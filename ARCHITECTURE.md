# NutriWell Kitchen Architecture

## Project Goal

NutriWell Kitchen generates recipes from user provided ingredients while keeping nutrition quality visible. It separates recipe creativity from nutrition trust. The system can reject unsafe or ambiguous inputs, label estimated nutrition, report potential allergen observations, and save completed recipes in local storage.

## High Level Architecture

| Area | Responsibility |
| --- | --- |
| Next.js frontend | Collect recipe inputs, explain modes, show progress, render results, and display saved recipes. |
| FastAPI API | Validate requests, expose typed endpoints, manage generation jobs, enforce CORS and payload limits, and return structured errors. |
| Service layer | Convert API requests into workflow calls, classify validation outcomes, collect warnings, and shape UI safe responses. |
| CrewAI workflow | Validate ingredients, generate recipe content, review quality, process nutrition, and format the final recipe. |
| Nutrition modules | Load local nutrient codes, normalize quantities, calculate deterministic nutrition where possible, and label provenance. |
| Repository layer | Save and read recipes from temporary local JSON storage with locking and atomic writes. |

## System Data Flow

```mermaid
flowchart TD
    User([User])
    UI[Next.js UI]
    API[FastAPI API layer]
    JM[Job Manager - async ThreadPoolExecutor]
    SVC[Recipe Service - RecipeBackend]
    CREW[Recipe Crew and Agents]
    DATA[Dataset and Nutrition Processing]
    VP[Validation and Provenance]
    REPO[Recipe Repository]
    JSON[(Local JSON Storage)]

    User --> UI
    UI -->|POST /api/v1/recipes/generate| API
    API --> JM
    JM --> SVC
    SVC --> CREW
    CREW --> DATA
    DATA --> VP
    VP --> REPO
    REPO --> JSON
```

The write to the repository happens only after the final cancellation checkpoint (see [Job Lifecycle and Retention](#job-lifecycle-and-retention)), so a cancelled job never reaches local storage.

## Asynchronous Polling Flow

```mermaid
sequenceDiagram
    participant UI as Next.js UI
    participant API as FastAPI
    participant JM as Job Manager
    UI->>API: POST /api/v1/recipes/generate
    API->>JM: create job (queued) + submit worker
    API-->>UI: 202 Accepted { job_id, status }
    loop poll until terminal
        UI->>API: GET /api/v1/jobs/{job_id}
        API->>JM: snapshot (under lock)
        API-->>UI: { status, stage, result? }
    end
    opt user cancels
        UI->>API: POST /api/v1/jobs/{job_id}/cancel
        API->>JM: request cancellation (best effort)
    end
```

## Frontend Responsibilities

The frontend is the primary user interface. It provides one main workflow:

1. The user enters ingredients, quantities, units, cuisine, meal type, servings, dietary preferences, and a mode.
2. In STRICT mode, the UI searches reviewed mappings and source clean local records, requires a supported ingredient choice, and accepts only exact positive mass amounts.
3. The UI validates duplicates, blank rows, quantity and serving limits, then starts one generation job. The standalone validation endpoint remains available to API clients but is not repeated by the browser generation flow.
4. The UI polls job status and renders readable stages such as validating ingredients, matching nutrition data, creating the recipe, reviewing the result, preparing nutrition, and finalising the recipe.
5. The UI displays the recipe first, then nutrition source, calculation status, warnings, allergen observations, and saved status.
6. The saved recipes area lists recipes saved in this local application, newest first, and opens a readable saved recipe detail view.

The frontend does not store provider secrets and does not calculate trusted nutrition in the browser.

## FastAPI Responsibilities

FastAPI exposes the local API contract:

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Basic health check with request ID. |
| `GET /api/v1/system/status` | Backend readiness and data status summary. |
| `GET /api/v1/data-sources` | Nutrition source and mapping summary. |
| `GET /api/v1/ingredients/search` | Search reviewed and usable local ingredients supported in STRICT mode. |
| `POST /api/v1/recipes/validate` | Validation without recipe generation. |
| `POST /api/v1/recipes/generate` | Create an asynchronous generation job. |
| `GET /api/v1/jobs/{job_id}` | Poll job status and result. |
| `POST /api/v1/jobs/{job_id}/cancel` | Request best effort cancellation. |
| `GET /api/v1/recipes` | List saved local recipes. |
| `GET /api/v1/recipes/{recipe_id}` | Open one saved local recipe. |

The API uses Pydantic models, request IDs, CORS allowlists, a payload size limit, structured errors, and redaction of local paths and internal exception details.

## Job Lifecycle and Retention

Generation runs asynchronously in a job manager backed by a bounded thread pool. Each job moves through a small state machine:

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: worker starts
    queued --> cancelled: cancel (future cancelled before start)
    running --> succeeded: generated (and persisted if requested)
    running --> failed: generation error
    running --> cancelled: cancel at final checkpoint (nothing persisted)
    succeeded --> [*]
    failed --> [*]
    cancelled --> [*]
```

Key properties:

- Snapshot consistency. The `202` payload from job creation is captured under the manager lock, so it can never reflect a half applied state written concurrently by the worker thread.
- Deferred persistence. The worker generates with persistence disabled, then performs a final cancellation check under the lock. Only past that commit point is the recipe persisted. A cancel that arrives before the checkpoint discards the result with nothing written. A cancel after it is a no-op because the result is already committed. This guarantees a cancelled job never leaves a saved recipe.
- Cuisine correctness. Deferred persistence records the cuisine the recipe was actually generated for. In FLEXIBLE mode this is the AI suggested cuisine, matching the crew's own persistence.
- Storage metadata. The `attempted` flag in `storage_result` reflects the request's persistence intent even when there is no successful recipe to save, so the async and synchronous paths report consistent metadata.
- Retention. Terminal jobs, meaning succeeded, failed, or cancelled, are pruned by a configurable time to live and a maximum retained job count, under the lock. Queued and running jobs are never pruned. This keeps the in memory store bounded under sustained traffic.

Job state is in process and non durable. It is not shared across backend instances and does not survive a restart. A durable job store is part of the [recommended production architecture](#recommended-production-database-architecture).

## Request Handling and Pagination

- Body size middleware. A pure ASGI middleware enforces the 128 KiB limit against the actual bytes received, not just the `Content-Length` header, so a missing, malformed, or dishonest length cannot bypass it. It buffers and replays the body so downstream handlers can still read it. Oversized bodies return `413`. A malformed `Content-Length` returns `400`.
- CORS ordering. The size limit middleware is registered so that CORS wraps outside it. Its `413` and `400` rejections still carry `Access-Control-Allow-Origin`, so a browser can read the structured error on a cross origin request.
- Pagination. `GET /api/v1/recipes` accepts an optional `limit` from 1 to 100 and an `offset` of 0 or more. With no `limit` it returns the full list, which keeps older clients working. Results are ordered deterministically by ascending id, so pages never drop or duplicate records. The top level `count` is the total. The `pagination` object reports `limit`, `offset`, `count`, `total`, and `has_more`. Out of range values are rejected with `422`.

## Service Layer Responsibilities

The service layer is the boundary between HTTP and the recipe workflow. It:

- Validates typed request models.
- Calls the selected backend workflow.
- Preserves mode isolation.
- Converts backend results into `RecipeServiceResponse`.
- Keeps storage failures separate from recipe generation success.
- Carries nutrition provenance and completeness into the UI response.
- Converts provider or parsing failures into safe, structured errors.

This layer allows the API, tests, and future interfaces to share one backend contract.

## CrewAI Workflow

The recipe workflow has five logical stages. Ingredient validation runs once in a gating crew. Its structured result is passed into a four stage generation crew:

| Stage | Purpose |
| --- | --- |
| Ingredient validation | Check ingredient safety, mode rules, and dataset support. |
| Recipe generation | Produce the recipe title, ingredient use, and instructions. |
| Quality review | Check completeness and recipe consistency. |
| Nutrition processing | Attach deterministic nutrition or labelled estimates. |
| Formatting | Return a structured recipe that satisfies the schema. |

CrewAI provides the collaborative recipe workflow, but the Python backend keeps deterministic policy checks around it. Only the recipe generation agent can use web research. Validation, quality, nutrition, and formatting operate on bounded request or prior stage data. Provider output is parsed, normalized, and validated before the API returns it.

## Mode Behaviour

### STRICT

STRICT uses validated ingredient matches and dataset nutrition only. It rejects unknown identities, ambiguous aliases, unsafe modifier guesses, fuzzy matches, duplicate aliases for one canonical food, raw or resolved source errors, and unsupported quantities before provider work. After generation it verifies that every selected food appears, no unselected food was added, every quantity is positive, and requested gram totals were preserved. AI estimated nutrition is never substituted for missing deterministic values.

### FLEXIBLE

FLEXIBLE allows ingredients outside the validated dataset. Recipe and nutrition details may contain estimates. The response labels estimated nutrition and keeps it separate from deterministic dataset nutrition.

### FUSION

FUSION gives the model freedom over cuisine, seasoning, and technique, but not over request identity or quantity. Request time evidence records whether each ingredient identity is verified and whether its amount is a supported gram mass. After generation, a deterministic audit rejects omitted, duplicated, substituted, or amount changed requested ingredients and unsafe generated ingredient text. Added ingredients are allowed when explicit, but they make nutrition estimate only. If the final output says additions were used while omitting them from the ingredient array, the recipe fails rather than receiving misleading nutrition.

Dataset nutrition is used only when every requested identity and user supplied gram mass is verified, the output preserves them, the model adds nothing, and the final output does not declare an estimate. Otherwise FUSION returns one explicitly labelled whole recipe estimate and retains the dataset attempt only as provenance evidence. Dataset totals and overlapping model estimates are never added together.

## Nutrition Data Sources

The nutrition system uses:

- Internal NW nutrient codes from the local nutrient CSV.
- Curated authoritative fixture records for a small set of foods.
- Local ingredient datasets for matching and compatibility checks.
- Mapping files that classify exact matches, aliases, ambiguous foods, rejected foods, and unmapped foods.

Reviewed exact or alias mappings take priority. Conflict resolved local records can contribute deterministic nutrition only when the resolved record and every contributing raw record contain usable nutrition with no source validation errors. This prevents resolution from hiding a quarantined raw row. Ambiguous, rejected, conflicting, source invalid, and nutrition empty records are excluded from the STRICT chooser.

## Ingredient Mapping

Ingredient names are normalized before matching. The matching layer distinguishes:

| Mapping type | Behaviour |
| --- | --- |
| Verified exact | Can be used for deterministic nutrition. |
| Verified alias | Can be used for deterministic nutrition with source traceability. |
| Local exact | Can be used when the local identity is unambiguous and contains usable normalized nutrition. |
| Ambiguous | Rejected in STRICT because the exact food identity is unclear. |
| Unmapped | Not used for deterministic nutrition. |
| Rejected | Explicitly blocked from deterministic nutrition. |

This is why a generic food such as `rice` can be rejected in STRICT while a more specific ingredient such as `cooked white rice` can pass.

## Nutrition Provenance

Each nutrition result carries a source label and calculation status flag:

| Source label | Meaning |
| --- | --- |
| Validated dataset | Nutrition came from reviewed local source data. |
| Estimated nutrition | Nutrition is approximate and not fully verified against the dataset. |
| Unknown | Source is unavailable. |

The API keeps stable provenance fields for validation and tests. The `complete` flag means all recipe ingredients and available source rows were processed without an error. It does not claim that every nutrient concept exists in the source data. The UI describes this as calculation status rather than complete dietary coverage.

Deterministic totals scale per 100 gram source values by user supplied ingredient mass, consistent with the [USDA FoodData Central calculation model](https://fdc.nal.usda.gov/Foundation_Foods_Documentation/). Cooking yield and nutrient retention factors are not yet applied, so the metadata reports that limitation even when source processing is complete.

## Validation and Quarantine

Validation protects against:

- Empty or duplicate ingredients.
- Multiple aliases that resolve to the same canonical food.
- Control characters and overly long ingredient names.
- Misaligned, non positive, non mass, or excessive STRICT amounts.
- Invalid serving counts.
- Ambiguous dataset matches in STRICT.
- Generated STRICT recipes that omit selected foods, add unselected foods, or alter requested weights.
- Incomplete deterministic nutrition in STRICT.
- Provider output that fails the recipe schema.
- Nutrient rows with incompatible dimensions or unapproved codes.
- Local path disclosure in errors.

Quarantined or invalid data cannot silently enter deterministic nutrition totals.

## Saved Recipe Repository

Saved recipes are stored in temporary local JSON storage. The repository layer uses:

- File locks for concurrent writes.
- Atomic replacement to reduce corruption risk.
- Structured saved records with inputs, validation result, status, nutrition metadata, and recipe result.
- Read APIs for list and detail views.

This storage is suitable for local development and review. It is not account based private user storage.

## Recommended Production Database Architecture

Local JSON storage and the in memory job store are development conveniences, not production infrastructure. A database is a planned future phase and is not implemented in this branch. The current design keeps that migration low risk by isolating persistence behind the `RecipeRepository` boundary.

A reasonable migration path, without changing the service contract:

- Stable repository interface. `list_recipes`, `get_recipe`, and `save_recipe` remain the boundary. Only the implementation changes, so the service, API, and tests are unaffected.
- Relational store. Replace the JSON repository with PostgreSQL. Manage schema evolution with Alembic migrations.
- Transactions. Persist each saved recipe in a transaction so a failure never leaves partial data, the same guarantee the atomic JSON write provides today.
- Indexes. Add indexes to support recipe listing and pagination, for example an ascending primary key or a created timestamp index, so limit and offset queries, or a keyset cursor, stay efficient as the table grows.
- Durable job state. Move job records out of process, for example into Redis or a database table, so job status survives restarts and is shared across instances.
- Background workers. Replace the in process thread pool with a task queue and workers, such as Celery, RQ, or Dramatiq, for horizontal scaling.
- Compatibility. These are additive infrastructure changes. None require altering the current mode logic, nutrition provenance, or validation policy.

Until then, the documentation and code treat JSON storage and in memory jobs as explicitly non durable and single instance.

## Error Handling

Errors are returned as structured objects with a code, message, details object, and request ID. Internal exception types and local paths are not shown to the user. The UI displays concise messages and avoids raw API payloads.

## Security Boundaries

The frontend receives only public configuration through `NEXT_PUBLIC_API_BASE_URL`. Provider secrets remain in backend environment variables. The API restricts CORS to configured origins, limits payload size, uses typed request models, and redacts local filesystem paths from error responses.

Production mode rejects local provider flags at startup. This prevents a production runtime from silently serving deterministic local test responses.

## External Services

Live recipe generation requires an OpenAI API key. Optional search tooling can use a Serper API key. Deterministic tests avoid paid provider calls and exercise the same API and service contracts through local controlled paths.

## Request Flow

1. The user submits the recipe builder form.
2. The frontend validates form constraints and calls `POST /api/v1/recipes/generate` once.
3. FastAPI validates the Pydantic request, creates a job, and returns the job ID.
4. The frontend polls `GET /api/v1/jobs/{job_id}`.
5. The backend runs deterministic preflight checks and one validation agent pass.
6. A four stage generation crew reuses the accepted validation context.
7. The backend normalizes nutrition, enforces mode specific output policy, validates the recipe schema, and optionally saves the result.
8. The frontend renders the recipe, nutrition provenance, warnings, allergen observations, and saved status.

## Testing Strategy

The project keeps meaningful automated tests at several layers:

- Backend unit tests for parsing, models, nutrition, datasets, allergens, reporting, migration, and serialization.
- Service tests for mode isolation, storage handling, provenance, and safe errors.
- API tests for request validation, job polling, CORS adjacent behaviour, production guardrails, and saved recipes.
- Property tests for randomized invariants in parsing and migration.
- Security tests for local path redaction and unsafe image references.
- Frontend component tests for validation, rendering, and backend unavailable states.
- Playwright tests for desktop, mobile, tablet, accessibility, loading states, strict rejection, flexible estimates, and cross browser rendering.

## Known Limitations

- The curated authoritative fixture set is intentionally small.
- Live provider quality depends on external model behaviour and configured credentials.
- Estimated nutrition is approximate.
- Potential allergen observations are advisory and cannot replace product labels or medical advice.
- Local JSON storage is not a production user database.
- No cloud deployment is included in this branch.

## Future Improvements

- Replace local JSON storage with a real database.
- Expand reviewed authoritative food mappings.
- Add authenticated saved recipes if the product needs accounts.
- Add a deployment specific configuration guide after choosing a host.
- Add operational logging that preserves redaction rules.
- Add an admin only data review workflow for ambiguous ingredient mappings.
