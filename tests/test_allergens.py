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


@pytest.mark.parametrize("text", ["buttermilk", "1 cup buttermilk", "cultured buttermilk"])
def test_buttermilk_compound_is_detected_as_dairy(text):
    finding = classify_dairy_text(text)

    assert finding.classification == "clear_dairy"
    assert finding.clear_dairy is True
    assert finding.trigger == "buttermilk"


def test_buttermilk_negation_and_plant_alternative_are_respected():
    assert classify_dairy_text("buttermilk-free dressing").classification == "negated"
    assert classify_dairy_text("vegan buttermilk").classification == "plant_alternative"


@pytest.mark.parametrize(
    "text",
    ["butternut squash", "buttercup flowers", "cheesecloth", "milkweed greens"],
)
def test_dairy_lookalike_compounds_are_not_flagged(text):
    # Boundary-safe matching must not misfire on words that merely contain a dairy
    # root as a substring.
    assert classify_dairy_text(text).classification == "none"


def test_ordinary_milk_and_butter_still_detected():
    assert classify_dairy_text("whole milk").classification == "clear_dairy"
    assert classify_dairy_text("salted butter").classification == "clear_dairy"


@pytest.mark.parametrize(
    "text",
    ["coconut buttermilk", "almond buttermilk", "soy buttermilk", "oat buttermilk"],
)
def test_plant_based_buttermilk_is_not_dairy(text):
    # A plant-milk qualifier must apply to the compound term too, not just "milk".
    assert classify_dairy_text(text).classification == "plant_alternative"


@pytest.mark.regression
@pytest.mark.parametrize(
    "text",
    [
        "cheese sauce with almond milk",
        "rice pudding with whole milk",
        "butter beans in milk sauce",
        "apple pie with butter",
    ],
)
def test_unrelated_qualifier_words_do_not_mask_clear_dairy(text):
    # A plant or false-positive qualifier only applies to its own term; any
    # other unambiguous dairy term in the same text must still be flagged.
    assert classify_dairy_text(text).classification == "clear_dairy"


@pytest.mark.regression
def test_false_positive_phrases_alone_stay_false_positives():
    assert classify_dairy_text("cream of tartar").classification == "false_positive"
    assert classify_dairy_text("butter beans").classification == "false_positive"


@pytest.mark.regression
def test_masked_dairy_still_removes_dairy_free_label():
    cleaned, warnings, _ = reconcile_dairy_free_labels(
        ["DAIRY_FREE"],
        [{"food": "cheese sauce with almond milk"}],
    )
    assert cleaned == []
    assert warnings


@pytest.mark.regression
def test_labels_pass_through_unchanged_without_dairy_contradiction():
    labels = ["HIGH_PROTEIN", "HIGH_PROTEIN", 5]
    cleaned, warnings, _ = reconcile_dairy_free_labels(labels, [{"food": "olive oil"}])
    assert cleaned == labels
    assert warnings == []


def test_plant_buttermilk_preserves_dairy_free_label():
    cleaned, warnings, _ = reconcile_dairy_free_labels(
        ["DAIRY_FREE", "MILK_FREE"],
        [{"food": "coconut buttermilk", "text": "200 ml coconut buttermilk"}],
    )
    assert cleaned == ["DAIRY_FREE", "MILK_FREE"]
    assert warnings == []
