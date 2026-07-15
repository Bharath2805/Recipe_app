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


def _contains_phrase(text: str, phrase: str) -> bool:
    escaped_phrase = re.escape(phrase).replace(r"\ ", r"\s+")
    return re.search(rf"\b{escaped_phrase}\b", text) is not None


def classify_dairy_text(value: Any) -> DairyTextFinding:
    """Classify named dairy text conservatively; this is not an allergen guarantee."""
    original = str(value or "").strip()
    text = normalize_ingredient_name(original).replace("-", " ")
    if not text:
        return DairyTextFinding("none", None, original)

    if re.search(r"\b(?:cream\s+of\s+tartar|butter\s+beans?)\b", text):
        trigger = "cream" if "cream of tartar" in text else "butter"
        return DairyTextFinding("false_positive", trigger, original)

    for term in (*_COMPOUND_DAIRY_TERMS, *_DAIRY_TERMS):
        if not _contains_phrase(text, term):
            continue

        if re.search(rf"\b(?:without|no)\s+(?:any\s+)?{re.escape(term)}\b", text):
            return DairyTextFinding("negated", term, original)
        if re.search(rf"\b{re.escape(term)}\s+free\b", text):
            return DairyTextFinding("negated", term, original)

        words = set(text.split())
        if term in {"milk", "buttermilk"} and words & _PLANT_MILK_QUALIFIERS:
            return DairyTextFinding("plant_alternative", term, original)
        if term == "butter" and words & _NON_DAIRY_BUTTER_QUALIFIERS:
            return DairyTextFinding("false_positive", term, original)
        if any(_contains_phrase(text, qualifier) for qualifier in _NON_DAIRY_QUALIFIERS):
            return DairyTextFinding("plant_alternative", term, original)

        return DairyTextFinding("clear_dairy", term, original)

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
) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    cleaned = list(dict.fromkeys(item for item in labels if isinstance(item, str)))
    findings = ingredient_dairy_findings(ingredients)
    clear = [item for item in findings if item["clearDairy"]]
    if not clear:
        return cleaned, [], findings

    removed = [label for label in cleaned if label in DAIRY_FREE_LABELS]
    if not removed:
        return cleaned, [], findings

    cleaned = [label for label in cleaned if label not in DAIRY_FREE_LABELS]
    triggers = ", ".join(sorted({str(item["trigger"]) for item in clear}))
    warnings = [
        "Potential dairy allergen detected from named ingredient text "
        f"({triggers}); removed contradictory label {label}. "
        "Requires manual ingredient-label verification."
        for label in removed
    ]
    return cleaned, warnings, findings
