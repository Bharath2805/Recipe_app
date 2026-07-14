# NutriWell Kitchen Architecture

## Project Goal

NutriWell Kitchen generates recipes from user-provided ingredients while keeping nutrition quality visible. It separates recipe creativity from nutrition trust. The system can reject unsafe or ambiguous inputs, label estimated nutrition, report potential allergen observations, and save completed recipes in local storage.

## High-Level Architecture

| Area | Responsibility |
| --- | --- |
| Next.js frontend | Collect recipe inputs, explain modes, show progress, render results, and display saved recipes. |
| FastAPI API | Validate requests, expose typed endpoints, manage generation jobs, enforce CORS and payload limits, and return structured errors. |
| Service layer | Convert API requests into workflow calls, classify validation outcomes, collect warnings, and shape UI-safe responses. |
| CrewAI workflow | Validate ingredients, generate recipe content, review quality, process nutrition, and format the final recipe. |
| Nutrition modules | Load local nutrient codes, normalize quantities, calculate deterministic nutrition where possible, and label provenance. |
| Repository layer | Save and read recipes from temporary local JSON storage with locking and atomic writes. |

## Frontend Responsibilities

The frontend is the primary user interface. It provides one main workflow:

1. The user enters ingredients, quantities, units, cuisine, meal type, servings, dietary preferences, and a mode.
2. The UI validates duplicate ingredients, empty values, unusual quantities, and invalid serving counts before calling the backend.
3. The UI calls validation first. If validation passes, it starts a generation job.
4. The UI polls job status and renders readable stages such as validating ingredients, matching nutrition data, creating the recipe, reviewing the result, preparing nutrition, and finalising the recipe.
5. The UI displays the recipe first, then nutrition source, completeness, warnings, allergen observations, and saved status.
6. The saved-recipes area lists recipes saved in this local application and opens a readable saved-recipe detail view.

The frontend does not store provider secrets and does not calculate trusted nutrition in the browser.

## FastAPI Responsibilities

FastAPI exposes the local API contract:

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Basic health check with request ID. |
| `GET /api/v1/system/status` | Backend readiness and data-status summary. |
| `GET /api/v1/data-sources` | Nutrition source and mapping summary. |
| `POST /api/v1/recipes/validate` | Validation without recipe generation. |
| `POST /api/v1/recipes/generate` | Create an asynchronous generation job. |
| `GET /api/v1/jobs/{job_id}` | Poll job status and result. |
| `POST /api/v1/jobs/{job_id}/cancel` | Request best-effort cancellation. |
| `GET /api/v1/recipes` | List saved local recipes. |
| `GET /api/v1/recipes/{recipe_id}` | Open one saved local recipe. |

The API uses Pydantic models, request IDs, CORS allowlists, a payload-size limit, structured errors, and redaction of local paths and internal exception details.

## Service-Layer Responsibilities

The service layer is the boundary between HTTP and the recipe workflow. It:

- Validates typed request models.
- Calls the selected backend workflow.
- Preserves mode isolation.
- Converts backend results into `RecipeServiceResponse`.
- Keeps storage failures separate from recipe-generation success.
- Carries nutrition provenance and completeness into the UI response.
- Converts provider or parsing failures into safe, structured errors.

This layer allows the API, tests, and future interfaces to share one backend contract.

## CrewAI Workflow

The recipe workflow has five stages:

| Stage | Purpose |
| --- | --- |
| Ingredient validation | Check ingredient safety, mode rules, and dataset support. |
| Recipe generation | Produce the recipe title, ingredient use, and instructions. |
| Quality review | Check completeness and recipe consistency. |
| Nutrition processing | Attach deterministic nutrition or labelled estimates. |
| Formatting | Return a structured recipe that satisfies the schema. |

CrewAI provides the collaborative recipe workflow, but the Python backend keeps deterministic policy checks around it. Provider output is parsed, normalized, and validated before the API returns it.

## Mode Behaviour

### STRICT

STRICT uses validated ingredient matches and dataset nutrition only. Unknown or ambiguous ingredients are rejected. AI-estimated nutrition is not silently substituted for missing deterministic values.

### FLEXIBLE

FLEXIBLE allows ingredients outside the validated dataset. Recipe and nutrition details may contain estimates. The response labels estimated nutrition and keeps it separate from deterministic dataset nutrition.

### FUSION

FUSION uses validated nutrition where it is complete. If deterministic nutrition is incomplete, it returns an explicitly labelled estimate instead of mixing incompatible totals. This prevents double-counting between source data and estimated values.

## Nutrition Data Sources

The nutrition system uses:

- Internal `NW-...` nutrient codes from the local nutrient CSV.
- Curated authoritative fixture records for a small set of foods.
- Local ingredient datasets for matching and compatibility checks.
- Mapping files that classify exact matches, aliases, ambiguous foods, rejected foods, and unmapped foods.

Only reviewed exact or alias mappings can contribute deterministic nutrition. Ambiguous and rejected mappings are surfaced as issues instead of being treated as valid matches.

## Ingredient Mapping

Ingredient names are normalized before matching. The matching layer distinguishes:

| Mapping type | Behaviour |
| --- | --- |
| Verified exact | Can be used for deterministic nutrition. |
| Verified alias | Can be used for deterministic nutrition with source traceability. |
| Ambiguous | Rejected in STRICT because the exact food identity is unclear. |
| Unmapped | Not used for deterministic nutrition. |
| Rejected | Explicitly blocked from deterministic nutrition. |

This is why generic foods such as `rice` can be rejected in STRICT while a more specific ingredient such as `cooked white rice` can pass.

## Nutrition Provenance

Each nutrition result carries a source label and completeness flag:

| Source label | Meaning |
| --- | --- |
| Validated dataset | Nutrition came from reviewed local source data. |
| Estimated nutrition | Nutrition is approximate and not fully verified against the dataset. |
| Unknown | Source is unavailable. |

The API keeps stable provenance fields for validation and tests. The UI converts them into readable labels.

## Validation And Quarantine

Validation protects against:

- Empty or duplicate ingredients.
- Control characters and overly long ingredient names.
- Invalid serving counts.
- Ambiguous dataset matches in STRICT.
- Incomplete deterministic nutrition in STRICT.
- Provider output that fails the recipe schema.
- Nutrient rows with incompatible dimensions or unapproved codes.
- Local path disclosure in errors.

Quarantined or invalid data cannot silently enter deterministic nutrition totals.

## Saved-Recipe Repository

Saved recipes are stored in temporary local JSON storage. The repository layer uses:

- File locks for concurrent writes.
- Atomic replacement to reduce corruption risk.
- Structured saved records with inputs, validation result, status, nutrition metadata, and recipe result.
- Read APIs for list and detail views.

This storage is suitable for local development and review. It is not account-based private user storage.

## Future Database Replacement Point

The `RecipeRepository` boundary is the replacement point for a database. A future implementation can keep the same service contract while replacing local JSON files with PostgreSQL, SQLite, or another durable store.

## Error Handling

Errors are returned as structured objects with a code, message, details object, and request ID. Internal exception types and local paths are not shown to the user. The UI displays concise messages and avoids raw API payloads.

## Security Boundaries

The frontend receives only public configuration through `NEXT_PUBLIC_API_BASE_URL`. Provider secrets remain in backend environment variables. The API restricts CORS to configured origins, limits payload size, uses typed request models, and redacts local filesystem paths from error responses.

Production mode rejects local provider flags at startup. This prevents a production runtime from silently serving deterministic local test responses.

## External Services

Live recipe generation requires an OpenAI API key. Optional search tooling can use a Serper API key. Deterministic tests avoid paid provider calls and exercise the same API and service contracts through local controlled paths.

## Request Flow

1. The user submits the recipe builder form.
2. The frontend validates basic form constraints.
3. The frontend calls `POST /api/v1/recipes/validate`.
4. FastAPI validates the Pydantic request and calls the service layer.
5. The service layer runs mode and ingredient validation.
6. If validation passes, the frontend calls `POST /api/v1/recipes/generate`.
7. FastAPI creates a job and returns the job ID.
8. The frontend polls `GET /api/v1/jobs/{job_id}`.
9. The backend runs the workflow, normalizes nutrition, validates the recipe schema, and optionally saves the result.
10. The frontend renders the recipe, nutrition provenance, warnings, allergen observations, and saved status.

## Testing Strategy

The project keeps meaningful automated tests at several layers:

- Backend unit tests for parsing, models, nutrition, datasets, allergens, reporting, migration, and serialization.
- Service tests for mode isolation, storage handling, provenance, and safe errors.
- API tests for request validation, job polling, CORS-adjacent behaviour, production guardrails, and saved recipes.
- Property tests for randomized invariants in parsing and migration.
- Security tests for local-path redaction and unsafe image references.
- Frontend component tests for validation, rendering, and backend-unavailable states.
- Playwright tests for desktop, mobile, tablet, accessibility, loading states, strict rejection, flexible estimates, and cross-browser rendering.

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
- Add a deployment-specific configuration guide after choosing a host.
- Add operational logging that preserves redaction rules.
- Add an admin-only data review workflow for ambiguous ingredient mappings.
