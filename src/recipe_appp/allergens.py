from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from .datasets import normalize_ingredient_name

DAIRY_FREE_LABELS = frozenset({"DAIRY_FREE", "MILK_FREE", "MILK_DAIRY_FREE"})

_DAIRY_TERMS = (
    "milk",
    "butter",
    "cheese",
    "yogurt",
    "yoghurt",
    "curd",
    "cream",
    "whey",
    "casein",
    "ghee",
)
# Compound dairy words whose dairy root ("milk"/"butter") is not a separate token,
# so the word-boundary match on the base terms above cannot see them. Only add
# terms that are unambiguously dairy as whole words (avoiding broad substring rules
# that would misfire on "butternut", "buttercup", "cheesecloth", etc.).
_COMPOUND_DAIRY_TERMS = ("buttermilk",)
_PLANT_MILK_QUALIFIERS = {
    "almond",
    "cashew",
    "coconut",
    "hemp",
    "oat",
    "pea",
    "rice",
    "soy",
    "soya",
}
_NON_DAIRY_QUALIFIERS = {"dairy free", "non dairy", "plant based", "vegan"}
_NON_DAIRY_BUTTER_QUALIFIERS = {
    "almond",
    "apple",
    "cashew",
    "cocoa",
    "coconut",
    "peanut",
    "seed",
    "sunflower",
}


@dataclass(frozen=True)
class DairyTextFinding:
    classification: str
    trigger: str | None
    text: str

    @property
    def clear_dairy(self) -> bool:
        return self.classification == "clear_dairy"

    def to_dict(self) -> dict[str, Any]:
        return {
            "classification": self.classification,
            "trigger": self.trigger,
            "text": self.text,
            "clearDairy": self.clear_dairy,
        }


_FALSE_POSITIVE_PHRASES = (
    ("cream", re.compile(r"\bcream\s+of\s+tartar\b")),
    ("butter", re.compile(r"\bbutter\s+beans?\b")),
)


def _contains_phrase(text: str, phrase: str) -> bool:
    escaped_phrase = re.escape(phrase).replace(r"\ ", r"\s+")
    return re.search(rf"\b{escaped_phrase}\b", text) is not None


def _classify_term(text: str, term: str) -> str:
    if re.search(rf"\b(?:without|no)\s+(?:any\s+)?{re.escape(term)}\b", text):
        return "negated"
    if re.search(rf"\b{re.escape(term)}\s+free\b", text):
        return "negated"
    # Non-dairy qualifiers only apply when adjacent to the term ("almond milk"),
    # otherwise an unrelated word elsewhere in the text ("rice pudding with
    # whole milk") would wrongly suppress a real dairy match.
    if term in {"milk", "buttermilk"}:
        qualifiers = "|".join(sorted(_PLANT_MILK_QUALIFIERS))
        if re.search(rf"\b(?:{qualifiers})\s+{re.escape(term)}\b", text):
            return "plant_alternative"
    if term == "butter":
        qualifiers = "|".join(sorted(_NON_DAIRY_BUTTER_QUALIFIERS))
        if re.search(rf"\b(?:{qualifiers})\s+butter\b", text):
            return "false_positive"
    if any(_contains_phrase(text, qualifier) for qualifier in _NON_DAIRY_QUALIFIERS):
        return "plant_alternative"
    return "clear_dairy"


def classify_dairy_text(value: Any) -> DairyTextFinding:
    """Classify named dairy text conservatively; this is not an allergen guarantee."""
    original = str(value or "").strip()
    text = normalize_ingredient_name(original).replace("-", " ")
    if not text:
        return DairyTextFinding("none", None, original)

    # Remove known non-dairy phrases so their words cannot classify, but keep
    # scanning the rest of the text: "butter beans in milk sauce" is still dairy.
    false_positive_trigger: str | None = None
    for trigger, pattern in _FALSE_POSITIVE_PHRASES:
        text, substitutions = pattern.subn(" ", text)
        if substitutions and false_positive_trigger is None:
            false_positive_trigger = trigger

    # Every matched term is classified; one clearly dairy term outweighs any
    # negated or plant-based finding for a different term in the same text.
    fallback: tuple[str, str] | None = None
    for term in (*_COMPOUND_DAIRY_TERMS, *_DAIRY_TERMS):
        if not _contains_phrase(text, term):
            continue
        classification = _classify_term(text, term)
        if classification == "clear_dairy":
            return DairyTextFinding("clear_dairy", term, original)
        if fallback is None:
            fallback = (classification, term)

    if fallback is not None:
        return DairyTextFinding(fallback[0], fallback[1], original)
    if false_positive_trigger is not None:
        return DairyTextFinding("false_positive", false_positive_trigger, original)
    return DairyTextFinding("none", None, original)


def ingredient_dairy_findings(ingredients: Any) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if not isinstance(ingredients, list):
        return findings
    for index, ingredient in enumerate(ingredients):
        if isinstance(ingredient, dict):
            text = " ".join(
                str(ingredient.get(field, "")) for field in ("food", "text")
            ).strip()
        else:
            text = str(ingredient or "").strip()
        finding = classify_dairy_text(text)
        if finding.classification == "none":
            continue
        findings.append({"ingredientIndex": index, **finding.to_dict()})
    return findings


def reconcile_dairy_free_labels(
    labels: Iterable[Any],
    ingredients: Any,
) -> tuple[list[Any], list[str], list[dict[str, Any]]]:
    # When no dairy contradiction exists the labels pass through untouched, so
    # callers never record a label change that did not actually happen.
    original = list(labels)
    findings = ingredient_dairy_findings(ingredients)
    clear = [item for item in findings if item["clearDairy"]]
    if not clear:
        return original, [], findings

    removed = list(
        dict.fromkeys(
            label for label in original if isinstance(label, str) and label in DAIRY_FREE_LABELS
        )
    )
    if not removed:
        return original, [], findings

    cleaned = [
        label
        for label in original
        if not (isinstance(label, str) and label in DAIRY_FREE_LABELS)
    ]
    triggers = ", ".join(sorted({str(item["trigger"]) for item in clear}))
    warnings = [
        "Potential dairy allergen detected from named ingredient text "
        f"({triggers}); removed contradictory label {label}. "
        "Requires manual ingredient-label verification."
        for label in removed
    ]
    return cleaned, warnings, findings
