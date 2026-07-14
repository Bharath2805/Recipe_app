from __future__ import annotations

import pytest

from recipe_appp.allergens import classify_dairy_text, reconcile_dairy_free_labels


@pytest.mark.parametrize(
    "text",
    ["whole milk", "salted butter", "cheddar cheese", "plain yoghurt", "lactose-free dairy milk"],
)
def test_clear_named_dairy_is_classified_conservatively(text):
    finding = classify_dairy_text(text)

    assert finding.classification == "clear_dairy"
    assert finding.clear_dairy is True


@pytest.mark.parametrize(
    ("text", "classification"),
    [
        ("oat milk", "plant_alternative"),
        ("coconut milk", "plant_alternative"),
        ("peanut butter", "false_positive"),
        ("cocoa butter", "false_positive"),
        ("vegan dairy-free cheese substitute", "plant_alternative"),
        ("made without milk", "negated"),
        ("milk-free dark chocolate", "negated"),
    ],
)
def test_non_dairy_and_negated_phrases_do_not_trigger_clear_dairy(text, classification):
    finding = classify_dairy_text(text)

    assert finding.classification == classification
    assert finding.clear_dairy is False


def test_dairy_label_reconciliation_uses_advisory_language_only():
    cleaned, warnings, findings = reconcile_dairy_free_labels(
        ["DAIRY_FREE", "HIGH_PROTEIN"],
        [{"food": "Butter", "text": "2 tbsp butter"}],
    )

    assert cleaned == ["HIGH_PROTEIN"]
    assert findings[0]["clearDairy"] is True
    assert "Potential dairy allergen detected" in warnings[0]
    assert "Requires manual ingredient-label verification" in warnings[0]
    assert "verified" not in warnings[0].casefold()
