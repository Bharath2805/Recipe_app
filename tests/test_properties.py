from __future__ import annotations

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from recipe_appp.datasets import normalize_ingredient_name
from recipe_appp.migration import migrate_legacy_recipe
from recipe_appp.models import validate_recipe_json_structure
from recipe_appp.nutrition import NutritionAggregator, convert_unit

MASS_UNITS = ("kg", "g", "mg", "µg")
ENERGY_UNITS = ("kcal", "kJ")


def _valid_recipe(quantity: float = 10.0, unit: str = "kcal") -> dict:
    return {
        "title": "Property Recipe",
        "subtitle": "",
        "titleImage": "",
        "additionalImages": [],
        "urls": [],
        "author": "InnovaLIving",
        "source": "NutriWell Kitchen",
        "access": "PUBLIC",
        "servings": "4",
        "mealType": "DINNER",
        "dishType": ["MAIN_COURSE"],
        "cuisine": ["WORLD"],
        "cookingMethod": ["BAKED"],
        "ingredients": [
            {
                "text": "100 g flour",
                "quantity": 100,
                "measure": "g",
                "food": "Flour",
                "weight": 100,
            }
        ],
        "preparationDesc": "Bake until cooked through.",
        "preparationLink": "",
        "preparationTimeMin": "5",
        "cookingTimeMin": "10",
        "otherInfo": "",
        "nutritionLabels": [],
        "allergies": [],
        "foodIntolerances": [],
        "allergenWarnings": [],
        "nutrients": [
            {
                "name": "Energy",
                "label": "NW-EN-302",
                "quantity": quantity,
                "unit": unit,
            }
        ],
    }


@pytest.mark.property
@given(
    value=st.floats(min_value=1e-9, max_value=1e6, allow_nan=False, allow_infinity=False),
    pair=st.one_of(
        st.tuples(st.sampled_from(MASS_UNITS), st.sampled_from(MASS_UNITS)),
        st.tuples(st.sampled_from(ENERGY_UNITS), st.sampled_from(ENERGY_UNITS)),
    ),
)
def test_compatible_unit_conversion_round_trip(value, pair):
    source, target = pair

    converted = convert_unit(value, source, target)
    restored = convert_unit(converted, target, source)

    assert restored == pytest.approx(value, rel=1e-12, abs=1e-12)


@pytest.mark.property
@given(
    first_value=st.floats(min_value=0, max_value=100, allow_nan=False, allow_infinity=False),
    second_value=st.floats(min_value=0, max_value=100, allow_nan=False, allow_infinity=False),
    first_weight=st.floats(min_value=0, max_value=10_000, allow_nan=False, allow_infinity=False),
    second_weight=st.floats(min_value=0, max_value=10_000, allow_nan=False, allow_infinity=False),
    servings=st.integers(min_value=1, max_value=100),
)
def test_aggregation_order_does_not_change_totals(
    first_value,
    second_value,
    first_weight,
    second_weight,
    servings,
):
    records = {
        "a": {
            "name": "A",
            "nutritionValue": [
                {"name": "Protein", "label": "NW-PROT-101", "value": first_value, "unit": "g"}
            ],
        },
        "b": {
            "name": "B",
            "nutritionValue": [
                {"name": "Protein", "label": "NW-PROT-101", "value": second_value, "unit": "g"}
            ],
        },
    }
    aggregator = NutritionAggregator(lambda name: records.get(name.casefold()))
    ingredients = [
        {"food": "A", "weight": first_weight},
        {"food": "B", "weight": second_weight},
    ]

    forward = aggregator.aggregate(ingredients, servings)
    reverse = aggregator.aggregate(list(reversed(ingredients)), servings)

    assert forward.nutrients == reverse.nutrients
    assert forward.complete == reverse.complete


@pytest.mark.property
@given(st.text(max_size=300))
def test_ingredient_key_normalization_is_idempotent(value):
    once = normalize_ingredient_name(value)

    assert normalize_ingredient_name(once) == once


@pytest.mark.property
@given(
    quantity=st.floats(min_value=0, max_value=10_000, allow_nan=False, allow_infinity=False)
)
def test_valid_recipe_json_round_trip_preserves_schema(quantity):
    recipe = _valid_recipe(quantity)
    assert validate_recipe_json_structure(recipe)["valid"] is True

    reloaded = json.loads(json.dumps(recipe, ensure_ascii=False))

    assert reloaded == recipe
    assert validate_recipe_json_structure(reloaded)["valid"] is True


@pytest.mark.property
@given(
    quantity=st.floats(min_value=0, max_value=10_000, allow_nan=False, allow_infinity=False)
)
def test_legacy_migration_is_idempotent(quantity):
    recipe = _valid_recipe(quantity, unit="KCAL")

    first = migrate_legacy_recipe({"result": recipe})
    second = migrate_legacy_recipe(first.migrated)

    assert first.migrated is not None
    assert second.migrated == first.migrated
    assert second.schema_valid is True


@pytest.mark.property
@given(weight=st.floats(max_value=-1e-12, allow_nan=False, allow_infinity=False))
def test_negative_weights_never_produce_nutrition_totals(weight):
    source = {
        "name": "A",
        "nutritionValue": [
            {"name": "Protein", "label": "NW-PROT-101", "value": 10, "unit": "g"}
        ],
    }
    result = NutritionAggregator(lambda _name: source).aggregate(
        [{"food": "A", "weight": weight}],
        1,
    )

    assert result.nutrients == []
    assert result.complete is False
    assert any(issue["code"] == "invalid_weight" for issue in result.issues)
