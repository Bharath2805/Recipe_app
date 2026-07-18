import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiClientError,
  getDataSources,
  getSystemStatus,
  searchStrictIngredients,
  startGeneration
} from "../src/lib/api";
import type { RecipeServiceRequest } from "../src/lib/api";

const validRequest = {
  ingredients: ["apple"],
  ingredient_amounts: ["100 g"],
  mode: "strict",
  cuisine: "WORLD",
  meal_type: "DINNER",
  servings: "4",
  dietary_preferences: [],
  configuration: { persist: false }
} satisfies RecipeServiceRequest;

function jsonResponse(payload: unknown, init: ResponseInit = {}) {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { "content-type": "application/json" },
    ...init
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("API client", () => {
  it("sends request IDs and parses typed health responses", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        request_id: "client-test",
        status: "ready",
        openai_configured: false,
        mock_backend_enabled: true,
        nutrition: {},
        allergen: {},
        warnings: []
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    const response = await getSystemStatus();

    expect(response.status).toBe("ready");
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/v1/system/status",
      expect.objectContaining({
        method: "GET",
        headers: expect.objectContaining({
          "content-type": "application/json",
          "x-request-id": expect.any(String)
        })
      })
    );
  });

  it("turns structured API errors into ApiClientError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          {
            error: {
              code: "request_validation_error",
              message: "Request validation failed.",
              details: { field: "ingredients" }
            }
          },
          { status: 422 }
        )
      )
    );

    await expect(startGeneration(validRequest)).rejects.toMatchObject({
      code: "request_validation_error",
      status: 422,
      message: "Request validation failed."
    } satisfies Partial<ApiClientError>);
  });

  it("encodes strict ingredient lookup queries and limits", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        request_id: "lookup-test",
        query: "white rice",
        items: [],
        count: 0,
        total_available: 251,
        exact_match: null
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    await searchStrictIngredients("white rice", 5);

    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/v1/ingredients/search?q=white+rice&limit=5",
      expect.objectContaining({ method: "GET" })
    );
  });

  it("preserves the HTTP status when an error response has no body", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 502 }))
    );

    await expect(getDataSources()).rejects.toMatchObject({
      code: "api_error",
      status: 502
    });
  });

  it("distinguishes invalid JSON from a network availability error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("<html>not json</html>", { status: 200 }))
    );

    await expect(getDataSources()).rejects.toMatchObject({
      code: "invalid_response",
      status: 200
    });
  });

  it("reports aborted requests with a cancellation code", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((_url: string, init: RequestInit) => {
        return new Promise((_resolve, reject) => {
          init.signal?.addEventListener("abort", () => {
            reject(new DOMException("aborted", "AbortError"));
          });
        });
      })
    );

    const controller = new AbortController();
    const promise = getSystemStatus(controller.signal);
    controller.abort();

    await expect(promise).rejects.toMatchObject({
      code: "request_cancelled",
      status: 0
    });
  });
});
