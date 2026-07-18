from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .nutrition import (
    EXPECTED_NUTRIENT_UNITS,
    NUTRIENT_CODE_PATTERN,
    convert_unit,
    normalize_nutrient_record,
    normalize_source_nutrients,
    normalize_unit,
    parse_number,
    validate_per_100g_nutrient,
)
from .paths import INGREDIENTS_ROOT
from .serialization import strict_json_loads

# Runtime files are an explicit inventory, not a precedence list. Duplicate
# identities are resolved from agreeing nutrition; unsafe conflicts are
# rejected as ambiguous.
RUNTIME_INGREDIENT_FILES = (
    "IngredientsBG_3_4_converted_with_labels_nutrition_whitelist_only.json",
    "IngredientsBG_converted_with_labels.json",
    "IngredientsBG_2_converted_with_labels.json",
    "IngredientsBG_5_6_converted_with_labels.json",
    "IngredientsBG_7_9_converted_with_labels.json",
    "IngredientsBG_10_13_converted_with_labels.json",
    "IngredientsBG_14_15_converted_with_labels.json",
    "IngredientsBG_last_converted_with_labels.json",
    "EFIngredients_01_216.json",
    "USIngredients_all_recoded_v2_nutrition_whitelist_only.json",
)

HISTORICAL_INGREDIENT_FILES = (
    "IngredientsBG_3_4_converted_with_labels.json",
)

_MODIFIERS = {
    "baked",
    "boiled",
    "canned",
    "cooked",
    "dried",
    "fresh",
    "frozen",
    "raw",
    "roasted",
    "steamed",
}


def normalize_ingredient_name(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold().strip()
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"[^\w\s-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _without_modifiers(value: str) -> str:
    return " ".join(word for word in value.split() if word not in _MODIFIERS)


@dataclass(frozen=True)
class IngredientMatch:
    record: dict[str, Any] | None
    source_file: str = ""
    match_type: str = "none"
    score: float = 0.0
    ambiguous: bool = False
    alternatives: tuple[str, ...] = ()

    @property
    def safe_for_nutrition(self) -> bool:
        return bool(
            self.record is not None
            and not self.ambiguous
            and self.match_type in {"exact", "punctuation_normalized"}
        )


@dataclass
class IngredientDatasetAudit:
    files: list[dict[str, Any]] = field(default_factory=list)
    raw_records: int = 0
    unique_names: int = 0
    unique_casefold_names: int = 0
    duplicate_rows: int = 0
    duplicate_casefold_rows: int = 0
    conflicting_duplicates: int = 0
    nutrient_rows: int = 0
    invalid_nutrient_rows: int = 0
    invalid_nutrient_orientation_rows: int = 0
    invalid_nutrient_unit_rows: int = 0
    invalid_records: int = 0
    runtime_duplicate_groups: int = 0
    runtime_legacy_conflict_rows: int = 0
    runtime_ambiguous_groups: int = 0
    runtime_conflict_types: dict[str, int] = field(default_factory=dict)
    nutrient_issue_counts: dict[str, int] = field(default_factory=dict)
    nutrient_issues: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "files": self.files,
            "rawRecords": self.raw_records,
            "uniqueNames": self.unique_names,
            "uniqueCasefoldNames": self.unique_casefold_names,
            "duplicateRows": self.duplicate_rows,
            "duplicateCasefoldRows": self.duplicate_casefold_rows,
            "conflictingDuplicates": self.conflicting_duplicates,
            "nutrientRows": self.nutrient_rows,
            "invalidNutrientRows": self.invalid_nutrient_rows,
            "invalidNutrientOrientationRows": self.invalid_nutrient_orientation_rows,
            "invalidNutrientOrientationRowsNote": (
                "legacy field name retained for comparison; these are split-fragment rows "
                "with missing labels, not reversed name/label orientation"
            ),
            "splitNutrientFragmentRows": sum(
                item.get("problemType") == "invalid_json_structure"
                for item in self.nutrient_issues
            ),
            "invalidNutrientUnitRows": self.invalid_nutrient_unit_rows,
            "invalidRecords": self.invalid_records,
            "runtimeDuplicateGroups": self.runtime_duplicate_groups,
            "runtimeLegacyConflictRows": self.runtime_legacy_conflict_rows,
            "runtimeAmbiguousGroups": self.runtime_ambiguous_groups,
            "runtimeConflictTypes": self.runtime_conflict_types,
            "nutrientIssueCounts": self.nutrient_issue_counts,
            "nutrientIssues": self.nutrient_issues,
        }


def _normalized_nutrient_map(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    normalized = normalize_source_nutrients(record.get("nutritionValue"))
    return {str(item["label"]): item for item in normalized.nutrients}


def _nutrients_agree(first: dict[str, Any], second: dict[str, Any]) -> bool:
    try:
        converted = convert_unit(
            float(second["quantity"]), str(second["unit"]), str(first["unit"])
        )
    except (TypeError, ValueError):
        return False
    return math.isclose(
        float(first["quantity"]), converted, rel_tol=1e-9, abs_tol=1e-12
    )


def _classify_candidate_group(candidates: list[dict[str, Any]]) -> str:
    raw_signatures = {
        json.dumps(item["record"], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        for item in candidates
    }
    if len(raw_signatures) == 1:
        return "equivalent_records"

    maps = [_normalized_nutrient_map(item["record"]) for item in candidates]
    signatures = [
        {
            code: (nutrient["quantity"], nutrient["unit"])
            for code, nutrient in nutrient_map.items()
        }
        for nutrient_map in maps
    ]
    if all(signatures[0] == signature for signature in signatures[1:]):
        return "same_normalized_nutrition"
    if any(not nutrient_map for nutrient_map in maps):
        return "disjoint_or_missing_nutrition"

    has_shared_code = False
    for first_index, first in enumerate(maps):
        for second in maps[first_index + 1 :]:
            shared = first.keys() & second.keys()
            has_shared_code = has_shared_code or bool(shared)
            if any(not _nutrients_agree(first[code], second[code]) for code in shared):
                return "conflicting_nutrition"
    return "compatible_subset_or_superset" if has_shared_code else "disjoint_or_missing_nutrition"


def _preferred_unit(code: str, candidates: list[dict[str, Any]]) -> str:
    expected = EXPECTED_NUTRIENT_UNITS.get(code)
    if expected is not None:
        return expected
    units = Counter(str(item["unit"]) for item in candidates)
    order = {"g": 0, "mg": 1, "µg": 2, "kg": 3, "kcal": 4, "kJ": 5}
    return min(units, key=lambda unit: (-units[unit], order.get(unit, 99), unit))


def _merge_agreeing_candidates(
    key: str,
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    names = Counter(str(item["record"].get("name", "")).strip() for item in candidates)
    display_name = min(names, key=lambda name: (-names[name], len(name), name.casefold()))
    by_code: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        for code, nutrient in _normalized_nutrient_map(candidate["record"]).items():
            by_code.setdefault(code, []).append(nutrient)

    nutrients: list[dict[str, Any]] = []
    for code in sorted(by_code):
        nutrient_candidates = by_code[code]
        target_unit = _preferred_unit(code, nutrient_candidates)
        first = nutrient_candidates[0]
        quantity = convert_unit(float(first["quantity"]), str(first["unit"]), target_unit)
        nutrients.append(
            {
                "name": first["name"],
                "label": code,
                "value": quantity,
                "unit": target_unit,
            }
        )

    merged: dict[str, Any] = {
        "name": display_name or key,
        "nutritionValue": nutrients,
        "_resolution": "merged only agreeing nutrient values across duplicate identities",
        "_sourceFiles": sorted({str(item["sourceFile"]) for item in candidates}),
    }
    for field_name in ("language",):
        values = {item["record"].get(field_name) for item in candidates}
        if len(values) == 1:
            merged[field_name] = values.pop()
    for field_name in ("allergen_label", "nutrients_label"):
        lists = [
            {str(value) for value in item["record"].get(field_name, []) if isinstance(value, str)}
            for item in candidates
        ]
        if lists:
            merged[field_name] = sorted(set.intersection(*lists))
    return merged


class IngredientDataset:
    def __init__(
        self,
        directory: Path | str = INGREDIENTS_ROOT,
        filenames: tuple[str, ...] = RUNTIME_INGREDIENT_FILES,
    ) -> None:
        self.directory = Path(directory)
        self.filenames = filenames
        self.records: list[dict[str, Any]] = []
        self.all_records: list[dict[str, Any]] = []
        self.lookup: dict[str, dict[str, Any]] = {}
        self.sources: dict[str, str] = {}
        self.candidate_groups: dict[str, list[dict[str, Any]]] = {}
        self.conflict_groups: list[dict[str, Any]] = []
        self.ambiguous_keys: dict[str, dict[str, Any]] = {}
        self.legacy_conflict_rows: list[dict[str, str]] = []
        self.duplicate_conflicts: list[dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        self.records = []
        self.all_records = []
        self.lookup = {}
        self.sources = {}
        self.candidate_groups = {}
        self.conflict_groups = []
        self.ambiguous_keys = {}
        self.legacy_conflict_rows = []
        self.duplicate_conflicts = []

        first_by_key: dict[str, dict[str, Any]] = {}
        first_source_by_key: dict[str, str] = {}

        for filename in self.filenames:
            path = self.directory / filename
            try:
                payload = strict_json_loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"Unable to load ingredient dataset {filename}: {exc}") from exc
            except ValueError as exc:
                raise ValueError(f"Ingredient dataset {filename} contains invalid JSON: {exc}") from exc
            if not isinstance(payload, list):
                raise ValueError(f"Ingredient dataset {filename} must contain a JSON array")

            for raw_record in payload:
                if not isinstance(raw_record, dict) or not str(raw_record.get("name", "")).strip():
                    continue
                record = deepcopy(raw_record)
                key = normalize_ingredient_name(record["name"])
                if not key:
                    continue
                self.all_records.append(record)
                self.candidate_groups.setdefault(key, []).append(
                    {"sourceFile": filename, "record": record}
                )
                if key in first_by_key:
                    if first_by_key[key] != record:
                        self.legacy_conflict_rows.append(
                            {
                                "name": str(record["name"]),
                                "kept": first_source_by_key[key],
                                "ignored": filename,
                            }
                        )
                else:
                    first_by_key[key] = record
                    first_source_by_key[key] = filename

        for key, candidates in self.candidate_groups.items():
            if len(candidates) == 1:
                record = deepcopy(candidates[0]["record"])
                source_files = [str(candidates[0]["sourceFile"])]
            else:
                conflict_type = _classify_candidate_group(candidates)
                safe = conflict_type in {
                    "equivalent_records",
                    "same_normalized_nutrition",
                    "compatible_subset_or_superset",
                }
                details = {
                    "ingredientKey": key,
                    "candidateCount": len(candidates),
                    "candidateRecords": deepcopy(candidates),
                    "conflictType": conflict_type,
                    "nutritionValuesDiffer": conflict_type == "conflicting_nutrition",
                    "unitsDiffer": len(
                        {
                            str(nutrient.get("unit"))
                            for item in candidates
                            for nutrient in item["record"].get("nutritionValue", [])
                            if isinstance(nutrient, dict)
                        }
                    )
                    > 1,
                    "sourceAuthority": "none_configured",
                    "legacyPrecedence": "first runtime file won",
                    "resolution": (
                        "merged agreeing normalized nutrients"
                        if safe
                        else "rejected as ambiguous in deterministic matching"
                    ),
                    "ambiguous": not safe,
                }
                self.conflict_groups.append(details)
                if not safe:
                    self.ambiguous_keys[key] = details
                    self.duplicate_conflicts.append(details)
                    continue
                if conflict_type == "equivalent_records":
                    record = deepcopy(candidates[0]["record"])
                else:
                    record = _merge_agreeing_candidates(key, candidates)
                source_files = sorted({str(item["sourceFile"]) for item in candidates})

            self.lookup[key] = record
            self.sources[key] = ", ".join(source_files)
            self.records.append(record)

    def source_for(self, record: dict[str, Any]) -> str:
        return self.sources.get(normalize_ingredient_name(record.get("name")), "unknown")

    def candidates_for(self, ingredient_name: str) -> list[dict[str, Any]]:
        return deepcopy(self.candidate_groups.get(normalize_ingredient_name(ingredient_name), []))

    def source_quality_issues(self, record: dict[str, Any]) -> list[dict[str, Any]]:
        """Return raw candidate errors that resolution must not silently erase."""
        key = normalize_ingredient_name(record.get("name"))
        candidates = self.candidate_groups.get(key, [])
        issues: list[dict[str, Any]] = []
        seen: set[str] = set()
        for candidate in candidates:
            normalized = normalize_source_nutrients(candidate["record"].get("nutritionValue"))
            for issue in normalized.issues:
                if issue.get("severity") != "error":
                    continue
                enriched = {
                    **deepcopy(issue),
                    "sourceFile": str(candidate["sourceFile"]),
                }
                signature = json.dumps(enriched, sort_keys=True, ensure_ascii=False)
                if signature in seen:
                    continue
                seen.add(signature)
                issues.append(enriched)
        return issues

    def match(self, ingredient_name: str) -> IngredientMatch:
        query = normalize_ingredient_name(ingredient_name)
        if not query:
            return IngredientMatch(None)

        if query in self.ambiguous_keys:
            candidates = self.candidate_groups[query]
            return IngredientMatch(
                None,
                match_type="ambiguous_dataset_conflict",
                score=1.0,
                ambiguous=True,
                alternatives=tuple(
                    f"{item['record'].get('name', query)} [{item['sourceFile']}]"
                    for item in candidates
                ),
            )

        direct = self.lookup.get(query)
        if direct is not None:
            return IngredientMatch(deepcopy(direct), self.source_for(direct), "exact", 1.0)

        # Collapse whitespace after replacing separators so "sun - dried" and
        # "sun-dried" normalize to the same key.
        punctuation_query = re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", query)).strip()
        punctuation_matches = [
            (key, record)
            for key, record in self.lookup.items()
            if re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", key)).strip() == punctuation_query
        ]
        if len(punctuation_matches) == 1:
            _, record = punctuation_matches[0]
            return IngredientMatch(
                deepcopy(record),
                self.source_for(record),
                "punctuation_normalized",
                0.99,
            )
        if len(punctuation_matches) > 1:
            return IngredientMatch(
                None,
                match_type="ambiguous_punctuation_match",
                score=0.99,
                ambiguous=True,
                alternatives=tuple(str(item[1].get("name", item[0])) for item in punctuation_matches[:3]),
            )

        simplified = _without_modifiers(query)
        if simplified and simplified in self.ambiguous_keys:
            candidates = self.candidate_groups[simplified]
            return IngredientMatch(
                None,
                match_type="ambiguous_dataset_conflict",
                score=0.98,
                ambiguous=True,
                alternatives=tuple(
                    f"{item['record'].get('name', simplified)} [{item['sourceFile']}]"
                    for item in candidates
                ),
            )
        if simplified and simplified != query and simplified in self.lookup:
            record = self.lookup[simplified]
            return IngredientMatch(
                deepcopy(record),
                self.source_for(record),
                "modifier_normalized",
                0.98,
            )

        parenthetical = re.findall(r"\(([^)]+)\)", ingredient_name)
        for candidate in parenthetical:
            nested = self.match(candidate)
            if nested.record is not None and not nested.ambiguous:
                return IngredientMatch(
                    nested.record,
                    nested.source_file,
                    "parenthetical_alias",
                    min(nested.score, 0.95),
                )

        query_tokens = set(simplified.split())
        scored: list[tuple[float, str, dict[str, Any], str]] = []
        for key, record in self.lookup.items():
            candidate = _without_modifiers(key)
            candidate_tokens = set(candidate.split())
            if query_tokens and query_tokens <= candidate_tokens:
                token_score = len(query_tokens) / len(candidate_tokens)
                score = 0.88 + min(0.09, token_score * 0.09)
            else:
                score = SequenceMatcher(None, simplified, candidate).ratio()
            if score >= 0.88:
                scored.append((score, key, record, self.sources[key]))

        if not scored:
            return IngredientMatch(None)
        scored.sort(key=lambda item: (-item[0], item[1]))
        best = scored[0]
        alternatives = tuple(item[2]["name"] for item in scored[:3])
        ambiguous = len(scored) > 1 and best[0] - scored[1][0] < 0.03
        return IngredientMatch(
            None if ambiguous else deepcopy(best[2]),
            "" if ambiguous else best[3],
            "ambiguous" if ambiguous else "fuzzy",
            best[0],
            ambiguous,
            alternatives,
        )

    def find(self, ingredient_name: str) -> dict[str, Any] | None:
        match = self.match(ingredient_name)
        return match.record if match.safe_for_nutrition else None


def _raw_split_pair(first: Any, second: Any) -> bool:
    if not isinstance(first, dict) or not isinstance(second, dict):
        return False
    return bool(
        first.get("label") is None
        and first.get("unit") is None
        and second.get("label") is None
        and second.get("unit") is None
        and parse_number(first.get("value")) is not None
        and NUTRIENT_CODE_PATTERN.fullmatch(str(second.get("name", "")).strip())
        and normalize_unit(second.get("value")) is not None
    )


def _source_issue(
    path: Path,
    ingredient: str,
    index: int,
    row: dict[str, Any],
    *,
    problem_type: str,
    failure: str,
    safely_correctable: bool,
    action: str,
    code: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    return {
        "datasetPath": str(path.resolve()),
        "ingredientIdentity": ingredient,
        "nutrientIndex": index,
        "nutrientCode": code if code is not None else row.get("label"),
        "nutrientName": name if name is not None else row.get("name"),
        "quantity": row.get("quantity", row.get("value")),
        "unit": row.get("unit"),
        "basis": "per_100_g",
        "problemType": problem_type,
        "validationFailure": failure,
        "safelyCorrectable": safely_correctable,
        "quarantined": True,
        "action": action,
    }


def _audit_record_nutrients(
    path: Path,
    ingredient: str,
    nutrients: list[Any],
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    split_details: dict[int, tuple[int, str, str, bool, str]] = {}
    for index in range(len(nutrients) - 1):
        if not _raw_split_pair(nutrients[index], nutrients[index + 1]):
            continue
        first = nutrients[index]
        second = nutrients[index + 1]
        reconstructed = normalize_nutrient_record(
            {
                "name": first.get("name"),
                "label": second.get("name"),
                "value": first.get("value"),
                "unit": second.get("value"),
            }
        )
        quality = (
            validate_per_100g_nutrient(reconstructed.record)
            if reconstructed.record is not None
            else None
        )
        safe = bool(quality and quality.valid)
        reason = (
            "adjacent rows can be reconstructed safely"
            if safe
            else "adjacent rows reconstruct structurally, but the resulting code/unit pair is invalid"
        )
        details = (
            index + 1,
            str(second.get("name", "")),
            str(first.get("name", "")),
            safe,
            reason,
        )
        split_details[index] = details
        split_details[index + 1] = (index, details[1], details[2], safe, reason)

    normalized_rows: dict[int, dict[str, Any]] = {}
    for index, row in enumerate(nutrients):
        if not isinstance(row, dict):
            issues.append(
                _source_issue(
                    path,
                    ingredient,
                    index,
                    {},
                    problem_type="invalid_json_structure",
                    failure="nutrient row is not an object",
                    safely_correctable=False,
                    action="quarantine row",
                )
            )
            continue
        if index in split_details:
            pair_index, code, name, safe, reason = split_details[index]
            issues.append(
                {
                    **_source_issue(
                        path,
                        ingredient,
                        index,
                        row,
                        problem_type="invalid_json_structure",
                        failure="nutrient fields are split across adjacent JSON rows",
                        safely_correctable=safe,
                        action=("reconstruct pair" if safe else "quarantine pair"),
                        code=code,
                        name=name,
                    ),
                    "pairedNutrientIndex": pair_index,
                    "correctionAssessment": reason,
                }
            )
            continue

        normalized = normalize_nutrient_record(row)
        if normalized.record is None:
            message = "; ".join(normalized.errors)
            raw_unit = str(row.get("unit", "")).strip()
            if "unit" in message:
                problem_type = "missing_unit" if not raw_unit else "unsupported_unit"
            elif "label" in message:
                problem_type = "missing_nutrient_code" if not row.get("label") else "invalid_nutrient_code"
            elif "negative" in message:
                problem_type = "negative_value"
            elif "quantity" in message:
                problem_type = "missing_quantity"
            else:
                problem_type = "other"

            duplicate_of_valid = False
            code = str(row.get("label", ""))
            quantity = parse_number(row.get("quantity", row.get("value")))
            raw_row_unit = str(row.get("unit", "") or "").strip()
            row_unit = normalize_unit(raw_row_unit)
            # A row whose unit is present but unsupported (e.g. "oz") can never
            # be proven redundant: the same numeric quantity in an unknown unit
            # may represent a conflicting value.
            comparable_unit = not raw_row_unit or row_unit is not None
            if code and quantity is not None and comparable_unit:
                for other_index, other in enumerate(nutrients):
                    if other_index == index:
                        continue
                    other_normalized = normalize_nutrient_record(other)
                    if other_normalized.record is None or other_normalized.record["label"] != code:
                        continue
                    if row_unit is not None:
                        try:
                            candidate_quantity = convert_unit(
                                quantity, row_unit, str(other_normalized.record["unit"])
                            )
                        except ValueError:
                            continue
                    else:
                        candidate_quantity = quantity
                    if math.isclose(
                        float(other_normalized.record["quantity"]),
                        candidate_quantity,
                        rel_tol=1e-9,
                        abs_tol=1e-12,
                    ):
                        duplicate_of_valid = True
                        break
            issues.append(
                _source_issue(
                    path,
                    ingredient,
                    index,
                    row,
                    problem_type=problem_type,
                    failure=message,
                    safely_correctable=duplicate_of_valid,
                    action=(
                        "quarantine redundant invalid duplicate"
                        if duplicate_of_valid
                        else "quarantine row; no authoritative correction available"
                    ),
                )
            )
            continue

        normalized_rows[index] = normalized.record
        quality = validate_per_100g_nutrient(normalized.record)
        if not quality.valid:
            issues.append(
                _source_issue(
                    path,
                    ingredient,
                    index,
                    row,
                    problem_type=quality.problem_type or "other",
                    failure=quality.message or "nutrient-aware validation failed",
                    safely_correctable=False,
                    action="preserve source row and quarantine from deterministic totals",
                    code=str(normalized.record["label"]),
                    name=str(normalized.record["name"]),
                )
            )

    indexes_by_code: dict[str, list[int]] = {}
    for index, normalized_row in normalized_rows.items():
        indexes_by_code.setdefault(str(normalized_row["label"]), []).append(index)
    for code, indexes in indexes_by_code.items():
        if len(indexes) < 2:
            continue
        first = normalized_rows[indexes[0]]
        equivalent = all(_nutrients_agree(first, normalized_rows[index]) for index in indexes[1:])
        reported_indexes = indexes[1:] if equivalent else indexes
        for index in reported_indexes:
            row = nutrients[index]
            issues.append(
                _source_issue(
                    path,
                    ingredient,
                    index,
                    row,
                    problem_type="duplicate_nutrient",
                    failure=(
                        "equivalent duplicate nutrient row"
                        if equivalent
                        else "conflicting duplicate nutrient values for the same code"
                    ),
                    safely_correctable=equivalent,
                    action=(
                        "deduplicate equivalent row"
                        if equivalent
                        else "quarantine all candidates for this nutrient code"
                    ),
                    code=code,
                    name=str(normalized_rows[index]["name"]),
                )
            )
    return issues


def audit_ingredient_files(directory: Path | str = INGREDIENTS_ROOT) -> IngredientDatasetAudit:
    directory = Path(directory)
    audit = IngredientDatasetAudit()
    seen: dict[str, dict[str, Any]] = {}
    seen_casefold_names: set[str] = set()

    for filename in (*RUNTIME_INGREDIENT_FILES, *HISTORICAL_INGREDIENT_FILES):
        path = directory / filename
        try:
            payload = strict_json_loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            audit.files.append({"path": str(path), "readable": False, "count": 0})
            audit.invalid_records += 1
            continue

        count = len(payload) if isinstance(payload, list) else 0
        audit.files.append(
            {
                "path": str(path),
                "readable": isinstance(payload, list),
                "count": count,
                "runtime": filename in RUNTIME_INGREDIENT_FILES,
            }
        )
        if not isinstance(payload, list):
            audit.invalid_records += 1
            continue
        audit.raw_records += len(payload)
        for record in payload:
            if not isinstance(record, dict) or not str(record.get("name", "")).strip():
                audit.invalid_records += 1
                continue
            key = normalize_ingredient_name(record["name"])
            casefold_name = str(record["name"]).strip().casefold()
            if casefold_name in seen_casefold_names:
                audit.duplicate_casefold_rows += 1
            else:
                seen_casefold_names.add(casefold_name)
            if key in seen:
                audit.duplicate_rows += 1
                if seen[key] != record:
                    audit.conflicting_duplicates += 1
            else:
                seen[key] = record
            nutrients = record.get("nutritionValue")
            if not isinstance(nutrients, list):
                audit.invalid_records += 1
                continue
            audit.nutrient_issues.extend(
                _audit_record_nutrients(path, str(record["name"]), nutrients)
            )
            for nutrient in nutrients:
                audit.nutrient_rows += 1
                normalized = normalize_nutrient_record(nutrient)
                if normalized.record is None:
                    audit.invalid_nutrient_rows += 1
                    if any("label must contain" in error for error in normalized.errors):
                        audit.invalid_nutrient_orientation_rows += 1
                    if any("unit is missing" in error for error in normalized.errors):
                        audit.invalid_nutrient_unit_rows += 1
    audit.unique_names = len(seen)
    audit.unique_casefold_names = len(seen_casefold_names)
    runtime_dataset = IngredientDataset(directory)
    audit.runtime_duplicate_groups = len(runtime_dataset.conflict_groups)
    audit.runtime_legacy_conflict_rows = len(runtime_dataset.legacy_conflict_rows)
    audit.runtime_ambiguous_groups = len(runtime_dataset.ambiguous_keys)
    audit.runtime_conflict_types = dict(
        sorted(Counter(item["conflictType"] for item in runtime_dataset.conflict_groups).items())
    )
    audit.nutrient_issue_counts = dict(
        sorted(Counter(item["problemType"] for item in audit.nutrient_issues).items())
    )
    return audit
