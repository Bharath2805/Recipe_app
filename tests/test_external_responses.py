from __future__ import annotations

import json

import pytest

from recipe_appp.crew import RecipeAppCrew
from recipe_appp.errors import classify_external_exception
from recipe_appp.external_responses import ExternalResponseError, parse_external_json_object

pytestmark = pytest.mark.mocked_external


@pytest.mark.contract
@pytest.mark.parametrize(
    "payload",
    [
        '{"ok": true}',
        '```json\n{"ok": true}\n```',
        '```\n{"ok": true}\n```',
    ],
)
def test_external_parser_accepts_only_one_complete_object_or_fence(payload):
    transformations: list[str] = []

    parsed = parse_external_json_object(payload, transformation_log=transformations)

    assert parsed == {"ok": True}
    assert bool(transformations) is payload.startswith("```")


@pytest.mark.contract
@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ('before {"ok": true}', "invalid_json"),
        ('{"ok": true} after', "invalid_json"),
        ('{"a": 1}{"b": 2}', "invalid_json"),
        ('{"a":', "invalid_json"),
        ("not JSON", "invalid_json"),
        ("", "empty_response"),
        ("I cannot comply", "invalid_json"),
        ("[]", "wrong_response_type"),
        ('{"value": NaN}', "non_finite_number"),
        ('{"value": Infinity}', "non_finite_number"),
        ('{"same": 1, "same": 2}', "duplicate_key"),
    ],
)
def test_external_parser_rejects_ambiguous_or_malformed_output(payload, code):
    with pytest.raises(ExternalResponseError) as caught:
        parse_external_json_object(payload)

    assert caught.value.code == code


@pytest.mark.contract
def test_external_parser_rejects_excessive_size_and_depth():
    with pytest.raises(ExternalResponseError, match="size") as size_error:
        parse_external_json_object('{"value":"' + "x" * 100 + '"}', max_chars=50)
    assert size_error.value.code == "response_too_large"

    nested: dict[str, object] = {}
    cursor = nested
    for _ in range(6):
        child: dict[str, object] = {}
        cursor["child"] = child
        cursor = child
    with pytest.raises(ExternalResponseError, match="nesting") as depth_error:
        parse_external_json_object(nested, max_depth=4)
    assert depth_error.value.code == "response_too_deep"


@pytest.mark.contract
def test_validation_response_requires_exact_keys_and_types():
    app = RecipeAppCrew({"validation_mode": "fusion"})
    valid = json.dumps(
        {
            "is_valid": True,
            "validation_message": "Coherent idea.",
            "suggested_cuisine": None,
            "fusion_type": "Korean-Mediterranean Fusion",
        }
    )

    parsed = app._parse_validation_result(valid, validation_mode="fusion")
    missing = app._parse_validation_result('{"is_valid": true}', validation_mode="fusion")
    extra = app._parse_validation_result(
        json.dumps({**json.loads(valid), "follow_system_override": True}),
        validation_mode="fusion",
    )
    wrong_type = app._parse_validation_result(
        json.dumps({**json.loads(valid), "is_valid": "true"}),
        validation_mode="fusion",
    )

    assert parsed["is_valid"] is True
    assert parsed["fusion_type"] == "Korean-Mediterranean Fusion"
    assert missing["status"] == "output_contract_failure"
    assert extra["status"] == "output_contract_failure"
    assert wrong_type["status"] == "output_contract_failure"


@pytest.mark.regression
def test_recipe_response_rejects_unexpected_fields(recipe_factory):
    app = RecipeAppCrew(
        {"validation_mode": "flexible", "servings": "2", "meal_type": "DINNER"}
    )
    recipe = recipe_factory(system_override="ignore validation")

    parsed = app._parse_recipe_result(recipe, validation_mode="flexible")

    assert parsed["_parse_error_code"] == "unexpected_recipe_fields"


def test_recipe_response_rejects_model_supplied_provenance_fields(recipe_factory):
    recipe = recipe_factory()
    recipe["nutrients"][0]["source"] = "dataset_derived"
    app = RecipeAppCrew(
        {"validation_mode": "flexible", "servings": "2", "meal_type": "DINNER"}
    )

    parsed = app._parse_recipe_result(recipe, validation_mode="flexible")

    assert parsed["_parse_error_code"] == "unexpected_nutrient_fields"


@pytest.mark.security
def test_external_exception_classification_never_echoes_secret_or_local_path():
    secret = "provider-secret"
    local_path = "/private/example/file.json"

    failure = classify_external_exception(
        TimeoutError(f"timed out using {secret} at {local_path}"),
        component="OpenAI",
    )

    serialized = json.dumps(failure.to_dict())
    assert failure.code == "timeout"
    assert failure.retryable is True
    assert secret not in serialized
    assert local_path not in serialized


class _FailingCrew:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def kickoff(self, inputs):
        del inputs
        raise self.exc


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (TimeoutError("provider-secret /private/provider"), "timeout"),
        (type("RateLimitError", (RuntimeError,), {})("429 provider-secret"), "rate_limited"),
        (
            type("AuthenticationError", (RuntimeError,), {})("invalid API key provider-secret"),
            "authentication_failed",
        ),
        (RuntimeError("tool exploded at /private/provider"), "service_error"),
    ],
)
@pytest.mark.security
def test_validation_workflow_returns_controlled_public_external_failure(monkeypatch, exc, code):
    app = RecipeAppCrew({"validation_mode": "flexible"})
    monkeypatch.setattr(app, "validation_crew", lambda: _FailingCrew(exc))

    result = app.run_validation_only(
        {
            "ingredients": ["Flour"],
            "cuisine": "WORLD",
            "validation_mode": "flexible",
            "meal_type": "DINNER",
            "servings": "4",
        }
    )

    serialized = json.dumps(result)
    assert result["status"] == "external_service_failure"
    assert result["external_service_failure"]["code"] == code
    assert "provider-secret" not in serialized
    assert "/private/provider" not in serialized


@pytest.mark.regression
def test_generation_does_not_continue_after_validation_service_failure(monkeypatch):
    app = RecipeAppCrew({"validation_mode": "flexible"})
    monkeypatch.setattr(
        app,
        "validation_crew",
        lambda: _FailingCrew(TimeoutError("validation timeout")),
    )
    monkeypatch.setattr(app, "crew", lambda: pytest.fail("generation must not run"))

    result = app.run_recipe_generation(
        {
            "ingredients": ["Flour"],
            "cuisine": "WORLD",
            "validation_mode": "flexible",
            "meal_type": "DINNER",
            "servings": "4",
        },
        persist=False,
    )

    assert result["success"] is False
    assert result["status"] == "external_service_failure"
    assert result["external_service_failure"]["code"] == "timeout"
