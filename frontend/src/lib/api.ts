import type { components } from "@/src/types/api";

export type RecipeServiceRequest = components["schemas"]["RecipeServiceRequest"];
export type ValidationApiResponse = components["schemas"]["ValidationApiResponse"];
export type GenerationJobResponse = components["schemas"]["GenerationJobResponse"];
export type DataSourcesResponse = components["schemas"]["DataSourcesResponse"];
export type StrictIngredientLookupResponse = components["schemas"]["StrictIngredientLookupResponse"];
export type StrictIngredientOption = components["schemas"]["StrictIngredientOption"];
export type SavedRecipeResponse = components["schemas"]["SavedRecipeResponse"];
export type SavedRecipesResponse = components["schemas"]["SavedRecipesResponse"];
export type SystemStatusResponse = components["schemas"]["SystemStatusResponse"];

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: unknown;

  constructor(
    message: string,
    options: { code: string; status: number; details?: unknown }
  ) {
    super(message);
    this.name = "ApiClientError";
    this.code = options.code;
    this.status = options.status;
    this.details = options.details;
  }
}

type FetchOptions = RequestInit & {
  timeoutMs?: number;
};

async function apiFetch<T>(path: string, options: FetchOptions = {}): Promise<T> {
  const controller = new AbortController();
  let timedOut = false;
  const timeout = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, options.timeoutMs ?? 20_000);
  const externalSignal = options.signal;
  const abortFromExternal = () => controller.abort();
  if (externalSignal?.aborted) {
    controller.abort();
  } else {
    externalSignal?.addEventListener("abort", abortFromExternal, { once: true });
  }
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      signal: controller.signal,
      headers: {
        "content-type": "application/json",
        "x-request-id": globalThis.crypto?.randomUUID?.() ?? `${Date.now()}`,
        ...(options.headers ?? {})
      }
    });
    const text = await response.text();
    let payload: unknown = null;
    if (text) {
      try {
        payload = JSON.parse(text) as unknown;
      } catch {
        throw new ApiClientError("The recipe service returned an unreadable response.", {
          code: "invalid_response",
          status: response.status
        });
      }
    }
    if (!response.ok) {
      const error = (payload ?? {}) as {
        error?: { code?: string; message?: string; details?: unknown };
      };
      throw new ApiClientError(error.error?.message ?? "The API request failed.", {
        code: error.error?.code ?? "api_error",
        status: response.status,
        details: error.error?.details
      });
    }
    return payload as T;
  } catch (error) {
    if (error instanceof ApiClientError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiClientError(
        timedOut ? "The request took too long." : "The request was cancelled.",
        {
          code: timedOut ? "request_timeout" : "request_cancelled",
          status: 0
        }
      );
    }
    throw new ApiClientError("The backend is unavailable or returned invalid JSON.", {
      code: "backend_unavailable",
      status: 0,
      details: error instanceof Error ? error.message : String(error)
    });
  } finally {
    window.clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", abortFromExternal);
  }
}

export function getSystemStatus(signal?: AbortSignal): Promise<SystemStatusResponse> {
  return apiFetch<SystemStatusResponse>("/api/v1/system/status", { method: "GET", signal, timeoutMs: 8_000 });
}

export function getDataSources(signal?: AbortSignal): Promise<DataSourcesResponse> {
  return apiFetch<DataSourcesResponse>("/api/v1/data-sources", { method: "GET", signal, timeoutMs: 8_000 });
}

export function searchStrictIngredients(
  query: string,
  limit = 8,
  signal?: AbortSignal
): Promise<StrictIngredientLookupResponse> {
  const parameters = new URLSearchParams({ q: query, limit: String(limit) });
  return apiFetch<StrictIngredientLookupResponse>(`/api/v1/ingredients/search?${parameters}`, {
    method: "GET",
    signal,
    timeoutMs: 8_000
  });
}

export function validateRecipe(
  payload: RecipeServiceRequest,
  signal?: AbortSignal
): Promise<ValidationApiResponse> {
  return apiFetch<ValidationApiResponse>("/api/v1/recipes/validate", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
    timeoutMs: 20_000
  });
}

export function startGeneration(
  payload: RecipeServiceRequest,
  signal?: AbortSignal
): Promise<GenerationJobResponse> {
  return apiFetch<GenerationJobResponse>("/api/v1/recipes/generate", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
    timeoutMs: 12_000
  });
}

export function getJob(jobId: string, signal?: AbortSignal): Promise<GenerationJobResponse> {
  return apiFetch<GenerationJobResponse>(`/api/v1/jobs/${jobId}`, {
    method: "GET",
    signal,
    timeoutMs: 8_000
  });
}

export function cancelJob(jobId: string): Promise<GenerationJobResponse> {
  return apiFetch<GenerationJobResponse>(`/api/v1/jobs/${jobId}/cancel`, {
    method: "POST",
    body: "{}",
    timeoutMs: 8_000
  });
}

export function getSavedRecipes(signal?: AbortSignal): Promise<SavedRecipesResponse> {
  return apiFetch<SavedRecipesResponse>("/api/v1/recipes", { method: "GET", signal, timeoutMs: 10_000 });
}

export function getSavedRecipe(recipeId: number, signal?: AbortSignal): Promise<SavedRecipeResponse> {
  return apiFetch<SavedRecipeResponse>(`/api/v1/recipes/${recipeId}`, {
    method: "GET",
    signal,
    timeoutMs: 10_000
  });
}
