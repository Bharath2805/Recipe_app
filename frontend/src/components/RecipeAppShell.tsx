"use client";

import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Database,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Square,
  Trash2
} from "lucide-react";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiClientError,
  cancelJob,
  getDataSources,
  getJob,
  getSavedRecipe,
  getSavedRecipes,
  getSystemStatus,
  startGeneration,
  validateRecipe
} from "@/src/lib/api";
import type {
  DataSourcesResponse,
  GenerationJobResponse,
  RecipeServiceRequest,
  SavedRecipesResponse,
  SystemStatusResponse
} from "@/src/lib/api";
import {
  BuilderForm,
  FormIssue,
  IngredientDraft,
  RecipeMode,
  buildBackendIngredients,
  createIngredientDraft,
  parseDietaryPreferences,
  validateBuilderForm
} from "@/src/lib/form";

const cuisineOptions = [
  "WORLD",
  "BULGARIAN",
  "MEDITERRANEAN",
  "ITALIAN",
  "INDIAN",
  "MEXICAN",
  "JAPANESE",
  "MIDDLE_EASTERN"
];

const mealTypeOptions = ["DINNER", "LUNCH", "BREAKFAST", "SNACK", "BRUNCH", "TEATIME"];

const modeCopy: Record<RecipeMode, { title: string; body: string; warning: string }> = {
  strict: {
    title: "Strict",
    body: "Uses validated ingredient matches and dataset nutrition only.",
    warning: "Unknown or ambiguous ingredients are rejected."
  },
  flexible: {
    title: "Flexible",
    body: "Allows ingredients outside the validated dataset.",
    warning: "Recipe and nutrition details may include estimates."
  },
  fusion: {
    title: "Fusion",
    body: "Uses validated data where it is safely available.",
    warning: "A labelled estimate is used when complete dataset nutrition is unavailable."
  }
};

const initialForm: BuilderForm = {
  ingredients: [
    { id: "initial-apple", name: "apple", quantity: "100 g", unit: "g" },
    { id: "initial-rice", name: "cooked white rice", quantity: "200 g", unit: "g" }
  ],
  mode: "strict",
  cuisine: "WORLD",
  mealType: "DINNER",
  servings: "4",
  dietaryPreferences: "",
  persist: false
};

type RecipeIngredientView = {
  food?: string;
  measure?: string;
  quantity?: string | number;
  text?: string;
};

type RecipeView = {
  title?: string;
  subtitle?: string;
  ingredients?: RecipeIngredientView[];
  preparationDesc?: string;
  validationWarnings?: string[];
};

type NutrientView = {
  label?: string;
  name?: string;
  quantity?: string | number;
  source?: string;
  unit?: string;
};

type SavedRecipeRecord = Record<string, unknown>;

function cloneIngredient(ingredient: IngredientDraft, regenerateId = false): IngredientDraft {
  return {
    ...ingredient,
    id: regenerateId ? createIngredientDraft().id : ingredient.id
  };
}

function cloneInitialForm(regenerateIds = false): BuilderForm {
  return {
    ...initialForm,
    ingredients: initialForm.ingredients.map((ingredient) => cloneIngredient(ingredient, regenerateIds))
  };
}

function asRecipeView(value: unknown): RecipeView | null {
  return value && typeof value === "object" ? (value as RecipeView) : null;
}

function issueSummary(issues: FormIssue[]) {
  const errors = issues.filter((issue) => issue.severity === "error").length;
  const warnings = issues.length - errors;
  if (errors) {
    return `${errors} error${errors === 1 ? "" : "s"} need attention.`;
  }
  if (warnings) {
    return `${warnings} warning${warnings === 1 ? "" : "s"} will be sent with visible uncertainty.`;
  }
  return "Inputs are ready.";
}

function errorText(error: unknown) {
  if (error instanceof ApiClientError) {
    return error.message;
  }
  return error instanceof Error ? error.message : "Unexpected error.";
}

function sourceLabel(source: unknown) {
  const value = String(source ?? "").trim().toLocaleLowerCase();
  const labels: Record<string, string> = {
    ai_estimate: "Estimated nutrition",
    dataset_derived: "Validated dataset",
    deterministic_mock_ai_estimate: "Estimated nutrition",
    deterministic_mock_dataset: "Validated dataset",
    fusion_partial_dataset_estimate: "Estimated nutrition",
    mock_provider_estimate: "Estimated nutrition",
    unavailable: "Unavailable",
    unknown: "Unknown"
  };
  return labels[value] ?? (value ? value.replaceAll("_", " ") : "Unknown");
}

function statusLabel(status: unknown) {
  const value = String(status ?? "").replaceAll("_", " ").trim();
  return value ? value.charAt(0).toUpperCase() + value.slice(1) : "Unknown";
}

function modeLabel(mode: unknown) {
  const value = String(mode ?? "").trim().toLocaleLowerCase();
  if (value === "strict") return "Strict";
  if (value === "flexible") return "Flexible";
  if (value === "fusion") return "Fusion";
  return value ? statusLabel(value) : "Recipe";
}

function stageLabel(stage: string) {
  const labels: Record<string, string> = {
    queued: "Queued",
    "validating request": "Validating ingredients",
    "matching ingredients": "Matching nutrition data",
    "generating recipe": "Creating the recipe",
    "reviewing recipe": "Reviewing the result",
    "processing nutrition": "Preparing nutrition",
    "formatting result": "Finalising the recipe",
    completed: "Completed",
    failed: "Needs attention",
    cancelled: "Cancelled"
  };
  return labels[stage] ?? statusLabel(stage);
}

function friendlyMessage(message: string) {
  if (/ingredients\.\d+\.(quantity|measure|weight)/i.test(message)) {
    return "The generated recipe included an ingredient amount that could not be safely read. Try again or adjust the ingredient list.";
  }
  return message
    .replaceAll("dataset_derived", "validated dataset")
    .replaceAll("ai_estimate", "estimated nutrition")
    .replaceAll("mock_provider_estimate", "estimated nutrition")
    .replaceAll("STRICT dataset validation failed", "Strict validation failed")
    .replaceAll("STRICT mode", "Strict mode");
}

function formatDate(value: unknown) {
  if (typeof value !== "string" || !value.trim()) {
    return "Date unavailable";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "Date unavailable";
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short"
  }).format(date);
}

function splitInstructions(value: string | undefined) {
  const text = value?.trim();
  if (!text) {
    return [];
  }
  const numbered = text
    .split(/\s*(?:^|\s)\d+\.\s+/)
    .map((item) => item.trim())
    .filter(Boolean);
  if (numbered.length > 1) {
    return numbered;
  }
  return text
    .split(/(?<=[.!?])\s+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function getSavedRecipeResult(item: SavedRecipeRecord): Record<string, unknown> | null {
  const result = item.result;
  return result && typeof result === "object" ? (result as Record<string, unknown>) : null;
}

function getSavedRecipeTitle(item: SavedRecipeRecord) {
  const result = getSavedRecipeResult(item);
  const title = result?.title;
  return typeof title === "string" && title.trim() ? title : `Recipe ${String(item.id ?? "")}`.trim();
}

function getSavedRecipeMode(item: SavedRecipeRecord) {
  const inputs = item.inputs;
  if (inputs && typeof inputs === "object" && "validation_mode" in inputs) {
    return modeLabel((inputs as Record<string, unknown>).validation_mode);
  }
  return modeLabel(item.mode);
}

function getSavedRecipeSource(item: SavedRecipeRecord) {
  const metadata = item.nutrition_metadata;
  if (metadata && typeof metadata === "object" && "source" in metadata) {
    return sourceLabel((metadata as Record<string, unknown>).source);
  }
  const result = getSavedRecipeResult(item);
  const resultMetadata = result?.nutritionMetadata;
  if (resultMetadata && typeof resultMetadata === "object" && "source" in resultMetadata) {
    return sourceLabel((resultMetadata as Record<string, unknown>).source);
  }
  return "Nutrition source unavailable";
}

export function RecipeAppShell() {
  const [form, setForm] = useState<BuilderForm>(() => cloneInitialForm());
  const [issues, setIssues] = useState<FormIssue[]>([]);
  const [status, setStatus] = useState<SystemStatusResponse | null>(null);
  const [dataSources, setDataSources] = useState<DataSourcesResponse | null>(null);
  const [saved, setSaved] = useState<SavedRecipesResponse | null>(null);
  const [savedQuery, setSavedQuery] = useState("");
  const [job, setJob] = useState<GenerationJobResponse | null>(null);
  const [selectedSavedRecipe, setSelectedSavedRecipe] = useState<SavedRecipeRecord | null>(null);
  const [savedPreviewLoading, setSavedPreviewLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [validationMessage, setValidationMessage] = useState<string | null>(null);
  const [offline, setOffline] = useState(() => (typeof window === "undefined" ? false : !navigator.onLine));
  const errorSummaryRef = useRef<HTMLDivElement>(null);
  const activeJobId = useRef<string | null>(null);

  const warnings = issues.filter((issue) => issue.severity === "warning");
  const errors = issues.filter((issue) => issue.severity === "error");
  const generatedResult = job?.result ?? null;
  const generatedRecipe = asRecipeView(generatedResult?.recipe);

  const savedItems = useMemo(() => {
    const items = saved?.items ?? [];
    const query = savedQuery.trim().toLocaleLowerCase();
    if (!query) {
      return items.slice(0, 8);
    }
    return items
      .filter((item) => JSON.stringify(item).toLocaleLowerCase().includes(query))
      .slice(0, 12);
  }, [saved, savedQuery]);

  useEffect(() => {
    const controller = new AbortController();
    const markOffline = () => setOffline(true);
    const markOnline = () => setOffline(false);
    window.addEventListener("offline", markOffline);
    window.addEventListener("online", markOnline);
    Promise.allSettled([
      getSystemStatus(controller.signal).then(setStatus),
      getDataSources(controller.signal).then(setDataSources),
      getSavedRecipes(controller.signal).then(setSaved)
    ]).then((results) => {
      const failed = results.some((result) => result.status === "rejected");
      if (failed) {
        setApiError("Some backend information is unavailable.");
      }
    });
    return () => {
      controller.abort();
      window.removeEventListener("offline", markOffline);
      window.removeEventListener("online", markOnline);
    };
  }, []);

  function updateIngredient(id: string, field: "name" | "quantity" | "unit", value: string) {
    setForm((current) => ({
      ...current,
      ingredients: current.ingredients.map((ingredient) =>
        ingredient.id === id ? { ...ingredient, [field]: value } : ingredient
      )
    }));
  }

  function addIngredient() {
    setForm((current) => ({
      ...current,
      ingredients: [...current.ingredients, createIngredientDraft()]
    }));
  }

  function removeIngredient(id: string) {
    setForm((current) => ({
      ...current,
      ingredients:
        current.ingredients.length > 1
          ? current.ingredients.filter((ingredient) => ingredient.id !== id)
          : current.ingredients
    }));
  }

  function buildRequest(): RecipeServiceRequest {
    return {
      ingredients: buildBackendIngredients(form),
      mode: form.mode,
      cuisine: form.cuisine,
      meal_type: form.mealType,
      dietary_preferences: parseDietaryPreferences(form.dietaryPreferences),
      servings: form.servings,
      configuration: { persist: form.persist }
    };
  }

  async function refreshSaved() {
    try {
      setSaved(await getSavedRecipes());
    } catch (error) {
      setApiError(errorText(error));
    }
  }

  async function openSavedRecipe(item: Record<string, unknown>) {
    const identifier = item.id;
    if (typeof identifier !== "number") {
      setSelectedSavedRecipe(item);
      return;
    }
    try {
      setSelectedSavedRecipe(item);
      setSavedPreviewLoading(true);
      const response = await getSavedRecipe(identifier);
      setSelectedSavedRecipe(response.item);
    } catch (error) {
      setApiError(errorText(error));
    } finally {
      setSavedPreviewLoading(false);
    }
  }

  async function pollGeneration(jobId: string) {
    activeJobId.current = jobId;
    let transientFailures = 0;
    while (activeJobId.current === jobId) {
      let snapshot: GenerationJobResponse;
      try {
        snapshot = await getJob(jobId);
        transientFailures = 0;
      } catch (error) {
        if (activeJobId.current !== jobId) {
          return;
        }
        if (error instanceof ApiClientError && error.status === 0 && transientFailures < 3) {
          transientFailures += 1;
          await new Promise((resolve) => window.setTimeout(resolve, 700));
          continue;
        }
        throw error;
      }
      if (activeJobId.current !== jobId) {
        return;
      }
      setJob(snapshot);
      if (snapshot.status === "succeeded" || snapshot.status === "failed" || snapshot.status === "cancelled") {
        if (snapshot.result?.storage_result.saved) {
          await refreshSaved();
        }
        return;
      }
      await new Promise((resolve) => window.setTimeout(resolve, 550));
    }
  }

  async function runGeneration() {
    const nextIssues = validateBuilderForm(form);
    setIssues(nextIssues);
    setValidationMessage(null);
    setApiError(null);
    if (nextIssues.some((issue) => issue.severity === "error")) {
      window.setTimeout(() => errorSummaryRef.current?.focus(), 0);
      return;
    }
    const payload = buildRequest();
    try {
      setBusy(true);
      const validation = await validateRecipe(payload);
      setValidationMessage(validation.response.message);
      if (!validation.response.is_valid) {
        setIssues([
          ...nextIssues,
          ...(validation.response.validation_issues ?? []).map((issue) => ({
            field: "backend",
            severity: issue.severity,
            message: issue.message
          }))
        ]);
        window.setTimeout(() => errorSummaryRef.current?.focus(), 0);
        return;
      }
      const started = await startGeneration(payload);
      setJob(started);
      await pollGeneration(started.job_id);
    } catch (error) {
      setApiError(errorText(error));
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runGeneration();
  }

  async function cancelActiveJob() {
    if (!job || job.status !== "running") {
      return;
    }
    activeJobId.current = null;
    try {
      setJob(await cancelJob(job.job_id));
    } catch (error) {
      setApiError(errorText(error));
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    activeJobId.current = null;
    setForm(cloneInitialForm(true));
    setIssues([]);
    setJob(null);
    setSelectedSavedRecipe(null);
    setValidationMessage(null);
    setApiError(null);
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">NutriWell Kitchen</p>
          <h1>Build recipes with nutrition provenance</h1>
          <p className="lede">
            Add ingredients, choose a validation mode, and review the nutrition source before relying on the result.
          </p>
        </div>
        <div className="status-strip" aria-label="System state">
          <StatusPill label={status?.status === "ready" ? "Backend ready" : "Backend needs setup"} state={status?.status ?? "degraded"} />
          <StatusPill label={offline ? "Network offline" : "Network online"} state={offline ? "degraded" : "ready"} />
        </div>
      </header>

      <div className="workspace">
        <form className="builder" onSubmit={submit} noValidate>
          <section className="panel" aria-labelledby="mode-heading">
            <div className="section-heading">
              <h2 id="mode-heading">Mode</h2>
              <p>Choose how strictly ingredient and nutrition evidence is handled.</p>
            </div>
            <div className="mode-grid" role="radiogroup" aria-label="Validation mode">
              {(Object.keys(modeCopy) as RecipeMode[]).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  className={`mode-option ${form.mode === mode ? "selected" : ""}`}
                  role="radio"
                  aria-checked={form.mode === mode}
                  onClick={() => setForm((current) => ({ ...current, mode }))}
                >
                  <span>{modeCopy[mode].title}</span>
                  <small>{modeCopy[mode].body}</small>
                  <em>{modeCopy[mode].warning}</em>
                </button>
              ))}
            </div>
          </section>

          <section className="panel" aria-labelledby="ingredients-heading">
            <div className="section-heading row-heading">
              <div>
                <h2 id="ingredients-heading">Ingredients</h2>
                <p>Enter the foods you want to use. Exact weights help produce better nutrition results.</p>
              </div>
              <button type="button" className="icon-button labelled" onClick={addIngredient}>
                <Plus aria-hidden="true" />
                Add
              </button>
            </div>
            <div className="ingredient-list">
              {form.ingredients.map((ingredient, index) => (
                <div className="ingredient-row" key={ingredient.id}>
                  <div>
                    <label htmlFor={`ingredient-${ingredient.id}`}>Ingredient {index + 1}</label>
                    <input
                      id={`ingredient-${ingredient.id}`}
                      value={ingredient.name}
                      onChange={(event) => updateIngredient(ingredient.id, "name", event.target.value)}
                      autoComplete="off"
                    />
                  </div>
                  <div>
                    <label htmlFor={`quantity-${ingredient.id}`}>Quantity</label>
                    <input
                      id={`quantity-${ingredient.id}`}
                      value={ingredient.quantity}
                      onChange={(event) => updateIngredient(ingredient.id, "quantity", event.target.value)}
                      autoComplete="off"
                    />
                  </div>
                  <div>
                    <label htmlFor={`unit-${ingredient.id}`}>Unit</label>
                    <select
                      id={`unit-${ingredient.id}`}
                      value={ingredient.unit}
                      onChange={(event) => updateIngredient(ingredient.id, "unit", event.target.value)}
                    >
                      {["g", "kg", "ml", "cup", "tbsp", "tsp", "pinch"].map((unit) => (
                        <option key={unit}>{unit}</option>
                      ))}
                    </select>
                  </div>
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Remove ingredient ${index + 1}`}
                    onClick={() => removeIngredient(ingredient.id)}
                  >
                    <Trash2 aria-hidden="true" />
                  </button>
                </div>
              ))}
            </div>
          </section>

          <section className="panel two-column" aria-labelledby="preferences-heading">
            <div className="section-heading full">
              <h2 id="preferences-heading">Preferences</h2>
              <p>These choices guide the recipe and are checked before generation.</p>
            </div>
            <div>
              <label htmlFor="cuisine">Cuisine</label>
              <select
                id="cuisine"
                value={form.cuisine}
                onChange={(event) => setForm((current) => ({ ...current, cuisine: event.target.value }))}
              >
                {cuisineOptions.map((cuisine) => (
                  <option key={cuisine}>{cuisine}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="mealType">Meal type</label>
              <select
                id="mealType"
                value={form.mealType}
                onChange={(event) => setForm((current) => ({ ...current, mealType: event.target.value }))}
              >
                {mealTypeOptions.map((mealType) => (
                  <option key={mealType}>{mealType}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="servings">Servings</label>
              <input
                id="servings"
                value={form.servings}
                onChange={(event) => setForm((current) => ({ ...current, servings: event.target.value }))}
              />
            </div>
            <div>
              <label htmlFor="dietary">Dietary preferences</label>
              <input
                id="dietary"
                value={form.dietaryPreferences}
                onChange={(event) => setForm((current) => ({ ...current, dietaryPreferences: event.target.value }))}
                placeholder="gluten free, high protein"
              />
            </div>
            <label className="checkbox-row full">
              <input
                type="checkbox"
                checked={form.persist}
                onChange={(event) => setForm((current) => ({ ...current, persist: event.target.checked }))}
              />
              Save this recipe in the local application
            </label>
          </section>

          <section className="panel" aria-labelledby="review-heading">
            <div className="section-heading">
              <h2 id="review-heading">Review</h2>
              <p>{issueSummary(issues)}</p>
            </div>
            {(errors.length > 0 || warnings.length > 0 || apiError) && (
              <div className="issue-summary" ref={errorSummaryRef} tabIndex={-1} role="alert">
                {apiError && <IssueRow severity="error" message={apiError} />}
                {errors.map((issue) => (
                  <IssueRow key={`${issue.field}-${issue.message}`} severity="error" message={issue.message} />
                ))}
                {warnings.map((issue) => (
                  <IssueRow key={`${issue.field}-${issue.message}`} severity="warning" message={issue.message} />
                ))}
              </div>
            )}
            {validationMessage && <p className="validation-note">{validationMessage}</p>}
            <div className="actions">
              <button type="submit" className="primary-action" disabled={busy || offline}>
                {busy ? <Loader2 className="spin" aria-hidden="true" /> : <Send aria-hidden="true" />}
                Generate recipe
              </button>
              {job?.status === "running" && (
                <button type="button" className="secondary-action" onClick={cancelActiveJob}>
                  <Square aria-hidden="true" />
                  Cancel
                </button>
              )}
              <button type="button" className="secondary-action" onClick={reset}>
                <RotateCcw aria-hidden="true" />
                Start over
              </button>
            </div>
          </section>
        </form>

        <aside className="side-rail">
          <GenerationPanel job={job} onRetry={() => void runGeneration()} />
          <DataSourcePanel dataSources={dataSources} />
        </aside>
      </div>

      <section className="result-zone" aria-live="polite">
        {generatedResult && generatedRecipe ? (
          <RecipeResult result={generatedResult} recipe={generatedRecipe} onCreateAnother={reset} />
        ) : (
          <div className="empty-state">
            <ClipboardList aria-hidden="true" />
            <h2>Recipe result</h2>
            <p>Generated recipes, warnings, allergen observations, and nutrition provenance will appear here.</p>
          </div>
        )}
      </section>

      <section className="saved-zone" aria-labelledby="saved-heading">
        <div className="section-heading row-heading">
          <div>
            <h2 id="saved-heading">Saved recipes</h2>
            <p>{saved ? `${saved.count} recipe${saved.count === 1 ? "" : "s"} saved in this local application` : "Saved recipes unavailable."}</p>
          </div>
          <button type="button" className="icon-button labelled" onClick={() => void refreshSaved()}>
            <RefreshCw aria-hidden="true" />
            Refresh
          </button>
        </div>
        <div className="search-line">
          <Search aria-hidden="true" />
          <label htmlFor="saved-search" className="sr-only">
            Search saved recipes
          </label>
          <input
            id="saved-search"
            value={savedQuery}
            onChange={(event) => setSavedQuery(event.target.value)}
            placeholder="Search saved recipes"
          />
        </div>
        {savedItems.length === 0 ? (
          <p className="muted">No saved recipes matched.</p>
        ) : (
          <div className="saved-list">
            {savedItems.map((item) => {
              return (
                <button
                  type="button"
                  className="saved-card"
                  key={String(item.id)}
                  onClick={() => void openSavedRecipe(item)}
                >
                  <strong>{getSavedRecipeTitle(item)}</strong>
                  <span>{getSavedRecipeMode(item)} · {formatDate(item.timestamp)}</span>
                  <small>{getSavedRecipeSource(item)}</small>
                </button>
              );
            })}
          </div>
        )}
        {selectedSavedRecipe && (
          <SavedRecipePreview item={selectedSavedRecipe} loading={savedPreviewLoading} />
        )}
      </section>
    </main>
  );
}

function StatusPill({ label, state }: { label: string; state: "ready" | "degraded" | string }) {
  const ready = state === "ready" || state === "ok";
  return (
    <span className={`status-pill ${ready ? "ready" : "degraded"}`}>
      {ready ? <CheckCircle2 aria-hidden="true" /> : <AlertTriangle aria-hidden="true" />}
      {label}
    </span>
  );
}

function IssueRow({ severity, message }: { severity: "error" | "warning"; message: string }) {
  return (
    <p className={`issue ${severity}`}>
      <AlertTriangle aria-hidden="true" />
      <span>{friendlyMessage(message)}</span>
    </p>
  );
}

function GenerationPanel({
  job,
  onRetry
}: {
  job: GenerationJobResponse | null;
  onRetry: () => void;
}) {
  if (!job) {
    return (
      <section className="rail-panel" aria-labelledby="generation-heading">
        <h2 id="generation-heading">Generation</h2>
        <p className="muted">No active job.</p>
      </section>
    );
  }
  const active = job.status === "queued" || job.status === "running";
  const resultIssues = job.result?.validation_issues ?? [];
  const externalFailures = job.result?.external_service_failures ?? [];
  const showResultIssues = job.status === "failed" || !job.result?.recipe;
  const issueMessages = new Set(resultIssues.map((issue) => issue.message));
  return (
    <section className="rail-panel" aria-labelledby="generation-heading">
      <h2 id="generation-heading">Generation</h2>
      <p className="stage-line">
        {active && <Loader2 className="spin" aria-hidden="true" />}
        <span>{stageLabel(job.stage)}</span>
      </p>
      <ol className="stage-list">
        {job.stages.map((stage) => (
          <li key={stage} className={stage === job.stage ? "current" : ""}>
            {stageLabel(stage)}
          </li>
        ))}
      </ol>
      {job.error && <IssueRow severity="error" message={job.error.message} />}
      {showResultIssues &&
        resultIssues.map((issue) => (
          <IssueRow key={`${issue.code}-${issue.message}`} severity={issue.severity} message={issue.message} />
        ))}
      {showResultIssues &&
        externalFailures
          .filter((failure) => !issueMessages.has(failure.message))
          .map((failure) => (
            <IssueRow key={`${failure.component}-${failure.code}`} severity="error" message={failure.message} />
          ))}
      {job.status === "failed" && (
        <button type="button" className="secondary-action compact" onClick={onRetry}>
          <RefreshCw aria-hidden="true" />
          Retry
        </button>
      )}
    </section>
  );
}

function DataSourcePanel({ dataSources }: { dataSources: DataSourcesResponse | null }) {
  const mappingCounts = dataSources?.mapping_counts ?? {};
  const validated = (mappingCounts.verified_exact ?? 0) + (mappingCounts.verified_alias ?? 0);
  const needsReview = (mappingCounts.ambiguous ?? 0) + (mappingCounts.unmapped ?? 0) + (mappingCounts.rejected ?? 0);
  return (
    <section className="rail-panel" aria-labelledby="data-heading">
      <h2 id="data-heading">Nutrition coverage</h2>
      <div className="data-line">
        <Database aria-hidden="true" />
        <span>{dataSources ? "Curated nutrition data is loaded" : "Loading nutrition data"}</span>
      </div>
      {dataSources && (
        <dl className="counts">
          <div>
            <dt>Validated matches</dt>
            <dd>{validated}</dd>
          </div>
          <div>
            <dt>Needs review</dt>
            <dd>{needsReview}</dd>
          </div>
          <div>
            <dt>Nutrients covered</dt>
            <dd>{dataSources.nutrient_mapping_count}</dd>
          </div>
          <div>
            <dt>Source groups</dt>
            <dd>{dataSources.sources.length}</dd>
          </div>
        </dl>
      )}
    </section>
  );
}

function RecipeResult({
  result,
  recipe,
  onCreateAnother
}: {
  result: NonNullable<GenerationJobResponse["result"]>;
  recipe: RecipeView;
  onCreateAnother: () => void;
}) {
  const nutrition = (result.nutrition ?? []) as NutrientView[];
  const ingredients = Array.isArray(recipe.ingredients) ? recipe.ingredients : [];
  const warnings = [...(result.warnings ?? []), ...(recipe.validationWarnings ?? [])];
  const provenance = result.nutrition_provenance as Record<string, unknown>;
  const instructions = splitInstructions(recipe.preparationDesc);
  return (
    <article className="recipe-result">
      <div className="result-header">
        <div>
          <p className="eyebrow">{modeLabel(result.mode)}</p>
          <h2>{recipe.title ?? "Untitled recipe"}</h2>
          <p>{recipe.subtitle ?? "Recipe details returned by the backend."}</p>
        </div>
        <div className="result-actions">
          <StatusPill label={result.nutrition_complete ? "Complete nutrition" : "Partial nutrition"} state={result.nutrition_complete ? "ready" : "degraded"} />
          <button type="button" className="secondary-action compact" onClick={onCreateAnother}>
            <RotateCcw aria-hidden="true" />
            Create another recipe
          </button>
        </div>
      </div>

      <div className="result-grid">
        <section>
          <h3>Ingredients</h3>
          <ul className="clean-list">
            {ingredients.map((ingredient, index) => (
              <li key={`${ingredient.food}-${index}`}>
                {ingredient.text || `${ingredient.quantity} ${ingredient.measure} ${ingredient.food}`}
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h3>Instructions</h3>
          {instructions.length > 0 ? (
            <ol className="clean-list instructions-list">
              {instructions.map((step, index) => (
                <li key={`${index}-${step}`}>{step}</li>
              ))}
            </ol>
          ) : (
            <p className="instructions">No preparation instructions were returned.</p>
          )}
        </section>
      </div>

      <section>
        <h3>Nutrition per serving</h3>
        {nutrition.length === 0 ? (
          <p className="muted">Nutrition unavailable.</p>
        ) : (
          <div className="nutrition-table" role="table" aria-label="Nutrition values">
            <div role="row" className="table-head">
              <span role="columnheader">Nutrient</span>
              <span role="columnheader">Amount</span>
              <span role="columnheader">Source</span>
            </div>
            {nutrition.slice(0, 12).map((nutrient) => (
              <div role="row" key={nutrient.label}>
                <span role="cell">{nutrient.name ?? nutrient.label ?? "Unknown nutrient"}</span>
                <span role="cell">{nutrient.quantity} {nutrient.unit}</span>
                <span role="cell">{sourceLabel(nutrient.source)}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="provenance">
        <h3>Provenance and warnings</h3>
        <dl className="counts">
          <div>
            <dt>Nutrition source</dt>
            <dd>{sourceLabel(provenance.source)}</dd>
          </div>
          <div>
            <dt>Completeness</dt>
            <dd>{result.nutrition_complete ? "Complete" : "Partial"}</dd>
          </div>
          <div>
            <dt>Saved</dt>
            <dd>{result.storage_result.saved ? `Saved as recipe ${result.storage_result.saved_id}` : "Not saved"}</dd>
          </div>
        </dl>
        {(result.validation_issues ?? []).map((issue) => (
          <IssueRow key={`${issue.code}-${issue.message}`} severity={issue.severity} message={issue.message} />
        ))}
        {(result.allergen_observations ?? []).length > 0 ? (
          (result.allergen_observations ?? []).map((observation) => (
            <IssueRow key={`${observation.kind}-${observation.text}`} severity="warning" message={`${observation.kind}: ${observation.text}`} />
          ))
        ) : (
          <p className="muted">No obvious allergen observation was returned. This is not an allergen-safety guarantee.</p>
        )}
        {warnings.map((warning) => (
          <IssueRow key={warning} severity="warning" message={warning} />
        ))}
      </section>
    </article>
  );
}

function SavedRecipePreview({ item, loading }: { item: SavedRecipeRecord; loading: boolean }) {
  const recipe = asRecipeView(getSavedRecipeResult(item));
  const ingredients = Array.isArray(recipe?.ingredients) ? recipe.ingredients : [];
  const instructions = splitInstructions(recipe?.preparationDesc);
  return (
    <div className="saved-preview">
      <div className="result-header">
        <div>
          <p className="eyebrow">{getSavedRecipeMode(item)}</p>
          <h3>{getSavedRecipeTitle(item)}</h3>
          <p>{formatDate(item.timestamp)}</p>
        </div>
        <StatusPill label={getSavedRecipeSource(item)} state={String(getSavedRecipeSource(item)).includes("Validated") ? "ready" : "degraded"} />
      </div>
      {loading ? (
        <p className="muted">Loading saved recipe.</p>
      ) : (
        <div className="saved-preview-grid">
          <section>
            <h4>Ingredients</h4>
            {ingredients.length > 0 ? (
              <ul className="clean-list">
                {ingredients.slice(0, 10).map((ingredient, index) => (
                  <li key={`${ingredient.food}-${index}`}>{ingredient.text || `${ingredient.quantity} ${ingredient.measure} ${ingredient.food}`}</li>
                ))}
              </ul>
            ) : (
              <p className="muted">Ingredient details are unavailable.</p>
            )}
          </section>
          <section>
            <h4>Summary</h4>
            <dl className="counts compact-counts">
              <div>
                <dt>Status</dt>
                <dd>{statusLabel(item.status)}</dd>
              </div>
              <div>
                <dt>Nutrition</dt>
                <dd>{getSavedRecipeSource(item)}</dd>
              </div>
            </dl>
          </section>
          {instructions.length > 0 && (
            <section className="full">
              <h4>Instructions</h4>
              <ol className="clean-list instructions-list">
                {instructions.slice(0, 6).map((step, index) => (
                  <li key={`${index}-${step}`}>{step}</li>
                ))}
              </ol>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
