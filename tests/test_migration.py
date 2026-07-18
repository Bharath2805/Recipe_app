from __future__ import annotations

import json
from copy import deepcopy

import pytest

from recipe_appp.migration import (
    build_migration_report,
    build_validated_corpus,
    migrate_legacy_recipe,
)
from recipe_appp.models import validate_recipe_json_structure


def _legacy_entries(recipe_factory):
    recipe = recipe_factory(title="Current legacy record")
    reversed_nutrients = recipe_factory(
        title="Reversed nutrients",
        nutrients=[
            {"name": "NW-EN-302", "label": "Energy", "quantity": 300, "unit": "KCAL"},
            {"name": "NW-PROT-101", "label": "Protein", "quantity": 20, "unit": "G"},
        ],
    )
    measurement_recipe = recipe_factory(
        title="Legacy measurement field",
        ingredients=[
            {
                "text": "1 cup milk",
                "quantity": 1,
                "measurement": "cup",
                "food": "milk",
                "weight": 240,
            }
        ],
    )
    partial_recipe = recipe_factory(title="Partial migration")
    partial_recipe["ingredients"][0]["quantity"] = "to taste"
    raw_recipe = json.dumps(recipe_factory(title="Raw legacy JSON"), indent=2).replace(
        '"quantity": 200,', '"quantity": 1/2, // legacy', 1
    )
    return [
        {"id": 1, "inputs": {"cuisine": "WORLD", "meal_type": "DINNER"}, "result": recipe},
        {
            "id": 2,
            "inputs": {"cuisine": "WORLD", "meal_type": "DINNER"},
            "result": reversed_nutrients,
        },
        {
            "id": 3,
            "inputs": {"cuisine": "WORLD", "meal_type": "DINNER"},
            "result": measurement_recipe,
        },
        {
            "id": 4,
            "inputs": {"cuisine": "WORLD", "meal_type": "DINNER"},
            "result": partial_recipe,
        },
        {
            "id": 5,
            "inputs": {"cuisine": "WORLD", "meal_type": "DINNER"},
            "result": {"raw_result": raw_recipe},
        },
    ]


def test_legacy_migration_preserves_original_and_records_each_safe_change(recipe_factory):
    recipe = recipe_factory(
        ingredients=[
            {
                "text": "1 cup milk",
                "quantity": 1,
                "measurement": "cup",
                "food": "milk",
                "weight": 240,
            }
        ],
        nutritionLabels=["DAIRY_FREE"],
        nutrients=[
            {"name": "NW-EN-302", "label": "Energy", "quantity": 100, "unit": "KCAL"}
        ],
    )
    original = deepcopy(recipe)

    migration = migrate_legacy_recipe({"id": 1, "result": recipe})

    assert recipe == original
    assert migration.schema_valid is True
    assert migration.migrated is not None
    assert migration.migrated["ingredients"][0]["measure"] == "cup"
    assert migration.migrated["nutrients"][0]["label"] == "NW-EN-302"
    assert migration.migrated["nutrients"][0]["unit"] == "kcal"
    assert migration.migrated["nutritionLabels"] == []
    assert migration.migrated["validationWarnings"]
    assert len(migration.transformations) >= 4


def test_migration_does_not_guess_missing_ingredient_values(recipe_factory):
    recipe = recipe_factory()
    recipe["ingredients"][0]["quantity"] = "to taste"

    migration = migrate_legacy_recipe({"result": recipe})

    assert migration.status == "partial"
    assert migration.migrated["ingredients"][0]["quantity"] == "to taste"
    assert any("quantity" in error for error in migration.errors)


def test_legacy_raw_json_recovery_is_bounded_to_comments_and_numeric_fractions(recipe_factory):
    recipe = recipe_factory()
    recipe["ingredients"][0]["quantity"] = 0.5
    raw = json.dumps(recipe, indent=2).replace(
        '"quantity": 0.5,', '"quantity": 1/2, // legacy'
    )

    migration = migrate_legacy_recipe({"result": {"raw_result": raw}})

    assert migration.parsed is True
    assert migration.schema_valid is True
    assert migration.migrated["ingredients"][0]["quantity"] == 0.5
    assert {item["action"] for item in migration.transformations} >= {
        "removed legacy JSON line comments outside strings",
        "evaluated unquoted numeric fraction literals",
    }


def test_legacy_migration_counts_are_reproducible(recipe_factory):
    report = build_migration_report(_legacy_entries(recipe_factory))

    assert report["summary"] == {
        "totalRecords": 5,
        "originalParsedRecords": 4,
        "validWithoutMigration": 1,
        "migratedParsedRecords": 5,
        "schemaValidRecords": 4,
        "partiallyMigratedRecords": 1,
        "unrecoverableRecords": 0,
        "duplicateRecipeIdGroups": 0,
        "recordsWithDuplicateRecipeIds": 0,
    }
    assert report["transformationCounts"][
        "swapped legacy nutrient name/label orientation"
    ] == 2
    assert report["transformationCounts"]["renamed unambiguous legacy field to measure"] == 1


@pytest.mark.regression
def test_migration_is_idempotent_for_already_current_recipe(recipe_factory):
    recipe = recipe_factory()

    first = migrate_legacy_recipe(recipe)
    second = migrate_legacy_recipe(first.migrated)

    assert first.schema_valid is True
    assert second.schema_valid is True
    assert second.migrated == first.migrated
    assert second.transformations == []


@pytest.mark.regression
def test_migration_never_rewrites_labels_without_dairy_contradiction(recipe_factory):
    # Duplicate or oddly typed labels must survive migration untouched unless a
    # deterministic dairy contradiction is actually being removed; anything else
    # would be a silent repair recorded under the wrong transformation.
    recipe = recipe_factory(nutritionLabels=["HIGH_PROTEIN", "HIGH_PROTEIN"])

    migration = migrate_legacy_recipe({"result": recipe})

    assert migration.migrated["nutritionLabels"] == ["HIGH_PROTEIN", "HIGH_PROTEIN"]
    assert all(
        transformation["action"] != "removed deterministic dairy-label contradiction"
        for transformation in migration.transformations
    )


def test_migration_does_not_guess_ambiguous_partially_reversed_nutrients(recipe_factory):
    recipe = recipe_factory(
        nutrients=[
            {"name": "NW-EN-301", "label": "NW-EN-302", "quantity": 100, "unit": "kcal"},
            {"name": "Energy", "label": "Calories", "quantity": 100, "unit": "kcal"},
        ]
    )

    migrated = migrate_legacy_recipe(recipe)

    assert migrated.status == "partial"
    assert migrated.migrated["nutrients"] == recipe["nutrients"]
    assert len([warning for warning in migrated.warnings if "orientation" in warning]) == 2


def test_migration_report_identifies_duplicate_ids_without_renumbering(recipe_factory):
    entries = [
        {"id": 4, "result": recipe_factory(title="First")},
        {"id": 4, "result": recipe_factory(title="Second")},
        {"id": "4", "result": recipe_factory(title="String ID")},
    ]

    report = build_migration_report(entries)

    assert report["summary"]["duplicateRecipeIdGroups"] == 1
    assert report["summary"]["recordsWithDuplicateRecipeIds"] == 2
    assert report["duplicateRecipeIds"] == [
        {"id": 4, "idType": "int", "count": 2, "positions": [0, 1]}
    ]
    assert [record["id"] for record in report["records"]] == [4, 4, "4"]


@pytest.mark.integration
def test_validated_corpus_contains_only_reloadable_current_schema_records(recipe_factory):
    corpus = build_validated_corpus(_legacy_entries(recipe_factory))

    assert corpus["summary"] == {
        "sourceRecordCount": 5,
        "includedRecordCount": 4,
        "excludedRecordCount": 1,
        "duplicateRecipeIdGroups": 0,
    }
    assert len(corpus["records"]) == 4
    assert len(corpus["exclusions"]) == 1
    assert all(
        record["recipe"] is not None
        and record["sourcePosition"] >= 0
        and record["transformations"] is not None
        and validate_recipe_json_structure(record["recipe"])["valid"]
        for record in corpus["records"]
    )
