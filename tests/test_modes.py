from __future__ import annotations

import json

import pytest

from recipe_appp.crew import CSVDataManager, RecipeAppCrew
from recipe_appp.datasets import IngredientDataset
from recipe_appp.storage import RecipeRepository

pytestmark = pytest.mark.integration


class FakeCrew:
    def __init__(self, result, captured):
        self.result = result
        self.captured = captured

    def kickoff(self, inputs):
        self.captured.update(inputs)
        return json.dumps(self.result)


@pytest.fixture
def mode_app(tmp_path):
    ingredient_file = tmp_path / "ingredients.json"
    ingredient_file.write_text(
        json.dumps(
            [
                {
                    "name": "Flour",
                    "nutritionValue": [
                        {"name": "Energy", "label": "NW-EN-302", "value": 100, "unit": "kcal"}
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    manager = CSVDataManager(IngredientDataset(tmp_path, ("ingredients.json",)))
    return RecipeAppCrew(
        csv_manager=manager,
        repository=RecipeRepository(tmp_path / "recipes.json"),
    )


def _approved_validation(mode, **overrides):
    result = {
        "is_valid": True,
        "proceed_to_generation": True,
        "validation_message": "Inputs approved for generation.",
        "validation_mode": mode,
        "suggested_cuisine": None,
        "fusion_type": None,
        "status": "validated",
        "dataset_validation": None,
    }
    result.update(overrides)
    return result


def _run_inputs(mode):
    return {
        "ingredients": ["Flour"],
        "cuisine": "WORLD",
        "validation_mode": mode,
        "meal_type": "DINNER",
        "servings": "2",
    }


def test_strict_unknown_ingredient_is_blocked_before_ai(mode_app, monkeypatch):
    monkeypatch.setattr(mode_app, "validation_crew", lambda: pytest.fail("AI must not be called"))

    result = mode_app.run_validation_only(
        {**_run_inputs("strict"), "ingredients": ["Unobtainium"]}
    )

    assert result["is_valid"] is False
    assert result["status"] == "dataset_validation_failure"


def test_fusion_relaxes_non_safety_validator_rejection(mode_app, monkeypatch):
    monkeypatch.setattr(
        mode_app,
        "validation_crew",
        lambda: FakeCrew(
            {
                "is_valid": False,
                "validation_message": "This is unusual and not a standard fusion pairing.",
                "suggested_cuisine": None,
                "fusion_type": None,
            },
            {},
        ),
    )

    result = mode_app.run_validation_only(_run_inputs("fusion"))

    assert result["is_valid"] is True
    assert result["proceed_to_generation"] is True
    assert result["status"] == "validated"
    assert result["validation_relaxed"] is True
    assert result["original_validation_status"] == "validation_failure"
    assert result["fusion_type"] == "model-selected fusion"


def test_fusion_keeps_safety_validator_rejection(mode_app, monkeypatch):
    monkeypatch.setattr(
        mode_app,
        "validation_crew",
        lambda: FakeCrew(
            {
                "is_valid": False,
                "validation_message": "Unsafe non-food chemical input.",
                "suggested_cuisine": None,
                "fusion_type": None,
            },
            {},
        ),
    )

    result = mode_app.run_validation_only(_run_inputs("fusion"))

    assert result["is_valid"] is False
    assert result["proceed_to_generation"] is False
    assert result["status"] == "validation_failure"
    assert "validation_relaxed" not in result


@pytest.mark.regression
def test_strict_generated_unknown_ingredient_does_not_fall_through_to_flexible_or_save(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory(
        ingredients=[
            {
                "text": "100 g unknown",
                "quantity": 100,
                "measure": "g",
                "food": "Unknown ingredient",
                "weight": 100,
            }
        ]
    )
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("strict"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(_run_inputs("strict"), persist=True)

    assert result["success"] is False
    assert result["status"] in {"output_contract_failure", "nutrition_policy_failure"}
    assert mode_app.repository.load() == []


def test_invalid_mode_is_rejected_instead_of_silently_becoming_strict(mode_app):
    result = mode_app.run_recipe_generation(_run_inputs("chaos"))

    assert result["success"] is False
    assert result["status"] == "input_validation_failure"
    assert result["validation_mode"] == "chaos"


@pytest.mark.parametrize("servings", [0, -1, "1/2", "NaN", "Infinity", None, [], {}])
def test_invalid_servings_fail_before_ai_without_hidden_fallback(mode_app, monkeypatch, servings):
    monkeypatch.setattr(mode_app, "validation_crew", lambda: pytest.fail("AI must not be called"))

    result = mode_app.run_validation_only({**_run_inputs("flexible"), "servings": servings})

    assert result["is_valid"] is False
    assert result["status"] == "input_validation_failure"


def test_strict_uses_dataset_nutrition_and_requested_mode(
    mode_app, recipe_factory, monkeypatch
):
    captured = {}
    recipe = recipe_factory()
    validation = _approved_validation(
        "strict",
        dataset_validation={
            "all_valid": True,
            "matched_ingredients": [{"name": "Flour"}],
            "invalid_ingredients": [],
        },
    )
    monkeypatch.setattr(mode_app, "run_validation_only", lambda _inputs: validation)
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, captured))

    result = mode_app.run_recipe_generation(_run_inputs("strict"), persist=False)

    assert result["success"] is True
    assert captured["validation_mode"] == "strict"
    assert captured["matched_ingredients_data"] == [{"name": "Flour"}]
    assert result["recipe_data"]["nutrients"][0]["source"] == "dataset_derived"
    assert result["nutrition_metadata"]["source"] == "dataset_derived"


def test_flexible_uses_suggested_cuisine_and_labels_ai_estimates(
    mode_app, recipe_factory, monkeypatch
):
    captured = {}
    validation = _approved_validation("flexible", suggested_cuisine="JAPANESE")
    monkeypatch.setattr(mode_app, "run_validation_only", lambda _inputs: validation)
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe_factory(), captured))

    result = mode_app.run_recipe_generation(_run_inputs("flexible"), persist=False)

    assert result["success"] is True
    assert captured["cuisine"] == "JAPANESE"
    assert result["suggested_cuisine"] == "JAPANESE"
    assert {item["source"] for item in result["recipe_data"]["nutrients"]} == {"ai_estimate"}


def test_fusion_uses_ai_estimate_when_dataset_match_is_incomplete(
    mode_app, recipe_factory, monkeypatch
):
    captured = {}
    recipe = recipe_factory(
        ingredients=[
            {"text": "100 g dragonfruit", "quantity": 100, "measure": "g", "food": "Dragonfruit", "weight": 100}
        ]
    )
    validation = _approved_validation("fusion", fusion_type="World Fusion")
    monkeypatch.setattr(mode_app, "run_validation_only", lambda _inputs: validation)
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, captured))

    result = mode_app.run_recipe_generation(_run_inputs("fusion"), persist=False)

    assert result["success"] is True
    assert captured["fusion_type"] == "World Fusion"
    assert result["nutrition_metadata"]["source"] == "ai_estimate"
    assert "datasetCandidate" in result["nutrition_metadata"]
    assert result["nutrition_metadata"]["nutrientProvenance"] == {
        "NW-EN-302": "ai_estimate"
    }
    assert result["nutrition_metadata"]["ingredientProvenance"][0]["source"] == "ai_estimate_required"


def test_fusion_uses_dataset_only_when_every_ingredient_matches(
    mode_app, recipe_factory, monkeypatch
):
    validation = _approved_validation("fusion", fusion_type="World Fusion")
    monkeypatch.setattr(mode_app, "run_validation_only", lambda _inputs: validation)
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe_factory(), {}))

    result = mode_app.run_recipe_generation(_run_inputs("fusion"), persist=False)

    assert result["success"] is True
    assert result["nutrition_metadata"]["source"] == "dataset_derived"
    assert {item["source"] for item in result["recipe_data"]["nutrients"]} == {"dataset_derived"}


def test_fusion_tracks_mixed_ingredient_provenance_without_double_counting_full_recipe_ai(
    mode_app, recipe_factory, monkeypatch
):
    recipe = recipe_factory(
        ingredients=[
            {"text": "100 g flour", "quantity": 100, "measure": "g", "food": "Flour", "weight": 100},
            {
                "text": "100 g dragonfruit",
                "quantity": 100,
                "measure": "g",
                "food": "Dragonfruit",
                "weight": 100,
            },
        ]
    )
    validation = _approved_validation("fusion", fusion_type="World Fusion")
    monkeypatch.setattr(mode_app, "run_validation_only", lambda _inputs: validation)
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(_run_inputs("fusion"), persist=False)
    metadata = result["nutrition_metadata"]

    assert result["success"] is True
    assert {item["source"] for item in metadata["ingredientProvenance"]} == {
        "dataset_derived",
        "ai_estimate_required",
    }
    assert {item["source"] for item in result["recipe_data"]["nutrients"]} == {"ai_estimate"}
    assert result["recipe_data"]["nutrients"][0]["quantity"] == 100
    assert metadata["strategy"] == "full_recipe_ai_estimate_with_partial_dataset_evidence"
    assert "double count" in metadata["mixingLimitation"]


def test_mode_specific_contexts_do_not_overlap(mode_app):
    strict = mode_app._prepare_csv_context("strict")
    flexible = mode_app._prepare_csv_context("flexible")
    fusion = mode_app._prepare_csv_context("fusion")

    assert "uses only unambiguous ingredient matches" in strict
    assert "may select the cuisine" in flexible
    assert "choose the fusion direction" in fusion
    assert "should not block generation in FUSION" in fusion
    assert "AI estimate" in flexible


def test_dietary_tag_checks_use_tokens_and_plant_alternative_exceptions(mode_app):
    manager = mode_app.csv_manager

    cleaned, warnings = manager.validate_dietary_tags(
        [
            {"food": "licorice", "text": "1 tsp licorice"},
            {"food": "almond flour", "text": "100 g almond flour"},
            {"food": "oat milk", "text": "200 ml oat milk"},
        ],
        ["KETO_FRIENDLY", "GLUTEN_FREE", "DAIRY_FREE"],
        [],
    )

    assert cleaned == ["KETO_FRIENDLY", "GLUTEN_FREE", "DAIRY_FREE"]
    assert warnings == []


def test_dietary_tag_checks_remove_clear_named_contradictions(mode_app):
    cleaned, warnings = mode_app.csv_manager.validate_dietary_tags(
        [
            {"food": "wheat flour", "text": "100 g wheat flour"},
            {"food": "cow milk", "text": "200 ml cow milk"},
        ],
        ["GLUTEN_FREE", "DAIRY_FREE"],
        [],
    )

    assert cleaned == []
    assert len(warnings) == 2
