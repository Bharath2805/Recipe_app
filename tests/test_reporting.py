from __future__ import annotations

import json

import pytest

from recipe_appp.datasets import IngredientDataset
from recipe_appp.reporting import (
    calculate_error_metrics,
    compare_recipe_nutrition,
    compute_recipe_statistics,
    load_json_array,
    render_statistics_report,
    summarize_comparisons,
)


def test_statistics_normalize_legacy_orientation_and_keep_label_groups_separate(
    recipe_factory,
):
    current = recipe_factory(
        nutritionLabels=["HIGH_PROTEIN"],
        allergies=["MILK"],
        nutrients=[
            {"name": "Energy", "label": "NW-EN-302", "quantity": 100, "unit": "kcal"},
            {"name": "Protein", "label": "NW-PROT-101", "quantity": 10, "unit": "g"},
        ],
    )
    legacy = recipe_factory(
        nutrients=[
            {"name": "NW-EN-302", "label": "Energy", "quantity": 300, "unit": "KCAL"},
            {"name": "NW-PROT-101", "label": "Protein", "quantity": 20, "unit": "G"},
        ]
    )
    entries = [
        {"inputs": {"cuisine": "TEST", "meal_type": "DINNER"}, "result": current},
        {"inputs": {"cuisine": "TEST", "meal_type": "DINNER"}, "result": legacy},
    ]

    metrics = compute_recipe_statistics(entries)

    assert metrics["energyPerServingKcal"]["mean"] == 200
    assert metrics["proteinPerServingG"]["mean"] == 15
    assert metrics["legacyOrientationSwapCount"] == 2
    assert metrics["nutritionLabels"] == {"HIGH_PROTEIN": 1}
    assert metrics["allergyObservations"] == {"MILK": 1}


def test_statistics_report_defines_formulas_scope_and_limitations(recipe_factory, tmp_path):
    source = tmp_path / "recipes.json"
    metrics = compute_recipe_statistics([{"result": recipe_factory()}])

    report = render_statistics_report(metrics, source)

    assert "Timestamp (UTC)" in report
    assert str(source.resolve()) in report
    assert "Schema completeness =" in report
    assert "Missing-data policy" in report
    assert "Outlier policy" in report
    assert "Overall Accuracy" not in report


def test_comparison_uses_per_serving_values_units_and_explicit_legacy_swap(tmp_path):
    (tmp_path / "ingredients.json").write_text(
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
    dataset = IngredientDataset(tmp_path, ("ingredients.json",))
    entry = {
        "id": 1,
        "result": {
            "title": "Comparison",
            "servings": "2 servings",
            "ingredients": [{"food": "Flour", "weight": 200}],
            "nutrients": [
                {"name": "NW-EN-302", "label": "Energy", "quantity": 110, "unit": "kcal"}
            ],
        },
    }

    comparison = compare_recipe_nutrition(entry, dataset)
    row = comparison["nutrientComparisons"][0]

    assert row["expectedDatasetDerived"] == 100
    assert row["observedRecipe"] == 110
    assert row["absolutePercentageError"] == pytest.approx(10)
    assert comparison["ingredientMatchRate"] == 1
    assert comparison["nutritionCoverage"] == 1
    assert len(comparison["actualNormalization"]["transformations"]) == 1


def test_comparison_summary_uses_transparent_aggregate_formulas(tmp_path):
    (tmp_path / "ingredients.json").write_text(
        json.dumps(
            [
                {
                    "name": "A",
                    "nutritionValue": [
                        {"name": "Protein", "label": "NW-PROT-101", "value": 10, "unit": "g"}
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    comparison = compare_recipe_nutrition(
        {
            "id": 1,
            "result": {
                "title": "A",
                "servings": 1,
                "ingredients": [{"food": "A", "weight": 100}],
                "nutrients": [
                    {"name": "Protein", "label": "NW-PROT-101", "quantity": 10, "unit": "g"}
                ],
            },
        },
        IngredientDataset(tmp_path, ("ingredients.json",)),
    )

    summary = summarize_comparisons([comparison])

    assert summary["ingredientMatchRate"] == 1
    assert summary["nutritionCoverage"] == 1
    assert summary["meanAbsolutePercentageError"] == 0


def test_near_zero_reference_is_kept_for_mae_but_excluded_from_mape():
    metrics = calculate_error_metrics(
        [
            {
                "expectedDatasetDerived": 1e-8,
                "absoluteError": 1.0,
                "absolutePercentageError": None,
                "symmetricAbsolutePercentageError": 200.0,
            }
        ]
    )

    assert metrics["validComparisonCount"] == 1
    assert metrics["meanAbsoluteError"] == 1
    assert metrics["meanAbsolutePercentageError"] is None
    assert metrics["nearZeroReferenceCount"] == 1


def test_mismatched_codes_reduce_coverage_without_treating_missing_as_zero(tmp_path):
    (tmp_path / "ingredients.json").write_text(
        json.dumps(
            [
                {
                    "name": "A",
                    "nutritionValue": [
                        {"name": "Protein", "label": "NW-PROT-101", "value": 10, "unit": "g"}
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    comparison = compare_recipe_nutrition(
        {
            "id": 1,
            "result": {
                "title": "A",
                "servings": 1,
                "ingredients": [{"food": "A", "weight": 100}],
                "nutrients": [
                    {"name": "Energy", "label": "NW-EN-302", "quantity": 10, "unit": "kcal"}
                ],
            },
        },
        IngredientDataset(tmp_path, ("ingredients.json",)),
    )

    assert comparison["nutritionCoverage"] == 0
    assert comparison["validComparisonCount"] == 0
    assert comparison["missingGeneratedNutrientCount"] == 1
    assert comparison["missingSourceNutrientCount"] == 1


def test_documented_invalid_outlier_is_excluded_and_reported_in_sensitivity_view(tmp_path):
    (tmp_path / "ingredients.json").write_text(
        json.dumps(
            [
                {
                    "name": "Butter",
                    "nutritionValue": [
                        {"name": "Cholesterol", "label": "NW-CHO-101", "value": 230, "unit": "g"}
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    comparison = compare_recipe_nutrition(
        {
            "id": 1,
            "result": {
                "title": "Butter",
                "servings": 1,
                "ingredients": [{"food": "Butter", "weight": 100}],
                "nutrients": [
                    {"name": "Cholesterol", "label": "NW-CHO-101", "quantity": 230, "unit": "g"}
                ],
            },
        },
        IngredientDataset(tmp_path, ("ingredients.json",)),
    )

    assert comparison["expectedNutrientCount"] == 0
    assert comparison["excludedInvalidCount"] == 1
    assert len(comparison["legacyThresholdExclusions"]) == 1
    assert comparison["includingDocumentedInvalid"]["validComparisonCount"] == 1


@pytest.mark.parametrize("content", ["", "[", "[NaN]", '[{"id": 1, "id": 2}]', "{}"])
def test_report_input_loader_rejects_invalid_json_without_exposing_path(tmp_path, content):
    path = tmp_path / "recipes.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError) as caught:
        load_json_array(path)

    assert str(tmp_path) not in str(caught.value)
