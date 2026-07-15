from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

MAX_INGREDIENT_QUANTITY = 1_000_000.0
MAX_SERVINGS = 10_000.0

_VULGAR_FRACTIONS = {
    "¼": 0.25,
    "½": 0.5,
    "¾": 0.75,
    "⅓": 1.0 / 3.0,
    "⅔": 2.0 / 3.0,
    "⅛": 0.125,
    "⅜": 0.375,
    "⅝": 0.625,
    "⅞": 0.875,
}

_QUANTITY_UNITS = {
    "g": ("g", 1.0),
    "gram": ("g", 1.0),
    "grams": ("g", 1.0),
    "kg": ("kg", 1000.0),
    "kilogram": ("kg", 1000.0),
    "kilograms": ("kg", 1000.0),
    "mg": ("mg", 0.001),
    "milligram": ("mg", 0.001),
    "milligrams": ("mg", 0.001),
    "ml": ("ml", None),
    "milliliter": ("ml", None),
    "milliliters": ("ml", None),
    "millilitre": ("ml", None),
    "millilitres": ("ml", None),
    "l": ("l", None),
    "liter": ("l", None),
    "liters": ("l", None),
    "litre": ("l", None),
    "litres": ("l", None),
    "cup": ("cup", None),
    "cups": ("cup", None),
    "tbsp": ("tbsp", None),
    "tablespoon": ("tbsp", None),
    "tablespoons": ("tbsp", None),
    "tsp": ("tsp", None),
    "teaspoon": ("tsp", None),
    "teaspoons": ("tsp", None),
    "pinch": ("pinch", None),
    "pinches": ("pinch", None),
}


@dataclass(frozen=True)
class QuantityParseResult:
    original: Any
    value: float | None
    unit: str | None = None
    grams: float | None = None
    error_code: str | None = None
    message: str | None = None

    @property
    def valid(self) -> bool:
        return self.value is not None and self.error_code is None


@dataclass(frozen=True)
class ServingParseResult:
    original: Any
    value: float | None
    error_code: str | None = None
    message: str | None = None

    @property
    def valid(self) -> bool:
        return self.value is not None and self.error_code is None


def _parse_unsigned_number(text: str) -> tuple[float | None, str | None]:
    if text in _VULGAR_FRACTIONS:
        return _VULGAR_FRACTIONS[text], None

    mixed = re.fullmatch(r"(\d+)\s+(\d+)\s*/\s*(\d+)", text)
    if mixed:
        denominator = int(mixed.group(3))
        if denominator == 0:
            return None, "division_by_zero"
        return int(mixed.group(1)) + int(mixed.group(2)) / denominator, None

    fraction = re.fullmatch(r"(\d+)\s*/\s*(\d+)", text)
    if fraction:
        denominator = int(fraction.group(2))
        if denominator == 0:
            return None, "division_by_zero"
        return int(fraction.group(1)) / denominator, None

    if re.search(r"[eE]", text):
        return None, "scientific_notation_unsupported"
    if "," in text and "." in text:
        return None, "mixed_separators"
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", text):
        return None, "ambiguous_separator"
    if re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+", text):
        return float(text.replace(",", "")), None
    if re.fullmatch(r"\d+,\d+", text):
        text = text.replace(",", ".")
    if not re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+)", text):
        return None, "unsupported_number"
    number = float(text)
    if not math.isfinite(number):
        return None, "non_finite"
    return number, None


def parse_ingredient_quantity(value: Any) -> QuantityParseResult:
    """Parse bounded mass or cup quantities without guessing unsupported text.

    Supported text uses a number followed by a known mass or kitchen-volume unit.
    Only mass units receive a deterministic gram conversion. Numbers may be integers,
    dot/comma decimals, comma-grouped thousands, simple fractions, mixed fractions,
    or common Unicode vulgar fractions. Dot triplets such as ``1.000`` are rejected
    as locale-ambiguous.
    """
    if not isinstance(value, str):
        return QuantityParseResult(
            value,
            None,
            error_code="wrong_type",
            message="Ingredient quantity must be text containing a number and supported unit.",
        )
    text = value.strip()
    if not text:
        return QuantityParseResult(
            value,
            None,
            error_code="empty",
            message="Ingredient quantity is empty.",
        )
    if re.search(r"[\x00-\x1f\x7f]", text):
        return QuantityParseResult(
            value,
            None,
            error_code="control_character",
            message="Ingredient quantity contains a control character.",
        )
    if re.search(r"\d\s*[-\u2013\u2014]\s*\d", text):
        return QuantityParseResult(
            value,
            None,
            error_code="range_unsupported",
            message="Ingredient quantity ranges are unsupported.",
        )

    match = re.fullmatch(
        r"([+-]?(?:\d+\s+\d+\s*/\s*\d+|\d+\s*/\s*\d+|[\u00bc\u00bd\u00be\u2153\u2154\u215b\u215c\u215d\u215e]|(?:\d+(?:[.,]\d+)*|\.\d+)))\s*([A-Za-z]+)",
        text,
    )
    if not match:
        return QuantityParseResult(
            value,
            None,
            error_code="unsupported_format",
            message="Ingredient quantity format is unsupported.",
        )

    raw_number = match.group(1)
    if raw_number.startswith("-"):
        return QuantityParseResult(
            value,
            None,
            error_code="negative",
            message="Ingredient quantity cannot be negative.",
        )
    if raw_number.startswith("+"):
        raw_number = raw_number[1:]
    number, number_error = _parse_unsigned_number(raw_number)
    if number is None:
        return QuantityParseResult(
            value,
            None,
            error_code=number_error or "unsupported_number",
            message="Ingredient quantity number is unsupported or ambiguous.",
        )
    if number > MAX_INGREDIENT_QUANTITY:
        return QuantityParseResult(
            value,
            None,
            error_code="too_large",
            message=f"Ingredient quantity exceeds the {MAX_INGREDIENT_QUANTITY:g} limit.",
        )

    raw_unit = match.group(2).casefold()
    unit_details = _QUANTITY_UNITS.get(raw_unit)
    if unit_details is None:
        return QuantityParseResult(
            value,
            None,
            error_code="unsupported_unit",
            message=f"Ingredient unit {match.group(2)!r} is unsupported.",
        )
    unit, grams_factor = unit_details
    grams = number * grams_factor if grams_factor is not None else None
    return QuantityParseResult(value, number, unit, grams)


def parse_serving_count(value: Any) -> ServingParseResult:
    """Parse a positive finite serving count without applying a fallback."""
    if isinstance(value, bool) or value is None:
        return ServingParseResult(
            value,
            None,
            "wrong_type",
            "Serving count must be a positive number or '<number> servings'.",
        )
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip()
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:servings?)?", text, re.IGNORECASE)
        if not match:
            return ServingParseResult(
                value,
                None,
                "unsupported_format",
                "Serving count format is unsupported.",
            )
        number = float(match.group(1))
    else:
        return ServingParseResult(
            value,
            None,
            "wrong_type",
            "Serving count must be a positive number or '<number> servings'.",
        )

    if not math.isfinite(number):
        return ServingParseResult(value, None, "non_finite", "Serving count must be finite.")
    if number <= 0:
        return ServingParseResult(value, None, "not_positive", "Serving count must be positive.")
    if number > MAX_SERVINGS:
        return ServingParseResult(
            value,
            None,
            "too_large",
            f"Serving count exceeds the {MAX_SERVINGS:g} limit.",
        )
    return ServingParseResult(value, number)
