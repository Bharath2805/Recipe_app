from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from .parsing import MAX_INGREDIENT_QUANTITY, parse_ingredient_quantity

NUTRIENT_CODE_PATTERN = re.compile(r"^NW-[A-Z0-9]+(?:-[A-Z0-9]+)+$")

_UNIT_ALIASES = {
    "g": "g",
    "gram": "g",
    "grams": "g",
    "mg": "mg",
    "milligram": "mg",
    "milligrams": "mg",
    "ug": "\u00b5g",
    "\u00b5g": "\u00b5g",
    "mcg": "\u00b5g",
    "microgram": "\u00b5g",
    "micrograms": "\u00b5g",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "kcal": "kcal",
    "calorie": "kcal",
    "calories": "kcal",
    "kj": "kJ",
}

# dimension, multiplier to the dimension base (grams or kilocalories)
_UNITS = {
    "g": ("mass", 1.0),
    "mg": ("mass", 1e-3),
    "\u00b5g": ("mass", 1e-6),
    "kg": ("mass", 1000.0),
    "kcal": ("energy", 1.0),
    "kJ": ("energy", 1.0 / 4.184),
}

# These mappings are intentionally narrow. They cover defects demonstrated in
# the local corpus; units for other NW codes are validated by dimension and
# physical bounds without inventing a canonical unit.
EXPECTED_NUTRIENT_UNITS = {
    "NW-CHO-101": "mg",  # Cholesterol
    "NW-MIN-308": "µg",  # Iodine / iodide
}


@dataclass(frozen=True)
class ParsedValue:
    value: float | None
    warning: str | None = None


@dataclass(frozen=True)
class NormalizedNutrient:
    record: dict[str, Any] | None
    transformations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()


@dataclass(frozen=True)
class NutrientQuality:
    valid: bool
    problem_type: str | None = None
    message: str | None = None


@dataclass
class NormalizedSourceNutrients:
    nutrients: list[dict[str, Any]] = field(default_factory=list)
    issues: list[dict[str, Any]] = field(default_factory=list)
    transformations: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class NutritionAggregationResult:
    nutrients: list[dict[str, Any]] = field(default_factory=list)
    issues: list[dict[str, Any]] = field(default_factory=list)
    servings: float = 1.0
    servings_fallback_used: bool = False
    matched_ingredients: int = 0
    missing_ingredients: list[str] = field(default_factory=list)
    missing_weight_count: int = 0
    source_records: list[dict[str, str]] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not any(issue.get("severity") == "error" for issue in self.issues)

    def metadata(self, source: str = "dataset_derived") -> dict[str, Any]:
        return {
            "source": source,
            "basis": "per_serving",
            "servingsUsed": self.servings,
            "servingsFallbackUsed": self.servings_fallback_used,
            "complete": self.complete,
            "nutrientCount": len(self.nutrients),
            "nutrientCodes": [str(item.get("label", "")) for item in self.nutrients],
            "completenessDefinition": (
                "all recipe ingredients and available source nutrient rows were processed without errors; "
                "this does not mean every nutrient concept is present in the source data"
            ),
            "matchedIngredientCount": self.matched_ingredients,
            "missingIngredients": self.missing_ingredients,
            "missingWeightCount": self.missing_weight_count,
            "sourceRecords": self.source_records,
            "issues": self.issues,
        }


def parse_number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    fraction = re.fullmatch(r"([+-]?\d+)\s*/\s*(\d+)", text)
    if fraction:
        denominator = int(fraction.group(2))
        return int(fraction.group(1)) / denominator if denominator else None

    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
        text = text.replace(",", "")
    elif re.fullmatch(r"[+-]?\d+,\d+", text):
        text = text.replace(",", ".")

    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", text):
        return None
    number = float(text)
    return number if math.isfinite(number) else None


def normalize_unit(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip().replace("\u03bc", "\u00b5").lower()
    return _UNIT_ALIASES.get(text)


def unit_dimension(unit: str) -> str | None:
    normalized = normalize_unit(unit)
    return _UNITS.get(normalized, (None, 0.0))[0] if normalized else None


def convert_unit(value: float, from_unit: str, to_unit: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Unit conversion value must be a finite number")
    source = normalize_unit(from_unit)
    target = normalize_unit(to_unit)
    if source not in _UNITS or target not in _UNITS:
        raise ValueError(f"Unsupported unit conversion: {from_unit!r} to {to_unit!r}")
    source_dimension, source_factor = _UNITS[source]
    target_dimension, target_factor = _UNITS[target]
    if source_dimension != target_dimension:
        raise ValueError(f"Incompatible unit conversion: {from_unit!r} to {to_unit!r}")
    return value * source_factor / target_factor


def parse_weight_grams(value: Any) -> ParsedValue:
    """Parse the recipe contract's gram weight field, including explicit mass units."""
    if isinstance(value, bool) or value is None:
        return ParsedValue(None, "weight is missing")
    if isinstance(value, (int, float)):
        number = parse_number(value)
        if number is None:
            return ParsedValue(None, "weight is not finite")
        if number < 0:
            return ParsedValue(None, "weight cannot be negative")
        if number > MAX_INGREDIENT_QUANTITY:
            return ParsedValue(None, "weight exceeds the supported recipe limit")
        return ParsedValue(number)
    if not isinstance(value, str) or not value.strip():
        return ParsedValue(None, "weight is missing")

    text = value.strip()
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)", text):
        number = parse_number(text)
        if number is None:
            return ParsedValue(None, "weight is not numeric")
        if number < 0:
            return ParsedValue(None, "weight cannot be negative")
        if number > MAX_INGREDIENT_QUANTITY:
            return ParsedValue(None, "weight exceeds the supported recipe limit")
        return ParsedValue(number)

    parsed = parse_ingredient_quantity(text)
    if not parsed.valid:
        return ParsedValue(None, parsed.message or "weight format is unsupported")
    if parsed.grams is None:
        return ParsedValue(None, f"unsupported weight unit: {parsed.unit}")
    # The quantity parser bounds the raw number, not the converted grams, so a
    # kilogram weight can exceed the recipe limit after conversion.
    if parsed.grams > MAX_INGREDIENT_QUANTITY:
        return ParsedValue(None, "weight exceeds the supported recipe limit")
    return ParsedValue(parsed.grams)


def parse_servings(value: Any, fallback: float = 1.0) -> ParsedValue:
    """Parse a positive serving count; invalid values use a visible safe fallback."""
    if fallback <= 0 or not math.isfinite(fallback):
        raise ValueError("Serving fallback must be a positive finite number")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = parse_number(value)
    elif isinstance(value, str):
        match = re.fullmatch(
            r"\s*([+-]?(?:\d+(?:[.,]\d+)?|\.\d+))\s*(?:servings?)?\s*",
            value,
            flags=re.IGNORECASE,
        )
        number = parse_number(match.group(1)) if match else None
    else:
        number = None

    if number is None:
        return ParsedValue(fallback, f"invalid servings; used fallback {fallback:g}")
    if number <= 0:
        return ParsedValue(fallback, f"servings must be positive; used fallback {fallback:g}")
    return ParsedValue(number)


def normalize_nutrient_record(
    record: Any,
    *,
    allow_legacy_orientation: bool = False,
) -> NormalizedNutrient:
    if not isinstance(record, dict):
        return NormalizedNutrient(None, errors=("nutrient must be an object",))

    name = str(record.get("name", "")).strip()
    label = str(record.get("label", "")).strip()
    transformations: list[str] = []

    if NUTRIENT_CODE_PATTERN.fullmatch(label):
        code = label
        description = name
    elif allow_legacy_orientation and NUTRIENT_CODE_PATTERN.fullmatch(name) and label:
        code = name
        description = label
        transformations.append("swapped legacy nutrient name/label orientation")
    else:
        return NormalizedNutrient(None, errors=("nutrient label must contain a valid NW code",))

    if not description or NUTRIENT_CODE_PATTERN.fullmatch(description):
        return NormalizedNutrient(None, errors=("nutrient name must be a human-readable description",))

    quantity_key = "quantity" if "quantity" in record else "value"
    quantity = parse_number(record.get(quantity_key))
    if quantity is None:
        return NormalizedNutrient(None, errors=("nutrient quantity is missing or invalid",))
    if quantity < 0:
        return NormalizedNutrient(None, errors=("nutrient quantity cannot be negative",))

    unit = normalize_unit(record.get("unit"))
    if unit is None:
        return NormalizedNutrient(None, errors=("nutrient unit is missing or unsupported",))

    normalized = {
        "name": description,
        "label": code,
        "quantity": quantity,
        "unit": unit,
    }
    return NormalizedNutrient(normalized, tuple(transformations))


def validate_per_100g_nutrient(nutrient: dict[str, Any]) -> NutrientQuality:
    """Validate source nutrition by code, dimension, and a per-100-g physical basis."""
    quantity = float(nutrient["quantity"])
    unit = str(nutrient["unit"])
    code = str(nutrient["label"])
    dimension = unit_dimension(unit)

    expected_unit = EXPECTED_NUTRIENT_UNITS.get(code)
    if expected_unit is not None and normalize_unit(unit) != expected_unit:
        return NutrientQuality(
            False,
            "unexpected_unit",
            f"{code} requires {expected_unit} in this dataset contract; found {unit}",
        )
    if code.startswith("NW-EN-") and dimension != "energy":
        return NutrientQuality(False, "wrong_dimension", "energy nutrient uses a non-energy unit")
    if not code.startswith("NW-EN-") and dimension == "energy":
        return NutrientQuality(False, "wrong_dimension", "non-energy nutrient uses an energy unit")
    if dimension == "energy":
        kcal = convert_unit(quantity, unit, "kcal")
        if kcal > 900.0:
            return NutrientQuality(
                False,
                "implausible_energy",
                "energy exceeds the 900 kcal physical ceiling per 100 g",
            )
        return NutrientQuality(True)
    if dimension == "mass":
        grams = convert_unit(quantity, unit, "g")
        if grams > 100.000001:
            return NutrientQuality(
                False,
                "implausible_mass",
                "nutrient mass exceeds 100 g per 100 g of ingredient",
            )
        return NutrientQuality(True)
    return NutrientQuality(False, "unsupported_unit", "unit has no supported dimension")


def is_implausible_per_100g(nutrient: dict[str, Any]) -> bool:
    return not validate_per_100g_nutrient(nutrient).valid


def _normalization_problem(errors: tuple[str, ...]) -> str:
    message = "; ".join(errors)
    if "label" in message:
        return "missing_or_invalid_code"
    if "unit" in message:
        return "missing_or_unsupported_unit"
    if "negative" in message:
        return "negative_value"
    if "quantity" in message:
        return "missing_quantity"
    return "invalid_structure"


def _is_split_fragment_pair(first: Any, second: Any) -> bool:
    if not isinstance(first, dict) or not isinstance(second, dict):
        return False
    if first.get("label") is not None or first.get("unit") is not None:
        return False
    if second.get("label") is not None or second.get("unit") is not None:
        return False
    first_name = str(first.get("name", "")).strip()
    second_name = str(second.get("name", "")).strip()
    return bool(
        first_name
        and not NUTRIENT_CODE_PATTERN.fullmatch(first_name)
        and parse_number(first.get("value")) is not None
        and NUTRIENT_CODE_PATTERN.fullmatch(second_name)
        and normalize_unit(second.get("value")) is not None
    )


def normalize_source_nutrients(records: Any) -> NormalizedSourceNutrients:
    """Normalize one ingredient's source rows and quarantine unsafe candidates."""
    result = NormalizedSourceNutrients()
    if not isinstance(records, list):
        result.issues.append(
            {
                "severity": "error",
                "code": "missing_nutrition",
                "problemType": "invalid_structure",
                "message": "source nutritionValue must be an array",
            }
        )
        return result

    candidates: list[tuple[int, dict[str, Any]]] = []
    index = 0
    while index < len(records):
        raw = records[index]
        source_indexes = [index]
        if index + 1 < len(records) and _is_split_fragment_pair(raw, records[index + 1]):
            second = records[index + 1]
            raw = {
                "name": raw.get("name"),
                "label": second.get("name"),
                "value": raw.get("value"),
                "unit": second.get("value"),
            }
            source_indexes.append(index + 1)
            result.transformations.append(
                {
                    "sourceIndexes": source_indexes,
                    "action": "reconstructed adjacent split nutrient fragments",
                }
            )
            index += 2
        else:
            index += 1

        normalized = normalize_nutrient_record(raw)
        if normalized.record is None:
            result.issues.append(
                {
                    "severity": "error",
                    "code": "corrupt_source_nutrient",
                    "problemType": _normalization_problem(normalized.errors),
                    "sourceIndexes": source_indexes,
                    "message": "; ".join(normalized.errors),
                }
            )
            continue
        quality = validate_per_100g_nutrient(normalized.record)
        if not quality.valid:
            if quality.problem_type in {"implausible_energy", "implausible_mass"}:
                issue_code = "source_outlier"
            elif quality.problem_type == "wrong_dimension":
                issue_code = "incompatible_nutrient_units"
            else:
                issue_code = "invalid_source_nutrient"
            result.issues.append(
                {
                    "severity": "error",
                    "code": issue_code,
                    "problemType": quality.problem_type,
                    "sourceIndexes": source_indexes,
                    "nutrient": normalized.record["label"],
                    "quantity": normalized.record["quantity"],
                    "unit": normalized.record["unit"],
                    "message": quality.message,
                }
            )
            continue
        candidates.append((source_indexes[0], normalized.record))

    by_code: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for source_index, nutrient in candidates:
        by_code.setdefault(str(nutrient["label"]), []).append((source_index, nutrient))

    for code in sorted(by_code):
        code_candidates = by_code[code]
        first_index, first = code_candidates[0]
        if len(code_candidates) == 1:
            result.nutrients.append(first)
            continue

        equivalent = True
        for _, candidate in code_candidates[1:]:
            try:
                converted = convert_unit(
                    float(candidate["quantity"]), candidate["unit"], first["unit"]
                )
            except ValueError:
                equivalent = False
                break
            if not math.isclose(converted, float(first["quantity"]), rel_tol=1e-9, abs_tol=1e-12):
                equivalent = False
                break
        if equivalent:
            result.nutrients.append(first)
            descriptions = sorted({str(item[1]["name"]) for item in code_candidates})
            result.issues.append(
                {
                    "severity": "warning",
                    "code": "duplicate_source_nutrient",
                    "problemType": "duplicate_nutrient",
                    "nutrient": code,
                    "sourceIndexes": [item[0] for item in code_candidates],
                    "descriptions": descriptions,
                    "message": (
                        "equivalent duplicate nutrient rows were deduplicated"
                        if len(descriptions) == 1
                        else "equivalent duplicate nutrient rows with differing descriptions were deduplicated by code"
                    ),
                }
            )
        else:
            result.issues.append(
                {
                    "severity": "error",
                    "code": "conflicting_duplicate_nutrient",
                    "problemType": "duplicate_nutrient",
                    "nutrient": code,
                    "sourceIndexes": [item[0] for item in code_candidates],
                    "candidates": [item[1] for item in code_candidates],
                    "message": "conflicting duplicate nutrient rows were all quarantined",
                }
            )
    description_codes: dict[str, set[str]] = {}
    for nutrient in result.nutrients:
        description = re.sub(r"\s+", " ", str(nutrient["name"]).casefold()).strip()
        description_codes.setdefault(description, set()).add(str(nutrient["label"]))
    for description, codes in description_codes.items():
        if len(codes) > 1:
            result.issues.append(
                {
                    "severity": "warning",
                    "code": "description_has_multiple_codes",
                    "problemType": "nutrient_identity",
                    "description": description,
                    "nutrientCodes": sorted(codes),
                    "message": "one source description maps to multiple distinct nutrient codes",
                }
            )
    primary_mass_codes = {
        "NW-CARB-101",
        "NW-FATS-101",
        "NW-PROT-101",
        "NW-WAT-101",
    }
    primary_mass_values = [
        convert_unit(float(item["quantity"]), str(item["unit"]), "g")
        for item in result.nutrients
        if item["label"] in primary_mass_codes and unit_dimension(str(item["unit"])) == "mass"
    ]
    if len(primary_mass_values) >= 2 and sum(primary_mass_values) > 105.0:
        result.issues.append(
            {
                "severity": "error",
                "code": "implausible_macronutrient_total",
                "problemType": "implausible_mass_balance",
                "quantity": sum(primary_mass_values),
                "unit": "g",
                "message": "primary macronutrients and water exceed 105 g per 100 g source basis",
            }
        )
    return result


def normalize_recipe_nutrients(
    records: Any,
    *,
    source: str = "ai_estimate",
    approved_nutrients: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    transformations: list[dict[str, Any]] = []

    if not isinstance(records, list):
        return [], {
            "source": source,
            "complete": False,
            "issues": [{"severity": "error", "code": "invalid_nutrients", "message": "nutrients must be an array"}],
            "transformations": [],
        }

    candidates: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for index, raw in enumerate(records):
        result = normalize_nutrient_record(raw, allow_legacy_orientation=True)
        for transformation in result.transformations:
            transformations.append({"index": index, "action": transformation})
        if result.errors or result.record is None:
            issues.append(
                {
                    "severity": "error",
                    "code": "invalid_nutrient",
                    "index": index,
                    "message": "; ".join(result.errors),
                }
            )
            continue

        code = result.record["label"]
        if approved_nutrients is not None and code not in approved_nutrients:
            issues.append(
                {
                    "severity": "error",
                    "code": "unapproved_nutrient_code",
                    "index": index,
                    "message": f"nutrient code {code} is not in the approved nutrient registry",
                }
            )
            continue

        dimension = unit_dimension(str(result.record["unit"]))
        if (code.startswith("NW-EN-") and dimension != "energy") or (
            not code.startswith("NW-EN-") and dimension == "energy"
        ):
            issues.append(
                {
                    "severity": "error",
                    "code": "incompatible_nutrient_units",
                    "index": index,
                    "message": f"nutrient {code} uses an incompatible unit dimension",
                }
            )
            continue

        if approved_nutrients is not None:
            canonical_name = approved_nutrients[code]
            if result.record["name"] != canonical_name:
                transformations.append(
                    {
                        "index": index,
                        "action": "replaced nutrient description from approved code registry",
                    }
                )
                result.record["name"] = canonical_name
        candidates.setdefault(code, []).append((index, result.record))

    for code, code_candidates in sorted(
        candidates.items(),
        key=lambda item: item[1][0][0],
    ):
        first_index, first = code_candidates[0]
        equivalent = True
        for _, candidate in code_candidates[1:]:
            try:
                converted = convert_unit(
                    float(candidate["quantity"]),
                    str(candidate["unit"]),
                    str(first["unit"]),
                )
            except (TypeError, ValueError):
                equivalent = False
                break
            if not math.isclose(
                converted,
                float(first["quantity"]),
                rel_tol=1e-9,
                abs_tol=1e-12,
            ):
                equivalent = False
                break
        if not equivalent:
            issues.append(
                {
                    "severity": "error",
                    "code": "conflicting_duplicate_nutrient",
                    "nutrient": code,
                    "sourceIndexes": [index for index, _ in code_candidates],
                    "message": f"conflicting values for nutrient {code} were quarantined",
                }
            )
            continue
        normalized.append({**first, "source": source})
        if len(code_candidates) > 1:
            issues.append(
                {
                    "severity": "warning",
                    "code": "duplicate_nutrient",
                    "nutrient": code,
                    "sourceIndexes": [index for index, _ in code_candidates],
                    "message": f"equivalent duplicate nutrient {code} was deduplicated",
                }
            )

    description_codes: dict[str, set[str]] = {}
    for nutrient in normalized:
        description = re.sub(r"\s+", " ", str(nutrient["name"]).casefold()).strip()
        description_codes.setdefault(description, set()).add(str(nutrient["label"]))
    for description, codes in description_codes.items():
        if len(codes) > 1:
            issues.append(
                {
                    "severity": "warning",
                    "code": "description_has_multiple_codes",
                    "description": description,
                    "nutrientCodes": sorted(codes),
                    "message": "one nutrient description maps to multiple distinct codes",
                }
            )

    return normalized, {
        "source": source,
        "basis": "per_serving",
        "complete": not any(item["severity"] == "error" for item in issues),
        "issues": issues,
        "transformations": transformations,
    }


class NutritionAggregator:
    def __init__(
        self,
        find_ingredient: Callable[[str], dict[str, Any] | None],
        source_for_ingredient: Callable[[dict[str, Any]], str] | None = None,
    ) -> None:
        self.find_ingredient = find_ingredient
        self.source_for_ingredient = source_for_ingredient or (lambda _record: "unknown")

    def aggregate(
        self,
        recipe_ingredients: Any,
        servings: Any,
        *,
        serving_fallback: float = 1.0,
    ) -> NutritionAggregationResult:
        parsed_servings = parse_servings(servings, fallback=serving_fallback)
        if parsed_servings.value is None:  # parse_servings guarantees a validated fallback
            raise ValueError("Serving parser returned no value")
        result = NutritionAggregationResult(
            servings=float(parsed_servings.value),
            servings_fallback_used=parsed_servings.warning is not None,
        )
        if parsed_servings.warning:
            result.issues.append(
                {"severity": "warning", "code": "servings_fallback", "message": parsed_servings.warning}
            )

        if not isinstance(recipe_ingredients, list):
            result.issues.append(
                {"severity": "error", "code": "invalid_ingredients", "message": "ingredients must be an array"}
            )
            return result
        if not recipe_ingredients:
            result.issues.append(
                {
                    "severity": "error",
                    "code": "empty_ingredients",
                    "message": "ingredients must contain at least one item",
                }
            )
            return result

        aggregate: dict[str, dict[str, Any]] = {}
        seen_source_records: set[tuple[str, str]] = set()

        for index, ingredient in enumerate(recipe_ingredients):
            if not isinstance(ingredient, dict):
                result.issues.append(
                    {
                        "severity": "error",
                        "code": "invalid_ingredient",
                        "ingredientIndex": index,
                        "message": "ingredient must be an object",
                    }
                )
                continue

            food_name = str(ingredient.get("food", "")).strip()
            if not food_name:
                result.issues.append(
                    {
                        "severity": "error",
                        "code": "missing_ingredient_name",
                        "ingredientIndex": index,
                        "message": "ingredient food name is missing",
                    }
                )
                continue

            source_record = self.find_ingredient(food_name)
            if source_record is None:
                result.missing_ingredients.append(food_name)
                result.issues.append(
                    {
                        "severity": "error",
                        "code": "ingredient_not_found",
                        "ingredient": food_name,
                        "message": "ingredient was not found in the authoritative runtime dataset",
                    }
                )
                continue

            result.matched_ingredients += 1
            source_file = self.source_for_ingredient(source_record)
            source_key = (str(source_record.get("name", food_name)), source_file)
            if source_key not in seen_source_records:
                result.source_records.append({"ingredient": source_key[0], "file": source_key[1]})
                seen_source_records.add(source_key)

            source_quality_issues = source_record.get("_sourceQualityIssues")
            if isinstance(source_quality_issues, list):
                for issue in source_quality_issues:
                    if isinstance(issue, dict):
                        result.issues.append(
                            {
                                **issue,
                                "ingredient": food_name,
                                "sourceFile": str(issue.get("sourceFile", source_file)),
                            }
                        )

            parsed_weight = parse_weight_grams(ingredient.get("weight"))
            if parsed_weight.value is None:
                result.missing_weight_count += 1
                result.issues.append(
                    {
                        "severity": "error",
                        "code": "invalid_weight",
                        "ingredient": food_name,
                        "message": parsed_weight.warning or "invalid weight",
                    }
                )
                continue
            if parsed_weight.value == 0:
                result.issues.append(
                    {
                        "severity": "error",
                        "code": "zero_weight",
                        "ingredient": food_name,
                        "message": "ingredient weight must be greater than zero",
                    }
                )
                continue

            source_nutrients = source_record.get("nutritionValue")
            if not isinstance(source_nutrients, list):
                result.issues.append(
                    {
                        "severity": "error",
                        "code": "missing_nutrition",
                        "ingredient": food_name,
                        "message": "source ingredient has no nutritionValue array",
                    }
                )
                continue

            multiplier = parsed_weight.value / 100.0 / result.servings
            source_result = normalize_source_nutrients(source_nutrients)
            for issue in source_result.issues:
                per_serving_quantity = None
                issue_quantity = parse_number(issue.get("quantity"))
                if issue_quantity is not None and normalize_unit(issue.get("unit")) is not None:
                    per_serving_quantity = issue_quantity * multiplier
                result.issues.append(
                    {
                        **issue,
                        "ingredient": food_name,
                        "sourceFile": source_file,
                        "perServingQuantity": per_serving_quantity,
                    }
                )

            for nutrient in source_result.nutrients:
                code = nutrient["label"]

                dimension = unit_dimension(nutrient["unit"])
                base_unit = "g" if dimension == "mass" else "kcal"
                base_quantity = convert_unit(nutrient["quantity"], nutrient["unit"], base_unit) * multiplier
                existing = aggregate.get(code)
                if existing is None:
                    aggregate[code] = {
                        "name": nutrient["name"],
                        "label": code,
                        "baseQuantity": base_quantity,
                        "baseUnit": base_unit,
                        "outputUnit": nutrient["unit"],
                    }
                elif existing["baseUnit"] != base_unit:
                    result.issues.append(
                        {
                            "severity": "error",
                            "code": "incompatible_nutrient_units",
                            "ingredient": food_name,
                            "nutrient": code,
                            "message": "incompatible nutrient dimensions were not summed",
                        }
                    )
                else:
                    existing["baseQuantity"] += base_quantity

        for code in sorted(aggregate):
            item = aggregate[code]
            quantity = convert_unit(item["baseQuantity"], item["baseUnit"], item["outputUnit"])
            result.nutrients.append(
                {
                    "name": item["name"],
                    "label": code,
                    "quantity": round(quantity, 6),
                    "unit": item["outputUnit"],
                    "source": "dataset_derived",
                }
            )
        return result


def count_nutrient_sources(nutrients: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = {"dataset_derived": 0, "ai_estimate": 0, "unknown": 0}
    for nutrient in nutrients:
        source = nutrient.get("source", "unknown")
        counts[source if source in counts else "unknown"] += 1
    return counts
