from __future__ import annotations

import math

import pytest

from recipe_appp.nutrition import (
    NutritionAggregator,
    convert_unit,
    normalize_nutrient_record,
    normalize_recipe_nutrients,
    normalize_source_nutrients,
    parse_number,
    parse_servings,
    parse_weight_grams,
    validate_per_100g_nutrient,
)


def _record(name, nutrients):
    return {"name": name, "nutritionValue": nutrients}


def _nutrient(name, label, value, unit):
    return {"name": name, "label": label, "value": value, "unit": unit}


def _aggregator(records):
    lookup = {name.casefold(): record for name, record in records.items()}
    return NutritionAggregator(
        lambda name: lookup.get(name.casefold()),
        lambda _record: "fixture.json",
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [("1,000", 1000), ("1,5", 1.5), ("1/2", 0.5), (".25", 0.25), (3, 3.0)],
)
def test_parse_number_supported_formats(value, expected):
    assert parse_number(value) == expected


@pytest.mark.parametrize("value", ["1-2", "one", "1,2,3", math.inf, True, None])
def test_parse_number_rejects_ambiguous_or_non_finite_values(value):
    assert parse_number(value) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("250 g", 250),
        ("250g", 250),
        ("0.25 kg", 250),
        ("1,000 g", 1000),
        ("1.5 g", 1.5),
        ("1,5 g", 1.5),
        ("0,25 kg", 250),
        ("½ kg", 500),
        ("250 G", 250),
        ("0 g", 0),
        ("1/2 kg", 500),
    ],
)
def test_weight_parser_converts_supported_mass_values(value, expected):
    parsed = parse_weight_grams(value)

    assert parsed.value == expected
    assert parsed.warning is None


@pytest.mark.parametrize(
    "value",
    ["-1 g", "200-250 g", "1.000 g", "a cup", "20 ml", "NaN g", "Infinity g", None],
)
def test_weight_parser_flags_unsupported_or_invalid_values(value):
    parsed = parse_weight_grams(value)

    assert parsed.value is None
    assert parsed.warning


@pytest.mark.regression
def test_weight_limit_applies_after_unit_conversion():
    # "2000 kg" passes the raw-number bound but converts to 2,000,000 g, which
    # must be rejected exactly like the same weight written in grams.
    rejected = parse_weight_grams("2000 kg")
    assert rejected.value is None
    assert rejected.warning == "weight exceeds the supported recipe limit"

    at_limit = parse_weight_grams("1000 kg")
    assert at_limit.value == 1_000_000.0
    assert at_limit.warning is None


def test_canonical_unit_conversion_supports_mass_and_energy():
    assert convert_unit(1, "g", "mg") == 1000
    assert convert_unit(1000, "mg", "g") == 1
    assert convert_unit(1000, "ug", "mg") == 1
    assert convert_unit(1000, "mcg", "mg") == 1
    assert convert_unit(1, "kg", "g") == 1000
    assert convert_unit(4.184, "kJ", "kcal") == pytest.approx(1)


def test_incompatible_or_unknown_units_are_rejected():
    with pytest.raises(ValueError, match="Incompatible"):
        convert_unit(1, "g", "kcal")
    with pytest.raises(ValueError, match="Unsupported"):
        convert_unit(1, "ml", "g")

    with pytest.raises(ValueError, match="finite"):
        convert_unit(math.inf, "g", "mg")


@pytest.mark.parametrize(
    ("value", "expected", "warned"),
    [(4, 4, False), (" 4 servings ", 4, False), (2.5, 2.5, False), (0, 4, True), (-2, 4, True), ("bad", 4, True), (None, 4, True)],
)
def test_serving_policy_is_positive_and_records_fallback(value, expected, warned):
    parsed = parse_servings(value, fallback=4)

    assert parsed.value == expected
    assert (parsed.warning is not None) is warned


def test_aggregation_scales_per_100g_then_sums_then_divides_by_servings():
    records = {
        "flour": _record("Flour", [_nutrient("Energy", "NW-EN-302", 360, "kcal")]),
        "butter": _record("Butter", [_nutrient("Energy", "NW-EN-302", 700, "kcal")]),
    }
    aggregator = _aggregator(records)
    ingredients = [{"food": "Flour", "weight": 200}, {"food": "Butter", "weight": 100}]

    full_recipe = aggregator.aggregate(ingredients, 1)
    per_serving = aggregator.aggregate(ingredients, 4)

    assert full_recipe.nutrients[0]["quantity"] == 1420
    assert per_serving.nutrients[0]["quantity"] == 355
    assert per_serving.nutrients[0]["source"] == "dataset_derived"


def test_aggregation_converts_compatible_units_before_summing():
    records = {
        "a": _record("A", [_nutrient("Mineral", "NW-MIN-101", 1, "g")]),
        "b": _record("B", [_nutrient("Mineral", "NW-MIN-101", 500, "mg")]),
    }
    result = _aggregator(records).aggregate(
        [{"food": "A", "weight": 100}, {"food": "B", "weight": 100}], 1
    )

    assert result.nutrients[0]["unit"] == "g"
    assert result.nutrients[0]["quantity"] == 1.5


def test_conflicting_duplicate_source_nutrients_are_all_quarantined():
    record = _record(
        "A",
        [
            _nutrient("Protein", "NW-PROT-101", 10, "g"),
            _nutrient("Protein", "NW-PROT-101", 99, "g"),
        ],
    )
    result = _aggregator({"a": record}).aggregate([{"food": "A", "weight": 100}], 1)

    assert result.nutrients == []
    assert any(issue["code"] == "conflicting_duplicate_nutrient" for issue in result.issues)


def test_equivalent_duplicate_source_nutrient_is_safely_deduplicated():
    record = _record(
        "A",
        [
            _nutrient("Protein", "NW-PROT-101", 10, "g"),
            _nutrient("Protein", "NW-PROT-101", 10000, "mg"),
        ],
    )
    result = _aggregator({"a": record}).aggregate([{"food": "A", "weight": 100}], 1)

    assert result.nutrients[0]["quantity"] == 10
    assert any(issue["code"] == "duplicate_source_nutrient" for issue in result.issues)


@pytest.mark.parametrize(
    ("ingredient", "issue_code"),
    [
        ({"food": "Missing", "weight": 100}, "ingredient_not_found"),
        ({"food": "A"}, "invalid_weight"),
        ({"food": "A", "weight": -1}, "invalid_weight"),
    ],
)
def test_aggregation_reports_missing_data_instead_of_inventing_values(ingredient, issue_code):
    record = _record("A", [_nutrient("Energy", "NW-EN-302", 100, "kcal")])
    result = _aggregator({"a": record}).aggregate([ingredient], 1)

    assert result.nutrients == []
    assert any(issue["code"] == issue_code for issue in result.issues)


def test_zero_weight_contributes_zero_without_error():
    record = _record("A", [_nutrient("Energy", "NW-EN-302", 100, "kcal")])
    result = _aggregator({"a": record}).aggregate([{"food": "A", "weight": 0}], 1)

    assert result.nutrients == []
    assert not any(issue["code"] == "invalid_weight" for issue in result.issues)


def test_empty_ingredient_array_is_not_a_complete_zero_nutrition_recipe():
    result = _aggregator({}).aggregate([], 1)

    assert result.nutrients == []
    assert result.complete is False
    assert result.issues[0]["code"] == "empty_ingredients"


@pytest.mark.regression
def test_conflicting_ai_nutrient_duplicates_are_quarantined_not_first_value_wins():
    nutrients, metadata = normalize_recipe_nutrients(
        [
            {"name": "Protein", "label": "NW-PROT-101", "quantity": 1, "unit": "g"},
            {"name": "Protein", "label": "NW-PROT-101", "quantity": 99, "unit": "g"},
        ],
        source="ai_estimate",
    )

    assert nutrients == []
    assert metadata["complete"] is False
    assert metadata["issues"][0]["code"] == "conflicting_duplicate_nutrient"


def test_equivalent_ai_nutrient_duplicates_are_deduplicated_by_dimension():
    nutrients, metadata = normalize_recipe_nutrients(
        [
            {"name": "Protein", "label": "NW-PROT-101", "quantity": 1, "unit": "g"},
            {"name": "Protein alt", "label": "NW-PROT-101", "quantity": 1000, "unit": "mg"},
        ],
        source="ai_estimate",
    )

    assert nutrients == [
        {
            "name": "Protein",
            "label": "NW-PROT-101",
            "quantity": 1.0,
            "unit": "g",
            "source": "ai_estimate",
        }
    ]
    assert metadata["complete"] is True
    assert metadata["issues"][0]["code"] == "duplicate_nutrient"


def test_ai_nutrient_codes_and_descriptions_use_approved_registry():
    approved = {"NW-PROT-101": "Protein"}
    nutrients, metadata = normalize_recipe_nutrients(
        [
            {"name": "Hallucinated description", "label": "NW-PROT-101", "quantity": 1, "unit": "G"},
            {"name": "Mystery", "label": "NW-FAKE-999", "quantity": 1, "unit": "g"},
        ],
        approved_nutrients=approved,
    )

    assert nutrients[0]["name"] == "Protein"
    assert nutrients[0]["unit"] == "g"
    assert metadata["complete"] is False
    assert any(issue["code"] == "unapproved_nutrient_code" for issue in metadata["issues"])
    assert metadata["transformations"][0]["action"].startswith("replaced nutrient description")


def test_nutrient_code_dimension_mismatch_is_rejected_for_ai_estimates():
    energy_as_mass, energy_metadata = normalize_recipe_nutrients(
        [{"name": "Energy", "label": "NW-EN-302", "quantity": 1, "unit": "g"}]
    )
    protein_as_energy, protein_metadata = normalize_recipe_nutrients(
        [{"name": "Protein", "label": "NW-PROT-101", "quantity": 1, "unit": "kcal"}]
    )

    assert energy_as_mass == []
    assert protein_as_energy == []
    assert energy_metadata["issues"][0]["code"] == "incompatible_nutrient_units"
    assert protein_metadata["issues"][0]["code"] == "incompatible_nutrient_units"


def test_same_description_with_distinct_codes_remains_separate_and_warned():
    nutrients, metadata = normalize_recipe_nutrients(
        [
            {"name": "Energy", "label": "NW-EN-301", "quantity": 100, "unit": "kcal"},
            {"name": "Energy", "label": "NW-EN-302", "quantity": 110, "unit": "kcal"},
        ]
    )

    assert {item["label"] for item in nutrients} == {"NW-EN-301", "NW-EN-302"}
    assert any(issue["code"] == "description_has_multiple_codes" for issue in metadata["issues"])


def test_implausible_primary_mass_balance_is_visible_and_incomplete():
    record = _record(
        "Impossible food",
        [
            _nutrient("Water", "NW-WAT-101", 90, "g"),
            _nutrient("Protein", "NW-PROT-101", 30, "g"),
        ],
    )

    result = _aggregator({"impossible food": record}).aggregate(
        [{"food": "Impossible food", "weight": 100}],
        1,
    )

    assert result.complete is False
    assert any(issue["code"] == "implausible_macronutrient_total" for issue in result.issues)


def test_corrupt_unknown_unit_and_outlier_rows_are_excluded_and_reported():
    record = _record(
        "A",
        [
            _nutrient("Energy", "NW-EN-302", 901, "kcal"),
            _nutrient("Protein", "NW-PROT-101", 10, None),
            {"name": "Broken", "label": "bad", "value": 1, "unit": "g"},
        ],
    )
    result = _aggregator({"a": record}).aggregate([{"food": "A", "weight": 100}], 1)

    assert result.nutrients == []
    assert any(issue["code"] == "source_outlier" for issue in result.issues)
    assert sum(issue["code"] == "corrupt_source_nutrient" for issue in result.issues) == 2
    assert result.complete is False


def test_same_code_with_incompatible_dimensions_is_not_summed():
    records = {
        "a": _record("A", [_nutrient("Value", "NW-TEST-101", 1, "g")]),
        "b": _record("B", [_nutrient("Value", "NW-TEST-101", 1, "kcal")]),
    }
    result = _aggregator(records).aggregate(
        [{"food": "A", "weight": 100}, {"food": "B", "weight": 100}], 1
    )

    assert result.nutrients[0]["quantity"] == 1
    assert any(issue["code"] == "incompatible_nutrient_units" for issue in result.issues)


def test_legacy_orientation_normalization_is_explicit():
    legacy = {"name": "NW-EN-302", "label": "Energy", "quantity": 100, "unit": "KCAL"}
    strict = normalize_nutrient_record(legacy)
    normalized, metadata = normalize_recipe_nutrients([legacy], source="ai_estimate")

    assert strict.record is None
    assert normalized[0]["name"] == "Energy"
    assert normalized[0]["label"] == "NW-EN-302"
    assert normalized[0]["source"] == "ai_estimate"
    assert metadata["transformations"] == [
        {"index": 0, "action": "swapped legacy nutrient name/label orientation"}
    ]


def test_nutrient_aware_validation_accepts_water_at_physical_limit():
    quality = validate_per_100g_nutrient(
        {"name": "Water", "label": "NW-WAT-101", "quantity": 100, "unit": "g"}
    )

    assert quality.valid is True


def test_nutrient_aware_validation_rejects_demonstrated_cholesterol_unit_defect():
    invalid = validate_per_100g_nutrient(
        {"name": "Cholesterol", "label": "NW-CHO-101", "quantity": 230, "unit": "g"}
    )
    valid = validate_per_100g_nutrient(
        {"name": "Cholesterol", "label": "NW-CHO-101", "quantity": 230, "unit": "mg"}
    )

    assert invalid.problem_type == "unexpected_unit"
    assert valid.valid is True


def test_split_iodine_fragments_are_reconstructed_then_quarantined_for_wrong_unit():
    result = normalize_source_nutrients(
        [
            {"name": "Iodide (I)", "value": "4", "label": None, "unit": None},
            {"name": "NW-MIN-308", "value": "MG", "label": None, "unit": None},
        ]
    )

    assert result.nutrients == []
    assert result.transformations[0]["action"] == "reconstructed adjacent split nutrient fragments"
    assert result.issues[0]["problemType"] == "unexpected_unit"
