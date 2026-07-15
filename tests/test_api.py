from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

import recipe_appp.api as api_module
from recipe_appp.api import app, create_app
from recipe_appp.service import RecipeServiceResponse, StorageResult


def _client(monkeypatch) -> TestClient:
    monkeypatch.setenv("RECIPE_APPP_MOCK_BACKEND", "1")
    return TestClient(app)


def _provider_client(monkeypatch) -> TestClient:
    monkeypatch.delenv("RECIPE_APPP_MOCK_BACKEND", raising=False)
    monkeypatch.setenv("RECIPE_APPP_MOCK_PROVIDER", "1")
    return TestClient(app)


def _recipe_payload(**overrides):
    payload = {
        "ingredients": ["apple"],
        "mode": "strict",
        "cuisine": "WORLD",
        "meal_type": "DINNER",
        "servings": "4",
        "configuration": {"persist": False},
    }
    payload.update(overrides)
    return payload


def _wait_for_job(client: TestClient, job_id: str) -> dict:
    deadline = time.time() + 10
    while time.time() < deadline:
        snapshot = client.get(f"/api/v1/jobs/{job_id}").json()
        if snapshot["status"] in {"succeeded", "failed"}:
            return snapshot
        time.sleep(0.05)
    raise AssertionError("generation job did not complete")


def test_health_and_status_do_not_expose_local_paths(monkeypatch):
    client = _client(monkeypatch)

    health = client.get("/api/health")
    status = client.get("/api/v1/system/status")

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert status.status_code == 200
    serialized = status.text
    assert "/private/" not in serialized
    assert "mock_backend_enabled" in serialized


def test_data_sources_report_reviewed_mapping_counts(monkeypatch):
    client = _client(monkeypatch)

    response = client.get("/api/v1/data-sources")
    payload = response.json()

    assert response.status_code == 200
    assert payload["mapping_counts"]["verified_exact"] == 2
    assert payload["mapping_counts"]["local_exact"] == 248
    assert payload["mapping_counts"]["ambiguous"] == 2
    assert payload["nutrient_mapping_count"] == 7
    assert payload["strict_ingredient_count"] == 251
    assert {source["name"] for source in payload["sources"]} == {
        "FoodData Central",
        "Local nutrition dataset",
    }


def test_strict_ingredient_lookup_returns_reviewed_and_local_choices(monkeypatch):
    client = _client(monkeypatch)

    rice = client.get("/api/v1/ingredients/search", params={"q": "rice"})
    exact = client.get(
        "/api/v1/ingredients/search",
        params={"q": "cooked white rice"},
    )
    local = client.get("/api/v1/ingredients/search", params={"q": "Sugar"})
    ambiguous = client.get("/api/v1/ingredients/search", params={"q": "milk"})
    invalid_source = client.get(
        "/api/v1/ingredients/search",
        params={"q": "Rolled oats"},
    )
    missing = client.get("/api/v1/ingredients/search", params={"q": "unobtainium"})

    assert rice.status_code == 200
    assert "White rice, cooked" in [item["name"] for item in rice.json()["items"]]
    assert rice.json()["exact_match"] is None
    assert exact.json()["exact_match"]["name"] == "White rice, cooked"
    assert exact.json()["exact_match"]["mapping_status"] == "verified_exact"
    assert local.json()["exact_match"]["name"] == "Sugar"
    assert local.json()["exact_match"]["mapping_status"] == "local_exact"
    assert local.json()["total_available"] == 251
    assert ambiguous.json()["items"]
    assert ambiguous.json()["exact_match"] is None
    assert invalid_source.json()["items"] == []
    assert invalid_source.json()["exact_match"] is None
    assert missing.json()["items"] == []
    assert missing.json()["exact_match"] is None


def test_strict_ingredient_lookup_excludes_raw_candidate_errors_and_modifier_guesses(
    monkeypatch,
):
    client = _client(monkeypatch)

    raw_source_error = client.get(
        "/api/v1/ingredients/search",
        params={"q": "Rabbit"},
    ).json()
    modifier_guess = client.get(
        "/api/v1/ingredients/search",
        params={"q": "raw Sugar"},
    ).json()

    assert raw_source_error["exact_match"] is None
    assert all(item["name"] != "Rabbit" for item in raw_source_error["items"])
    assert modifier_guess["exact_match"] is None


def test_strict_ingredient_lookup_can_browse_and_bounds_parameters(monkeypatch):
    client = _client(monkeypatch)

    browse = client.get("/api/v1/ingredients/search", params={"limit": 2})
    invalid_limit = client.get("/api/v1/ingredients/search", params={"limit": 26})

    assert browse.status_code == 200
    assert browse.json()["count"] == 2
    assert {item["mapping_status"] for item in browse.json()["items"]} <= {
        "verified_exact",
        "verified_alias",
        "local_exact",
    }
    assert invalid_limit.status_code == 422


def test_local_provider_status_is_ready_without_full_backend_mock(monkeypatch):
    client = _provider_client(monkeypatch)

    response = client.get("/api/v1/system/status")
    payload = response.json()

    assert response.status_code == 200
    assert payload["status"] == "ready"
    assert payload["mock_backend_enabled"] is False
    assert payload["mock_provider_enabled"] is True


def test_production_runtime_rejects_local_provider_flags(monkeypatch):
    monkeypatch.setenv("RECIPE_APPP_ENV", "production")
    monkeypatch.setenv("RECIPE_APPP_MOCK_PROVIDER", "1")

    with pytest.raises(RuntimeError, match="Production runtime cannot start"):
        create_app()


def test_production_runtime_starts_without_local_provider_flags(monkeypatch):
    monkeypatch.setenv("RECIPE_APPP_ENV", "production")
    monkeypatch.delenv("RECIPE_APPP_MOCK_PROVIDER", raising=False)
    monkeypatch.delenv("RECIPE_APPP_MOCK_BACKEND", raising=False)

    client = TestClient(create_app())

    assert client.get("/api/health").status_code == 200


def test_validate_strict_rejects_unknown_without_ai_fallback(monkeypatch):
    client = _client(monkeypatch)

    response = client.post(
        "/api/v1/recipes/validate",
        json={
            "ingredients": ["unknown ingredient"],
            "mode": "strict",
            "cuisine": "WORLD",
            "meal_type": "DINNER",
            "servings": "4",
            "configuration": {"persist": False},
        },
    )
    payload = response.json()["response"]

    assert response.status_code == 200
    assert payload["is_valid"] is False
    assert payload["status"] == "dataset_validation_failure"


def test_local_provider_strict_rejects_ambiguous_dataset_match_before_provider(monkeypatch):
    client = _provider_client(monkeypatch)

    response = client.post(
        "/api/v1/recipes/validate",
        json=_recipe_payload(ingredients=["rice"]),
    )
    payload = response.json()["response"]

    assert response.status_code == 200
    assert payload["is_valid"] is False
    assert payload["status"] == "dataset_validation_failure"
    assert payload["details"]["dataset_validation"]["ambiguous_ingredients"]


def test_local_provider_strict_rejects_source_invalid_record_before_generation(monkeypatch):
    client = _provider_client(monkeypatch)

    response = client.post(
        "/api/v1/recipes/validate",
        json=_recipe_payload(ingredients=["Rolled oats"]),
    )
    payload = response.json()["response"]

    assert response.status_code == 200
    assert payload["is_valid"] is False
    assert payload["status"] == "dataset_validation_failure"
    assert "nutrition source validation" in payload["message"]


def test_local_provider_fusion_allows_ambiguous_match_as_estimate(monkeypatch):
    client = _provider_client(monkeypatch)

    validation = client.post(
        "/api/v1/recipes/validate",
        json=_recipe_payload(mode="fusion", ingredients=["rice"]),
    )
    validation_payload = validation.json()["response"]

    assert validation.status_code == 200
    assert validation_payload["is_valid"] is True
    assert validation_payload["status"] == "validated"
    assert validation_payload["details"]["dataset_validation"]["ambiguous_ingredients"]

    generation = client.post(
        "/api/v1/recipes/generate",
        json=_recipe_payload(mode="fusion", ingredients=["rice"]),
    )
    assert generation.status_code == 202
    snapshot = _wait_for_job(client, generation.json()["job_id"])
    result = snapshot["result"]

    assert snapshot["status"] == "succeeded"
    assert result["nutrition_complete"] is False
    assert result["nutrition_provenance"]["source"] == "ai_estimate"
    assert {issue["code"] for issue in result["nutrition_provenance"]["issues"]} >= {
        "fusion_estimate_required",
        "fusion_partial_dataset_estimate",
    }


def test_local_provider_fusion_rejects_duplicate_verified_identity(monkeypatch):
    client = _provider_client(monkeypatch)

    response = client.post(
        "/api/v1/recipes/validate",
        json=_recipe_payload(
            mode="fusion",
            ingredients=["apple", "fuji apple"],
        ),
    )
    payload = response.json()["response"]

    assert response.status_code == 200
    assert payload["is_valid"] is False
    assert payload["status"] == "input_validation_failure"
    assert "fuji apple duplicates apple" in payload["message"]


def test_local_provider_fusion_uses_dataset_only_for_verified_request_mass(monkeypatch):
    client = _provider_client(monkeypatch)

    generation = client.post(
        "/api/v1/recipes/generate",
        json=_recipe_payload(
            mode="fusion",
            ingredients=["apple"],
            ingredient_amounts=["100 g"],
        ),
    )
    snapshot = _wait_for_job(client, generation.json()["job_id"])
    result = snapshot["result"]

    assert snapshot["status"] == "succeeded"
    assert result["nutrition_complete"] is True
    assert result["nutrition_provenance"]["source"] == "dataset_derived"
    assert result["nutrition_provenance"]["strategy"] == ("request_verified_dataset_aggregation")


def test_local_provider_fusion_known_food_without_amount_is_estimate(monkeypatch):
    client = _provider_client(monkeypatch)

    generation = client.post(
        "/api/v1/recipes/generate",
        json=_recipe_payload(mode="fusion", ingredients=["apple"]),
    )
    snapshot = _wait_for_job(client, generation.json()["job_id"])
    result = snapshot["result"]

    assert snapshot["status"] == "succeeded"
    assert result["nutrition_complete"] is False
    assert result["nutrition_provenance"]["source"] == "ai_estimate"
    assert "request_amount_missing" in result["nutrition_provenance"]["estimateReasons"]


def test_local_provider_fusion_source_invalid_food_is_estimate(monkeypatch):
    client = _provider_client(monkeypatch)

    generation = client.post(
        "/api/v1/recipes/generate",
        json=_recipe_payload(
            mode="fusion",
            ingredients=["Rolled oats"],
            ingredient_amounts=["100 g"],
        ),
    )
    snapshot = _wait_for_job(client, generation.json()["job_id"])
    result = snapshot["result"]

    assert snapshot["status"] == "succeeded"
    assert result["nutrition_complete"] is False
    assert result["nutrition_provenance"]["source"] == "ai_estimate"
    assert (
        "request_identity_source_ineligible" in (result["nutrition_provenance"]["estimateReasons"])
    )


def test_generation_job_completes_with_request_id_and_provenance(monkeypatch):
    client = _client(monkeypatch)

    response = client.post(
        "/api/v1/recipes/generate",
        headers={"x-request-id": "test-request"},
        json={
            "ingredients": ["apple"],
            "mode": "strict",
            "cuisine": "WORLD",
            "meal_type": "DINNER",
            "servings": "4",
            "configuration": {"persist": False},
        },
    )
    assert response.status_code == 202
    job = response.json()
    assert job["request_id"] == "test-request"

    deadline = time.time() + 5
    while time.time() < deadline:
        snapshot = client.get(f"/api/v1/jobs/{job['job_id']}").json()
        if snapshot["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.05)
    else:  # pragma: no cover - defensive timeout for a hung executor
        raise AssertionError("generation job did not complete")

    assert snapshot["status"] == "succeeded"
    assert snapshot["stage"] == "completed"
    assert snapshot["result"]["nutrition_provenance"]["source"] == "dataset_derived"
    assert snapshot["result"]["storage_result"]["saved"] is False


def test_generation_job_calls_generate_without_a_duplicate_validation_pass(monkeypatch):
    calls = {"generate": 0}

    class GenerateOnlyBackend:
        def validate(self, _request):
            raise AssertionError("generation jobs must not call the standalone validation endpoint")

        def generate(self, request):
            calls["generate"] += 1
            return RecipeServiceResponse(
                status="workflow_failure",
                mode=request.mode,
                storage_result=StorageResult(attempted=False, saved=False),
            )

    monkeypatch.setattr(api_module, "_backend", lambda: GenerateOnlyBackend())
    client = TestClient(app)

    response = client.post("/api/v1/recipes/generate", json=_recipe_payload())
    snapshot = _wait_for_job(client, response.json()["job_id"])

    assert snapshot["status"] == "failed"
    assert calls == {"generate": 1}


def test_local_provider_generation_uses_real_dataset_nutrition(monkeypatch):
    client = _provider_client(monkeypatch)

    response = client.post(
        "/api/v1/recipes/generate",
        json=_recipe_payload(
            ingredients=["apple", "cooked white rice"],
            ingredient_amounts=["100 g", "200 g"],
        ),
    )
    assert response.status_code == 202
    snapshot = _wait_for_job(client, response.json()["job_id"])
    result = snapshot["result"]

    assert snapshot["status"] == "succeeded"
    assert result["recipe"]["title"] == "Validated Provenance Bowl"
    assert result["nutrition_provenance"]["source"] == "dataset_derived"
    assert result["nutrition_complete"] is True
    assert {item["source"] for item in result["nutrition"]} == {"dataset_derived"}
    assert [item["weight"] for item in result["recipe"]["ingredients"]] == [100, 200]


@pytest.mark.parametrize(
    "overrides",
    [
        {"ingredient_amounts": ["100 g", "200 g"]},
        {"ingredient_amounts": ["0 g"]},
        {"ingredient_amounts": ["1 cup"]},
    ],
)
def test_strict_request_rejects_misaligned_or_non_mass_amounts(monkeypatch, overrides):
    client = _provider_client(monkeypatch)

    response = client.post(
        "/api/v1/recipes/validate",
        json=_recipe_payload(**overrides),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_error"


@pytest.mark.parametrize("amount", ["0 g", "-1 g", "many cups", "1000001 cup"])
def test_fusion_request_rejects_invalid_supplied_amount(monkeypatch, amount):
    client = _provider_client(monkeypatch)

    response = client.post(
        "/api/v1/recipes/validate",
        json=_recipe_payload(
            mode="fusion",
            ingredient_amounts=[amount],
        ),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_error"


@pytest.mark.parametrize(
    ("failure_mode", "expected_code"),
    [
        ("provider_timeout", "provider_timeout"),
        ("provider_refusal", "provider_refusal"),
        ("invalid_provider_json", "invalid_provider_json"),
        ("rate_limit", "rate_limited"),
    ],
)
def test_local_provider_failure_is_classified_without_fake_success(
    monkeypatch,
    failure_mode,
    expected_code,
):
    client = _provider_client(monkeypatch)
    monkeypatch.setenv("RECIPE_APPP_MOCK_FAILURE", failure_mode)

    response = client.post(
        "/api/v1/recipes/generate",
        json=_recipe_payload(mode="flexible", ingredients=["dragonfruit"]),
    )
    assert response.status_code == 202
    snapshot = _wait_for_job(client, response.json()["job_id"])
    result = snapshot["result"]

    assert snapshot["status"] == "failed"
    assert result["recipe"] is None
    assert result["external_service_failures"][0]["code"] == expected_code
    assert result["storage_result"]["saved"] is False


def test_api_returns_structured_validation_and_payload_errors(monkeypatch):
    client = _client(monkeypatch)

    validation = client.post("/api/v1/recipes/validate", json={"ingredients": []})
    non_finite = client.post(
        "/api/v1/recipes/validate",
        json={
            "ingredients": [{"name": "apple", "quantity": "NaN", "unit": "g"}],
            "servings": "Infinity",
            "mode": "STRICT",
        },
    )
    too_large = client.post(
        "/api/v1/recipes/validate",
        headers={"content-length": str(129 * 1024)},
        content=b"{}",
    )

    assert validation.status_code == 422
    assert validation.json()["error"]["code"] == "request_validation_error"
    assert non_finite.status_code == 422
    assert non_finite.json()["error"]["code"] == "request_validation_error"
    assert too_large.status_code == 413
    assert too_large.json()["error"]["code"] == "payload_too_large"


def test_saved_recipe_missing_id_is_structured_404(monkeypatch):
    client = _client(monkeypatch)

    response = client.get("/api/v1/recipes/999999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "recipe_not_found"
