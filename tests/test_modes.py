from __future__ import annotations

import json

import pytest

from recipe_appp.crew import CSVDataManager, RecipeAppCrew, _strip_dietary_negations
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
                },
                {
                    "name": "Sugar",
                    "nutritionValue": [
                        {"name": "Energy", "label": "NW-EN-302", "value": 400, "unit": "kcal"}
                    ],
                },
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

    result = mode_app.run_validation_only({**_run_inputs("strict"), "ingredients": ["Unobtainium"]})

    assert result["is_valid"] is False
    assert result["status"] == "dataset_validation_failure"


def test_strict_source_nutrition_error_is_blocked_before_ai(tmp_path, monkeypatch):
    ingredient_file = tmp_path / "ingredients.json"
    ingredient_file.write_text(
        json.dumps(
            [
                {
                    "name": "Rolled oats",
                    "nutritionValue": [
                        {
                            "name": "Energy",
                            "label": "NW-EN-101",
                            "value": 1533,
                            "unit": "kcal",
                        },
                        {
                            "name": "Protein",
                            "label": "NW-PROT-101",
                            "value": 13.2,
                            "unit": "g",
                        },
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    app = RecipeAppCrew(
        csv_manager=CSVDataManager(IngredientDataset(tmp_path, ("ingredients.json",))),
        repository=RecipeRepository(tmp_path / "recipes.json"),
    )
    monkeypatch.setattr(app, "validation_crew", lambda: pytest.fail("AI must not be called"))

    result = app.run_validation_only({**_run_inputs("strict"), "ingredients": ["Rolled oats"]})

    assert result["is_valid"] is False
    assert result["status"] == "dataset_validation_failure"
    assert result["validation_message"] == (
        "STRICT nutrition source validation failed for: Rolled oats"
    )
    nutrition_issues = result["dataset_validation"]["nutrition_issues"]
    assert nutrition_issues[0]["issues"][0]["code"] == "source_outlier"


def test_strict_duplicate_aliases_for_one_food_are_blocked_before_ai(monkeypatch):
    app = RecipeAppCrew()
    monkeypatch.setattr(app, "validation_crew", lambda: pytest.fail("AI must not be called"))

    result = app.run_validation_only(
        {
            **_run_inputs("strict"),
            "ingredients": ["apple", "fuji apple"],
        }
    )

    assert result["is_valid"] is False
    duplicates = result["dataset_validation"]["duplicate_mapped_ingredients"]
    assert duplicates == [
        {
            "input": "fuji apple",
            "duplicatesInput": "apple",
            "matchedName": "Apple, raw with skin",
        }
    ]


def test_fusion_duplicate_aliases_for_one_food_are_blocked_before_ai(monkeypatch):
    app = RecipeAppCrew()
    monkeypatch.setattr(app, "validation_crew", lambda: pytest.fail("AI must not be called"))

    result = app.run_validation_only(
        {
            **_run_inputs("fusion"),
            "ingredients": ["apple", "fuji apple"],
        }
    )

    assert result["is_valid"] is False
    assert result["status"] == "input_validation_failure"
    assert "fuji apple duplicates apple" in result["validation_message"]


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
    assert result["fusion_type"] == "Open cross-cuisine fusion"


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


@pytest.mark.parametrize(
    "message",
    [
        "This request cannot be approved.",
        "The recipe conflicts with the requested dietary preference.",
        "The ingredients conflict with the user's allergy.",
    ],
)
def test_fusion_only_relaxes_explicit_culinary_rejections(
    mode_app,
    monkeypatch,
    message,
):
    monkeypatch.setattr(
        mode_app,
        "validation_crew",
        lambda: FakeCrew(
            {
                "is_valid": False,
                "validation_message": message,
                "suggested_cuisine": None,
                "fusion_type": None,
            },
            {},
        ),
    )

    result = mode_app.run_validation_only(_run_inputs("fusion"))

    assert result["is_valid"] is False
    assert result["proceed_to_generation"] is False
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
    assert result["status"] == "nutrition_policy_failure"
    assert any(
        issue["code"] == "strict_unapproved_generated_ingredient"
        for issue in result["nutrition_metadata"]["issues"]
    )
    assert mode_app.repository.load() == []


@pytest.mark.regression
def test_strict_canonicalizes_bounded_formatter_food_shortening(
    tmp_path,
    recipe_factory,
    monkeypatch,
):
    app = RecipeAppCrew(repository=RecipeRepository(tmp_path / "recipes.json"))
    canonical = "Chicken breast, raw, skinless and boneless"
    recipe = recipe_factory(
        cookingMethod=["POACHING"],
        ingredients=[
            {
                "text": canonical,
                "quantity": 200,
                "measure": "g",
                "food": "Chicken breast",
                "weight": 200,
            }
        ],
    )
    monkeypatch.setattr(
        app,
        "run_validation_only",
        lambda _inputs: _approved_validation("strict"),
    )
    monkeypatch.setattr(app, "crew", lambda: FakeCrew(recipe, {}))

    result = app.run_recipe_generation(
        {
            **_run_inputs("strict"),
            "ingredients": [canonical],
            "ingredient_amounts": ["200 g"],
        },
        persist=False,
    )

    assert result["success"] is True
    assert result["recipe_data"]["ingredients"][0]["food"] == canonical
    assert result["recipe_data"]["cookingMethod"] == ["POACHED"]
    assert {
        "field": "ingredients.0.food",
        "action": "canonicalized to validated STRICT ingredient",
    } in result["recipe_data"]["normalizationMetadata"]["transformations"]
    assert {
        "field": "cookingMethod",
        "action": "normalized approved enum token spelling",
    } in result["recipe_data"]["normalizationMetadata"]["transformations"]


@pytest.mark.regression
def test_unknown_cooking_method_is_not_normalized_into_an_approved_token(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory(cookingMethod=["MAGIC_COOKING"])
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("strict"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(_run_inputs("strict"), persist=False)

    assert result["success"] is False
    assert result["status"] == "output_contract_failure"
    assert any("cookingMethod" in error for error in result["contract_errors"])


@pytest.mark.regression
def test_strict_rejects_duplicate_generated_rows_for_one_selected_food(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory()
    recipe["ingredients"] = [
        {
            "text": "100 g flour",
            "quantity": 100,
            "measure": "g",
            "food": "Flour",
            "weight": 100,
        },
        {
            "text": "100 g flour",
            "quantity": 100,
            "measure": "g",
            "food": "Flour",
            "weight": 100,
        },
    ]
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("strict"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("strict"), "ingredient_amounts": ["200 g"]},
        persist=False,
    )

    assert result["success"] is False
    assert result["status"] == "nutrition_policy_failure"
    assert any(
        issue["code"] == "strict_duplicate_generated_ingredient"
        for issue in result["nutrition_metadata"]["issues"]
    )


@pytest.mark.regression
def test_strict_generated_known_but_unselected_ingredient_is_rejected(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory(
        ingredients=[
            {
                "text": "200 g flour",
                "quantity": 200,
                "measure": "g",
                "food": "Flour",
                "weight": 200,
            },
            {
                "text": "10 g sugar",
                "quantity": 10,
                "measure": "g",
                "food": "Sugar",
                "weight": 10,
            },
        ]
    )
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("strict"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(_run_inputs("strict"), persist=False)

    assert result["success"] is False
    assert result["status"] == "nutrition_policy_failure"
    assert any(
        issue["code"] == "strict_unapproved_generated_ingredient"
        for issue in result["nutrition_metadata"]["issues"]
    )


@pytest.mark.regression
def test_strict_generated_recipe_must_include_every_selected_ingredient(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("strict"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe_factory(), {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("strict"), "ingredients": ["Flour", "Sugar"]},
        persist=False,
    )

    assert result["success"] is False
    assert result["status"] == "nutrition_policy_failure"
    assert any(
        issue["code"] == "strict_missing_requested_ingredient"
        for issue in result["nutrition_metadata"]["issues"]
    )


@pytest.mark.regression
def test_strict_generated_recipe_preserves_requested_gram_amounts(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("strict"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe_factory(), {}))

    rejected = mode_app.run_recipe_generation(
        {**_run_inputs("strict"), "ingredient_amounts": ["100 g"]},
        persist=False,
    )
    accepted = mode_app.run_recipe_generation(
        {**_run_inputs("strict"), "ingredient_amounts": ["200 g"]},
        persist=False,
    )

    assert rejected["success"] is False
    assert any(
        issue["code"] == "strict_requested_weight_mismatch"
        for issue in rejected["nutrition_metadata"]["issues"]
    )
    assert accepted["success"] is True


@pytest.mark.regression
def test_strict_generated_recipe_rejects_zero_quantity_even_with_a_weight(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory()
    recipe["ingredients"][0]["quantity"] = 0
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("strict"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(_run_inputs("strict"), persist=False)

    assert result["success"] is False
    assert any(
        issue["code"] == "strict_non_positive_quantity"
        for issue in result["nutrition_metadata"]["issues"]
    )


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


@pytest.mark.parametrize("amount", ["0 g", "-1 g", "many cups", "1000001 cup"])
def test_invalid_fusion_amount_fails_before_ai(mode_app, monkeypatch, amount):
    monkeypatch.setattr(mode_app, "validation_crew", lambda: pytest.fail("AI must not be called"))

    result = mode_app.run_validation_only({**_run_inputs("fusion"), "ingredient_amounts": [amount]})

    assert result["is_valid"] is False
    assert result["status"] == "input_validation_failure"
    assert "FUSION ingredient amounts" in result["validation_message"]


def test_strict_uses_dataset_nutrition_and_requested_mode(mode_app, recipe_factory, monkeypatch):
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
    assert "Cooking yield" in result["nutrition_metadata"]["calculationLimitations"][0]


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
            {
                "text": "100 g dragonfruit",
                "quantity": 100,
                "measure": "g",
                "food": "Dragonfruit",
                "weight": 100,
            }
        ]
    )
    validation = _approved_validation("fusion", fusion_type="World Fusion")
    monkeypatch.setattr(mode_app, "run_validation_only", lambda _inputs: validation)
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, captured))

    result = mode_app.run_recipe_generation(
        {
            **_run_inputs("fusion"),
            "ingredients": ["Dragonfruit"],
            "ingredient_amounts": ["100 g"],
        },
        persist=False,
    )

    assert result["success"] is True
    assert captured["fusion_type"] == "World Fusion"
    assert result["nutrition_metadata"]["source"] == "ai_estimate"
    assert "datasetCandidate" in result["nutrition_metadata"]
    assert result["nutrition_metadata"]["nutrientProvenance"] == {"NW-EN-302": "ai_estimate"}
    # Whole-recipe estimate: the ingredient's nutritional source matches the
    # nutrients (ai_estimate), while its unverified request status is preserved.
    provenance_entry = result["nutrition_metadata"]["ingredientProvenance"][0]
    assert provenance_entry["source"] == "ai_estimate"
    assert provenance_entry["requestVerified"] is False
    assert result["nutrition_metadata"]["complete"] is False


def test_fusion_uses_dataset_only_when_every_ingredient_matches(
    mode_app, recipe_factory, monkeypatch
):
    validation = _approved_validation("fusion", fusion_type="World Fusion")
    monkeypatch.setattr(mode_app, "run_validation_only", lambda _inputs: validation)
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe_factory(), {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("fusion"), "ingredient_amounts": ["200 g"]},
        persist=False,
    )

    assert result["success"] is True
    assert result["nutrition_metadata"]["source"] == "dataset_derived"
    assert {item["source"] for item in result["recipe_data"]["nutrients"]} == {"dataset_derived"}
    # Ingredient-level provenance is consistent with the emitted dataset nutrients.
    provenance = result["nutrition_metadata"]["ingredientProvenance"]
    assert provenance and {item["source"] for item in provenance} == {"dataset_derived"}
    assert all(item["requestVerified"] is True for item in provenance)


def test_fusion_tracks_mixed_ingredient_provenance_without_double_counting_full_recipe_ai(
    mode_app, recipe_factory, monkeypatch
):
    recipe = recipe_factory(
        ingredients=[
            {
                "text": "100 g flour",
                "quantity": 100,
                "measure": "g",
                "food": "Flour",
                "weight": 100,
            },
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

    result = mode_app.run_recipe_generation(
        {
            **_run_inputs("fusion"),
            "ingredients": ["Flour", "Dragonfruit"],
            "ingredient_amounts": ["100 g", "100 g"],
        },
        persist=False,
    )
    metadata = result["nutrition_metadata"]

    assert result["success"] is True
    # Whole-recipe estimate: every ingredient's nutritional source matches the
    # emitted nutrients (ai_estimate) instead of contradicting them...
    assert {item["source"] for item in metadata["ingredientProvenance"]} == {"ai_estimate"}
    # ...while the mixed request/dataset-match provenance is still tracked per item.
    assert {item["requestVerified"] for item in metadata["ingredientProvenance"]} == {
        True,
        False,
    }
    assert {item["source"] for item in result["recipe_data"]["nutrients"]} == {"ai_estimate"}
    assert result["recipe_data"]["nutrients"][0]["quantity"] == 100
    assert metadata["strategy"] == "full_recipe_ai_estimate_with_request_evidence"
    assert "double count" in metadata["mixingLimitation"]


@pytest.mark.regression
def test_fusion_does_not_silently_narrow_an_ambiguous_request(
    tmp_path,
    recipe_factory,
    monkeypatch,
):
    app = RecipeAppCrew(repository=RecipeRepository(tmp_path / "recipes.json"))
    recipe = recipe_factory(
        ingredients=[
            {
                "text": "100 g cooked white rice",
                "quantity": 100,
                "measure": "g",
                "food": "White rice, cooked",
                "weight": 100,
            }
        ]
    )
    monkeypatch.setattr(
        app,
        "run_validation_only",
        lambda _inputs: _approved_validation("fusion", fusion_type="World Fusion"),
    )
    monkeypatch.setattr(app, "crew", lambda: FakeCrew(recipe, {}))

    result = app.run_recipe_generation(
        {
            **_run_inputs("fusion"),
            "ingredients": ["rice"],
            "ingredient_amounts": ["100 g"],
        },
        persist=False,
    )

    assert result["success"] is False
    assert result["status"] == "fusion_input_consistency_failure"
    assert any("omitted requested ingredient 'rice'" in item for item in result["contract_errors"])


@pytest.mark.regression
def test_fusion_rejects_changed_requested_mass(mode_app, recipe_factory, monkeypatch):
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("fusion", fusion_type="World Fusion"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe_factory(), {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("fusion"), "ingredient_amounts": ["100 g"]},
        persist=False,
    )

    assert result["success"] is False
    assert result["status"] == "fusion_input_consistency_failure"
    assert any("changed 'Flour' from 100 g" in item for item in result["contract_errors"])


@pytest.mark.regression
def test_fusion_rejects_displayed_amount_that_conflicts_with_verified_mass(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory()
    recipe["ingredients"][0].update({"quantity": 1, "measure": "cup", "weight": 100})
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("fusion", fusion_type="World Fusion"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("fusion"), "ingredient_amounts": ["100 g"]},
        persist=False,
    )

    assert result["success"] is False
    assert result["status"] == "fusion_input_consistency_failure"
    assert any("changed the displayed amount" in item for item in result["contract_errors"])


@pytest.mark.regression
def test_fusion_rejects_unsafe_generated_addition(mode_app, recipe_factory, monkeypatch):
    recipe = recipe_factory(
        ingredients=[
            {
                "text": "100 g flour",
                "quantity": 100,
                "measure": "g",
                "food": "Flour",
                "weight": 100,
            },
            {
                "text": "1 g bleach",
                "quantity": 1,
                "measure": "g",
                "food": "Bleach",
                "weight": 1,
            },
        ]
    )
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("fusion", fusion_type="World Fusion"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("fusion"), "ingredient_amounts": ["100 g"]},
        persist=False,
    )

    assert result["success"] is False
    assert result["status"] == "fusion_input_consistency_failure"
    assert any("unsafe ingredient text" in item for item in result["contract_errors"])


@pytest.mark.regression
def test_fusion_rejects_disclosed_additions_missing_from_ingredient_array(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory(
        preparationDesc=("Cook the flour with onion and garlic, then season and serve."),
        otherInfo=(
            "Nutritional analysis includes estimates due to additional ingredients "
            "not originally requested."
        ),
    )
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("fusion", fusion_type="World Fusion"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("fusion"), "ingredient_amounts": ["200 g"]},
        persist=False,
    )

    assert result["success"] is False
    assert result["status"] == "fusion_input_consistency_failure"
    assert any("missing from the ingredient array" in item for item in result["contract_errors"])


def test_fusion_never_upgrades_formatter_estimate_disclosure_to_dataset_verified(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory(otherInfo="Nutrition is an AI estimate and is not dataset verified.")
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("fusion", fusion_type="World Fusion"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("fusion"), "ingredient_amounts": ["200 g"]},
        persist=False,
    )

    assert result["success"] is True
    assert result["partial"] is True
    assert result["nutrition_metadata"]["source"] == "ai_estimate"
    assert "generated_output_declares_estimate" in (result["nutrition_metadata"]["estimateReasons"])


def test_fusion_added_ingredient_forces_one_whole_recipe_estimate(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory(
        ingredients=[
            {
                "text": "100 g flour",
                "quantity": 100,
                "measure": "g",
                "food": "Flour",
                "weight": 100,
            },
            {
                "text": "10 g sugar",
                "quantity": 10,
                "measure": "g",
                "food": "Sugar",
                "weight": 10,
            },
        ]
    )
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("fusion", fusion_type="World Fusion"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("fusion"), "ingredient_amounts": ["100 g"]},
        persist=False,
    )

    assert result["success"] is True
    assert result["partial"] is True
    assert result["nutrition_metadata"]["source"] == "ai_estimate"
    assert "generated_ingredient_added" in result["nutrition_metadata"]["estimateReasons"]


def test_fusion_volume_amount_is_preserved_but_remains_estimate_only(
    mode_app,
    recipe_factory,
    monkeypatch,
):
    recipe = recipe_factory()
    recipe["ingredients"][0].update(
        {"text": "1 cup flour", "quantity": 1, "measure": "cup", "weight": 120}
    )
    monkeypatch.setattr(
        mode_app,
        "run_validation_only",
        lambda _inputs: _approved_validation("fusion", fusion_type="World Fusion"),
    )
    monkeypatch.setattr(mode_app, "crew", lambda: FakeCrew(recipe, {}))

    result = mode_app.run_recipe_generation(
        {**_run_inputs("fusion"), "ingredient_amounts": ["1 cup"]},
        persist=False,
    )

    assert result["success"] is True
    assert result["partial"] is True
    assert "request_amount_declared_volume" in result["nutrition_metadata"]["estimateReasons"]


def test_mode_specific_contexts_do_not_overlap(mode_app):
    strict = mode_app._prepare_csv_context("strict")
    flexible = mode_app._prepare_csv_context("flexible")
    fusion = mode_app._prepare_csv_context("fusion")

    assert "request-specific choices" in strict
    assert "may select the cuisine" in flexible
    assert "choose cuisine, seasoning, and technique freely" in fusion
    assert "do not block generation" in fusion
    assert "preserve each requested ingredient and amount" in fusion
    assert "AI estimate" in flexible


def test_generation_crew_reuses_validated_context_without_repeating_validator(mode_app):
    mode_app.user_inputs = {"validation_mode": "strict"}

    workflow = mode_app.crew()

    assert [agent.role for agent in workflow.agents] == [
        "Recipe Generation Agent",
        "Recipe Quality Agent",
        "Nutrition Processing Agent",
        "Recipe Formatting Agent",
    ]
    assert len(workflow.tasks) == 4
    assert mode_app.ingredient_validator().tools == []
    assert len(mode_app.recipe_generator().tools) == 1
    assert mode_app.recipe_quality_assurance().tools == []
    assert mode_app.nutritionist().tools == []
    assert mode_app.recipe_formatter().tools == []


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


def _fusion_audit(evidence, generated, recipe=None):
    crew = RecipeAppCrew({"validation_mode": "fusion", "servings": "2", "meal_type": "DINNER"})
    crew.user_inputs = {"fusion_ingredient_evidence": evidence}
    return crew._audit_fusion_output(generated, recipe or {})


def _verified_mass_evidence(grams, name="chicken"):
    return [
        {
            "requested_name": name,
            "dataset_identity": None,
            "requested_weight_grams": float(grams),
            "match_status": "verified",
            "amount_status": "verified_mass",
            "requested_amount": f"{grams:g} g",
        }
    ]


def _generated_mass(grams, name="chicken"):
    return [{"food": name, "weight": grams, "quantity": grams, "measure": "g"}]


def test_fusion_mass_tolerance_accepts_small_rounding():
    # 200 g requested, 200.3 g generated (0.15%) is within the 1% / 0.5 g tolerance.
    audit = _fusion_audit(_verified_mass_evidence(200), _generated_mass(200.3))
    assert audit["issues"] == []
    assert audit["datasetEligible"] is True


def test_fusion_mass_tolerance_accepts_exact_value():
    audit = _fusion_audit(_verified_mass_evidence(200), _generated_mass(200))
    assert audit["issues"] == []
    assert audit["datasetEligible"] is True


def test_fusion_mass_tolerance_rejects_out_of_tolerance():
    # 210 g vs 200 g requested (5%) exceeds tolerance and must be rejected.
    audit = _fusion_audit(_verified_mass_evidence(200), _generated_mass(210))
    assert any(item["code"] == "fusion_requested_weight_mismatch" for item in audit["issues"])
    assert audit["datasetEligible"] is False


def test_fusion_mass_tolerance_handles_very_small_quantities():
    # For tiny amounts the 0.5 g absolute floor governs.
    within = _fusion_audit(_verified_mass_evidence(2), _generated_mass(2.4))
    assert within["issues"] == []
    beyond = _fusion_audit(_verified_mass_evidence(2), _generated_mass(3))
    assert any(item["code"] == "fusion_requested_weight_mismatch" for item in beyond["issues"])


def test_dietary_tag_negation_forms_preserve_labels(mode_app):
    manager = mode_app.csv_manager

    cleaned, warnings = manager.validate_dietary_tags(
        [
            {"food": "tamari", "text": "1 tbsp wheat-free tamari"},
            {"food": "soy sauce", "text": "1 tbsp gluten free soy sauce"},
            {"food": "syrup", "text": "50 ml sugar-free syrup"},
            {"food": "cocoa", "text": "20 g no added sugar cocoa"},
        ],
        ["GLUTEN_FREE", "KETO_FRIENDLY"],
        [],
    )

    assert cleaned == ["GLUTEN_FREE", "KETO_FRIENDLY"]
    assert warnings == []


def test_dietary_tag_negation_does_not_mask_a_real_blocker(mode_app):
    manager = mode_app.csv_manager

    cleaned, warnings = manager.validate_dietary_tags(
        [
            # A genuine blocker alongside a negated mention must still block.
            {"food": "wheat flour", "text": "100 g wheat flour"},
            {"food": "tamari", "text": "1 tbsp wheat-free tamari"},
        ],
        ["GLUTEN_FREE"],
        [],
    )

    assert cleaned == []
    assert len(warnings) == 1


def test_strip_dietary_negations_covers_negation_and_ambiguity():
    # Negated forms remove the bare blocker token...
    assert "wheat" not in _strip_dietary_negations("wheat free tamari", "wheat").split()
    assert "wheat" not in _strip_dietary_negations("without wheat bread base", "wheat").split()
    assert "wheat" not in _strip_dietary_negations("free from wheat crackers", "wheat").split()
    assert "sugar" not in _strip_dietary_negations("no added sugar cocoa", "sugar").split()
    # ...a genuine mention survives...
    assert "wheat" in _strip_dietary_negations("whole wheat flour", "wheat").split()
    # ...and a bare mention survives even when a negated mention is also present.
    assert "wheat" in _strip_dietary_negations("wheat flour and wheat free soy", "wheat").split()
