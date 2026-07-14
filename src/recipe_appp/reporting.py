from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .allergens import DAIRY_FREE_LABELS, ingredient_dairy_findings
from .datasets import IngredientDataset, normalize_ingredient_name
from .models import REQUIRED_RECIPE_FIELDS, validate_recipe_json_structure
from .nutrition import (
    NutritionAggregator,
    convert_unit,
    count_nutrient_sources,
    normalize_nutrient_record,
    normalize_recipe_nutrients,
    parse_number,
    parse_weight_grams,
    unit_dimension,
)
from .serialization import extract_recipe_object, strict_json_loads

ENERGY_CODES = {"NW-EN-101", "NW-EN-301", "NW-EN-302"}
PROTEIN_CODES = {"NW-PROT-101"}
MAPE_REFERENCE_FLOOR = 1e-6
LEGACY_DAIRY_TERMS = {"butter", "casein", "cheese", "ghee", "milk", "whey", "yogurt"}


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_json_array(path: Path | str) -> list[Any]:
    source = Path(path)
    try:
        payload = strict_json_loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"Unable to load JSON array {source.name}: content is invalid") from exc
    if not isinstance(payload, list):
        raise ValueError(f"Expected a JSON array in {source.name}")
    return payload


def extract_recipe_result(entry: Any) -> dict[str, Any] | None:
    return extract_recipe_object(entry)


def _source_for_recipe(entry: dict[str, Any], recipe: dict[str, Any]) -> str:
    metadata = recipe.get("nutritionMetadata") or entry.get("nutrition_metadata") or {}
    source = metadata.get("source") if isinstance(metadata, dict) else None
    return source if source in {"dataset_derived", "ai_estimate", "unknown"} else "unknown"


def audit_dairy_label_conflicts(entries: Iterable[Any]) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    for position, entry in enumerate(entries):
        recipe = extract_recipe_result(entry)
        if recipe is None:
            continue
        labels = set(recipe.get("nutritionLabels", [])) | set(recipe.get("allergies", []))
        contradictory_labels = sorted(labels & DAIRY_FREE_LABELS)
        findings = ingredient_dairy_findings(recipe.get("ingredients"))
        clear = [item for item in findings if item["clearDairy"]]
        if not clear or not contradictory_labels:
            continue
        conflicts.append(
            {
                "recipeId": entry.get("id") if isinstance(entry, dict) else None,
                "position": position,
                "title": recipe.get("title"),
                "ingredients": recipe.get("ingredients"),
                "dietaryLabels": recipe.get("nutritionLabels", []),
                "allergyLabels": recipe.get("allergies", []),
                "contradictoryLabels": contradictory_labels,
                "findings": findings,
                "triggeringTerms": sorted({str(item["trigger"]) for item in clear}),
                "falsePositive": False,
                "ambiguousIngredient": False,
                "resolution": "remove contradictory dairy-free label in migrated copy",
                "warning": "Potential allergen detected; requires manual ingredient-label verification.",
            }
        )
    return conflicts


def count_legacy_lexical_dairy_conflicts(entries: Iterable[Any]) -> int:
    count = 0
    for entry in entries:
        recipe = extract_recipe_result(entry)
        if recipe is None:
            continue
        ingredient_tokens = set(
            normalize_ingredient_name(
                json.dumps(recipe.get("ingredients", []), ensure_ascii=False)
            ).replace("-", " ").split()
        )
        labels = set(recipe.get("nutritionLabels", [])) | set(recipe.get("allergies", []))
        count += bool(ingredient_tokens & LEGACY_DAIRY_TERMS and labels & DAIRY_FREE_LABELS)
    return count


def compute_recipe_statistics(entries: Iterable[Any]) -> dict[str, Any]:
    entries = list(entries)
    cuisines: Counter[str] = Counter()
    meal_types: Counter[str] = Counter()
    nutrition_labels: Counter[str] = Counter()
    allergy_observations: Counter[str] = Counter()
    energy_values: list[float] = []
    protein_values: list[float] = []
    source_counts = {"dataset_derived": 0, "ai_estimate": 0, "unknown": 0}
    present_slots = 0
    total_slots = len(entries) * len(REQUIRED_RECIPE_FIELDS)
    parsed_count = 0
    schema_valid_count = 0
    invalid_nutrient_count = 0
    legacy_orientation_swaps = 0
    missing_weight_count = 0
    outlier_count = 0
    validation_failure_count = 0
    potential_dairy_label_conflicts = 0
    dairy_false_positive_or_alternative_count = 0

    for entry in entries:
        if not isinstance(entry, dict):
            validation_failure_count += 1
            continue
        raw_inputs = entry.get("inputs")
        inputs: dict[str, Any] = raw_inputs if isinstance(raw_inputs, dict) else {}
        cuisines[str(inputs.get("cuisine") or "Unknown")] += 1
        meal_types[str(inputs.get("meal_type") or "Unknown")] += 1
        if "fail" in str(entry.get("status", "")).casefold():
            validation_failure_count += 1

        recipe = extract_recipe_result(entry)
        if recipe is None:
            continue
        parsed_count += 1
        present_slots += sum(field in recipe for field in REQUIRED_RECIPE_FIELDS)
        if validate_recipe_json_structure(recipe)["valid"]:
            schema_valid_count += 1

        source = _source_for_recipe(entry, recipe)
        nutrients, metadata = normalize_recipe_nutrients(recipe.get("nutrients"), source=source)
        invalid_nutrient_count += sum(
            issue.get("code") == "invalid_nutrient" for issue in metadata.get("issues", [])
        )
        legacy_orientation_swaps += len(metadata.get("transformations", []))
        counts = count_nutrient_sources(nutrients)
        for key, count in counts.items():
            source_counts[key] += count

        for nutrient in nutrients:
            quantity = parse_number(nutrient.get("quantity"))
            if quantity is None:
                continue
            if nutrient["label"] in ENERGY_CODES and unit_dimension(nutrient["unit"]) == "energy":
                energy_values.append(convert_unit(quantity, nutrient["unit"], "kcal"))
            if nutrient["label"] in PROTEIN_CODES and unit_dimension(nutrient["unit"]) == "mass":
                protein_values.append(convert_unit(quantity, nutrient["unit"], "g"))

        ingredients = recipe.get("ingredients")
        if isinstance(ingredients, list):
            for ingredient in ingredients:
                if not isinstance(ingredient, dict) or parse_weight_grams(ingredient.get("weight")).value is None:
                    missing_weight_count += 1

        for label in recipe.get("nutritionLabels", []):
            if isinstance(label, str):
                nutrition_labels[label] += 1
        for observation in recipe.get("allergies", []):
            if isinstance(observation, str):
                allergy_observations[observation] += 1

        reported_labels = set(recipe.get("nutritionLabels", [])) | set(recipe.get("allergies", []))
        dairy_findings = ingredient_dairy_findings(recipe.get("ingredients"))
        if any(item["clearDairy"] for item in dairy_findings) and reported_labels & DAIRY_FREE_LABELS:
            potential_dairy_label_conflicts += 1
        dairy_false_positive_or_alternative_count += sum(
            item["classification"] in {"false_positive", "plant_alternative", "negated"}
            for item in dairy_findings
        )

        nutrition_metadata = recipe.get("nutritionMetadata") or entry.get("nutrition_metadata")
        if isinstance(nutrition_metadata, dict):
            outlier_count += sum(
                issue.get("code") == "source_outlier"
                for issue in nutrition_metadata.get("issues", [])
                if isinstance(issue, dict)
            )

    return {
        "recordCount": len(entries),
        "parsedRecipeCount": parsed_count,
        "parseFailureCount": len(entries) - parsed_count,
        "schemaValidCount": schema_valid_count,
        "schemaCompleteness": present_slots / total_slots if total_slots else None,
        "energyPerServingKcal": {
            "count": len(energy_values),
            "mean": statistics.fmean(energy_values) if energy_values else None,
        },
        "proteinPerServingG": {
            "count": len(protein_values),
            "mean": statistics.fmean(protein_values) if protein_values else None,
        },
        "cuisines": dict(sorted(cuisines.items())),
        "mealTypes": dict(sorted(meal_types.items())),
        "nutritionLabels": dict(nutrition_labels.most_common()),
        "allergyObservations": dict(allergy_observations.most_common()),
        "nutritionSourceCounts": source_counts,
        "invalidNutrientCount": invalid_nutrient_count,
        "legacyOrientationSwapCount": legacy_orientation_swaps,
        "missingWeightCount": missing_weight_count,
        "outlierCount": outlier_count,
        "validationFailureCount": validation_failure_count,
        "potentialDairyLabelConflictCount": potential_dairy_label_conflicts,
        "legacyLexicalDairyLabelConflictCount": count_legacy_lexical_dairy_conflicts(entries),
        "dairyFalsePositiveOrAlternativeCount": dairy_false_positive_or_alternative_count,
    }


def render_statistics_report(metrics: dict[str, Any], source_path: Path | str) -> str:
    energy = metrics["energyPerServingKcal"]
    protein = metrics["proteinPerServingG"]
    lines = [
        "# Recipe Generation Report",
        "",
        f"- Timestamp (UTC): `{utc_timestamp()}`",
        f"- Source dataset: `{Path(source_path).resolve()}`",
        f"- Selection criteria: all {metrics['recordCount']} top-level records",
        "- Missing-data policy: missing and invalid values are counted and excluded from means",
        "- Outlier policy: only source values already marked `source_outlier` are counted; none are invented",
        "- Known limitation: historical records without provenance are classified as `unknown`",
        "",
        "## Metric Definitions",
        "",
        "- Schema completeness = present required-field slots / all required-field slots.",
        "- Schema valid count = recipes passing the current strict Pydantic contract.",
        "- Nutrition coverage here is represented by the number of valid values contributing to each mean.",
        "- Means are arithmetic means of normalized per-serving values; energy is converted to kcal and protein to g.",
        "- Label counts keep `nutritionLabels` and `allergies` separate.",
        "- Potential dairy-label conflicts use bounded named-ingredient classification with plant-alternative, false-positive, and negation exceptions; they still require manual review.",
        "",
        "## Results",
        "",
        f"- Parsed recipes: {metrics['parsedRecipeCount']} / {metrics['recordCount']}",
        f"- Schema-valid recipes: {metrics['schemaValidCount']} / {metrics['parsedRecipeCount']}",
        f"- Schema completeness: {metrics['schemaCompleteness']:.2%}" if metrics["schemaCompleteness"] is not None else "- Schema completeness: unavailable",
        f"- Invalid nutrient rows: {metrics['invalidNutrientCount']}",
        f"- Explicit legacy orientation swaps: {metrics['legacyOrientationSwapCount']}",
        f"- Missing ingredient weights: {metrics['missingWeightCount']}",
        f"- Flagged source outliers: {metrics['outlierCount']}",
        f"- Validation failures: {metrics['validationFailureCount']}",
        f"- Potential dairy-label conflicts: {metrics['potentialDairyLabelConflictCount']}",
        f"- Reproduced legacy lexical dairy-label conflicts: {metrics['legacyLexicalDairyLabelConflictCount']}",
        f"- Plant-alternative, false-positive, or negated dairy mentions excluded: {metrics['dairyFalsePositiveOrAlternativeCount']}",
        f"- Mean energy: {energy['mean']:.3f} kcal per serving from {energy['count']} recipes" if energy["mean"] is not None else "- Mean energy: unavailable",
        f"- Mean protein: {protein['mean']:.3f} g per serving from {protein['count']} recipes" if protein["mean"] is not None else "- Mean protein: unavailable",
        "",
        "## Nutrition Provenance",
        "",
    ]
    for source, count in metrics["nutritionSourceCounts"].items():
        lines.append(f"- `{source}`: {count} nutrient rows")
    lines.extend(["", "## Cuisine Distribution", ""])
    for label, count in metrics["cuisines"].items():
        lines.append(f"- {label}: {count}")
    lines.extend(["", "## Nutrition Labels", ""])
    for label, count in metrics["nutritionLabels"].items():
        lines.append(f"- `{label}`: {count}")
    return "\n".join(lines) + "\n"


def _nutrient_map(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {record["label"]: record for record in records}


def calculate_error_metrics(comparisons: Iterable[dict[str, Any]]) -> dict[str, Any]:
    rows = list(comparisons)
    absolute_errors = [float(item["absoluteError"]) for item in rows]
    percentage_errors = [
        float(item["absolutePercentageError"])
        for item in rows
        if item.get("absolutePercentageError") is not None
    ]
    symmetric_errors = [
        float(item["symmetricAbsolutePercentageError"])
        for item in rows
        if item.get("symmetricAbsolutePercentageError") is not None
    ]
    return {
        "validComparisonCount": len(rows),
        "meanAbsoluteError": statistics.fmean(absolute_errors) if absolute_errors else None,
        "medianAbsoluteError": statistics.median(absolute_errors) if absolute_errors else None,
        "meanAbsolutePercentageError": (
            statistics.fmean(percentage_errors) if percentage_errors else None
        ),
        "medianAbsolutePercentageError": (
            statistics.median(percentage_errors) if percentage_errors else None
        ),
        "symmetricMeanAbsolutePercentageError": (
            statistics.fmean(symmetric_errors) if symmetric_errors else None
        ),
        "mapeComparisonCount": len(percentage_errors),
        "nearZeroReferenceCount": sum(
            abs(float(item["expectedDatasetDerived"])) <= MAPE_REFERENCE_FLOOR
            for item in rows
        ),
        "maeUnitCaveat": (
            "Absolute errors retain each nutrient's comparison unit; aggregate MAE and median "
            "are descriptive only because mass and energy units are mixed."
        ),
    }


def _build_nutrient_comparisons(
    expected_map: dict[str, dict[str, Any]],
    actual_map: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], int, int]:
    common_codes = sorted(expected_map.keys() & actual_map.keys())
    comparisons: list[dict[str, Any]] = []
    incompatible_count = 0
    for code in common_codes:
        expected = expected_map[code]
        observed = actual_map[code]
        try:
            observed_in_expected_unit = convert_unit(
                float(observed["quantity"]), observed["unit"], expected["unit"]
            )
        except ValueError:
            incompatible_count += 1
            continue
        expected_quantity = float(expected["quantity"])
        absolute_error = abs(observed_in_expected_unit - expected_quantity)
        percentage_error = (
            absolute_error / abs(expected_quantity) * 100.0
            if abs(expected_quantity) > MAPE_REFERENCE_FLOOR
            else None
        )
        symmetric_denominator = abs(observed_in_expected_unit) + abs(expected_quantity)
        symmetric_error = (
            200.0 * absolute_error / symmetric_denominator
            if symmetric_denominator > MAPE_REFERENCE_FLOOR
            else None
        )
        comparisons.append(
            {
                "label": code,
                "name": expected["name"],
                "unit": expected["unit"],
                "expectedDatasetDerived": expected_quantity,
                "observedRecipe": observed_in_expected_unit,
                "absoluteError": absolute_error,
                "absolutePercentageError": percentage_error,
                "symmetricAbsolutePercentageError": symmetric_error,
                "mapeEligible": percentage_error is not None,
            }
        )
    return comparisons, incompatible_count, len(common_codes)


def _legacy_threshold_exclusions(
    entry: dict[str, Any],
    recipe: dict[str, Any],
    dataset: IngredientDataset,
    servings: float,
) -> list[dict[str, Any]]:
    exclusions: list[dict[str, Any]] = []
    ingredients = recipe.get("ingredients")
    if not isinstance(ingredients, list):
        return exclusions
    for ingredient in ingredients:
        if not isinstance(ingredient, dict):
            continue
        food = str(ingredient.get("food", "")).strip()
        candidates = dataset.candidates_for(food)
        if not candidates:
            match = dataset.match(food)
            if match.record is not None:
                candidates = dataset.candidates_for(str(match.record.get("name", "")))
        if not candidates:
            continue
        legacy_candidate = candidates[0]
        weight = parse_weight_grams(ingredient.get("weight")).value
        if weight is None:
            continue
        nutrients = legacy_candidate["record"].get("nutritionValue")
        if not isinstance(nutrients, list):
            continue
        seen_codes: set[str] = set()
        for nutrient in nutrients:
            normalized = normalize_nutrient_record(nutrient)
            if normalized.record is None:
                continue
            item = normalized.record
            code = str(item["label"])
            if code in seen_codes:
                continue
            seen_codes.add(code)
            dimension = unit_dimension(str(item["unit"]))
            above_old_threshold = (
                dimension == "energy"
                and convert_unit(float(item["quantity"]), str(item["unit"]), "kcal") > 900
            ) or (
                dimension == "mass"
                and convert_unit(float(item["quantity"]), str(item["unit"]), "g") > 100.000001
            )
            if not above_old_threshold:
                continue
            reason = "failed the historical universal per-100-g threshold"
            if code == "NW-CHO-101" and str(item["unit"]) == "g":
                reason = (
                    "documented unit defect: cholesterol is g here while local US/EF "
                    "records use mg; source value is quarantined, not converted"
                )
            exclusions.append(
                {
                    "recipeId": entry.get("id"),
                    "recipe": recipe.get("title"),
                    "ingredient": food,
                    "nutrient": item["name"],
                    "nutrientCode": code,
                    "sourceFile": str(legacy_candidate["sourceFile"]),
                    "sourceValue": item["quantity"],
                    "unit": item["unit"],
                    "calculatedPerServingValue": float(item["quantity"]) * weight / 100.0 / servings,
                    "reasonExcluded": reason,
                }
            )
    return exclusions


def _inclusive_expected_map(
    expected_map: dict[str, dict[str, Any]],
    exclusions: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    inclusive = {code: dict(value) for code, value in expected_map.items()}
    for exclusion in exclusions:
        code = str(exclusion["nutrientCode"])
        contribution = float(exclusion["calculatedPerServingValue"])
        unit = str(exclusion["unit"])
        if code in inclusive:
            try:
                contribution = convert_unit(contribution, unit, str(inclusive[code]["unit"]))
            except ValueError:
                continue
            inclusive[code]["quantity"] = float(inclusive[code]["quantity"]) + contribution
        else:
            inclusive[code] = {
                "name": exclusion["nutrient"],
                "label": code,
                "quantity": contribution,
                "unit": unit,
            }
    return inclusive


def compare_recipe_nutrition(
    entry: dict[str, Any],
    dataset: IngredientDataset,
) -> dict[str, Any]:
    recipe = extract_recipe_result(entry)
    if recipe is None:
        return {"recipeId": entry.get("id"), "error": "recipe result could not be parsed"}

    ingredients = recipe.get("ingredients")
    servings = recipe.get("servings") or (entry.get("inputs") or {}).get("servings")
    aggregation = NutritionAggregator(dataset.find, dataset.source_for).aggregate(
        ingredients,
        servings,
        serving_fallback=1.0,
    )
    source = _source_for_recipe(entry, recipe)
    actual, actual_metadata = normalize_recipe_nutrients(recipe.get("nutrients"), source=source)
    expected_map = _nutrient_map(aggregation.nutrients)
    actual_map = _nutrient_map(actual)
    comparisons, incompatible_count, common_code_count = _build_nutrient_comparisons(
        expected_map, actual_map
    )
    error_metrics = calculate_error_metrics(comparisons)
    ingredient_count = len(ingredients) if isinstance(ingredients, list) else 0
    ingredient_matches = [
        dataset.match(str(item.get("food", "")))
        for item in ingredients
        if isinstance(item, dict)
    ] if isinstance(ingredients, list) else []
    ambiguous_count = sum(item.ambiguous for item in ingredient_matches)
    legacy_exclusions = _legacy_threshold_exclusions(
        entry, recipe, dataset, aggregation.servings
    )
    inclusive_expected = _inclusive_expected_map(expected_map, legacy_exclusions)
    inclusive_comparisons, inclusive_incompatible, _ = _build_nutrient_comparisons(
        inclusive_expected, actual_map
    )
    mode = str((entry.get("inputs") or {}).get("validation_mode") or "unknown").casefold()
    if mode not in {"strict", "flexible", "fusion"}:
        mode = "unknown"
    excluded_issue_codes = {
        "conflicting_duplicate_nutrient",
        "corrupt_source_nutrient",
        "incompatible_nutrient_units",
        "invalid_source_nutrient",
        "source_outlier",
    }
    return {
        "recipeId": entry.get("id"),
        "title": recipe.get("title", "Unknown"),
        "servingsUsed": aggregation.servings,
        "ingredientMatchRate": (
            aggregation.matched_ingredients / ingredient_count if ingredient_count else None
        ),
        "nutritionCoverage": len(comparisons) / len(expected_map) if expected_map else None,
        **error_metrics,
        "validationMode": mode,
        "observedNutritionSource": source,
        "matchedIngredientCount": aggregation.matched_ingredients,
        "totalIngredientCount": ingredient_count,
        "missingIngredients": aggregation.missing_ingredients,
        "missingWeightCount": aggregation.missing_weight_count,
        "expectedNutrientCount": len(expected_map),
        "observedNutrientCount": len(actual_map),
        "commonNutrientCodeCount": common_code_count,
        "commonNutrientCount": len(comparisons),
        "missingGeneratedNutrientCount": len(expected_map.keys() - actual_map.keys()),
        "missingSourceNutrientCount": len(actual_map.keys() - expected_map.keys()),
        "incompatibleUnitCount": incompatible_count,
        "ambiguousIngredientCount": ambiguous_count,
        "unmatchedIngredientCount": ingredient_count - aggregation.matched_ingredients,
        "outlierCount": sum(issue.get("code") == "source_outlier" for issue in aggregation.issues),
        "invalidSourceRecordCount": sum(
            issue.get("code") in excluded_issue_codes for issue in aggregation.issues
        ),
        "excludedInvalidCount": sum(
            issue.get("code") in excluded_issue_codes for issue in aggregation.issues
        ),
        "legacyThresholdExclusions": legacy_exclusions,
        "includingDocumentedInvalid": {
            **calculate_error_metrics(inclusive_comparisons),
            "nutritionCoverage": (
                len(inclusive_comparisons) / len(inclusive_expected)
                if inclusive_expected
                else None
            ),
            "incompatibleUnitCount": inclusive_incompatible,
            "includedInvalidOccurrenceCount": len(legacy_exclusions),
            "policy": "sensitivity analysis only; documented-invalid values remain quarantined at runtime",
        },
        "actualNormalization": actual_metadata,
        "aggregationMetadata": aggregation.metadata(),
        "nutrientComparisons": comparisons,
        "inclusiveNutrientComparisons": inclusive_comparisons,
    }


def summarize_comparisons(comparisons: list[dict[str, Any]]) -> dict[str, Any]:
    valid = [item for item in comparisons if "error" not in item]
    ingredient_total = sum(item["totalIngredientCount"] for item in valid)
    matched_total = sum(item["matchedIngredientCount"] for item in valid)
    expected_total = sum(item["expectedNutrientCount"] for item in valid)
    valid_comparison_total = sum(item["commonNutrientCount"] for item in valid)
    all_rows = [row for item in valid for row in item["nutrientComparisons"]]
    inclusive_rows = [row for item in valid for row in item["inclusiveNutrientComparisons"]]
    metrics = calculate_error_metrics(all_rows)
    inclusive_metrics = calculate_error_metrics(inclusive_rows)

    nutrient_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in all_rows:
        nutrient_groups[str(row["label"])].append(row)
    error_by_nutrient = {
        code: {
            **calculate_error_metrics(rows),
            "name": rows[0]["name"],
            "unit": rows[0]["unit"],
        }
        for code, rows in sorted(nutrient_groups.items())
    }

    source_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in valid:
        source_groups[str(item["observedNutritionSource"])].extend(item["nutrientComparisons"])

    mode_results: dict[str, dict[str, Any]] = {}
    for mode in ("strict", "flexible", "fusion"):
        mode_items = [item for item in valid if item["validationMode"] == mode]
        mode_rows = [row for item in mode_items for row in item["nutrientComparisons"]]
        mode_expected = sum(item["expectedNutrientCount"] for item in mode_items)
        if not mode_items:
            mode_results[mode] = {
                "availability": "unavailable",
                "recordCount": 0,
                "reason": "no real records for this mode in the selected evaluation range",
            }
        else:
            mode_results[mode] = {
                "availability": "available",
                "recordCount": len(mode_items),
                "nutritionCoverage": len(mode_rows) / mode_expected if mode_expected else None,
                **calculate_error_metrics(mode_rows),
                "observedSourceCounts": dict(
                    Counter(item["observedNutritionSource"] for item in mode_items)
                ),
                "interpretation": (
                    "stored historical values compared with current deterministic dataset totals; "
                    "unknown observed provenance prevents precision validation"
                    if any(item["observedNutritionSource"] == "unknown" for item in mode_items)
                    else "observed provenance is explicitly recorded"
                ),
            }

    return {
        "recipeCount": len(comparisons),
        "comparisonFailureCount": len(comparisons) - len(valid),
        "ingredientMatchRate": matched_total / ingredient_total if ingredient_total else None,
        "nutritionCoverage": valid_comparison_total / expected_total if expected_total else None,
        **metrics,
        "totalExpectedNutrientComparisons": expected_total,
        "totalAvailableDatasetValues": expected_total,
        "totalGeneratedValues": sum(item["observedNutrientCount"] for item in valid),
        "totalMatchingNutrientCodes": sum(item["commonNutrientCodeCount"] for item in valid),
        "totalValidComparisons": valid_comparison_total,
        "totalMissingGeneratedNutrients": sum(item["missingGeneratedNutrientCount"] for item in valid),
        "totalMissingSourceNutrients": sum(item["missingSourceNutrientCount"] for item in valid),
        "totalIncompatibleUnits": sum(item["incompatibleUnitCount"] for item in valid),
        "totalUnmatchedIngredients": sum(item["unmatchedIngredientCount"] for item in valid),
        "totalAmbiguousIngredients": sum(item["ambiguousIngredientCount"] for item in valid),
        "totalExcludedInvalidValues": sum(item["excludedInvalidCount"] for item in valid),
        "outlierCount": sum(item["outlierCount"] for item in valid),
        "invalidSourceRecordCount": sum(item["invalidSourceRecordCount"] for item in valid),
        "missingWeightCount": sum(item["missingWeightCount"] for item in valid),
        "legacyOrientationSwapCount": sum(
            len(item["actualNormalization"].get("transformations", [])) for item in valid
        ),
        "includingDocumentedInvalid": {
            **inclusive_metrics,
            "nutritionCoverage": len(inclusive_rows) / expected_total if expected_total else None,
            "includedInvalidOccurrenceCount": sum(
                len(item["legacyThresholdExclusions"]) for item in valid
            ),
            "policy": "sensitivity analysis only; runtime uses quarantined-value exclusions",
        },
        "errorByNutrient": error_by_nutrient,
        "errorByRecipe": [
            {
                "recipeId": item["recipeId"],
                "title": item["title"],
                "nutritionCoverage": item["nutritionCoverage"],
                **{
                    key: item[key]
                    for key in (
                        "validComparisonCount",
                        "meanAbsoluteError",
                        "medianAbsoluteError",
                        "meanAbsolutePercentageError",
                        "medianAbsolutePercentageError",
                        "symmetricMeanAbsolutePercentageError",
                    )
                },
            }
            for item in valid
        ],
        "errorBySourceType": {
            source: calculate_error_metrics(rows)
            for source, rows in sorted(source_groups.items())
        },
        "modeResults": mode_results,
        "legacyThresholdExclusions": [
            exclusion
            for item in valid
            for exclusion in item["legacyThresholdExclusions"]
        ],
    }
