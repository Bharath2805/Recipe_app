from __future__ import annotations

from dataclasses import replace

import pytest

from recipe_appp.crew import CSVDataManager
from recipe_appp.nutrition import NutritionAggregator
from recipe_appp.nutrition_sources import (
    AuthoritativeNutritionIndex,
    get_authoritative_nutrition_index,
    get_strict_ingredient_catalog,
)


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


def test_verified_ingredient_search_suggests_specific_records_without_verifying_ambiguity():
    index = get_authoritative_nutrition_index()

    rice_results = index.search_verified_ingredients("rice")
    milk_results = index.search_verified_ingredients("milk")

    assert [item["name"] for item in rice_results] == ["White rice, cooked"]
    assert index.verified_ingredient_match("rice") is None
    assert index.verified_ingredient_match("cooked white rice") == rice_results[0]
    assert milk_results == []


def test_verified_ingredient_search_supports_aliases_and_bounded_browse_results():
    index = get_authoritative_nutrition_index()

    assert index.search_verified_ingredients("fuji")[0]["name"] == "Apple, raw with skin"
    assert index.search_verified_ingredients("chicken", limit=1)[0]["source_food_id"] == "171077"
    assert len(index.search_verified_ingredients("", limit=2)) == 2


def test_strict_catalog_adds_usable_local_records_and_keeps_blockers_closed():
    catalog = get_strict_ingredient_catalog()

    sugar = catalog.exact_match("Sugar")

    assert catalog.total_available == 251
    assert sugar is not None
    assert sugar["mapping_status"] == "local_exact"
    assert sugar["source"] == "Local nutrition dataset"
    assert catalog.exact_match("milk") is None
    assert catalog.exact_match("cabbage") is None
    assert catalog.exact_match("Shrimps") is None
    assert catalog.exact_match("Rolled oats") is None
    assert catalog.exact_match("Rabbit") is None
    assert catalog.exact_match("raw Sugar") is None
    assert any(item["name"].startswith("Milk ") for item in catalog.search("milk"))


def test_every_advertised_strict_choice_validates_and_aggregates_cleanly():
    catalog = get_strict_ingredient_catalog()
    manager = CSVDataManager()

    for item in catalog.all_items():
        name = str(item["name"])
        validation = manager.validate_ingredients([name], require_clean_nutrition=True)
        aggregation = manager.aggregate_nutrition(
            [{"food": name, "weight": 100}],
            1,
        )
        nutrients = aggregation.nutrients

        assert catalog.exact_match(name) is not None, name
        assert validation["all_valid"] is True, name
        assert nutrients, name
        assert aggregation.complete, name


def test_authoritative_alias_collision_is_fail_closed():
    original = get_authoritative_nutrition_index()
    rice_mapping = next(
        mapping
        for mapping in original.mappings
        if mapping.canonical_display_name == "White rice, cooked"
    )
    collision = replace(rice_mapping, aliases=(*rice_mapping.aliases, "apple"))
    index = AuthoritativeNutritionIndex(
        records=list(original.records_by_key.values()),
        mappings=[*original.mappings, collision],
        nutrient_mappings=original.nutrient_mappings,
        source_metadata=original.source_metadata,
    )

    mapping = index.mapping_for("apple")

    assert mapping is not None
    assert mapping.mapping_status == "ambiguous"
    assert index.find_verified_ingredient("apple") is None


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


def _known_ingredient_name() -> str:
    return str(get_strict_ingredient_catalog().all_items()[0]["name"])


def test_aggregate_nutrition_returns_independent_results_per_call():
    manager = CSVDataManager()
    name = _known_ingredient_name()

    good = manager.aggregate_nutrition([{"food": name, "weight": 100}], 1)
    bad = manager.aggregate_nutrition([{"food": "zzz-not-a-real-food-xyz", "weight": 100}], 1)

    assert good.complete is True
    assert bad.complete is False
    assert good is not bad


def test_aggregate_nutrition_does_not_carry_state_across_success_and_failure():
    manager = CSVDataManager()
    name = _known_ingredient_name()

    # success -> failure -> success and failure -> success must each reflect their
    # own input, never a previous call's aggregation.
    assert manager.aggregate_nutrition([{"food": name, "weight": 100}], 1).complete is True
    assert manager.aggregate_nutrition([{"food": "zzz-nope", "weight": 100}], 1).complete is False
    assert manager.aggregate_nutrition([{"food": name, "weight": 100}], 1).complete is True
    assert manager.aggregate_nutrition([{"food": "zzz-nope", "weight": 100}], 1).complete is False


@pytest.mark.concurrency
def test_aggregate_nutrition_is_safe_under_shared_concurrent_use():
    import threading

    manager = CSVDataManager()
    name = _known_ingredient_name()
    outcomes: dict[str, bool] = {}

    def run(key: str, ingredients: list[dict[str, object]], expected: bool) -> None:
        for _ in range(25):
            if manager.aggregate_nutrition(ingredients, 1).complete is not expected:
                outcomes[key] = False
                return
        outcomes.setdefault(key, True)

    threads = [
        threading.Thread(target=run, args=("good", [{"food": name, "weight": 100}], True)),
        threading.Thread(target=run, args=("bad", [{"food": "zzz-nope", "weight": 100}], False)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert outcomes == {"good": True, "bad": True}
