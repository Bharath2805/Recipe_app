from __future__ import annotations

import json

import pytest

from recipe_appp.crew import CSVDataManager
from recipe_appp.datasets import (
    IngredientDataset,
    _audit_record_nutrients,
    audit_ingredient_files,
)


def _write_dataset(path, records):
    path.write_text(json.dumps(records), encoding="utf-8")


def test_runtime_dataset_count_and_full_audit_are_reproducible():
    runtime = IngredientDataset()
    audit = audit_ingredient_files()

    assert len(runtime.records) == 917
    assert len(runtime.candidate_groups) == 960
    assert len(runtime.conflict_groups) == 383
    assert len(runtime.ambiguous_keys) == 43
    assert len(runtime.legacy_conflict_rows) == 264
    assert audit.raw_records == 1447
    assert audit.unique_casefold_names == 1043
    assert audit.unique_names == 960
    assert audit.duplicate_casefold_rows == 404
    assert audit.duplicate_rows == 487
    assert audit.invalid_nutrient_orientation_rows == 160
    assert audit.invalid_nutrient_unit_rows == 178
    assert audit.invalid_nutrient_rows == 338
    assert audit.runtime_conflict_types == {
        "compatible_subset_or_superset": 35,
        "conflicting_nutrition": 42,
        "disjoint_or_missing_nutrition": 1,
        "equivalent_records": 130,
        "same_normalized_nutrition": 175,
    }
    assert audit.nutrient_issue_counts["invalid_json_structure"] == 160
    assert audit.nutrient_issue_counts["unsupported_unit"] == 178
    assert audit.to_dict()["splitNutrientFragmentRows"] == 160


def test_conflicting_duplicate_identity_is_rejected_instead_of_using_file_order(tmp_path):
    _write_dataset(
        tmp_path / "first.json",
        [{"name": "Flour", "nutritionValue": [{"name": "Energy", "label": "NW-EN-302", "value": 100, "unit": "kcal"}]}],
    )
    _write_dataset(
        tmp_path / "second.json",
        [{"name": "Flour", "nutritionValue": [{"name": "Energy", "label": "NW-EN-302", "value": 200, "unit": "kcal"}]}],
    )
    dataset = IngredientDataset(tmp_path, ("first.json", "second.json"))

    match = dataset.match("flour")

    assert dataset.find("flour") is None
    assert match.ambiguous is True
    assert dataset.duplicate_conflicts[0]["conflictType"] == "conflicting_nutrition"
    assert dataset.legacy_conflict_rows == [
        {"name": "Flour", "kept": "first.json", "ignored": "second.json"}
    ]


def test_compatible_subset_duplicates_merge_without_source_precedence(tmp_path):
    protein = {"name": "Protein", "label": "NW-PROT-101", "value": 10, "unit": "g"}
    energy = {"name": "Energy", "label": "NW-EN-302", "value": 100, "unit": "kcal"}
    _write_dataset(
        tmp_path / "first.json",
        [{"name": "Flour", "nutritionValue": [protein], "allergen_label": ["A", "B"]}],
    )
    _write_dataset(
        tmp_path / "second.json",
        [{"name": "Flour", "nutritionValue": [protein, energy], "allergen_label": ["B", "C"]}],
    )

    dataset = IngredientDataset(tmp_path, ("first.json", "second.json"))
    record = dataset.find("flour")

    assert record is not None
    assert {item["label"] for item in record["nutritionValue"]} == {
        "NW-EN-302",
        "NW-PROT-101",
    }
    assert record["allergen_label"] == ["B"]
    assert dataset.conflict_groups[0]["resolution"] == "merged agreeing normalized nutrients"


def test_ambiguous_matches_are_not_silently_accepted(tmp_path):
    records = [
        {"name": "Green apple", "nutritionValue": []},
        {"name": "Red apple", "nutritionValue": []},
    ]
    _write_dataset(tmp_path / "ingredients.json", records)
    dataset = IngredientDataset(tmp_path, ("ingredients.json",))

    match = dataset.match("apple")

    assert match.record is None
    assert match.ambiguous is True
    assert match.alternatives == ("Green apple", "Red apple")


def test_shared_word_alone_no_longer_validates_unrelated_input(tmp_path):
    _write_dataset(
        tmp_path / "ingredients.json",
        [{"name": "Flour wheat type 500", "nutritionValue": []}],
    )
    dataset = IngredientDataset(tmp_path, ("ingredients.json",))

    assert dataset.find("flour dragon scales") is None


@pytest.mark.regression
def test_contained_food_name_and_brand_word_are_not_authoritative_matches(tmp_path):
    _write_dataset(
        tmp_path / "ingredients.json",
        [
            {"name": "Apple juice", "nutritionValue": []},
            {"name": "Acme Milk Drink", "nutritionValue": []},
        ],
    )
    dataset = IngredientDataset(tmp_path, ("ingredients.json",))
    manager = CSVDataManager(dataset)

    assert dataset.match("apple").match_type == "fuzzy"
    assert dataset.find("apple") is None
    assert dataset.find("milk") is None
    assert manager.validate_ingredients(["apple", "milk"])["all_valid"] is False


def test_matching_normalizes_case_spacing_punctuation_and_unicode_form(tmp_path):
    _write_dataset(
        tmp_path / "ingredients.json",
        [{"name": "Café-au-lait", "nutritionValue": []}],
    )
    dataset = IngredientDataset(tmp_path, ("ingredients.json",))

    assert dataset.find("  CAFÉ au lait ") is not None
    assert dataset.find("cafe\u0301-au-lait") is not None


@pytest.mark.regression
def test_spaced_separator_variants_match_punctuation_normalized(tmp_path):
    _write_dataset(
        tmp_path / "ingredients.json",
        [{"name": "Sun - dried tomato", "nutritionValue": []}],
    )
    dataset = IngredientDataset(tmp_path, ("ingredients.json",))

    assert dataset.find("sun dried tomato") is not None
    assert dataset.find("sun-dried tomato") is not None


@pytest.mark.regression
def test_invalid_duplicate_requires_matching_units(tmp_path):
    # 5 oz is not proven equal to 5 g, so the invalid row must not be reported
    # as a safely correctable redundant duplicate.
    conflicting = _audit_record_nutrients(
        tmp_path / "ingredients.json",
        "flour",
        [
            {"name": "Protein", "label": "NW-PROT-101", "value": 5, "unit": "g"},
            {"name": "Protein", "label": "NW-PROT-101", "value": 5, "unit": "oz"},
        ],
    )
    assert len(conflicting) == 1
    assert conflicting[0]["safelyCorrectable"] is False

    convertible = _audit_record_nutrients(
        tmp_path / "ingredients.json",
        "flour",
        [
            {"name": "Protein", "label": "NW-PROT-101", "value": 5, "unit": "g"},
            {"name": "", "label": "NW-PROT-101", "value": 5000, "unit": "mg"},
        ],
    )
    assert len(convertible) == 1
    assert convertible[0]["safelyCorrectable"] is True


@pytest.mark.regression
def test_match_results_cannot_mutate_shared_dataset_state(tmp_path):
    _write_dataset(
        tmp_path / "ingredients.json",
        [
            {
                "name": "Flour",
                "nutritionValue": [
                    {"name": "Protein", "label": "NW-PROT-101", "value": 10, "unit": "g"}
                ],
            }
        ],
    )
    dataset = IngredientDataset(tmp_path, ("ingredients.json",))
    first = dataset.find("Flour")
    assert first is not None

    first["name"] = "Mutated"
    first["nutritionValue"][0]["value"] = 999
    second = dataset.find("Flour")

    assert second is not None
    assert second["name"] == "Flour"
    assert second["nutritionValue"][0]["value"] == 10


@pytest.mark.parametrize("query", ["", "<script>alert(1)</script>", "cafe au lait transliterated"])
def test_empty_markup_and_transliteration_do_not_create_false_matches(tmp_path, query):
    _write_dataset(
        tmp_path / "ingredients.json",
        [{"name": "Coffee", "nutritionValue": []}],
    )
    dataset = IngredientDataset(tmp_path, ("ingredients.json",))

    assert dataset.find(query) is None


def test_csv_manager_exposes_deterministic_dataset_and_approved_codes():
    manager = CSVDataManager()

    assert len(manager.ingredients_list) == 917
    assert len(manager.get_allowed_nutrients()) == 473
    assert manager.is_valid_nutrient("NW-EN-301") is True
    assert manager.is_valid_nutrient("NW-EN-302") is True


def test_csv_manager_validation_reports_unknown_and_ambiguous_inputs(tmp_path):
    _write_dataset(
        tmp_path / "ingredients.json",
        [
            {"name": "Green apple", "nutritionValue": []},
            {"name": "Red apple", "nutritionValue": []},
            {"name": "Potato", "nutritionValue": []},
        ],
    )
    manager = CSVDataManager(IngredientDataset(tmp_path, ("ingredients.json",)))
    result = manager.validate_ingredients(["Potato", "apple", "Unobtainium"])

    assert result["valid_ingredients"] == ["Potato"]
    assert result["invalid_ingredients"] == ["apple", "Unobtainium"]
    assert result["ambiguous_ingredients"][0]["input"] == "apple"
    assert result["all_valid"] is False


@pytest.mark.parametrize(
    "content",
    [
        '[{"name": "A", "nutritionValue": NaN}]',
        '[{"name": "A", "name": "B", "nutritionValue": []}]',
        "[",
        "{}",
    ],
)
def test_runtime_dataset_loader_fails_closed_on_nonstandard_or_wrong_json(tmp_path, content):
    path = tmp_path / "ingredients.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError) as caught:
        IngredientDataset(tmp_path, ("ingredients.json",))

    assert str(tmp_path) not in str(caught.value)
