import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RecipeAppShell } from "../src/components/RecipeAppShell";

const apiMocks = vi.hoisted(() => ({
  cancelJob: vi.fn(),
  getDataSources: vi.fn(),
  getJob: vi.fn(),
  getSavedRecipes: vi.fn(),
  getSystemStatus: vi.fn(),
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
  mapping_counts: { verified_exact: 2, verified_alias: 1, ambiguous: 2, unmapped: 1, rejected: 1 },
  nutrient_mapping_count: 7,
  validation_issue_count: 0,
  warnings: []
};

const saved = { request_id: "test", items: [], count: 0 };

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

beforeEach(() => {
  apiMocks.getSystemStatus.mockResolvedValue(defaultStatus);
  apiMocks.getDataSources.mockResolvedValue(defaultSources);
  apiMocks.getSavedRecipes.mockResolvedValue(saved);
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
  it("renders the primary sections and data-source status", async () => {
    render(<RecipeAppShell />);

    expect(screen.getByRole("heading", { name: /build recipes with nutrition provenance/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Mode" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Ingredients" })).toBeInTheDocument();
    await expect(screen.findByText(/curated nutrition data is loaded/i)).resolves.toBeInTheDocument();
  });

  it("blocks duplicate ingredients before calling the backend", async () => {
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    const secondIngredient = screen.getByLabelText("Ingredient 2");
    await user.clear(secondIngredient);
    await user.type(secondIngredient, " Apple ");
    await user.click(screen.getByRole("button", { name: /generate recipe/i }));

    expect(await screen.findByText("Duplicate ingredients are not supported.")).toBeInTheDocument();
    expect(apiMocks.validateRecipe).not.toHaveBeenCalled();
  });

  it("runs a complete local generation and displays provenance", async () => {
    const user = userEvent.setup();
    render(<RecipeAppShell />);

    await user.click(screen.getByRole("button", { name: /generate recipe/i }));

    expect(await screen.findByRole("heading", { name: "Apple Provenance Bowl" })).toBeInTheDocument();
    expect(screen.getAllByText("Validated dataset").length).toBeGreaterThan(0);
    expect(screen.getByText(/No obvious allergen observation/i)).toBeInTheDocument();
  });

  it("shows backend availability failures without throwing", async () => {
    apiMocks.getSystemStatus.mockRejectedValueOnce(new Error("offline"));
    render(<RecipeAppShell />);

    await waitFor(() => {
      expect(screen.getByText("Some backend information is unavailable.")).toBeInTheDocument();
    });
  });
});
