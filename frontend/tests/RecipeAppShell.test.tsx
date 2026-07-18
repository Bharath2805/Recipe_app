import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RecipeAppShell } from "../src/components/RecipeAppShell";

const apiMocks = vi.hoisted(() => ({
  cancelJob: vi.fn(),
  getDataSources: vi.fn(),
  getJob: vi.fn(),
  getSavedRecipe: vi.fn(),
  getSavedRecipes: vi.fn(),
  getSystemStatus: vi.fn(),
  searchStrictIngredients: vi.fn(),
  startGeneration: vi.fn(),
  validateRecipe: vi.fn()
}));

vi.mock("@/src/lib/api", () => {
  class ApiClientError extends Error {
    code: string;
    status: number;
    details: unknown;

    constructor(message: string, options: { code: string; status: number; details?: unknown }) {
      super(message);
      this.name = "ApiClientError";
      this.code = options.code;
      this.status = options.status;
      this.details = options.details;
    }
  }

  return {
    ApiClientError,
    ...apiMocks
  };
});

const defaultStatus = {
  request_id: "test",
  status: "ready",
  openai_configured: false,
  mock_backend_enabled: true,
  mock_provider_enabled: false,
  nutrition: {},
  allergen: {},
  warnings: []
};

const defaultSources = {
  request_id: "test",
  sources: [{ name: "FoodData Central" }],
  mapping_counts: { verified_exact: 2, verified_alias: 1, local_exact: 248, ambiguous: 2, unmapped: 1, rejected: 1 },
  nutrient_mapping_count: 7,
  validation_issue_count: 0,
  strict_ingredient_count: 251,
  warnings: []
};

const saved = { request_id: "test", items: [], count: 0 };

const strictOptions = [
  {
    name: "Apple, raw with skin",
    aliases: ["apple", "apples", "fuji apple", "raw apple"],
    source: "FoodData Central",
    source_food_id: "1750340",
    source_food_name: "Apples, fuji, with skin, raw",
    food_category: "Fruits and Fruit Juices",
    preparation_state: "raw, with skin",
    value_basis: "per 100 g edible portion",
    mapping_status: "verified_alias"
  },
  {
    name: "White rice, cooked",
    aliases: ["cooked white rice", "white rice cooked", "rice, cooked"],
    source: "FoodData Central",
    source_food_id: "168878",
    source_food_name: "Rice, white, long-grain, regular, enriched, cooked",
    food_category: "Cereal Grains and Pasta",
    preparation_state: "cooked, enriched",
    value_basis: "per 100 g edible portion",
    mapping_status: "verified_exact"
  },
  {
    name: "Chicken breast, raw, skinless and boneless",
    aliases: ["raw chicken breast", "chicken breast raw", "skinless boneless chicken breast"],
    source: "FoodData Central",
    source_food_id: "171077",
    source_food_name: "Chicken breast, skinless, boneless, raw",
    food_category: "Poultry Products",
    preparation_state: "raw, skinless, boneless breast meat",
    value_basis: "per 100 g edible portion",
    mapping_status: "verified_exact"
  },
  {
    name: "Sugar",
    aliases: [],
    source: "Local nutrition dataset",
    source_food_id: "sugar",
    source_food_name: "Sugar",
    food_category: "Local ingredient record",
    preparation_state: "As listed in the local dataset",
    value_basis: "per 100 g",
    mapping_status: "local_exact"
  }
] as const;

function strictLookupResponse(query: string) {
  const normalized = query.trim().toLocaleLowerCase();
  const items = strictOptions.filter((option) =>
    [option.name, ...option.aliases].some((label) =>
      label.toLocaleLowerCase().includes(normalized)
    )
  );
  const exactMatch = strictOptions.find((option) =>
    [option.name, ...option.aliases].some(
      (label) => label.toLocaleLowerCase() === normalized
    )
  );
  return {
    request_id: "lookup-test",
    query,
    items,
    count: items.length,
    total_available: 251,
    exact_match: exactMatch ?? null
  };
}

const successfulJob = {
  request_id: "test",
  job_id: "job-1",
  status: "succeeded",
  stage: "completed",
  stages: ["validating request", "completed"],
  created_at: "2026-07-14T00:00:00Z",
  updated_at: "2026-07-14T00:00:00Z",
  cancellable: false,
  result: {
    status: "complete",
    mode: "strict",
    recipe: {
      title: "Apple Provenance Bowl",
      subtitle: "A simple generated recipe",
      ingredients: [{ text: "100 g apple", food: "apple" }],
      preparationDesc: "Cook and serve.",
      validationWarnings: []
    },
    validation_issues: [],
    nutrition: [{ label: "NW-EN-301", name: "Energy", quantity: 130, unit: "kcal", source: "dataset_derived" }],
    nutrition_provenance: { source: "dataset_derived", complete: true },
    nutrition_complete: true,
    allergen_observations: [],
    warnings: [],
    external_service_failures: [],
    storage_result: { attempted: false, saved: false, saved_id: null, error_code: null, message: null },
    validation_result: null
  },
  error: null
};

const estimatedJob = {
  ...successfulJob,
  status: "succeeded",
  result: {
    ...successfulJob.result,
    status: "partial",
    mode: "fusion",
    nutrition: successfulJob.result.nutrition.map((item) => ({
      ...item,
      source: "ai_estimate"
    })),
    nutrition_provenance: { source: "ai_estimate", complete: false },
    nutrition_complete: false
  }
};

beforeEach(() => {
  vi.clearAllMocks();
  apiMocks.getSystemStatus.mockResolvedValue(defaultStatus);
  apiMocks.getDataSources.mockResolvedValue(defaultSources);
  apiMocks.getSavedRecipes.mockResolvedValue(saved);
  apiMocks.searchStrictIngredients.mockImplementation((query: string) =>
    Promise.resolve(strictLookupResponse(query))
  );
  apiMocks.validateRecipe.mockResolvedValue({
    request_id: "test",
    response: {
      status: "validated",
      mode: "strict",
      is_valid: true,
      message: "Validation passed.",
      suggested_cuisine: null,
      fusion_type: null,
      validation_issues: [],
      external_service_failures: [],
      details: {}
    }
  });
  apiMocks.startGeneration.mockResolvedValue({ ...successfulJob, status: "queued", stage: "queued", result: null });
  apiMocks.getJob.mockResolvedValue(successfulJob);
  apiMocks.cancelJob.mockResolvedValue({ ...successfulJob, status: "cancelled", stage: "cancelled" });
});

describe("RecipeAppShell", () => {
  it("renders the primary workspace and keeps healthy connectivity silent", async () => {
    render(<RecipeAppShell />);

    expect(screen.getByRole("heading", { name: "NutriWell Kitchen" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Mode" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Ingredients" })).toBeInTheDocument();
    await expect(screen.findByText("251 ingredients available in Strict")).resolves.toBeInTheDocument();
    expect(screen.queryByText("Backend ready")).not.toBeInTheDocument();
    expect(screen.queryByText("Network online")).not.toBeInTheDocument();
  });

  it("blocks duplicate ingredients before calling the backend", async () => {
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    const secondIngredient = screen.getByLabelText("Ingredient 2");
    await user.clear(secondIngredient);
    await user.type(secondIngredient, " Apple ");
    await user.click(screen.getByRole("button", { name: /generate recipe/i }));

    expect(await screen.findByText("Duplicate ingredients are not supported.")).toBeInTheDocument();
    expect(apiMocks.startGeneration).not.toHaveBeenCalled();
  });

  it("runs a complete local generation and displays provenance", async () => {
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    await user.click(screen.getByRole("button", { name: /generate recipe/i }));

    expect(await screen.findByRole("heading", { name: "Apple Provenance Bowl" })).toBeInTheDocument();
    expect(screen.getAllByText("Validated dataset").length).toBeGreaterThan(0);
    expect(screen.getByText(/No obvious allergen observation/i)).toBeInTheDocument();
    expect(apiMocks.validateRecipe).not.toHaveBeenCalled();
    expect(apiMocks.startGeneration).toHaveBeenCalledWith(
      expect.objectContaining({
        ingredients: ["apple", "cooked white rice"],
        ingredient_amounts: ["100 g", "200 g"]
      })
    );
  });

  it("labels Fusion estimates as not dataset verified", async () => {
    const user = userEvent.setup();
    apiMocks.getJob.mockResolvedValueOnce(estimatedJob);
    render(<RecipeAppShell />);

    await user.click(screen.getByRole("button", { name: /generate recipe/i }));

    expect(await screen.findByText("Estimate only")).toBeInTheDocument();
    expect(screen.getByText("Not dataset verified")).toBeInTheDocument();
    expect(screen.getAllByText("Estimated nutrition").length).toBeGreaterThan(0);
  });

  it("offers and selects a verified strict ingredient", async () => {
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    const ingredient = screen.getByLabelText("Ingredient 1");
    await user.clear(ingredient);
    await user.type(ingredient, "chicken");
    await user.click(
      await screen.findByRole("option", {
        name: /Chicken breast, raw, skinless and boneless/i
      })
    );

    expect(ingredient).toHaveValue("Chicken breast, raw, skinless and boneless");
    expect(
      await screen.findByText(/Available in Strict: Chicken breast, raw, skinless and boneless/i)
    ).toBeInTheDocument();
  });

  it("offers and selects an ingredient from the local strict dataset", async () => {
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    const ingredient = screen.getByLabelText("Ingredient 1");
    await user.clear(ingredient);
    await user.type(ingredient, "sug");
    await user.click(await screen.findByRole("option", { name: /Sugar/i }));

    expect(ingredient).toHaveValue("Sugar");
    expect(await screen.findByText("Available in Strict: Sugar")).toBeInTheDocument();
  });

  it("supports keyboard selection in the strict ingredient combobox", async () => {
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    const ingredient = screen.getByLabelText("Ingredient 1");
    await user.clear(ingredient);
    await user.type(ingredient, "chicken");
    await screen.findByRole("option", {
      name: /Chicken breast, raw, skinless and boneless/i
    });
    await user.keyboard("{ArrowDown}{Enter}");

    expect(ingredient).toHaveValue("Chicken breast, raw, skinless and boneless");
  });

  it("shows not found and blocks an unsupported strict ingredient", async () => {
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    const ingredient = screen.getByLabelText("Ingredient 1");
    await user.clear(ingredient);
    await user.type(ingredient, "milk");

    expect(await screen.findByText("Not found in the Strict ingredient list")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /generate recipe/i }));

    expect(await screen.findByText("Choose an available ingredient from the Strict list.")).toBeInTheDocument();
    expect(apiMocks.startGeneration).not.toHaveBeenCalled();
  });

  it("shows backend availability failures without throwing", async () => {
    apiMocks.getSystemStatus.mockRejectedValueOnce(new Error("offline"));
    apiMocks.searchStrictIngredients
      .mockRejectedValueOnce(new Error("lookup offline"))
      .mockRejectedValueOnce(new Error("lookup offline"))
      .mockImplementation((query: string) => Promise.resolve(strictLookupResponse(query)));
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    expect(await screen.findByText("Recipe service unavailable")).toBeInTheDocument();
    expect(screen.getByText("offline")).toBeInTheDocument();
    expect(await screen.findAllByText("Strict lookup unavailable.")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Generate recipe" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() => {
      expect(screen.queryByText("Recipe service unavailable")).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Generate recipe" })).toBeEnabled();
    });
    await waitFor(() => {
      expect(screen.queryByText("Strict lookup unavailable.")).not.toBeInTheDocument();
    });
  });

  it("shows animated cooking progress while a job is active", async () => {
    const user = userEvent.setup();
    apiMocks.getJob.mockImplementation(() => new Promise(() => undefined));
    render(<RecipeAppShell />);

    await user.click(screen.getByRole("button", { name: /generate recipe/i }));

    const generation = screen.getByRole("region", { name: "Generation" });
    expect(await within(generation).findByText("Warming up the kitchen")).toBeInTheDocument();
    expect(within(generation).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "5");
    expect(screen.getByRole("button", { name: "Cooking recipe" })).toBeDisabled();
  });

  it("keeps saved-recipe failures scoped and retryable", async () => {
    const user = userEvent.setup();
    apiMocks.getSavedRecipes.mockRejectedValueOnce(new Error("Saved storage unavailable."));
    render(<RecipeAppShell />);

    expect(await screen.findByText("Saved recipes could not be loaded")).toBeInTheDocument();
    expect(screen.queryByText("Recipe could not start")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Reload saved recipes" }));
    await waitFor(() => {
      expect(screen.queryByText("Saved recipes could not be loaded")).not.toBeInTheDocument();
    });
  });

  it("retries a failed Strict ingredient lookup in place", async () => {
    const user = userEvent.setup();
    let chickenAttempts = 0;
    apiMocks.searchStrictIngredients.mockImplementation((query: string) => {
      if (query === "chicken" && chickenAttempts++ === 0) {
        return Promise.reject(new Error("Lookup interrupted."));
      }
      return Promise.resolve(strictLookupResponse(query));
    });
    render(<RecipeAppShell />);

    const ingredient = screen.getByLabelText("Ingredient 1");
    await user.clear(ingredient);
    await user.type(ingredient, "chicken");
    expect(await screen.findByText("Strict lookup unavailable.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Retry Strict ingredient lookup" }));
    expect(
      await screen.findByRole("option", { name: /Chicken breast, raw, skinless and boneless/i })
    ).toBeInTheDocument();
  });

  it("offers a clean retry when generation cannot start", async () => {
    const user = userEvent.setup();
    apiMocks.startGeneration.mockRejectedValueOnce(new Error("Start failed."));
    render(<RecipeAppShell />);

    await user.click(screen.getByRole("button", { name: /generate recipe/i }));
    expect(await screen.findByText("Recipe could not start")).toBeInTheDocument();
    expect(screen.getByText("Start failed.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Apple Provenance Bowl" })).toBeInTheDocument();
  });

  it("keeps polling after cancelling a running job until the backend confirms", async () => {
    const user = userEvent.setup();
    const runningJob = {
      ...successfulJob,
      status: "running",
      stage: "generating recipe",
      cancellable: true,
      result: null
    };
    const cancelledJob = { ...successfulJob, status: "cancelled", stage: "cancelled", result: null };
    apiMocks.getJob
      .mockResolvedValueOnce(runningJob)
      .mockResolvedValue(cancelledJob);
    // A running worker only acknowledges the cancellation request; the job
    // reaches the cancelled state at a later checkpoint.
    apiMocks.cancelJob.mockResolvedValue(runningJob);
    render(<RecipeAppShell />);

    await user.click(screen.getByRole("button", { name: /generate recipe/i }));
    await user.click(await screen.findByRole("button", { name: "Cancel" }));

    const generation = screen.getByRole("region", { name: "Generation" });
    expect(
      await within(generation).findByText("Generation cancelled", undefined, { timeout: 4000 })
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Generate recipe" })).toBeEnabled();
    });
  });

  it("ignores stale saved-recipe detail responses after a newer selection", async () => {
    const user = userEvent.setup();
    const items = [
      { id: 1, timestamp: "2026-07-14T00:00:00Z", result: { title: "First Recipe" } },
      { id: 2, timestamp: "2026-07-15T00:00:00Z", result: { title: "Second Recipe" } }
    ];
    apiMocks.getSavedRecipes.mockResolvedValue({ request_id: "test", items, count: 2 });
    let resolveFirst: ((value: unknown) => void) | undefined;
    apiMocks.getSavedRecipe.mockImplementation((recipeId: number) => {
      if (recipeId === 1) {
        return new Promise((resolve) => {
          resolveFirst = resolve;
        });
      }
      return Promise.resolve({ request_id: "test", item: items[1] });
    });
    render(<RecipeAppShell />);

    await user.click(await screen.findByRole("button", { name: /First Recipe/ }));
    await user.click(screen.getByRole("button", { name: /Second Recipe/ }));
    await screen.findByRole("heading", { name: "Second Recipe", level: 3 });
    resolveFirst?.({ request_id: "test", item: items[0] });

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Second Recipe", level: 3 })).toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: "First Recipe", level: 3 })).not.toBeInTheDocument();
    });
  });

  it("recovers progress after a cancellation request fails", async () => {
    const user = userEvent.setup();
    apiMocks.getJob
      .mockImplementationOnce(() => new Promise(() => undefined))
      .mockResolvedValueOnce(successfulJob);
    apiMocks.cancelJob.mockRejectedValueOnce(new Error("Cancel failed."));
    render(<RecipeAppShell />);

    await user.click(screen.getByRole("button", { name: /generate recipe/i }));
    await user.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(await screen.findByText("Cancellation did not complete")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Resume progress" }));
    expect(await screen.findByRole("heading", { name: "Apple Provenance Bowl" })).toBeInTheDocument();
  });

  it("shows a repeated generation failure message only once", async () => {
    const user = userEvent.setup();
    const message = "energy exceeds the 900 kcal physical ceiling per 100 g";
    apiMocks.getJob.mockResolvedValueOnce({
      ...successfulJob,
      status: "failed",
      stage: "failed",
      result: {
        ...successfulJob.result,
        status: "nutrition_policy_failure",
        recipe: null,
        validation_issues: [
          { severity: "error", code: "source_outlier", message },
          { severity: "error", code: "nutrition_policy_failure", message }
        ]
      }
    });
    render(<RecipeAppShell />);

    await user.click(screen.getByRole("button", { name: /generate recipe/i }));

    expect(await screen.findAllByText(message)).toHaveLength(1);
  });
});
