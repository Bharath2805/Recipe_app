from __future__ import annotations

import pytest

from recipe_appp.nutrition import NutritionAggregator
from recipe_appp.nutrition_sources import get_authoritative_nutrition_index


def test_authoritative_mapping_counts_keep_ambiguous_and_unmapped_visible():
    index = get_authoritative_nutrition_index()
    counts = index.mapping_counts()

    assert counts["verified_exact"] == 2
    assert counts["verified_alias"] == 1
    assert counts["ambiguous"] == 2
    assert counts["unmapped"] == 1
    assert counts["rejected"] == 1


def test_authoritative_index_uses_curated_aliases_but_never_ambiguous_terms():
    index = get_authoritative_nutrition_index()

    apple = index.find_verified_ingredient(" Apple ")
    milk = index.find_verified_ingredient("milk")
    dry_rice = index.find_verified_ingredient("rice")
    cooked_rice = index.find_verified_ingredient("cooked white rice")

    assert apple is not None
    assert apple["_authoritativeSource"]["sourceFoodId"] == "1750340"
    assert milk is None
    assert dry_rice is None
    assert cooked_rice is not None
    assert cooked_rice["_authoritativeSource"]["preparationState"] == "cooked, enriched"


def test_authoritative_fixture_aggregation_is_traceable_and_scaled():
    index = get_authoritative_nutrition_index()

    def source_for(record):
        return index.source_for_ingredient_record(record) or "unknown"

    result = NutritionAggregator(index.find_verified_ingredient, source_for).aggregate(
        [{"food": "cooked white rice", "weight": 200}],
        "2",
    )

    energy = next(item for item in result.nutrients if item["label"] == "NW-EN-301")
    carbs = next(item for item in result.nutrients if item["label"] == "NW-CARB-101")

    assert result.complete is True
    assert result.source_records == [
        {"ingredient": "White rice, cooked", "file": "FoodData Central:168878"}
    ]
    assert energy["quantity"] == pytest.approx(130)
    assert carbs["quantity"] == pytest.approx(28.17)


def test_authoritative_record_validation_has_no_quarantined_fixture_rows():
    index = get_authoritative_nutrition_index()

    assert index.validate_records() == []
