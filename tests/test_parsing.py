from __future__ import annotations

import math

import pytest

from recipe_appp.parsing import parse_ingredient_quantity, parse_serving_count


@pytest.mark.contract
@pytest.mark.parametrize(
    ("raw", "value", "unit", "grams"),
    [
        ("250 g", 250, "g", 250),
        ("250g", 250, "g", 250),
        (" 250 g", 250, "g", 250),
        ("250 G", 250, "g", 250),
        ("0.25 kg", 0.25, "kg", 250),
        ("0,25 kg", 0.25, "kg", 250),
        ("1,000 g", 1000, "g", 1000),
        ("1.5 g", 1.5, "g", 1.5),
        ("1,5 g", 1.5, "g", 1.5),
        ("1/2 kg", 0.5, "kg", 500),
        ("½ kg", 0.5, "kg", 500),
        ("250 mg", 250, "mg", 0.25),
        ("125 ml", 125, "ml", None),
        ("2 tbsp", 2, "tbsp", None),
        ("2 1/2 cups", 2.5, "cup", None),
        ("0 g", 0, "g", 0),
    ],
)
def test_ingredient_quantity_supported_formats(raw, value, unit, grams):
    result = parse_ingredient_quantity(raw)

    assert result.valid is True
    assert result.original == raw
    assert result.value == pytest.approx(value)
    assert result.unit == unit
    assert result.grams == pytest.approx(grams) if grams is not None else result.grams is None


@pytest.mark.contract
@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("1.000 g", "ambiguous_separator"),
        ("200-250 g", "range_unsupported"),
        ("200 – 250 g", "range_unsupported"),
        ("about 200 g", "unsupported_format"),
        ("to taste", "unsupported_format"),
        ("one spoon", "unsupported_format"),
        ("a pinch", "unsupported_format"),
        ("-5 g", "negative"),
        ("999999999 g", "too_large"),
        ("NaN g", "unsupported_format"),
        ("Infinity g", "unsupported_format"),
        ("1e3 g", "unsupported_format"),
        ("1,000.5 g", "mixed_separators"),
        ("1\tkg", "control_character"),
        (None, "wrong_type"),
        ([], "wrong_type"),
    ],
)
def test_ingredient_quantity_unsupported_formats_are_explicit(raw, code):
    result = parse_ingredient_quantity(raw)

    assert result.valid is False
    assert result.value is None
    assert result.original == raw
    assert result.error_code == code
    assert result.message


@pytest.mark.contract
@pytest.mark.parametrize(
    ("raw", "expected"),
    [(4, 4), ("4", 4), ("4 servings", 4), (" 4 servings", 4), (4.0, 4)],
)
def test_serving_count_supported_formats(raw, expected):
    result = parse_serving_count(raw)

    assert result.valid is True
    assert result.original == raw
    assert result.value == expected


@pytest.mark.contract
@pytest.mark.parametrize(
    "raw",
    [0, -1, "1/2", "two", "four people", "serves 4", "4-6", "NaN", "Infinity", None, [], {}],
)
def test_serving_count_rejects_unsupported_or_unsafe_values(raw):
    result = parse_serving_count(raw)

    assert result.valid is False
    assert result.value is None
    assert result.error_code


@pytest.mark.contract
def test_serving_count_rejects_non_finite_native_numbers():
    assert parse_serving_count(math.nan).error_code == "non_finite"
    assert parse_serving_count(math.inf).error_code == "non_finite"
    assert parse_serving_count(-math.inf).error_code == "non_finite"
