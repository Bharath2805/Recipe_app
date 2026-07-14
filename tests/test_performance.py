from __future__ import annotations

import time
import tracemalloc

import pytest

from recipe_appp.datasets import IngredientDataset
from recipe_appp.migration import build_migration_report
from recipe_appp.nutrition import NutritionAggregator
from recipe_appp.reporting import compute_recipe_statistics


@pytest.mark.performance
def test_offline_dataset_and_corpus_workflows_stay_within_smoke_limits(recipe_factory):
    tracemalloc.start()
    started = time.perf_counter()
    dataset = IngredientDataset()
    dataset_seconds = time.perf_counter() - started
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    entries = [
        {
            "id": index,
            "inputs": {"cuisine": "WORLD", "meal_type": "DINNER"},
            "result": recipe_factory(title=f"Performance fixture {index}"),
        }
        for index in range(50)
    ]
    started = time.perf_counter()
    migration = build_migration_report(entries)
    migration_seconds = time.perf_counter() - started
    started = time.perf_counter()
    statistics = compute_recipe_statistics(entries)
    statistics_seconds = time.perf_counter() - started

    assert len(dataset.records) > 0
    assert migration["summary"]["totalRecords"] == len(entries)
    assert statistics["recordCount"] == len(entries)
    assert dataset_seconds < 10
    assert migration_seconds < 10
    assert statistics_seconds < 10
    assert peak_bytes < 512 * 1024 * 1024


@pytest.mark.performance
def test_large_recipe_aggregation_is_bounded_and_deterministic():
    source = {
        "name": "Fixture",
        "nutritionValue": [
            {"name": "Protein", "label": "NW-PROT-101", "value": 10, "unit": "g"},
            {"name": "Energy", "label": "NW-EN-302", "value": 100, "unit": "kcal"},
        ],
    }
    lookup_count = 0

    def lookup(_name):
        nonlocal lookup_count
        lookup_count += 1
        return source

    ingredients = [
        {"food": f"Fixture {index}", "weight": 100 + index}
        for index in range(100)
    ]
    aggregator = NutritionAggregator(lookup)

    started = time.perf_counter()
    result = aggregator.aggregate(ingredients, 10)
    elapsed = time.perf_counter() - started

    assert result.complete is True
    assert len(result.nutrients) == 2
    assert lookup_count == 100
    assert elapsed < 2
