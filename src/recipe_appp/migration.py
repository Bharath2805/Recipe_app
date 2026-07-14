from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from .allergens import reconcile_dairy_free_labels
from .models import validate_recipe_json_structure
from .nutrition import NUTRIENT_CODE_PATTERN, normalize_unit
from .serialization import extract_json_value, strict_json_loads


@dataclass
class LegacyRecipeMigration:
    original: Any
    migrated: dict[str, Any] | None = None
    transformations: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    parsed: bool = False
    schema_valid: bool = False

    @property
    def status(self) -> str:
        if self.schema_valid:
            return "valid"
        if self.parsed:
            return "partial"
        return "unrecoverable"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "parsed": self.parsed,
            "schemaValid": self.schema_valid,
            "original": self.original,
            "migrated": self.migrated,
            "transformations": self.transformations,
            "warnings": self.warnings,
            "errors": self.errors,
        }


def _map_outside_json_strings(
    value: str,
    transform: Callable[[str], tuple[str, int]],
) -> tuple[str, int]:
    output: list[str] = []
    outside: list[str] = []
    in_string = False
    escaped = False
    count = 0

    def flush() -> None:
        nonlocal count
        if not outside:
            return
        transformed, found = transform("".join(outside))
        output.append(transformed)
        count += found
        outside.clear()

    for character in value:
        if in_string:
            output.append(character)
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            flush()
            output.append(character)
            in_string = True
        else:
            outside.append(character)
    flush()
    return "".join(output), count


def _strip_line_comments(value: str) -> tuple[str, int]:
    output: list[str] = []
    index = 0
    in_string = False
    escaped = False
    count = 0
    while index < len(value):
        character = value[index]
        if in_string:
            output.append(character)
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            index += 1
            continue
        if character == '"':
            in_string = True
            output.append(character)
            index += 1
            continue
        if character == "/" and index + 1 < len(value) and value[index + 1] == "/":
            count += 1
            index += 2
            while index < len(value) and value[index] not in "\r\n":
                index += 1
            continue
        output.append(character)
        index += 1
    return "".join(output), count


def _replace_numeric_fractions(value: str) -> tuple[str, int]:
    pattern = re.compile(r"(?<![\w.])([+-]?\d+)\s*/\s*(\d+)(?=\s*[,}\]])")

    def transform(segment: str) -> tuple[str, int]:
        found = 0

        def replacement(match: re.Match[str]) -> str:
            nonlocal found
            denominator = int(match.group(2))
            if denominator == 0:
                return match.group(0)
            found += 1
            return str(int(match.group(1)) / denominator)

        return pattern.sub(replacement, segment), found

    return _map_outside_json_strings(value, transform)


def _extract_legacy_recipe(
    value: Any,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], list[str]]:
    transformations: list[dict[str, Any]] = []
    errors: list[str] = []
    parsed = extract_json_value(value)
    if isinstance(parsed, dict) and "result" in parsed and not any(
        key in parsed for key in ("title", "ingredients", "nutrients")
    ):
        parsed = extract_json_value(parsed["result"])

    raw_result = parsed.get("raw_result") if isinstance(parsed, dict) else None
    if isinstance(parsed, dict) and isinstance(raw_result, str) and not any(
        key in parsed for key in ("title", "ingredients", "nutrients")
    ):
        cleaned, comment_count = _strip_line_comments(raw_result)
        if comment_count:
            transformations.append(
                {
                    "field": "result.raw_result",
                    "action": "removed legacy JSON line comments outside strings",
                    "count": comment_count,
                }
            )
        cleaned, fraction_count = _replace_numeric_fractions(cleaned)
        if fraction_count:
            transformations.append(
                {
                    "field": "result.raw_result",
                    "action": "evaluated unquoted numeric fraction literals",
                    "count": fraction_count,
                }
            )
        try:
            parsed = strict_json_loads(cleaned)
        except (json.JSONDecodeError, ValueError) as exc:
            errors.append(f"legacy raw_result could not be parsed: {exc}")
            return None, transformations, errors

    if not isinstance(parsed, dict) or not any(
        key in parsed for key in ("title", "ingredients", "nutrients")
    ):
        errors.append("recipe result could not be parsed as an object")
        return None, transformations, errors
    return deepcopy(parsed), transformations, errors


def migrate_legacy_recipe(value: Any) -> LegacyRecipeMigration:
    result = LegacyRecipeMigration(original=deepcopy(value))
    recipe, parsing_transformations, parsing_errors = _extract_legacy_recipe(value)
    result.transformations.extend(parsing_transformations)
    result.errors.extend(parsing_errors)
    if recipe is None:
        return result

    result.parsed = True
    ingredients = recipe.get("ingredients")
    if isinstance(ingredients, list):
        for index, ingredient in enumerate(ingredients):
            if not isinstance(ingredient, dict):
                continue
            if "measure" not in ingredient and isinstance(ingredient.get("measurement"), str):
                ingredient["measure"] = ingredient.pop("measurement")
                result.transformations.append(
                    {
                        "field": f"ingredients.{index}.measurement",
                        "action": "renamed unambiguous legacy field to measure",
                    }
                )

    nutrients = recipe.get("nutrients")
    if isinstance(nutrients, list):
        for index, nutrient in enumerate(nutrients):
            if not isinstance(nutrient, dict):
                continue
            name = str(nutrient.get("name", "")).strip()
            label = str(nutrient.get("label", "")).strip()
            name_is_code = NUTRIENT_CODE_PATTERN.fullmatch(name) is not None
            label_is_code = NUTRIENT_CODE_PATTERN.fullmatch(label) is not None
            if name_is_code and label and not label_is_code:
                nutrient["name"], nutrient["label"] = label, name
                result.transformations.append(
                    {
                        "field": f"nutrients.{index}",
                        "action": "swapped legacy nutrient name/label orientation",
                    }
                )
            elif name_is_code == label_is_code:
                result.warnings.append(
                    f"nutrients.{index}: orientation is not an unambiguous code/description pair"
                )
            unit = normalize_unit(nutrient.get("unit"))
            if unit is not None and nutrient.get("unit") != unit:
                nutrient["unit"] = unit
                result.transformations.append(
                    {
                        "field": f"nutrients.{index}.unit",
                        "action": "canonicalized supported nutrient unit spelling",
                    }
                )

    for field_name in ("nutritionLabels", "allergies"):
        labels = recipe.get(field_name)
        if not isinstance(labels, list):
            continue
        cleaned, warnings, _ = reconcile_dairy_free_labels(labels, ingredients)
        if cleaned != labels:
            removed = [item for item in labels if item not in cleaned]
            recipe[field_name] = cleaned
            result.transformations.append(
                {
                    "field": field_name,
                    "action": "removed deterministic dairy-label contradiction",
                    "values": removed,
                }
            )
            result.warnings.extend(warnings)

    if result.warnings:
        existing_warnings = recipe.get("validationWarnings")
        if not isinstance(existing_warnings, list):
            existing_warnings = []
        recipe["validationWarnings"] = list(
            dict.fromkeys(
                [item for item in existing_warnings if isinstance(item, str)]
                + result.warnings
            )
        )
        result.transformations.append(
            {
                "field": "validationWarnings",
                "action": "recorded unresolved migration and ingredient-label warnings",
            }
        )

    validation = validate_recipe_json_structure(recipe)
    result.migrated = recipe
    result.schema_valid = bool(validation["valid"])
    result.errors.extend(str(error) for error in validation["errors"])
    return result


def _extract_current_recipe(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    current: Any = value.get("result", value)
    for _ in range(3):
        parsed = extract_json_value(current)
        if not isinstance(parsed, dict):
            return None
        if any(key in parsed for key in ("title", "ingredients", "nutrients")):
            return deepcopy(parsed)
        if "result" not in parsed:
            return None
        current = parsed["result"]
    return None


def _normalize_orientation_only(recipe: dict[str, Any]) -> dict[str, Any]:
    normalized = deepcopy(recipe)
    nutrients = normalized.get("nutrients")
    if not isinstance(nutrients, list):
        return normalized
    for nutrient in nutrients:
        if not isinstance(nutrient, dict):
            continue
        name = str(nutrient.get("name", "")).strip()
        label = str(nutrient.get("label", "")).strip()
        if NUTRIENT_CODE_PATTERN.fullmatch(name) and label and not NUTRIENT_CODE_PATTERN.fullmatch(label):
            nutrient["name"], nutrient["label"] = label, name
        unit = normalize_unit(nutrient.get("unit"))
        if unit is not None:
            nutrient["unit"] = unit
    return normalized


def categorize_validation_error(error: str) -> str:
    text = error.casefold()
    if "nutrient" in text and ("valid nw code" in text or "stable nw nutrient code" in text):
        return "nutrient_orientation_or_code"
    if "cookingmethod" in text or "cooking method" in text:
        return "invalid_cooking_method"
    if "ingredients" in text and "quantity" in text:
        return "invalid_ingredient_quantity"
    if "ingredients" in text and "measure" in text:
        return "missing_ingredient_unit"
    if "ingredients" in text and "food" in text:
        return "missing_ingredient_text"
    if "ingredients" in text and "weight" in text:
        return "missing_ingredient_weight"
    if "servings" in text:
        return "invalid_servings"
    if "mealtype" in text or "meal type" in text:
        return "invalid_meal_type"
    if "dishtype" in text or "dish type" in text:
        return "invalid_dish_type"
    if "should be an array" in text or "list_type" in text:
        return "wrong_scalar_or_array_type"
    if "missing required field" in text or "field required" in text:
        return "missing_required_field"
    return "other_validation_error"


def build_migration_report(entries: Iterable[Any]) -> dict[str, Any]:
    entries = list(entries)
    identifier_groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    identifier_values: dict[tuple[str, str], Any] = {}
    for position, entry in enumerate(entries):
        if not isinstance(entry, dict) or "id" not in entry:
            continue
        identifier = entry["id"]
        key = (type(identifier).__name__, repr(identifier))
        identifier_groups[key].append(position)
        identifier_values[key] = identifier
    duplicate_identifiers = [
        {
            "id": identifier_values[key],
            "idType": key[0],
            "count": len(positions),
            "positions": positions,
        }
        for key, positions in sorted(identifier_groups.items())
        if len(positions) > 1
    ]
    duplicate_positions = {
        position
        for item in duplicate_identifiers
        for position in item["positions"]
    }
    records: list[dict[str, Any]] = []
    failure_recipes: dict[str, set[Any]] = defaultdict(set)
    current_failure_recipes: dict[str, set[Any]] = defaultdict(set)
    orientation_only_failure_recipes: dict[str, set[Any]] = defaultdict(set)
    transformation_counts: Counter[str] = Counter()
    original_parsed = 0
    valid_without_migration = 0

    for position, entry in enumerate(entries):
        identifier = entry.get("id") if isinstance(entry, dict) else None
        failure_identifier = identifier if identifier is not None else position
        current_recipe = _extract_current_recipe(entry)
        if current_recipe is not None:
            original_parsed += 1
            current_validation = validate_recipe_json_structure(current_recipe)
            valid_without_migration += int(current_validation["valid"])
            for error in current_validation["errors"]:
                current_failure_recipes[categorize_validation_error(str(error))].add(
                    failure_identifier
                )
            orientation_validation = validate_recipe_json_structure(
                _normalize_orientation_only(current_recipe)
            )
            for error in orientation_validation["errors"]:
                orientation_only_failure_recipes[
                    categorize_validation_error(str(error))
                ].add(failure_identifier)

        migrated = migrate_legacy_recipe(entry)
        if position in duplicate_positions:
            migrated.warnings.append(
                "recipe ID is duplicated in the migration input and requires manual resolution"
            )
        record = {"id": identifier, "position": position, **migrated.to_dict()}
        records.append(record)
        for transformation in migrated.transformations:
            transformation_counts[str(transformation.get("action", "unknown"))] += int(
                transformation.get("count", 1)
            )
        for error in migrated.errors:
            failure_recipes[categorize_validation_error(error)].add(
                identifier if identifier is not None else position
            )

    valid = sum(record["schemaValid"] for record in records)
    parsed = sum(record["parsed"] for record in records)
    failure_breakdown = [
        {
            "failure": category,
            "affectedRecipeCount": len(identifiers),
            "exampleRecipeIds": sorted(identifiers, key=str)[:10],
        }
        for category, identifiers in sorted(failure_recipes.items())
    ]

    def breakdown(groups: dict[str, set[Any]]) -> list[dict[str, Any]]:
        return [
            {
                "failure": category,
                "affectedRecipeCount": len(identifiers),
                "exampleRecipeIds": sorted(identifiers, key=str)[:10],
            }
            for category, identifiers in sorted(groups.items())
        ]

    return {
        "summary": {
            "totalRecords": len(records),
            "originalParsedRecords": original_parsed,
            "validWithoutMigration": valid_without_migration,
            "migratedParsedRecords": parsed,
            "schemaValidRecords": valid,
            "partiallyMigratedRecords": parsed - valid,
            "unrecoverableRecords": len(records) - parsed,
            "duplicateRecipeIdGroups": len(duplicate_identifiers),
            "recordsWithDuplicateRecipeIds": len(duplicate_positions),
        },
        "duplicateRecipeIds": duplicate_identifiers,
        "transformationCounts": dict(sorted(transformation_counts.items())),
        "currentFailureBreakdown": breakdown(current_failure_recipes),
        "orientationOnlyFailureBreakdown": breakdown(orientation_only_failure_recipes),
        "failureBreakdown": failure_breakdown,
        "records": records,
    }


def build_validated_corpus(entries: Iterable[Any]) -> dict[str, Any]:
    """Build a traceable corpus without mutating or silently repairing source records."""
    report = build_migration_report(entries)
    duplicate_positions = {
        position
        for item in report["duplicateRecipeIds"]
        for position in item["positions"]
    }
    records: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    for record in report["records"]:
        position = int(record["position"])
        if record["schemaValid"] and position not in duplicate_positions:
            records.append(
                {
                    "sourceId": record["id"],
                    "sourcePosition": position,
                    "transformations": deepcopy(record["transformations"]),
                    "warnings": list(record["warnings"]),
                    "recipe": deepcopy(record["migrated"]),
                }
            )
            continue
        reasons = list(record["errors"])
        if position in duplicate_positions:
            reasons.append("duplicate source recipe ID")
        exclusions.append(
            {
                "sourceId": record["id"],
                "sourcePosition": position,
                "migrationStatus": record["status"],
                "reasons": reasons,
            }
        )
    return {
        "summary": {
            "sourceRecordCount": report["summary"]["totalRecords"],
            "includedRecordCount": len(records),
            "excludedRecordCount": len(exclusions),
            "duplicateRecipeIdGroups": report["summary"]["duplicateRecipeIdGroups"],
        },
        "policy": {
            "sourceMutation": False,
            "schemaValidOnly": True,
            "duplicateIdsExcluded": True,
            "missingValueGuessing": False,
        },
        "records": records,
        "exclusions": exclusions,
    }
