# NutriWell Kitchen

NutriWell Kitchen is a local recipe-generation application with ingredient validation, mode-specific policy checks, nutrition provenance, potential allergen observations, and saved recipes. The product uses a FastAPI backend, a CrewAI recipe workflow, and a Next.js frontend. It is intended for software review and experimentation, not for medical, dietary, or allergen-safety decisions.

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

## Recipe Modes

| Mode | Behaviour |
| --- | --- |
| STRICT | Uses validated ingredient matches and dataset nutrition only. The UI requires source-clean choices and exact mass amounts. Canonical aliases cannot be entered twice, and generated recipes must use every selected food, preserve requested gram totals, and add no unselected foods. Unknown, conflicting, source-invalid, and nutrition-empty ingredients are rejected. |
| FLEXIBLE | Allows ingredients outside the validated dataset. Recipe and nutrition details may contain estimates. Estimated values are approximate. |
| FUSION | Lets the model choose a fusion direction more freely when dataset coverage is incomplete. Unsafe, invalid, and non-food inputs are still rejected. Complete dataset matches use deterministic nutrition; incomplete matches use labelled estimates without mixing totals. |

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

## Data And Nutrition Sources

The application uses a small curated authoritative fixture set plus local dataset loaders. Verified exact and alias mappings can contribute deterministic nutrition. Local records are admitted to STRICT only when both the resolved record and every raw record that contributed to it are free of source-validation errors. Ambiguous, rejected, source-invalid, nutrition-empty, or unmapped ingredients cannot be silently treated as reliable nutrition data.

Current curated examples include raw Fuji apple, cooked enriched long-grain white rice, and raw skinless boneless chicken breast. The nutrient mapping covers selected internal `NW-...` codes such as energy, protein, fat, carbohydrate, fibre, sugars, and sodium.

## Accuracy Limitations

Nutrition coverage is limited by available source data and validated mappings. A completed dataset calculation means every recipe ingredient and available source row was processed without errors; it does not mean that every nutrient concept exists in the source. Estimated nutrition is approximate and should not be used for precise dietary planning. Missing nutrients are not filled with zero or hidden estimates.

Potential allergen observations are advisory. Always check product labels, preparation conditions, cross-contact risk, and individual medical requirements before preparing or eating a recipe.

## Local Storage Note

Saved recipes are stored in local server-side JSON storage. This is not authenticated user storage and should not be treated as private account history. The repository layer uses file locking and atomic writes to reduce corruption risk during local use.
