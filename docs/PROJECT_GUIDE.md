# Recipe App Project Guide

This guide explains the Recipe App (NutriWell Kitchen) in plain English. It is written for a professor, a fellow student, or a new developer who has never seen the code before. It is more practical and beginner friendly than the other two documents. For a short overview see [README.md](../README.md). For the deeper technical design see [ARCHITECTURE.md](../ARCHITECTURE.md).

## 1. What this project is

NutriWell Kitchen is a local web application that creates recipes from ingredients you type in. Its main idea is simple: keep the creative part (writing a recipe) separate from the trustworthy part (knowing where the nutrition numbers came from).

It solves a common problem with recipe tools. Many tools invent nutrition values and present them as facts. This project instead tells you clearly whether a nutrition value came from a reviewed dataset or was only estimated by a language model. A "dataset" here means a curated set of food records with known nutrition per 100 grams.

Who can use it: anyone running it on their own machine for learning, review, or experimentation. It is not built for medical, dietary, or allergen safety decisions.

In the interface a user can:

- Enter ingredients with quantities and units.
- Choose a cuisine, a meal type, servings, and dietary preferences.
- Pick one of three modes (STRICT, FLEXIBLE, FUSION).
- Generate a recipe and watch its progress.
- See the recipe, its nutrition, and where the nutrition came from.
- Read potential allergen notes.
- Save recipes and open them again later.

What the current version supports: everything above, running on one machine, with recipes and job state stored locally.

What is still planned: a real database, durable background jobs that survive a restart, and user accounts. These are not built yet. This guide marks them clearly as future work.

## 2. Main features

- **Recipe generation.** The app turns your ingredients and choices into a full recipe with a title, steps, and nutrition.
- **Ingredient input.** You add one row per ingredient, each with a quantity and a unit.
- **Recipe modes.** STRICT, FLEXIBLE, and FUSION change how strict the rules are. Section 3 explains each one.
- **Nutrition calculation.** The app calculates nutrition per serving. Dataset values are scaled from per 100 gram records using the mass you entered.
- **Nutrition source tracking (provenance).** Every result records whether the numbers are dataset derived or estimated. Section 7 explains this.
- **Dietary checks.** The app can remove a dietary label that a named ingredient clearly contradicts. For example, it removes a "gluten free" label if an ingredient is plain wheat flour. It understands negations such as "wheat free".
- **Allergen related warnings.** The app can flag some named allergens, such as dairy words. These are advisory notes only. They are not a medical or food safety guarantee, and they cannot detect hidden or cross contact allergens. Always check the real product labels.
- **Saved recipes.** Completed recipes can be saved and listed again.
- **Background recipe generation jobs.** Generating a recipe can take time, so it runs as a background job. The page does not freeze while it waits.
- **Job progress.** The interface shows readable stages while the job runs.
- **Cancellation.** You can cancel a job that is still queued or running.
- **Pagination.** The saved recipe list can be requested in pages using `limit` and `offset`.
- **Frontend error handling.** If a screen crashes, a friendly error page appears instead of a blank page. It does not show internal error details.
- **Responsive interface.** The layout works on desktop, tablet, and phone widths.

## 3. The three recipe modes

A "mode" decides how careful the app is about ingredients and nutrition.

### STRICT mode

Use STRICT when you want trustworthy nutrition and no guessing.

- Ingredients must match the approved dataset.
- Unknown or ambiguous ingredients are rejected. "Ambiguous" means the exact food is unclear, for example plain `rice`, which could be many different foods.
- The mode is designed to fail safely. If it is not sure, it refuses rather than guessing.
- Nutrition comes only from reviewed dataset records.
- When validation fails, the app returns a clear message and does not produce a recipe with invented nutrition.

Example: You enter `cooked white rice` and `apple`. Both are in the dataset, so STRICT generates the recipe and uses dataset nutrition. If you enter plain `rice`, STRICT rejects it and asks you to choose a specific supported ingredient.

### FLEXIBLE mode

Use FLEXIBLE when you want a creative recipe and you accept that some nutrition may be estimated.

- It allows ingredients that are not in the reviewed dataset.
- The model can make substitutions and suggestions and can pick a suitable cuisine.
- Nutrition may be estimated when a dataset match is not available.
- Estimated nutrition is clearly labelled as an estimate, and it is kept separate from dataset nutrition.
- Safety checks still apply. Clearly unsafe or non food inputs are still blocked.

Example: You enter `dragonfruit`, which is not in the dataset. FLEXIBLE still creates a recipe, marks the nutrition as an estimate, and shows a note that the values are approximate.

### FUSION mode

"Fusion" here means the model is free to mix cooking styles and cuisines, but it must keep your exact ingredients and amounts.

- The model chooses the cuisine, seasoning, and technique.
- The app records evidence for each ingredient: whether its identity is verified and whether its amount is a supported gram mass.
- After generation, a deterministic check compares the output against your request.
- It detects missing ingredients, repeated ingredients, and unexpected added ingredients.
- Dataset nutrition is used only when every requested ingredient identity and gram mass is verified, the output preserves them, nothing was added, and the output does not declare an estimate.
- In every other case it returns one clearly labelled whole recipe estimate. Dataset totals and model estimates are never added together.

Example: You enter `chicken 200 g` and `apple 100 g`. If the model keeps both exactly and both are verified in the dataset, FUSION uses dataset nutrition. If the model adds an unlisted spice, the nutrition becomes a labelled estimate instead.

## 4. How the complete system works

Here is the full flow from click to result.

1. The user opens the Next.js frontend in a browser. Next.js is the framework that builds the web pages.
2. The user enters ingredients and selects a mode.
3. The frontend sends the request to the FastAPI backend. FastAPI is the Python web framework that serves the API.
4. The backend validates the request (types, sizes, and basic rules).
5. A background job is created and the backend immediately returns a job id.
6. The recipe service starts the recipe workflow for that job.
7. The agents generate and review the recipe. An "agent" is one focused worker in the workflow.
8. Nutrition and provenance are calculated.
9. The final output is validated against the recipe schema (its required shape).
10. The result is returned to the frontend when the job is polled.
11. The recipe is saved only when persistence is requested and the job was not cancelled.
12. The frontend displays the recipe, its nutrition, and where the nutrition came from.

Background polling in simple words: the browser does not wait on one long request. Instead it asks the backend "is the job done yet?" every fraction of a second. It keeps asking until the job succeeds, fails, or is cancelled, then it shows the result.

```mermaid
flowchart TD
    User([User])
    UI[Next.js frontend]
    API[FastAPI backend]
    JM[Job Manager]
    SVC[Recipe Service]
    CREW[Recipe agents and crew]
    DATA[Dataset and nutrition processing]
    VP[Validation and provenance]
    REPO[Recipe repository]
    JSON[(Local JSON storage)]

    User --> UI
    UI -->|POST /api/v1/recipes/generate| API
    API --> JM
    JM --> SVC
    SVC --> CREW
    CREW --> DATA
    DATA --> VP
    VP --> REPO
    REPO --> JSON
    UI -.->|poll GET /api/v1/jobs/id| API
```

The saving step (repository to storage) runs only after the final cancellation check, so a cancelled job never saves a recipe.

## 5. Main project components

### Frontend

- Built with Next.js and React using TypeScript.
- It is the main user interface for entering ingredients and reading results.
- It talks to the backend through a small typed API client in `frontend/src/lib/api.ts`.
- It polls the job status endpoint until the job finishes.
- It shows validation messages, loading states, and job stages.
- It has an application error boundary at `frontend/app/error.tsx`. If a page throws an error, this shows a safe fallback page with a retry button and no internal details.

### FastAPI backend

- Exposes the API endpoints (see Section 15).
- Validates every request using Pydantic models. Pydantic is a Python library that checks data shapes.
- Enforces a request body size limit so a huge request cannot overload the server.
- Uses a CORS allowlist. CORS decides which website origins may call the API from a browser.
- Creates background jobs, reports job status, and supports cancellation.
- Lists saved recipes with pagination.

### Service layer

- Located in `src/recipe_appp/service.py`.
- It sits between the API routes and the recipe workflow.
- It exists so the API, the tests, and any future interface can share one clear contract.
- It converts a request into a workflow call and shapes the result for the UI.
- It controls persistence. Saving is a separate step, so a storage failure does not look like a recipe failure, and a cancelled job can skip saving entirely.

### Recipe agents and crew

- Located in `src/recipe_appp/crew.py` with configuration in `src/recipe_appp/config/agents.yaml` and `src/recipe_appp/config/tasks.yaml`.
- The workflow uses four agents:
  - **Ingredient Validation Agent** (`ingredient_validator`): checks ingredient safety, mode rules, and dataset support.
  - **Recipe Generation Agent** (`recipe_generator`): writes the recipe title, ingredient use, and steps.
  - **Recipe Quality Agent** (`recipe_quality_assurance`): checks completeness and consistency.
  - **Nutrition Processing Agent** (`nutritionist`): attaches dataset nutrition or labelled estimates.
- The work is divided into five tasks: `validate_ingredients`, `generate_recipe`, `quality_assurance_check`, `analyze_nutrition`, and `format_recipe_json`.
- Validation runs once as a gate. Its result is passed into the generation stages, so the validation agent is not asked again and again.
- The three modes differ in how strict the surrounding Python checks are. STRICT allows only verified dataset nutrition. FLEXIBLE allows labelled estimates. FUSION allows creative style but still verifies your ingredients and amounts.
- Only the generation agent can use web research. The other agents work on bounded request data or the previous stage output. All model output is parsed and validated before the API returns it.

### Nutrition and dataset processing

- Located mainly in `src/recipe_appp/nutrition.py`, `src/recipe_appp/nutrition_sources.py`, and `src/recipe_appp/datasets.py`.
- **Dataset derived nutrition** comes from reviewed local records.
- **AI estimated nutrition** comes from the model when no dataset match is available.
- **Mixed source nutrition** does not happen silently. FUSION either uses full dataset nutrition or one labelled whole recipe estimate, never a hidden mix.
- **Provenance** records the source of every value (see Section 7).
- **Quantity conversion** scales per 100 gram values by the mass you entered, and converts supported units.
- **Validation** rejects negative values, unapproved nutrient codes, and mismatched units.

### Storage

- Located in `src/recipe_appp/storage.py` behind a `RecipeRepository` class. This class is the boundary: the rest of the code calls `list_recipes`, `get_recipe`, and `save_recipe` and does not care how storage works underneath.
- Recipes are saved to a local JSON file at `knowledge/recipes/generated_recipes.json`.
- Writes use a file lock and an atomic replace. A file lock prevents two writes at once. An atomic replace writes to a temporary file and swaps it in, so a crash does not leave half written data.
- Local JSON is fine for development and review on one machine.
- It is not ideal for production with several servers, because a plain file cannot be shared safely across many processes and does not support transactions or indexes. A database is planned for that case (see Section 20).

## 6. Job lifecycle

A generation job moves through these states, using the exact names from the code:

- `queued`: created and waiting for a worker.
- `running`: a worker is generating the recipe.
- `succeeded`: finished with a valid result.
- `failed`: finished with an error.
- `cancelled`: stopped on request.

How it works:

- A job is created when the frontend calls the generate endpoint. The backend returns a job id right away.
- The frontend reads progress by polling the job status endpoint. It shows readable stages such as validating request, matching ingredients, generating recipe, reviewing recipe, processing nutrition, and formatting result.
- Cancellation is best effort. A queued job is cancelled at once. A running job is cancelled at a final checkpoint before anything is saved.
- Persistence happens only after that final cancellation check. This is why a cancelled job never leaves a saved recipe.
- Completed jobs (succeeded, failed, cancelled) are removed after a retention period and once a maximum retained count is passed. This keeps memory use bounded.
- Active jobs (queued or running) are never removed by that cleanup.

Job state lives in memory. It is not shared across servers and does not survive a restart.

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: worker starts
    queued --> cancelled: cancel before start
    running --> succeeded: valid result
    running --> failed: error
    running --> cancelled: cancel before save
    succeeded --> [*]
    failed --> [*]
    cancelled --> [*]
```

## 7. Nutrition provenance

"Provenance" means the origin of something. Here it means where each nutrition value came from.

Users should know this because a dataset value and a model estimate are not equally reliable. Showing the source keeps the app honest.

- **Dataset derived values** come from reviewed records. They are the most trustworthy.
- **AI estimated values** come from the model. They are approximate.
- **Mixed values** are avoided. FUSION picks one path so dataset and estimate numbers are not added together.
- **Request verified ingredients** are ingredients whose identity and gram mass were confirmed against the dataset. Each ingredient carries this flag, so you can see which parts of your request were verified even when the final nutrition is an estimate.
- **Partial dataset matches** happen when only some ingredients are in the dataset. In FUSION this leads to one labelled whole recipe estimate rather than a misleading mix.
- Estimated values should never be shown as exact facts. The interface labels them clearly.

Example: You make a FUSION recipe with `chicken 200 g` (verified) and `dragonfruit 100 g` (not in the dataset). The nutrition is returned as one labelled estimate. The per ingredient provenance still shows that chicken was request verified, so you know that part of your input was matched even though the totals are estimated.

## 8. Requirements before running the project

Required software, read from the repository:

- **Python** version `>=3.10,<3.14`.
- **uv**, the Python package and environment tool used here.
- **Node.js** version `>=22.10.0`.
- **npm** (Node's package manager), version `>=10` is recommended.
- **Git** to clone and manage the code.
- Supported operating systems: macOS, Linux, and Windows.

Data files: the local ingredient dataset lives in the `airecipedata` folder and the curated nutrition fixtures live under `src/recipe_appp/data`. These are already in the repository.

Settings, grouped by purpose:

- **Required for live recipe generation:** `OPENAI_API_KEY`.
- **Optional:** `SERPER_API_KEY` (only used for optional web search), `RECIPE_APPP_CORS_ORIGINS`.
- **Development only:** `RECIPE_APPP_MOCK_PROVIDER`, `RECIPE_APPP_MOCK_BACKEND`, `RECIPE_APPP_MOCK_DELAY_MS`.
- **Test only:** `RECIPE_APPP_MOCK_PROVIDER` and `RECIPE_APPP_MOCK_FAILURE` help tests run without a real provider.
- **Production:** `RECIPE_APPP_ENV=production` or `ENVIRONMENT=production` turns on a guardrail. In production the app refuses to start if a mock flag is enabled, so it can never silently serve fake test recipes.

You do not need `OPENAI_API_KEY` for local development or tests if you use the mock provider described below.

## 9. Environment configuration

Create a file named `.env` in the project root. Do not commit it. Never put a real key in the frontend.

Backend variables:

```env
OPENAI_API_KEY=YOUR_API_KEY_HERE
SERPER_API_KEY=YOUR_OPTIONAL_SEARCH_KEY_HERE
RECIPE_APPP_CORS_ORIGINS=http://127.0.0.1:3000,http://localhost:3000
RECIPE_APPP_ENV=development
```

Frontend variable:

```env
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

What each one controls:

- `OPENAI_API_KEY`: the provider key for live recipe generation. Required for live use. Must stay secret. Backend only.
- `SERPER_API_KEY`: an optional key for web search during generation. Optional. Must stay secret. Backend only.
- `RECIPE_APPP_CORS_ORIGINS`: the list of browser origins allowed to call the API. Optional. Safe to set locally.
- `RECIPE_APPP_ENV`: the environment name. Set it to `production` to enable the production guardrail. Optional in development.
- `NEXT_PUBLIC_API_BASE_URL`: the backend URL the browser calls. Any value starting with `NEXT_PUBLIC_` is visible in the browser, so never put a secret here.

Mock provider for local development and tests:

- Set `RECIPE_APPP_MOCK_PROVIDER=1` on the backend to generate recipes without any provider key. This path still uses the real local dataset and nutrition logic, so it is good for local work and automated tests.
- The production guardrail means this flag cannot be used while `RECIPE_APPP_ENV=production` (or `ENVIRONMENT=production`). The app will refuse to start in that case.

## 10. How to install the backend

Run these commands from a terminal.

```bash
# 1. Clone the repository (use your own copy or fork URL)
git clone https://github.com/Bharath2805/Recipe_app.git
cd Recipe_app

# 2. Install Python dependencies and create the .venv environment
uv sync --frozen
```

`uv sync` creates a local virtual environment in a `.venv` folder and installs the exact locked versions. A "virtual environment" is an isolated set of Python packages just for this project.

You usually do not need to activate anything, because `uv run <command>` runs inside `.venv` for you. If you prefer to activate it manually:

```bash
# macOS or Linux
source .venv/bin/activate

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

Check that installation worked:

```bash
uv run python -c "import recipe_appp; print('backend ready')"
```

## 11. How to run the backend

Start the backend with the mock provider (no key needed):

```bash
PYTHONPATH=src RECIPE_APPP_MOCK_PROVIDER=1 uv run uvicorn recipe_appp.api:app --host 127.0.0.1 --port 8000
```

Or start it for live generation (needs `OPENAI_API_KEY` in your environment or `.env`):

```bash
PYTHONPATH=src uv run uvicorn recipe_appp.api:app --host 127.0.0.1 --port 8000
```

Details:

- The default host is `127.0.0.1` and the default port is `8000`.
- The interactive API documentation is at `http://127.0.0.1:8000/docs`.
- The raw API schema is at `http://127.0.0.1:8000/openapi.json`.
- Check the health endpoint: `curl http://127.0.0.1:8000/api/health`. A healthy reply includes `"status": "ok"`.

Common startup errors:

- "address already in use": a backend is already running on port 8000. Stop it or use another port.
- "OpenAI credentials are not configured": you started live mode without a key. Use the mock provider or set `OPENAI_API_KEY`.
- "Production runtime cannot start with local provider modes enabled": you set a mock flag with `RECIPE_APPP_ENV=production`. Remove the mock flag or the production flag.

## 12. How to install and run the frontend

The frontend lives in the `frontend` folder.

```bash
# Install dependencies
cd frontend
npm ci
```

Set the backend URL if it is not the default. The default already points to `http://127.0.0.1:8000`, so you can skip this if your backend runs there. To override it, put `NEXT_PUBLIC_API_BASE_URL` in your environment or a frontend `.env` file.

Start development mode:

```bash
npm run dev
```

Open `http://127.0.0.1:3000` in your browser.

Create and run a production build:

```bash
npm run build
npm run start
```

## 13. How to run the complete application

Use two terminals.

1. Start the backend (terminal one):

```bash
cd Recipe_app
PYTHONPATH=src RECIPE_APPP_MOCK_PROVIDER=1 uv run uvicorn recipe_appp.api:app --host 127.0.0.1 --port 8000
```

2. Start the frontend (terminal two):

```bash
cd Recipe_app/frontend
npm run dev
```

3. Open `http://127.0.0.1:3000` in your browser.
4. Enter one or more ingredients with amounts.
5. Select a mode (STRICT, FLEXIBLE, or FUSION).
6. Click generate. The backend creates a background job.
7. Watch the progress stages until the job finishes.
8. View the recipe, its nutrition, and the nutrition source labels.
9. Save the recipe, then open it again from the saved list.

Default ports: backend `8000`, frontend `3000`.

## 14. How to run the tests

### Backend tests

```bash
# Full test suite
uv run pytest -q

# A focused test file or a keyword
uv run pytest tests/test_modes.py
uv run pytest -k "fusion"

# Lint, types, and a compile check
uv run ruff check src tests
uv run mypy
uv run pyright
uv run python -m compileall src
```

### Frontend tests

```bash
cd frontend
npm run typecheck   # TypeScript check
npm run lint        # ESLint
npm run test        # Vitest unit and component tests
npm run build       # Production build
npm run test:e2e    # Playwright end to end tests
```

Notes:

- Playwright should run against isolated test servers, not against a development server you are already using. The bundled Playwright config starts its own backend and frontend for the test run.
- The Playwright config starts the backend with the mock provider enabled, so end to end tests do not need a real provider key.
- Test totals change over time, so this guide does not list a fixed number. Run the commands above to see current results.

## 15. API overview

Base path for versioned endpoints is `/api/v1`. All responses carry a request id. Errors are structured objects with a `code`, a `message`, and a `details` object. Internal error types and local file paths are never shown.

| Method | Path | Purpose | Important request fields | Important response fields | Common errors |
| --- | --- | --- | --- | --- | --- |
| GET | `/api/health` | Health check | none | `status`, `request_id` | none |
| GET | `/api/v1/system/status` | Backend readiness and data summary | none | `status`, `openai_configured`, `mock_provider_enabled` | none |
| GET | `/api/v1/data-sources` | Nutrition source and mapping summary | none | `sources`, `mapping_counts` | none |
| GET | `/api/v1/ingredients/search` | Search STRICT supported ingredients | `q`, `limit` | `items`, `count`, `exact_match` | `422` for bad query values |
| POST | `/api/v1/recipes/validate` | Validate without generating | ingredients, mode, amounts | `is_valid`, `validation_message` | `422`, `413` |
| POST | `/api/v1/recipes/generate` | Create a background generation job | ingredients, mode, cuisine, servings, configuration | `job_id`, `status`, `stage` | `422`, `413` |
| GET | `/api/v1/jobs/{job_id}` | Poll job status and result | none | `status`, `stage`, `result` | `404` if unknown or expired |
| POST | `/api/v1/jobs/{job_id}/cancel` | Best effort cancellation | none | `status`, `stage` | `404` if unknown |
| GET | `/api/v1/recipes` | List saved recipes (paginated) | `limit`, `offset` | `items`, `count`, `pagination` | `422` for bad values |
| GET | `/api/v1/recipes/{recipe_id}` | Open one saved recipe | none | `item` | `404` if not found |

The generate endpoint returns `202 Accepted`, which means "accepted and now running in the background". The interactive documentation at `/docs` lists every field in detail.

Note on synchronous versus asynchronous: recipe generation from the browser is asynchronous (create a job, then poll). The `validate` endpoint is synchronous (it returns right away). There is no separate synchronous generate endpoint.

## 16. Saved recipes and pagination

- A recipe is saved only when the request asks for it and the job was not cancelled. Saving happens after the final cancellation check.
- A recipe is not saved when persistence is turned off, when generation fails, or when the job is cancelled.
- Saved recipes are listed with `GET /api/v1/recipes`.
- `limit` sets how many recipes to return. It must be between `1` and `100`.
- `offset` sets how many to skip from the start. It must be `0` or more.
- The maximum page size is `100`.
- Ordering is deterministic (ascending id), so pages never drop or repeat records.
- The response includes a `pagination` object with `limit`, `offset`, `count` (items on this page), `total` (all saved), and `has_more`. The top level `count` field is the total number saved.
- If you omit `limit`, the full list is returned. This keeps older clients working.

Example request for the second page of two recipes:

```bash
curl "http://127.0.0.1:8000/api/v1/recipes?limit=2&offset=2"
```

## 17. Error handling

- **Validation error:** your input broke a rule (missing field, wrong type, or too large). Check the field names and values in your request.
- **Unknown ingredient error (STRICT):** an ingredient is not in the dataset. Choose a supported ingredient from the search, or switch to FLEXIBLE.
- **Ambiguous ingredient error (STRICT):** the food is not specific enough, such as plain `rice`. Use a more specific name.
- **Unavailable provider:** the model service failed or is not configured. Check your `OPENAI_API_KEY`, or use the mock provider.
- **Job failure:** the job ended with `failed`. Read the job error message and the backend logs.
- **Cancelled job:** the job ended with `cancelled`. No recipe was saved. Start a new job if you still want a recipe.
- **Oversized request:** the body was larger than the limit and returned `413`. Send a smaller request.
- **Backend unavailable:** the frontend could not reach the API. Confirm the backend is running and that `NEXT_PUBLIC_API_BASE_URL` is correct.
- **Storage failure:** saving failed. Check file permissions on `knowledge/recipes/` and that the storage file is valid JSON.
- **Frontend error boundary:** a screen crashed and the fallback page appeared. Reload with the retry button and check the browser console in development.

## 18. How to make changes safely

Normal workflow:

1. Create a branch: `git switch -c my-change`.
2. Make one focused change.
3. Add or update tests for that change.
4. Run the focused tests for the area you touched.
5. Run the full test suite (backend and frontend).
6. Review your diff with `git diff`.
7. Create a clear commit with a short, honest subject.
8. Push the branch: `git push origin my-change`.
9. Open a pull request if the project uses them.

Where common tasks usually need changes:

| Change needed | Files or area to inspect |
| --- | --- |
| Add a frontend field | `frontend/src/components/RecipeAppShell.tsx`, `frontend/src/lib/api.ts`, `frontend/src/types/api.ts`, `frontend/tests` |
| Add an API field | `src/recipe_appp/models.py` or `service.py`, `src/recipe_appp/api.py`, then regenerate `frontend/src/types/api.ts`, plus `tests` |
| Change recipe rules | `src/recipe_appp/crew.py`, `src/recipe_appp/config/*.yaml`, `tests/test_modes.py` |
| Add an agent | `src/recipe_appp/config/agents.yaml`, `src/recipe_appp/config/tasks.yaml`, `src/recipe_appp/crew.py`, `tests` |
| Change nutrition logic | `src/recipe_appp/nutrition.py`, `src/recipe_appp/nutrition_sources.py`, `src/recipe_appp/datasets.py`, `tests/test_nutrition_sources.py` |
| Change persistence | `src/recipe_appp/storage.py`, `src/recipe_appp/service.py`, `tests/test_storage.py`, `tests/test_api.py` |
| Add a database | new repository in `src/recipe_appp/storage.py` area, migrations, configuration, and tests |

## 19. How to add or change an agent

Agent changes need care, because a careless change can weaken the safety rules. Follow these steps.

- Agents are configured in `src/recipe_appp/config/agents.yaml`.
- Tasks are configured in `src/recipe_appp/config/tasks.yaml`.
- Agents and tasks are connected in `src/recipe_appp/crew.py`.
- Agent output is parsed, normalized, and validated in `crew.py` before the API returns it.

To add a new agent:

1. Add its role and goal in `agents.yaml`.
2. Add its task in `tasks.yaml`.
3. Wire it into the crew in `crew.py`.
4. Make sure its output passes through the existing parsing and validation.
5. Add tests that cover its new behavior.

To update an existing agent:

1. Change its config or prompt.
2. Keep the output schema the same, so the parser and the frontend still work.
3. Update or add tests for the new behavior.

Prompt safety rules:

- Do not change a prompt without adding or updating a test. Prompts affect real output.
- Keep the STRICT rules in the Python code, not only in prompts. The deterministic checks in `crew.py` must still reject unknown, ambiguous, added, or amount changed ingredients. An agent must not be able to bypass STRICT by wording alone.
- Keep the output schema stable. If you must change it, update the models and the frontend types together.

After any agent change, run all three modes:

```bash
uv run pytest tests/test_modes.py
uv run pytest -k "strict or flexible or fusion"
uv run pytest
```

## 20. How to add a database later

A database is not implemented yet. This section is planned work, not current functionality.

The `RecipeRepository` boundary is designed so this migration is low risk. A clean plan:

1. Keep the repository interface stable (`list_recipes`, `get_recipe`, `save_recipe`).
2. Add a PostgreSQL repository implementation next to the JSON one.
3. Add database configuration through environment variables.
4. Add Alembic migrations. Alembic is a tool that manages database schema changes over time.
5. Create recipe and job tables.
6. Add indexes for listing and pagination so large tables stay fast.
7. Use transactions when saving a recipe, so a failure never leaves partial data.
8. Add integration tests against a test database.
9. Migrate the local JSON data into the database if you need to keep it.
10. Change the application configuration to select the database repository.
11. Consider Redis or a queue system so background jobs survive restarts and can be shared across servers.
12. Keep the JSON repository available for local development and tests if that is still useful.

Code areas that would likely change: the storage module, the service layer configuration that selects a repository, new migration files, and new tests. The mode logic, nutrition provenance, and validation would not need to change.

## 21. Production considerations

Before a real production deployment, plan for these. Most are not built yet.

- A production database instead of local JSON.
- A durable job queue and separate worker processes, so jobs survive restarts.
- Authentication and authorization, so recipes belong to real users.
- Rate limiting, to protect the API from abuse.
- Monitoring and alerting, to notice problems early.
- Structured logging that keeps the existing redaction rules.
- Secret management, so keys are not stored in plain files.
- Backups and a data retention policy.
- Deployment configuration for your chosen host.
- HTTPS for all traffic.
- Database migrations as part of the release process.
- Health checks wired into the platform.
- Privacy review of any stored user data.
- Regular dependency updates and a security review.

## 22. Common problems and solutions

| Problem | Solution |
| --- | --- |
| Python command not found | Install Python `>=3.10,<3.14` and install `uv`, then run `uv sync --frozen`. |
| Virtual environment not active | Use `uv run <command>`, or activate `.venv` with `source .venv/bin/activate`. |
| Missing Python dependency | Run `uv sync --frozen` again. |
| Node module missing | Run `npm ci` inside the `frontend` folder. |
| Port already in use | Something already runs on 8000 or 3000. Stop it with `lsof -ti :8000 :3000 \| xargs kill`, or use other ports. |
| Frontend cannot reach backend | Confirm the backend is running and `NEXT_PUBLIC_API_BASE_URL` matches its address. |
| CORS error in the browser | Add your frontend origin to `RECIPE_APPP_CORS_ORIGINS` and restart the backend. |
| Missing API key | Set `OPENAI_API_KEY`, or start the backend with `RECIPE_APPP_MOCK_PROVIDER=1`. |
| Mock provider disabled unexpectedly | The production guardrail blocks mocks when `RECIPE_APPP_ENV=production`. Unset the production flag for local use. |
| Recipe generation stays pending | Keep polling the job endpoint. Check the backend logs for a provider error, and confirm the backend is reachable. |
| Tests use the wrong backend | Let Playwright start its own isolated servers. Do not point tests at a running development server. |
| Playwright connects to an existing dev server | Stop your dev servers first, or run Playwright on separate ports so it starts fresh ones. |
| Storage file permission error | Check write permission on `knowledge/recipes/` and the storage file. |
| Malformed local JSON file | Fix or reset `knowledge/recipes/generated_recipes.json` to a valid JSON array. |
| Request too large | The body passed the 128 KiB limit and returned `413`. Send a smaller request. |
| Database not configured | There is no database yet. Storage uses local JSON. See Section 20 for the plan. |

## 23. Current limitations

- Recipes and job state use local JSON and in memory storage.
- There is no production database yet.
- Background jobs are not durable. They do not survive a backend restart.
- Live recipe quality depends on the external provider and on valid credentials.
- Nutrition source coverage is limited to a small curated dataset.
- Estimated nutrition is approximate, and cooking yield and nutrient retention factors are not applied.
- Allergen detection is advisory only. It can miss hidden or cross contact allergens.
- The app is not a medical or food safety tool.
- There is no user authentication. Saved recipes are shared local storage, not private accounts.
- There is no bundled cloud deployment in this repository.

## 24. Recommended next steps

This is a suggested order, not a set of decided features.

1. Review the current project with the professor.
2. Confirm the database requirements.
3. Confirm any required agent architecture changes.
4. Design the PostgreSQL schema.
5. Implement the database repository behind the existing interface.
6. Add migrations and integration tests.
7. Review and update agent responsibilities if needed.
8. Add authentication if the product needs accounts.
9. Prepare deployment configuration for a chosen host.
10. Complete the final academic documentation.

## 25. Quick reference

```bash
# Backend install
uv sync --frozen

# Backend run (mock provider, no key needed)
PYTHONPATH=src RECIPE_APPP_MOCK_PROVIDER=1 uv run uvicorn recipe_appp.api:app --host 127.0.0.1 --port 8000

# Frontend install
cd frontend && npm ci

# Frontend run
cd frontend && npm run dev

# Backend tests
uv run pytest -q

# Frontend tests
cd frontend && npm run test

# Production build (frontend)
cd frontend && npm run build && npm run start
```

- API documentation: `http://127.0.0.1:8000/docs`
- Default frontend URL: `http://127.0.0.1:3000`
- Default backend URL: `http://127.0.0.1:8000`
