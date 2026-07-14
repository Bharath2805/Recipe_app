from __future__ import annotations

import json
import math

import pytest

from recipe_appp.models import (
    Ingredient,
    Nutrient,
    Recipe,
    ValidationMode,
    create_sample_recipe,
    extract_json_from_text,
    validate_recipe_json_structure,
)
from recipe_appp.serialization import extract_recipe_object


def test_enums_and_dataclasses_remain_compatible():
    ingredient = Ingredient("2 cups flour", 2.0, "cups", "flour", 250.0)
    nutrient = Nutrient("Energy", "NW-EN-301", 100, "kcal")
    recipe = Recipe(title="Test", ingredients=[ingredient], nutrients=[nutrient])

    assert ValidationMode.STRICT.value == "strict"
    assert recipe.to_dict()["ingredients"][0]["food"] == "flour"
    assert recipe.to_dict()["nutrients"][0]["label"] == "NW-EN-301"


def test_complete_recipe_contract_accepts_json_integers(recipe_factory):
    result = validate_recipe_json_structure(recipe_factory())

    assert result == {"valid": True, "errors": [], "warnings": [], "score": 100}


def test_missing_required_fields_are_reported():
    result = validate_recipe_json_structure({"title": "Incomplete"})

    assert result["valid"] is False
    assert "Missing required field: nutrients" in result["errors"]


def test_array_fields_are_not_silently_coerced(recipe_factory):
    recipe = recipe_factory(dishType="MAIN_COURSE", cuisine="WORLD")
    result = validate_recipe_json_structure(recipe)

    assert result["valid"] is False
    assert "Field 'dishType' (Dish type array) should be an array" in result["errors"]
    assert "Field 'cuisine' (Cuisine array) should be an array" in result["errors"]


def test_empty_ingredient_and_nutrient_arrays_are_invalid(recipe_factory):
    result = validate_recipe_json_structure(recipe_factory(ingredients=[], nutrients=[]))

    assert result["valid"] is False
    assert any("ingredients" in error for error in result["errors"])
    assert any("nutrients" in error for error in result["errors"])


@pytest.mark.parametrize(
    "ingredient",
    [
        {"text": "100 g flour", "quantity": True, "measure": "g", "food": "Flour", "weight": 100},
        {"text": "100 g flour", "quantity": 100, "measure": "", "food": "Flour", "weight": 100},
        {"text": "100 g flour", "quantity": 100, "measure": "g", "food": "", "weight": 100},
        {"text": "100 g flour", "quantity": -1, "measure": "g", "food": "Flour", "weight": 100},
        {"text": "100 g flour", "quantity": 100, "measure": "g", "food": "Flour", "weight": math.inf},
        {"text": "100 g flour", "quantity": 100, "measure": "g", "food": "Flour", "weight": 999999999},
        {
            "text": "100 g flour",
            "quantity": 100,
            "measure": "g",
            "food": "Flour",
            "weight": 100,
            "unknown": True,
        },
    ],
)
def test_ingredient_contract_rejects_unsafe_types_missing_units_and_extremes(
    recipe_factory,
    ingredient,
):
    result = validate_recipe_json_structure(recipe_factory(ingredients=[ingredient]))

    assert result["valid"] is False
    assert any("ingredients" in error for error in result["errors"])


@pytest.mark.parametrize("servings", ["0", "-1", "1/2", "1e2", "NaN", "Infinity", "10001"])
def test_recipe_contract_rejects_unsupported_serving_values(recipe_factory, servings):
    result = validate_recipe_json_structure(recipe_factory(servings=servings))

    assert result["valid"] is False


def test_non_finite_or_boolean_nutrient_quantities_are_invalid(recipe_factory):
    for quantity in (math.nan, math.inf, -math.inf, True):
        nutrient = {
            "name": "Energy",
            "label": "NW-EN-302",
            "quantity": quantity,
            "unit": "kcal",
        }
        assert validate_recipe_json_structure(recipe_factory(nutrients=[nutrient]))["valid"] is False


def test_invalid_meal_and_dish_types_remain_visible(recipe_factory):
    result = validate_recipe_json_structure(
        recipe_factory(mealType="MIDNIGHT", dishType=["YUMMY_THING"])
    )

    assert result["valid"] is False
    assert any("mealType" in error for error in result["errors"])
    assert any("dishType" in error for error in result["errors"])


def test_nutrient_orientation_is_strict_in_contract(recipe_factory):
    legacy = {
        "name": "NW-EN-302",
        "label": "Energy",
        "quantity": 100,
        "unit": "kcal",
    }
    result = validate_recipe_json_structure(recipe_factory(nutrients=[legacy]))

    assert result["valid"] is False
    assert any("valid NW code" in error for error in result["errors"])


def test_sample_recipe_matches_current_contract():
    result = validate_recipe_json_structure(create_sample_recipe().to_dict())

    assert result["valid"] is True


def test_shared_json_extraction_does_not_mutate_escaped_text():
    assert extract_json_from_text('```json\n{"a": "x}y"}\n```') == {"a": "x}y"}
    assert extract_json_from_text('prefix {"b": 2} suffix') == {"b": 2}


def test_saved_recipe_extraction_is_bounded_and_backend_reusable(recipe_factory):
    recipe = recipe_factory()
    wrapped = {"result": json.dumps({"result": recipe})}

    assert extract_recipe_object(wrapped) == recipe
    assert extract_recipe_object({"result": {"result": {"result": {"result": recipe}}}}, max_depth=3) is None
    assert extract_recipe_object("not json") is None
