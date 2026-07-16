# NutriWell Kitchen

NutriWell Kitchen is a local recipe-generation application with ingredient validation, mode-specific policy checks, nutrition provenance, potential allergen observations, and saved recipes. The product uses a FastAPI backend, a CrewAI recipe workflow, and a Next.js frontend. It is intended for software review and experimentation, not for medical, dietary, or allergen-safety decisions.

New to the project? Start with the [Project Guide](docs/PROJECT_GUIDE.md), a practical, plain-English walkthrough of what it does, how the flow works, how to run it, and how to change it safely.

## Main Features

- Ingredient rows with quantity, unit, cuisine, meal type, servings, and dietary preferences.
- STRICT, FLEXIBLE, and FUSION recipe-generation modes.
- Searchable STRICT choices from reviewed mappings and usable local ingredient records.
- Ingredient validation before generation.
- Recipe generation through the backend service boundary.
- Nutrition processing with source and calculation-status labels.
- Warnings when nutrition is incomplete or estimated.
- Potential allergen observations that require manual verification.
- Local saved-recipes list and saved-recipe detail view.
- Asynchronous recipe generation with a job queue, polled status stages, and best-effort cancellation.
- Paginated saved-recipe listing with a bounded maximum page size.
- Request body-size limits enforced on the actual bytes received.
- A client error boundary that fails safely without exposing internal details.
- Typed FastAPI contract and generated TypeScript API types.

## Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js App Router, React, TypeScript |
| Backend API | FastAPI, Pydantic, Uvicorn |
| Recipe workflow | CrewAI with five recipe stages |
| Data and nutrition | Curated local mappings, local dataset loaders, nutrition normalization |
| Storage | Local JSON repository with file locking and atomic writes |
| Tests | Pytest, Hypothesis, Ruff, mypy, Pyright, Vitest, Playwright |

## Architecture Summary

The browser sends one typed generation request to FastAPI. FastAPI validates the request, creates a job, and calls the Python service layer. The service runs deterministic preflight checks and one CrewAI validation stage, then passes that result into four generation stages instead of asking the validation agent repeatedly. Nutrition normalization, warning collection, allergen observations, and optional local persistence run before the frontend receives the final job result.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full system description.

## Asynchronous Generation and Jobs

Recipe generation runs as an asynchronous job so the browser never blocks on a long provider call.

- `POST /api/v1/recipes/generate` returns `202 Accepted` with a `job_id` and an initial snapshot.
- The frontend polls `GET /api/v1/jobs/{job_id}` and renders readable stages (validating request, matching ingredients, generating recipe, reviewing, processing nutrition, formatting result).
- Terminal states are `succeeded`, `failed`, and `cancelled`.
- `POST /api/v1/jobs/{job_id}/cancel` requests best-effort cancellation. A queued job is cancelled immediately; a running job is cancelled at a final checkpoint **before** anything is persisted, so a cancelled job never leaves a saved recipe behind.
- Persistence is deferred until after that final cancellation check. Successful jobs persist (when requested) and record the cuisine the recipe was actually generated for.
- The in-memory job store is bounded: terminal jobs are pruned by a time-to-live and a maximum retained-job count, and active (queued or running) jobs are never pruned.

Job storage is in-process and non-durable. It is not shared across multiple backend instances and does not survive a restart; see [Storage and Planned Database](#storage-and-planned-database).

## API Overview

All responses are typed (Pydantic models) and carry a request ID. Errors are structured `{ code, message, details }` objects with internal exception types and local paths redacted.

| Method & path | Purpose |
| --- | --- |
| `GET /api/health` | Health check with request ID. |
| `GET /api/v1/system/status` | Backend readiness and data-status summary. |
| `GET /api/v1/data-sources` | Nutrition source and mapping summary. |
| `GET /api/v1/ingredients/search?q=&limit=` | Search STRICT-supported ingredients. |
| `POST /api/v1/recipes/validate` | Validate a request without generating. |
| `POST /api/v1/recipes/generate` | Create an async generation job (`202`). |
| `GET /api/v1/jobs/{job_id}` | Poll job status and result (`404` if unknown/expired). |
| `POST /api/v1/jobs/{job_id}/cancel` | Best-effort cancellation. |
| `GET /api/v1/recipes?limit=&offset=` | List saved recipes (paginated). |
| `GET /api/v1/recipes/{recipe_id}` | Open one saved recipe (`404` if not found). |

**Pagination.** `GET /api/v1/recipes` accepts optional `limit` (1–100) and `offset` (≥ 0). Omitting `limit` returns the full list (backward compatible); the top-level `count` is always the total, and `pagination` reports `{ limit, offset, count, total, has_more }`. Ordering is deterministic (ascending id) so pages never drop or duplicate records. Invalid values return `422`.

**Request-size limit.** Request bodies are capped at 128 KiB, enforced against the actual bytes received (so a missing, malformed, or dishonest `Content-Length` cannot bypass it). Oversized bodies return `413`; a malformed `Content-Length` returns `400`. These rejections still carry CORS headers so a browser can read the structured error.

The OpenAPI schema is served at `/openapi.json`; the frontend regenerates TypeScript types from it with `npm run generate:api`.

## Recipe Modes

| Mode | Behaviour |
| --- | --- |
| STRICT | Uses validated ingredient matches and dataset nutrition only. The UI requires source-clean choices and exact mass amounts. Canonical aliases cannot be entered twice, and generated recipes must use every selected food, preserve requested gram totals, and add no unselected foods. Unknown, conflicting, source-invalid, and nutrition-empty ingredients are rejected. |
| FLEXIBLE | Allows ingredients outside the validated dataset. Recipe and nutrition details may contain estimates. Estimated values are approximate. |
| FUSION | Lets the model choose cuisine and technique while preserving each requested ingredient and amount. Unsafe, dietary-conflicting, invalid, and non-food inputs are still rejected. Every food used by the method must remain in the ingredient array. Dataset nutrition is used only when every request identity and user-supplied gram mass is verified, the generated recipe preserves them, nothing is added, and the output does not declare an estimate; every other result uses one clearly labelled whole-recipe estimate. |

## Prerequisites

- Python `>=3.10,<3.14`
- `uv`
- Node.js `>=22.10.0`
- npm `>=10`
- An `OPENAI_API_KEY` for live recipe generation

## Installation

Install Python dependencies:

```bash
uv sync --frozen
```

Install frontend dependencies:

```bash
cd frontend
npm ci
```

Regenerate frontend API types after backend schema changes:

```bash
cd frontend
npm run generate:api
```

## Environment Variables

Backend variables:

```env
OPENAI_API_KEY=your_openai_key
SERPER_API_KEY=your_optional_serper_key
RECIPE_APPP_CORS_ORIGINS=http://127.0.0.1:3000,http://localhost:3000
RECIPE_APPP_ENV=development
```

Frontend variable:

```env
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

Do not put provider secrets in `NEXT_PUBLIC_*` variables or frontend files. In production, set `RECIPE_APPP_ENV=production` or `ENVIRONMENT=production`.

## Run Locally

Start the backend:

```bash
PYTHONPATH=src uv run uvicorn recipe_appp.api:app --host 127.0.0.1 --port 8000
```

Start the frontend:

```bash
cd frontend
npm run dev
```

Open `http://127.0.0.1:3000`.

## Production Build Commands

Backend container image:

```bash
docker build -t nutriwell-kitchen-api .
docker run --env-file .env -p 8000:8000 nutriwell-kitchen-api
```

Frontend production build:

```bash
cd frontend
npm run build
npm run start
```

## Running Tests

Backend checks:

```bash
uv run pytest -q
uv run ruff check .
uv run python -m mypy src
uv run pyright src
uv run python -m compileall -q -x '^./.venv/' .
uv lock --check
git diff --check
```

Frontend checks:

```bash
cd frontend
npm run lint
npm run typecheck
npm run test
npm run test:coverage
npm run build
npm run test:e2e
```

## Project Structure

```text
.
├── src/recipe_appp/         # Python backend package
│   ├── api.py               # FastAPI app, job manager, middleware, endpoints
│   ├── service.py           # HTTP <-> workflow boundary (RecipeBackend)
│   ├── crew.py              # CrewAI orchestration, validation, nutrition aggregation
│   ├── models.py            # Pydantic recipe/contract models
│   ├── nutrition*.py        # nutrient codes, aggregation, provenance, sources
│   ├── datasets.py          # ingredient dataset loading and normalization
│   ├── allergens.py         # dairy/allergen text classification
│   ├── parsing.py           # quantity/serving parsing
│   ├── storage.py           # RecipeRepository (locked, atomic JSON storage)
│   └── ...                  # errors, security, serialization, migration, reporting
├── tests/                   # backend pytest suite (unit, property, security, api)
├── frontend/
│   ├── app/                 # Next.js App Router (page.tsx, layout.tsx, error.tsx)
│   ├── src/                 # components and the typed API client
│   ├── tests/               # Vitest component/unit tests
│   └── e2e/                 # Playwright end-to-end tests
├── airecipedata/            # local ingredient dataset files
├── pyproject.toml           # backend deps, tool config (ruff, mypy, pytest)
└── Dockerfile / Procfile    # container / process definitions
```

## Data And Nutrition Sources

The application uses a small curated authoritative fixture set plus local dataset loaders. Verified exact and alias mappings can contribute deterministic nutrition. Local records are admitted to STRICT only when both the resolved record and every raw record that contributed to it are free of source-validation errors. Ambiguous, rejected, source-invalid, nutrition-empty, or unmapped ingredients cannot be silently treated as reliable nutrition data.

Current curated examples include raw Fuji apple, cooked enriched long-grain white rice, and raw skinless boneless chicken breast. The nutrient mapping covers selected internal `NW-...` codes such as energy, protein, fat, carbohydrate, fibre, sugars, and sodium.

## Accuracy Limitations

Nutrition coverage is limited by available source data and validated mappings. A completed dataset calculation means every recipe ingredient and available source row was processed without errors; it does not mean that every nutrient concept exists in the source. Estimated nutrition is approximate and should not be used for precise dietary planning. Missing nutrients are not filled with zero or hidden estimates.

Dataset values are scaled from per-100-g records using user-supplied mass, following the [USDA FoodData Central calculation model](https://fdc.nal.usda.gov/Foundation_Foods_Documentation/). The application does not yet apply cooking-yield or nutrient-retention factors, so prepared-dish values may differ from raw ingredient totals; see the USDA [recipe calculation guidance](https://www.ars.usda.gov/ARSUserFiles/80400525/Articles/ndbc26_recipe.pdf) and [retention-factor tables](https://www.ars.usda.gov/arsuserfiles/80400530/pdf/retn06.pdf). Nutrition is reported per requested serving, but it is not a regulatory serving-size determination.

Potential allergen observations are advisory. Always check product labels, preparation conditions, cross-contact risk, and individual medical requirements before preparing or eating a recipe.

## Storage and Planned Database

Saved recipes are stored in **local server-side JSON storage**, not a database. This is not authenticated user storage and should not be treated as private account history. The repository layer uses file locking (`fcntl.flock`) and atomic writes (write-temp-then-`os.replace` with `fsync`) to reduce corruption risk during local use.

This is intentional for development and review. It is **not** a production, multi-instance datastore: it does not support horizontal scaling, connection pooling, transactions across records, or concurrent access from multiple backend processes. Asynchronous job state is likewise held in memory and is not durable.

A production database is a **planned future phase**, not yet implemented. The `RecipeRepository` boundary is designed to make that migration low-risk:

- The repository interface (`list_recipes` / `get_recipe` / `save_recipe`) stays stable; only the implementation changes.
- The local JSON repository can be replaced with PostgreSQL, with schema migrations managed by Alembic.
- Persistence would use transactions, with indexes to support recipe listing and pagination.
- Durable job state and background workers (for example Redis plus a task queue such as Celery, RQ, or Dramatiq) would replace the in-process job store when multi-instance deployment is required.

See [ARCHITECTURE.md](ARCHITECTURE.md#recommended-production-database-architecture) for the migration path.

## Security Considerations

- **Secrets stay server-side.** Provider keys live only in backend environment variables; never in `NEXT_PUBLIC_*` variables or frontend code.
- **CORS** is restricted to a configured allowlist (`RECIPE_APPP_CORS_ORIGINS`), registered so that even rejected requests return CORS headers.
- **Request-size limits** (128 KiB) are enforced on actual received bytes, bounding request memory use.
- **Structured, redacted errors.** API errors never expose internal exception types or local filesystem paths; the frontend renders concise messages, not raw payloads, and the client error boundary shows no stack traces.
- **Production guardrail.** With `RECIPE_APPP_ENV=production` (or `ENVIRONMENT=production`), the app refuses to start with local mock-provider flags enabled, so a production runtime cannot silently serve deterministic test responses.
- **Bounded resources.** The job store is pruned by TTL and a maximum count; saved-recipe listings are paginated with a maximum page size.
- **Storage safety.** The repository rejects symlinked storage paths and writes atomically to avoid partial data after a crash.

Model-generated recipe text is rendered as text (not raw HTML) in the frontend. Treat all generated content as untrusted and review it before use.

## Known Limitations

- The curated authoritative nutrition fixture set is intentionally small.
- Estimated nutrition is approximate; cooking-yield and nutrient-retention factors are not applied.
- Potential allergen observations are advisory and cannot replace product labels or medical advice.
- Saved-recipe and job storage are local and non-durable; there is no production database yet.
- Live recipe quality depends on the configured external model and credentials.

## Future Improvements

- Replace local JSON storage with a production database (see the migration path above).
- Move durable job state and background processing to a queue/worker system for multi-instance deployment.
- Expand the reviewed authoritative food mappings.
- Add authenticated, account-scoped saved recipes if the product needs accounts.
- Add cooking-yield and nutrient-retention factors to dataset nutrition.
- Add operational logging that preserves the existing redaction rules.
