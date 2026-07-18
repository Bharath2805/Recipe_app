"use client";

import {
  AlertTriangle,
  Blend,
  ChefHat,
  CheckCircle2,
  CircleCheck,
  CircleDashed,
  ClipboardList,
  CloudOff,
  CookingPot,
  Database,
  Flame,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Square,
  Trash2,
  WifiOff,
  X,
  type LucideIcon
} from "lucide-react";
import {
  type FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState
} from "react";
import {
  ApiClientError,
  cancelJob,
  getDataSources,
  getJob,
  getSavedRecipe,
  getSavedRecipes,
  getSystemStatus,
  searchStrictIngredients,
  startGeneration
} from "@/src/lib/api";
import type {
  DataSourcesResponse,
  GenerationJobResponse,
  RecipeServiceRequest,
  SavedRecipesResponse,
  StrictIngredientLookupResponse,
  StrictIngredientOption,
  SystemStatusResponse
} from "@/src/lib/api";
import {
  BuilderForm,
  FormIssue,
  IngredientDraft,
  RecipeMode,
  buildBackendIngredientAmounts,
  buildBackendIngredients,
  buildBackendServings,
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

const modeCopy: Record<
  RecipeMode,
  { title: string; body: string; warning: string; icon: LucideIcon }
> = {
  strict: {
    title: "Strict",
    body: "Uses validated ingredient matches and dataset nutrition only.",
    warning: "Unknown or ambiguous ingredients are rejected.",
    icon: ShieldCheck
  },
  flexible: {
    title: "Flexible",
    body: "Allows ingredients outside the validated dataset.",
    warning: "Recipe and nutrition details may include estimates.",
    icon: SlidersHorizontal
  },
  fusion: {
    title: "Fusion",
    body: "AI chooses the cuisine and technique while your ingredients and quantities stay traceable.",
    warning: "Dataset nutrition requires verified identities and gram weights; otherwise the whole recipe is labelled as an estimate.",
    icon: Blend
  }
};

const generationSteps = [
  {
    stage: "validating request",
    label: "Checking ingredients",
    detail: "Reviewing names, quantities, and mode rules."
  },
  {
    stage: "matching ingredients",
    label: "Matching nutrition",
    detail: "Connecting each ingredient to its safest available source."
  },
  {
    stage: "generating recipe",
    label: "Building the recipe",
    detail: "Turning your selected ingredients into a practical dish."
  },
  {
    stage: "reviewing recipe",
    label: "Reviewing the result",
    detail: "Checking completeness, quantities, and preparation steps."
  },
  {
    stage: "processing nutrition",
    label: "Calculating nutrition",
    detail: "Scaling available nutrient values for this recipe."
  },
  {
    stage: "formatting result",
    label: "Plating the result",
    detail: "Preparing the final recipe and provenance details."
  }
] as const;

type ActionError = {
  title: string;
  message: string;
  retry: "generate" | "resume" | null;
};

const initialForm: BuilderForm = {
  ingredients: [
    {
      id: "initial-apple",
      name: "apple",
      quantity: "100",
      unit: "g",
      strictMatch: "Apple, raw with skin"
    },
    {
      id: "initial-rice",
      name: "cooked white rice",
      quantity: "200",
      unit: "g",
      strictMatch: "White rice, cooked"
    }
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
    if (error.code === "request_timeout") {
      return "The request took too long. Your connection may be slow, or the recipe service may still be busy.";
    }
    if (error.code === "request_cancelled") {
      return "The request was cancelled before it finished.";
    }
    if (error.status === 0) {
      return "We could not reach the recipe service. Check your connection and try again.";
    }
    if (error.status === 429) {
      return "The recipe service is handling a lot of requests. Wait a moment, then try again.";
    }
    if (error.status >= 500) {
      return "The recipe service hit a temporary problem. Your inputs are still here, so you can try again.";
    }
    return friendlyMessage(error.message);
  }
  return error instanceof Error && error.message.trim()
    ? error.message
    : "Something unexpected happened. Your inputs are still here, so you can try again.";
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

function generationStep(job: GenerationJobResponse) {
  if (job.stage === "queued") {
    return {
      index: 0,
      label: "Warming up the kitchen",
      detail: "Your recipe is queued and will start shortly.",
      progress: 5
    };
  }
  const index = generationSteps.findIndex((step) => step.stage === job.stage);
  if (index >= 0) {
    const step = generationSteps[index];
    return {
      index,
      label: step.label,
      detail: step.detail,
      progress: Math.round(((index + 0.55) / generationSteps.length) * 100)
    };
  }
  return {
    index: generationSteps.length - 1,
    label: stageLabel(job.stage),
    detail: "Finishing the current recipe step.",
    progress: 94
  };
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

function StrictIngredientField({
  ingredientId,
  value,
  strict,
  recoveryNonce,
  onChange,
  onMatchChange,
  onSelect
}: {
  ingredientId: string;
  value: string;
  strict: boolean;
  recoveryNonce: number;
  onChange: (ingredientId: string, value: string) => void;
  onMatchChange: (ingredientId: string, match: string | null | undefined) => void;
  onSelect: (ingredientId: string, option: StrictIngredientOption) => void;
}) {
  const [lookup, setLookup] = useState<StrictIngredientLookupResponse | null>(null);
  const [loading, setLoading] = useState(strict);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [retryNonce, setRetryNonce] = useState(0);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const lookupRootRef = useRef<HTMLDivElement>(null);
  const inputId = `ingredient-${ingredientId}`;
  const listboxId = `strict-options-${ingredientId}`;
  const statusId = `strict-status-${ingredientId}`;

  useEffect(() => {
    if (!strict) {
      return;
    }

    const controller = new AbortController();
    let active = true;
    const query = value.trim();

    const timer = window.setTimeout(async () => {
      setLookup(null);
      setLookupError(null);
      setLoading(true);
      if (!query) {
        onMatchChange(ingredientId, null);
      }
      try {
        const response = await searchStrictIngredients(query, 8, controller.signal);
        if (!active) return;
        setLookup(response);
        onMatchChange(ingredientId, response.exact_match?.name ?? null);
      } catch (error) {
        if (!active) return;
        setLookupError(errorText(error));
        onMatchChange(ingredientId, undefined);
      } finally {
        if (active) setLoading(false);
      }
    }, 180);

    return () => {
      active = false;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [ingredientId, onMatchChange, recoveryNonce, retryNonce, strict, value]);

  if (!strict) {
    return (
      <input
        id={inputId}
        value={value}
        onChange={(event) => onChange(ingredientId, event.target.value)}
        autoComplete="off"
      />
    );
  }

  const exactMatch = lookup?.exact_match ?? null;
  const options = lookup?.items ?? [];
  const notFound = !loading && !lookupError && Boolean(value.trim()) && lookup?.count === 0;
  const showOptions = open && !exactMatch && options.length > 0;

  function selectOption(option: StrictIngredientOption) {
    onSelect(ingredientId, option);
    setLookup({
      request_id: lookup?.request_id ?? "local-selection",
      query: option.name,
      items: [option],
      count: 1,
      total_available: lookup?.total_available ?? 1,
      exact_match: option
    });
    setActiveIndex(-1);
    setOpen(false);
  }

  function closeWhenFocusLeaves() {
    window.setTimeout(() => {
      if (!lookupRootRef.current?.contains(document.activeElement)) {
        setOpen(false);
      }
    }, 0);
  }

  return (
    <div className="strict-ingredient-lookup" onBlur={closeWhenFocusLeaves} ref={lookupRootRef}>
      <div className="strict-search-control">
        <Search aria-hidden="true" />
        <input
          id={inputId}
          role="combobox"
          aria-autocomplete="list"
          aria-controls={showOptions ? listboxId : undefined}
          aria-describedby={statusId}
          aria-expanded={showOptions}
          aria-activedescendant={
            showOptions && activeIndex >= 0
              ? `${listboxId}-${activeIndex}`
              : undefined
          }
          aria-invalid={notFound || undefined}
          value={value}
          onChange={(event) => {
            setLookup(null);
            setLookupError(null);
            setLoading(true);
            onChange(ingredientId, event.target.value);
            setActiveIndex(-1);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              setActiveIndex(-1);
              setOpen(false);
            } else if (event.key === "ArrowDown" && options.length > 0) {
              event.preventDefault();
              setOpen(true);
              setActiveIndex((current) => (current + 1) % options.length);
            } else if (event.key === "ArrowUp" && options.length > 0) {
              event.preventDefault();
              setOpen(true);
              setActiveIndex((current) =>
                current <= 0 ? options.length - 1 : current - 1
              );
            } else if (event.key === "Enter" && showOptions && activeIndex >= 0) {
              event.preventDefault();
              selectOption(options[activeIndex]);
            }
          }}
          autoComplete="off"
        />
      </div>
      <p
        id={statusId}
        className={`strict-lookup-status ${exactMatch ? "available" : notFound ? "not-found" : ""}`}
        aria-live="polite"
      >
        {loading ? (
          <><Loader2 className="spin" aria-hidden="true" /> Checking Strict list</>
        ) : lookupError ? (
          <>
            <AlertTriangle aria-hidden="true" />
            <span>Strict lookup unavailable.</span>
            <button
              type="button"
              className="inline-icon-action"
              aria-label="Retry Strict ingredient lookup"
              title="Retry Strict ingredient lookup"
              onPointerDown={(event) => event.preventDefault()}
              onClick={() => setRetryNonce((current) => current + 1)}
            >
              <RefreshCw aria-hidden="true" />
            </button>
          </>
        ) : exactMatch ? (
          <><CheckCircle2 aria-hidden="true" /> Available in Strict: {exactMatch.name}</>
        ) : notFound ? (
          <><AlertTriangle aria-hidden="true" /> Not found in the Strict ingredient list</>
        ) : (
          <><Search aria-hidden="true" /> Choose from {lookup?.total_available ?? "available"} Strict ingredients</>
        )}
      </p>
      {showOptions && (
        <div className="strict-options" id={listboxId} role="listbox" aria-label="Strict ingredients">
          {options.map((option, index) => (
            <button
              type="button"
              role="option"
              aria-selected={activeIndex === index}
              className="strict-option"
              id={`${listboxId}-${index}`}
              key={`${option.source}-${option.source_food_id}`}
              onMouseEnter={() => setActiveIndex(index)}
              onPointerDown={(event) => event.preventDefault()}
              onClick={() => selectOption(option)}
            >
              <strong>{option.name}</strong>
              <span>{option.preparation_state} · {option.source}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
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
  const [savedPreviewError, setSavedPreviewError] = useState<string | null>(null);
  const [savedLoading, setSavedLoading] = useState(true);
  const [savedError, setSavedError] = useState<string | null>(null);
  const [dataSourcesLoading, setDataSourcesLoading] = useState(true);
  const [dataSourcesError, setDataSourcesError] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [serviceRecoveryNonce, setServiceRecoveryNonce] = useState(0);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<ActionError | null>(null);
  const [validationMessage, setValidationMessage] = useState<string | null>(null);
  const [offline, setOffline] = useState(() => (typeof window === "undefined" ? false : !navigator.onLine));
  const errorSummaryRef = useRef<HTMLDivElement>(null);
  const actionErrorRef = useRef<HTMLDivElement>(null);
  const activeJobId = useRef<string | null>(null);
  const pollSequence = useRef(0);
  const generationInFlight = useRef(false);
  const savedPreviewSequence = useRef(0);

  const warnings = issues.filter((issue) => issue.severity === "warning");
  const errors = issues.filter((issue) => issue.severity === "error");
  const generatedResult = job?.result ?? null;
  const generatedRecipe = asRecipeView(generatedResult?.recipe);
  const activeJob = job?.status === "queued" || job?.status === "running";
  const serviceDegraded = Boolean(status && status.status !== "ready");

  const { savedItems, savedMatchCount } = useMemo(() => {
    // Newest first, so a recipe saved a moment ago is always visible even when
    // the list is longer than the preview below.
    const items = [...(saved?.items ?? [])].sort((first, second) => {
      const firstId = typeof first.id === "number" ? first.id : -1;
      const secondId = typeof second.id === "number" ? second.id : -1;
      return secondId - firstId;
    });
    const query = savedQuery.trim().toLocaleLowerCase();
    if (!query) {
      return { savedItems: items.slice(0, 8), savedMatchCount: items.length };
    }
    const matches = items.filter((item) =>
      JSON.stringify(item).toLocaleLowerCase().includes(query)
    );
    return { savedItems: matches.slice(0, 12), savedMatchCount: matches.length };
  }, [saved, savedQuery]);

  useEffect(() => {
    const controller = new AbortController();
    const markOffline = () => setOffline(true);
    const markOnline = () => setOffline(false);
    window.addEventListener("offline", markOffline);
    window.addEventListener("online", markOnline);
    void getSystemStatus(controller.signal)
      .then((nextStatus) => {
        setStatus(nextStatus);
        setStatusError(null);
      })
      .catch((error) => {
        if (!controller.signal.aborted) setStatusError(errorText(error));
      });
    void getDataSources(controller.signal)
      .then((nextSources) => {
        setDataSources(nextSources);
        setDataSourcesError(null);
      })
      .catch((error) => {
        if (!controller.signal.aborted) setDataSourcesError(errorText(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setDataSourcesLoading(false);
      });
    void getSavedRecipes(controller.signal)
      .then((nextSaved) => {
        setSaved(nextSaved);
        setSavedError(null);
      })
      .catch((error) => {
        if (!controller.signal.aborted) setSavedError(errorText(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setSavedLoading(false);
      });
    return () => {
      activeJobId.current = null;
      controller.abort();
      window.removeEventListener("offline", markOffline);
      window.removeEventListener("online", markOnline);
    };
  }, []);

  const updateIngredientName = useCallback((id: string, value: string) => {
    setForm((current) => ({
      ...current,
      ingredients: current.ingredients.map((ingredient) =>
        ingredient.id === id ? { ...ingredient, name: value, strictMatch: null } : ingredient
      )
    }));
  }, []);

  const updateStrictMatch = useCallback((id: string, match: string | null | undefined) => {
    setForm((current) => ({
      ...current,
      ingredients: current.ingredients.map((ingredient) =>
        ingredient.id === id && ingredient.strictMatch !== match
          ? { ...ingredient, strictMatch: match }
          : ingredient
      )
    }));
  }, []);

  const selectStrictIngredient = useCallback((id: string, option: StrictIngredientOption) => {
    setForm((current) => ({
      ...current,
      ingredients: current.ingredients.map((ingredient) =>
        ingredient.id === id
          ? { ...ingredient, name: option.name, strictMatch: option.name }
          : ingredient
      )
    }));
  }, []);

  function updateIngredient(id: string, field: "quantity" | "unit", value: string) {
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
      ingredients:
        current.ingredients.length >= 50
          ? current.ingredients
          : [...current.ingredients, createIngredientDraft({ strictMatch: null })]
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
      ingredient_amounts: buildBackendIngredientAmounts(form),
      mode: form.mode,
      cuisine: form.cuisine,
      meal_type: form.mealType,
      dietary_preferences: parseDietaryPreferences(form.dietaryPreferences),
      servings: buildBackendServings(form),
      configuration: { persist: form.persist }
    };
  }

  async function checkSystemStatus() {
    setOffline(!navigator.onLine);
    setStatusError(null);
    try {
      setStatus(await getSystemStatus());
      setServiceRecoveryNonce((current) => current + 1);
      void refreshDataSources();
      void refreshSaved();
    } catch (error) {
      setStatusError(errorText(error));
    }
  }

  async function refreshDataSources() {
    setDataSourcesLoading(true);
    setDataSourcesError(null);
    try {
      setDataSources(await getDataSources());
    } catch (error) {
      setDataSourcesError(errorText(error));
    } finally {
      setDataSourcesLoading(false);
    }
  }

  async function refreshSaved() {
    setSavedLoading(true);
    setSavedError(null);
    try {
      setSaved(await getSavedRecipes());
    } catch (error) {
      setSavedError(errorText(error));
    } finally {
      setSavedLoading(false);
    }
  }

  async function openSavedRecipe(item: Record<string, unknown>) {
    const identifier = item.id;
    // Sequence token: when the user opens another recipe before this request
    // settles, the stale response must not overwrite the newer selection.
    const sequence = ++savedPreviewSequence.current;
    if (typeof identifier !== "number") {
      setSelectedSavedRecipe(item);
      return;
    }
    try {
      setSelectedSavedRecipe(item);
      setSavedPreviewError(null);
      setSavedPreviewLoading(true);
      const response = await getSavedRecipe(identifier);
      if (savedPreviewSequence.current !== sequence) {
        return;
      }
      setSelectedSavedRecipe(response.item);
    } catch (error) {
      if (savedPreviewSequence.current !== sequence) {
        return;
      }
      setSavedPreviewError(errorText(error));
    } finally {
      if (savedPreviewSequence.current === sequence) {
        setSavedPreviewLoading(false);
      }
    }
  }

  async function pollGeneration(jobId: string) {
    // Sequence token: restarting or resuming polling invalidates any previous
    // loop that may still be awaiting a response for the same job id, so two
    // loops never poll the same job concurrently.
    const sequence = ++pollSequence.current;
    activeJobId.current = jobId;
    let transientFailures = 0;
    while (activeJobId.current === jobId && pollSequence.current === sequence) {
      let snapshot: GenerationJobResponse;
      try {
        snapshot = await getJob(jobId);
        transientFailures = 0;
      } catch (error) {
        if (activeJobId.current !== jobId || pollSequence.current !== sequence) {
          return;
        }
        if (error instanceof ApiClientError && error.status === 0 && transientFailures < 3) {
          transientFailures += 1;
          await new Promise((resolve) => window.setTimeout(resolve, 700));
          continue;
        }
        throw error;
      }
      if (activeJobId.current !== jobId || pollSequence.current !== sequence) {
        return;
      }
      setJob(snapshot);
      const validationResult = snapshot.result?.validation_result;
      const jobValidationMessage =
        validationResult && typeof validationResult === "object"
          ? validationResult.validation_message
          : null;
      if (typeof jobValidationMessage === "string" && jobValidationMessage.trim()) {
        setValidationMessage(jobValidationMessage);
      }
      if (snapshot.status === "succeeded" || snapshot.status === "failed" || snapshot.status === "cancelled") {
        activeJobId.current = null;
        if (snapshot.result?.storage_result.saved) {
          await refreshSaved();
        }
        return;
      }
      await new Promise((resolve) => window.setTimeout(resolve, 550));
    }
  }

  async function runGeneration() {
    // Ref-based reentrancy guard: a double click or a still-enabled retry
    // button must not start a second concurrent generation (and a second
    // saved copy of the same recipe).
    if (generationInFlight.current || activeJobId.current) {
      return;
    }
    const nextIssues = validateBuilderForm(form);
    setIssues(nextIssues);
    setValidationMessage(null);
    setActionError(null);
    if (nextIssues.some((issue) => issue.severity === "error")) {
      window.setTimeout(() => errorSummaryRef.current?.focus(), 0);
      return;
    }
    const payload = buildRequest();
    let started: GenerationJobResponse;
    generationInFlight.current = true;
    setBusy(true);
    try {
      started = await startGeneration(payload);
      setJob(started);
    } catch (error) {
      setActionError({
        title: "Recipe could not start",
        message: errorText(error),
        retry: "generate"
      });
      window.setTimeout(() => actionErrorRef.current?.focus(), 0);
      generationInFlight.current = false;
      setBusy(false);
      return;
    }
    // Hand the reentrancy guard over to activeJobId, which pollGeneration sets
    // synchronously below. The flag must not stay latched across the polling
    // await: a poll wedged on a hung request would otherwise block resume and
    // retry forever, because this function's finally would never run.
    generationInFlight.current = false;
    try {
      await pollGeneration(started.job_id);
    } catch (error) {
      setActionError({
        title: "Recipe progress was interrupted",
        message: errorText(error),
        retry: "resume"
      });
      window.setTimeout(() => actionErrorRef.current?.focus(), 0);
    } finally {
      setBusy(false);
    }
  }

  async function resumeGeneration() {
    if (!job || (job.status !== "queued" && job.status !== "running")) {
      return;
    }
    // A non-null activeJobId means a live poll loop is already attached; a
    // stale loop wedged on a hung request has already released it.
    if (generationInFlight.current || activeJobId.current) {
      return;
    }
    setActionError(null);
    setBusy(true);
    try {
      await pollGeneration(job.job_id);
    } catch (error) {
      setActionError({
        title: "Recipe progress is still unavailable",
        message: errorText(error),
        retry: "resume"
      });
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runGeneration();
  }

  async function cancelActiveJob() {
    if (!job || (job.status !== "queued" && job.status !== "running")) {
      return;
    }
    const jobId = job.job_id;
    activeJobId.current = null;
    setActionError(null);
    try {
      const snapshot = await cancelJob(jobId);
      setJob(snapshot);
      if (snapshot.status === "queued" || snapshot.status === "running") {
        // The backend acknowledged the cancellation but the worker has not
        // reached a checkpoint yet; keep polling so the UI reaches the
        // terminal cancelled state instead of freezing mid-progress.
        await pollGeneration(jobId);
      }
    } catch (error) {
      setActionError({
        title: "Cancellation did not complete",
        message: `${errorText(error)} You can resume progress tracking without starting another recipe.`,
        retry: "resume"
      });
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
    setSavedPreviewError(null);
    setValidationMessage(null);
    setActionError(null);
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand-lockup">
          <span className="brand-mark" aria-hidden="true">
            <ChefHat />
          </span>
          <div>
            <p className="eyebrow">Recipe workspace</p>
            <h1>NutriWell Kitchen</h1>
          </div>
        </div>
        <div className="topbar-copy">
          <p className="lede">
            Build recipes from the ingredients you have, with clear nutrition sources and validation choices.
          </p>
        </div>
      </header>

      {(offline || statusError || serviceDegraded) && (
        <ServiceNotice
          offline={offline}
          message={
            offline
              ? "Reconnect to continue generating or loading saved recipes. Your current inputs are preserved."
              : statusError ?? "The recipe service needs attention before every feature is available."
          }
          onRetry={() => void checkSystemStatus()}
        />
      )}

      <div className="workspace">
        <form className="builder" onSubmit={submit} noValidate>
          <section className="panel" aria-labelledby="mode-heading">
            <div className="section-heading">
              <h2 id="mode-heading">Mode</h2>
              <p>Choose how strictly ingredient and nutrition evidence is handled.</p>
            </div>
            <div className="mode-grid" role="radiogroup" aria-label="Validation mode">
              {(Object.keys(modeCopy) as RecipeMode[]).map((mode) => {
                const ModeIcon = modeCopy[mode].icon;
                return (
                  <button
                    key={mode}
                    type="button"
                    className={`mode-option ${form.mode === mode ? "selected" : ""}`}
                    role="radio"
                    aria-checked={form.mode === mode}
                    onClick={() => setForm((current) => ({ ...current, mode }))}
                  >
                    <div className="mode-option-heading">
                      <ModeIcon aria-hidden="true" />
                      <strong>{modeCopy[mode].title}</strong>
                    </div>
                    <small>{modeCopy[mode].body}</small>
                    <em>{modeCopy[mode].warning}</em>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="panel" aria-labelledby="ingredients-heading">
            <div className="section-heading row-heading">
              <div>
                <h2 id="ingredients-heading">Ingredients</h2>
                <p>
                  {form.mode === "strict"
                    ? "Search ingredients available in the validated local nutrition list."
                    : "Enter the foods you want to use. Exact weights help produce better nutrition results."}
                </p>
              </div>
              <button
                type="button"
                className="icon-button labelled"
                onClick={addIngredient}
                disabled={form.ingredients.length >= 50}
              >
                <Plus aria-hidden="true" />
                Add
              </button>
            </div>
            <div className="ingredient-list">
              {form.ingredients.map((ingredient, index) => (
                <div className="ingredient-row" key={ingredient.id}>
                  <div>
                    <label htmlFor={`ingredient-${ingredient.id}`}>Ingredient {index + 1}</label>
                    <StrictIngredientField
                      key={`${ingredient.id}-${form.mode}`}
                      ingredientId={ingredient.id}
                      value={ingredient.name}
                      strict={form.mode === "strict"}
                      recoveryNonce={serviceRecoveryNonce}
                      onChange={updateIngredientName}
                      onMatchChange={updateStrictMatch}
                      onSelect={selectStrictIngredient}
                    />
                  </div>
                  <div>
                    <label htmlFor={`quantity-${ingredient.id}`}>Quantity</label>
                    <input
                      id={`quantity-${ingredient.id}`}
                      value={ingredient.quantity}
                      onChange={(event) => updateIngredient(ingredient.id, "quantity", event.target.value)}
                      inputMode="decimal"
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
                      {["g", "kg", "mg", "ml", "l", "cup", "tbsp", "tsp", "pinch"].map((unit) => (
                        <option
                          key={unit}
                          disabled={form.mode === "strict" && !["g", "kg", "mg"].includes(unit)}
                        >
                          {unit}
                        </option>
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
            {(errors.length > 0 || warnings.length > 0) && (
              <div className="issue-summary" ref={errorSummaryRef} tabIndex={-1} role="alert">
                {errors.map((issue) => (
                  <IssueRow key={`${issue.field}-${issue.message}`} severity="error" message={issue.message} />
                ))}
                {warnings.map((issue) => (
                  <IssueRow key={`${issue.field}-${issue.message}`} severity="warning" message={issue.message} />
                ))}
              </div>
            )}
            {actionError && (
              <div ref={actionErrorRef} tabIndex={-1}>
                <ErrorNotice
                  title={actionError.title}
                  message={actionError.message}
                  onDismiss={() => setActionError(null)}
                  onRetry={
                    actionError.retry === "resume"
                      ? () => void resumeGeneration()
                      : actionError.retry === "generate"
                        ? () => void runGeneration()
                        : undefined
                  }
                  retryLabel={actionError.retry === "resume" ? "Resume progress" : "Try again"}
                />
              </div>
            )}
            {validationMessage && <p className="validation-note">{validationMessage}</p>}
            <div className="actions">
              <button type="submit" className="primary-action" disabled={busy || activeJob || offline || Boolean(statusError)}>
                {busy ? <ChefHat className="chef-working" aria-hidden="true" /> : <Sparkles aria-hidden="true" />}
                {busy ? "Cooking recipe" : "Generate recipe"}
              </button>
              {(job?.status === "queued" || job?.status === "running") && (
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
            {activeJob && job && (
              <div className="review-cooking">
                <CookingProgress job={job} paused={actionError?.retry === "resume"} compact />
              </div>
            )}
          </section>
        </form>

        <aside className="side-rail">
          <GenerationPanel job={job} onRetry={() => void runGeneration()} retryDisabled={busy} />
          <DataSourcePanel
            dataSources={dataSources}
            loading={dataSourcesLoading}
            error={dataSourcesError}
            onRetry={() => void refreshDataSources()}
          />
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
            <p>
              {saved
                ? `${saved.count} recipe${saved.count === 1 ? "" : "s"} saved in this local application`
                : savedLoading
                  ? "Loading your saved recipes."
                  : "Saved recipes are unavailable."}
            </p>
          </div>
          <button
            type="button"
            className="icon-button labelled"
            onClick={() => void refreshSaved()}
            disabled={savedLoading}
          >
            <RefreshCw className={savedLoading ? "spin" : undefined} aria-hidden="true" />
            Refresh
          </button>
        </div>
        {savedError && (
          <ErrorNotice
            compact
            title="Saved recipes could not be loaded"
            message={savedError}
            onRetry={() => void refreshSaved()}
            retryLabel="Reload saved recipes"
          />
        )}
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
            disabled={!saved}
          />
        </div>
        {savedLoading && !saved ? (
          <LoadingLines label="Loading saved recipes" rows={3} />
        ) : !saved ? null : savedItems.length === 0 ? (
          <p className="muted">
            {savedQuery.trim() ? "No saved recipes matched your search." : "No recipes have been saved yet."}
          </p>
        ) : (
          <div className="saved-list">
            {savedMatchCount > savedItems.length && (
              <p className="muted">
                Showing the {savedItems.length} most recent of {savedMatchCount}{" "}
                {savedQuery.trim() ? "matching recipes." : "saved recipes. Use search to find older ones."}
              </p>
            )}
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
          <SavedRecipePreview
            item={selectedSavedRecipe}
            loading={savedPreviewLoading}
            error={savedPreviewError}
            onRetry={() => void openSavedRecipe(selectedSavedRecipe)}
          />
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

function ServiceNotice({
  offline,
  message,
  onRetry
}: {
  offline: boolean;
  message: string;
  onRetry: () => void;
}) {
  const NoticeIcon = offline ? WifiOff : CloudOff;
  return (
    <div className="service-notice" role="alert">
      <span className="service-notice-icon" aria-hidden="true">
        <NoticeIcon />
      </span>
      <div>
        <strong>{offline ? "You are offline" : "Recipe service unavailable"}</strong>
        <p>{message}</p>
      </div>
      <button type="button" className="secondary-action compact" onClick={onRetry}>
        <RefreshCw aria-hidden="true" />
        Check again
      </button>
    </div>
  );
}

function ErrorNotice({
  title,
  message,
  onRetry,
  retryLabel = "Try again",
  onDismiss,
  compact = false
}: {
  title: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  onDismiss?: () => void;
  compact?: boolean;
}) {
  return (
    <div className={`error-notice ${compact ? "compact" : ""}`} role="alert">
      <AlertTriangle aria-hidden="true" />
      <div className="error-notice-copy">
        <strong>{title}</strong>
        <p>{friendlyMessage(message)}</p>
        {onRetry && (
          <button type="button" className="text-action" onClick={onRetry}>
            <RefreshCw aria-hidden="true" />
            {retryLabel}
          </button>
        )}
      </div>
      {onDismiss && (
        <button
          type="button"
          className="inline-icon-action"
          aria-label="Dismiss error"
          title="Dismiss error"
          onClick={onDismiss}
        >
          <X aria-hidden="true" />
        </button>
      )}
    </div>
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

function LoadingLines({ label, rows = 2 }: { label: string; rows?: number }) {
  return (
    <div className="loading-lines" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, index) => (
        <span key={index} style={{ width: `${92 - index * 11}%` }} />
      ))}
      <span className="sr-only">{label}</span>
    </div>
  );
}

function CookingProgress({
  job,
  paused = false,
  compact = false
}: {
  job: GenerationJobResponse;
  paused?: boolean;
  compact?: boolean;
}) {
  const step = generationStep(job);
  const stepNumber = Math.min(step.index + 1, generationSteps.length);
  return (
    <div
      className={`cooking-progress ${compact ? "compact" : ""} ${paused ? "paused" : ""}`}
      role="status"
      aria-live="polite"
    >
      <div className="cooking-scene" aria-hidden="true">
        <span className="steam steam-one" />
        <span className="steam steam-two" />
        <span className="steam steam-three" />
        <Sparkles className="cooking-spark spark-one" />
        <Sparkles className="cooking-spark spark-two" />
        <CookingPot className="cooking-pot" />
        <Flame className="cooking-flame" />
      </div>
      <div className="cooking-copy">
        <span className="cooking-step">
          {paused ? "Progress paused" : `Step ${stepNumber} of ${generationSteps.length}`}
        </span>
        <strong>{paused ? "Waiting to reconnect" : step.label}</strong>
        <p>{paused ? "Resume tracking to continue receiving this recipe's progress." : step.detail}</p>
        <div
          className="progress-track"
          role="progressbar"
          aria-label="Recipe generation progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={step.progress}
        >
          <span style={{ width: `${step.progress}%` }} />
        </div>
      </div>
    </div>
  );
}

function GenerationPanel({
  job,
  onRetry,
  retryDisabled = false
}: {
  job: GenerationJobResponse | null;
  onRetry: () => void;
  retryDisabled?: boolean;
}) {
  if (!job) {
    return (
      <section className="rail-panel generation-panel" aria-labelledby="generation-heading">
        <h2 id="generation-heading">Generation</h2>
        <div className="generation-idle">
          <ChefHat aria-hidden="true" />
          <div>
            <strong>Ready to cook</strong>
            <span>Your generation progress will appear here.</span>
          </div>
        </div>
      </section>
    );
  }
  const active = job.status === "queued" || job.status === "running";
  const rawResultIssues = job.result?.validation_issues ?? [];
  const resultIssues = rawResultIssues.filter(
    (issue, index) =>
      rawResultIssues.findIndex(
        (candidate) =>
          candidate.severity === issue.severity && candidate.message === issue.message
      ) === index
  );
  const externalFailures = job.result?.external_service_failures ?? [];
  const showResultIssues = job.status === "failed" || !job.result?.recipe;
  const issueMessages = new Set(resultIssues.map((issue) => issue.message));
  return (
    <section className={`rail-panel generation-panel ${active ? "active" : ""}`} aria-labelledby="generation-heading">
      <h2 id="generation-heading">Generation</h2>
      {active ? (
        <CookingProgress job={job} />
      ) : (
        <div className={`generation-outcome ${job.status}`}>
          {job.status === "succeeded" ? <CircleCheck aria-hidden="true" /> : <CircleDashed aria-hidden="true" />}
          <div>
            <strong>
              {job.status === "succeeded"
                ? "Recipe ready"
                : job.status === "cancelled"
                  ? "Generation cancelled"
                  : "Generation needs attention"}
            </strong>
            <span>{stageLabel(job.stage)}</span>
          </div>
        </div>
      )}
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
        <button type="button" className="secondary-action compact" onClick={onRetry} disabled={retryDisabled}>
          <RefreshCw aria-hidden="true" />
          Retry
        </button>
      )}
    </section>
  );
}

function DataSourcePanel({
  dataSources,
  loading,
  error,
  onRetry
}: {
  dataSources: DataSourcesResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}) {
  const mappingCounts = dataSources?.mapping_counts ?? {};
  const validated = dataSources?.strict_ingredient_count ?? 0;
  const needsReview = (mappingCounts.ambiguous ?? 0) + (mappingCounts.unmapped ?? 0) + (mappingCounts.rejected ?? 0);
  return (
    <section className="rail-panel" aria-labelledby="data-heading">
      <h2 id="data-heading">Nutrition coverage</h2>
      {loading && !dataSources && <LoadingLines label="Loading nutrition coverage" rows={3} />}
      {error && (
        <ErrorNotice
          compact
          title="Nutrition coverage unavailable"
          message={error}
          onRetry={onRetry}
          retryLabel="Reload coverage"
        />
      )}
      {dataSources && (
        <>
          <div className="data-line">
            <Database aria-hidden="true" />
            <span>{validated} ingredients available in Strict</span>
          </div>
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
              <dt>Nutrient mappings</dt>
              <dd>{dataSources.nutrient_mapping_count}</dd>
            </div>
            <div>
              <dt>Source groups</dt>
              <dd>{dataSources.sources.length}</dd>
            </div>
          </dl>
        </>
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
  const warnings = Array.from(new Set([...(result.warnings ?? []), ...(recipe.validationWarnings ?? [])]));
  const provenance = result.nutrition_provenance as Record<string, unknown>;
  const nutritionSource = sourceLabel(provenance.source);
  const estimatedNutrition = nutritionSource === "Estimated nutrition";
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
          <StatusPill
            label={
              estimatedNutrition
                ? "Estimate only"
                : result.nutrition_complete
                  ? "Calculation complete"
                  : "Calculation incomplete"
            }
            state={result.nutrition_complete && !estimatedNutrition ? "ready" : "degraded"}
          />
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
                {ingredient.quantity != null && ingredient.measure && ingredient.food
                  ? `${ingredient.quantity} ${ingredient.measure} ${ingredient.food}`
                  : ingredient.text || ingredient.food || "Unnamed ingredient"}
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
            <dd>{nutritionSource}</dd>
          </div>
          <div>
            <dt>Processing</dt>
            <dd>
              {estimatedNutrition
                ? "Not dataset verified"
                : result.nutrition_complete
                  ? "No source-processing gaps"
                  : "Source-processing gaps found"}
            </dd>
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

function SavedRecipePreview({
  item,
  loading,
  error,
  onRetry
}: {
  item: SavedRecipeRecord;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}) {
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
        <LoadingLines label="Loading saved recipe details" rows={4} />
      ) : error ? (
        <ErrorNotice
          compact
          title="Recipe details could not be loaded"
          message={error}
          onRetry={onRetry}
          retryLabel="Reload recipe"
        />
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
