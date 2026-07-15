from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from .datasets import IngredientDataset, normalize_ingredient_name
from .nutrition import normalize_source_nutrients
from .paths import AUTHORITATIVE_DATA_ROOT
from .serialization import strict_json_loads

VERIFIED_MAPPING_STATUSES = {"verified_exact", "verified_alias"}
LOCAL_MAPPING_STATUS = "local_exact"


def strict_nutrition_eligibility(
    record: dict[str, Any],
) -> tuple[bool, list[dict[str, Any]]]:
    normalized = normalize_source_nutrients(record.get("nutritionValue"))
    errors = [
        deepcopy(issue)
        for issue in normalized.issues
        if issue.get("severity") == "error"
    ]
    if not normalized.nutrients and not errors:
        errors.append(
            {
                "severity": "error",
                "code": "missing_nutrition",
                "message": "ingredient has no usable nutrition rows",
            }
        )
    return bool(normalized.nutrients) and not errors, errors


def strict_dataset_eligibility(
    dataset: IngredientDataset,
    record: dict[str, Any],
) -> tuple[bool, list[dict[str, Any]]]:
    """Require both the resolved record and every contributing source row to be clean."""
    eligible, errors = strict_nutrition_eligibility(record)
    source_errors = dataset.source_quality_issues(record)
    combined: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for issue in [*source_errors, *errors]:
        signature = (
            str(issue.get("code", "")),
            str(issue.get("message", "")),
            str(issue.get("nutrient", "")),
        )
        if signature in seen:
            continue
        seen.add(signature)
        combined.append(issue)
    return eligible and not source_errors, combined


@dataclass(frozen=True)
class SourceNutrient:
    source_nutrient_id: str
    source_nutrient_name: str
    source_nutrient_unit: str
    amount: float
    internal_code: str
    internal_name: str


@dataclass(frozen=True)
class AuthoritativeFoodRecord:
    source_name: str
    source_version: str
    source_food_id: str
    original_food_name: str
    normalised_food_name: str
    food_category: str
    preparation_state: str
    value_basis: str
    retrieval_date: str
    licence: str
    mapping_confidence: float
    validation_status: str
    source_warning: str
    nutrients: tuple[SourceNutrient, ...]


@dataclass(frozen=True)
class IngredientMapping:
    internal_ingredient_identity: str
    canonical_display_name: str
    aliases: tuple[str, ...]
    source: str | None
    source_food_id: str | None
    source_food_name: str | None
    preparation_state: str
    mapping_status: str
    mapping_confidence: float
    reviewer_note: str
    last_validation_date: str


@dataclass(frozen=True)
class NutrientMapping:
    internal_code: str
    internal_name: str
    source: str
    source_nutrient_id: str
    source_nutrient_name: str
    source_unit: str
    canonical_internal_unit: str
    conversion_rule: str
    mapping_status: str
    notes: str


class NutritionSourceAdapter(Protocol):
    source_name: str
    source_version: str

    def get_record(self, source_food_id: str) -> AuthoritativeFoodRecord | None: ...

    def all_records(self) -> list[AuthoritativeFoodRecord]: ...


class JsonNutritionSource:
    def __init__(
        self,
        *,
        source_name: str,
        source_version: str,
        records: list[AuthoritativeFoodRecord],
    ) -> None:
        self.source_name = source_name
        self.source_version = source_version
        self._records = {record.source_food_id: record for record in records}

    def get_record(self, source_food_id: str) -> AuthoritativeFoodRecord | None:
        return self._records.get(source_food_id)

    def all_records(self) -> list[AuthoritativeFoodRecord]:
        return list(self._records.values())


class FoodDataCentralSource(JsonNutritionSource):
    pass


class CiqualSource(JsonNutritionSource):
    pass


class LocalIngredientSource(JsonNutritionSource):
    pass


def _require_text(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be non-empty text")
    return value


def _require_float(payload: dict[str, Any], key: str) -> float:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be numeric")
    return float(value)


def _food_record_from_json(payload: dict[str, Any]) -> AuthoritativeFoodRecord:
    nutrients = payload.get("nutrients")
    if not isinstance(nutrients, list):
        raise ValueError("authoritative source nutrients must be an array")
    parsed_nutrients: list[SourceNutrient] = []
    for nutrient in nutrients:
        if not isinstance(nutrient, dict):
            raise ValueError("authoritative nutrient must be an object")
        parsed_nutrients.append(
            SourceNutrient(
                source_nutrient_id=_require_text(nutrient, "sourceNutrientId"),
                source_nutrient_name=_require_text(nutrient, "sourceNutrientName"),
                source_nutrient_unit=_require_text(nutrient, "sourceNutrientUnit"),
                amount=_require_float(nutrient, "amount"),
                internal_code=_require_text(nutrient, "internalCode"),
                internal_name=_require_text(nutrient, "internalName"),
            )
        )
    return AuthoritativeFoodRecord(
        source_name=_require_text(payload, "sourceName"),
        source_version=_require_text(payload, "sourceVersion"),
        source_food_id=_require_text(payload, "sourceFoodId"),
        original_food_name=_require_text(payload, "originalFoodName"),
        normalised_food_name=_require_text(payload, "normalisedFoodName"),
        food_category=_require_text(payload, "foodCategory"),
        preparation_state=_require_text(payload, "preparationState"),
        value_basis=_require_text(payload, "valueBasis"),
        retrieval_date=_require_text(payload, "retrievalDate"),
        licence=_require_text(payload, "licence"),
        mapping_confidence=_require_float(payload, "mappingConfidence"),
        validation_status=_require_text(payload, "validationStatus"),
        source_warning=str(payload.get("sourceWarning", "")),
        nutrients=tuple(parsed_nutrients),
    )


def _ingredient_mapping_from_json(payload: dict[str, Any]) -> IngredientMapping:
    aliases = payload.get("aliases")
    if not isinstance(aliases, list) or not all(isinstance(item, str) for item in aliases):
        raise ValueError("ingredient mapping aliases must be an array of text")
    return IngredientMapping(
        internal_ingredient_identity=_require_text(payload, "internalIngredientIdentity"),
        canonical_display_name=_require_text(payload, "canonicalDisplayName"),
        aliases=tuple(item for item in aliases if item.strip()),
        source=payload.get("source") if isinstance(payload.get("source"), str) else None,
        source_food_id=(
            payload.get("sourceFoodId") if isinstance(payload.get("sourceFoodId"), str) else None
        ),
        source_food_name=(
            payload.get("sourceFoodName") if isinstance(payload.get("sourceFoodName"), str) else None
        ),
        preparation_state=_require_text(payload, "preparationState"),
        mapping_status=_require_text(payload, "mappingStatus"),
        mapping_confidence=_require_float(payload, "mappingConfidence"),
        reviewer_note=_require_text(payload, "reviewerNote"),
        last_validation_date=_require_text(payload, "lastValidationDate"),
    )


def _nutrient_mapping_from_json(payload: dict[str, Any]) -> NutrientMapping:
    return NutrientMapping(
        internal_code=_require_text(payload, "internalCode"),
        internal_name=_require_text(payload, "internalName"),
        source=_require_text(payload, "source"),
        source_nutrient_id=_require_text(payload, "sourceNutrientId"),
        source_nutrient_name=_require_text(payload, "sourceNutrientName"),
        source_unit=_require_text(payload, "sourceUnit"),
        canonical_internal_unit=_require_text(payload, "canonicalInternalUnit"),
        conversion_rule=_require_text(payload, "conversionRule"),
        mapping_status=_require_text(payload, "mappingStatus"),
        notes=_require_text(payload, "notes"),
    )


class AuthoritativeNutritionIndex:
    """Reviewed authoritative nutrition mappings with no fuzzy promotion path."""

    def __init__(
        self,
        *,
        records: list[AuthoritativeFoodRecord],
        mappings: list[IngredientMapping],
        nutrient_mappings: list[NutrientMapping],
        source_metadata: list[dict[str, Any]],
    ) -> None:
        self.records_by_key = {
            (record.source_name, record.source_food_id): record for record in records
        }
        self.records_by_food_id = {record.source_food_id: record for record in records}
        self.mappings = mappings
        self.nutrient_mappings = nutrient_mappings
        self.source_metadata = source_metadata
        mappings_by_alias: dict[str, list[IngredientMapping]] = {}
        for mapping in mappings:
            normalized_aliases = {
                normalize_ingredient_name(alias)
                for alias in (mapping.canonical_display_name, *mapping.aliases)
            }
            for normalized in normalized_aliases:
                if normalized:
                    mappings_by_alias.setdefault(normalized, []).append(mapping)

        self._mapping_by_alias: dict[str, IngredientMapping] = {}
        for normalized, candidates in mappings_by_alias.items():
            unique_candidates = list(dict.fromkeys(candidates))
            if len(unique_candidates) == 1:
                self._mapping_by_alias[normalized] = unique_candidates[0]
                continue
            canonical_names = sorted(
                {mapping.canonical_display_name for mapping in unique_candidates},
                key=str.casefold,
            )
            self._mapping_by_alias[normalized] = IngredientMapping(
                internal_ingredient_identity=f"ambiguous-alias:{normalized}",
                canonical_display_name=normalized,
                aliases=(),
                source=None,
                source_food_id=None,
                source_food_name=None,
                preparation_state="ambiguous",
                mapping_status="ambiguous",
                mapping_confidence=0.0,
                reviewer_note=(
                    "Alias is shared by multiple reviewed mappings: "
                    + ", ".join(canonical_names)
                ),
                last_validation_date="unresolved",
            )
        self._verified_nutrient_pairs = {
            (mapping.source, mapping.source_nutrient_id, mapping.internal_code)
            for mapping in nutrient_mappings
            if mapping.mapping_status in VERIFIED_MAPPING_STATUSES
        }

    @classmethod
    def from_directory(cls, directory: Path | str = AUTHORITATIVE_DATA_ROOT) -> AuthoritativeNutritionIndex:
        directory = Path(directory)
        foods_payload = strict_json_loads(
            (directory / "authoritative_foods.json").read_text(encoding="utf-8")
        )
        if not isinstance(foods_payload, dict):
            raise ValueError("authoritative foods payload must be an object")
        records_payload = foods_payload.get("records")
        sources_payload = foods_payload.get("sources")
        if not isinstance(records_payload, list) or not isinstance(sources_payload, list):
            raise ValueError("authoritative foods payload is missing arrays")
        records = [
            _food_record_from_json(item)
            for item in records_payload
            if isinstance(item, dict)
        ]

        mappings_payload = strict_json_loads(
            (directory / "ingredient_mappings.json").read_text(encoding="utf-8")
        )
        nutrient_mappings_payload = strict_json_loads(
            (directory / "nutrient_mappings.json").read_text(encoding="utf-8")
        )
        if not isinstance(mappings_payload, list) or not isinstance(nutrient_mappings_payload, list):
            raise ValueError("authoritative mappings must be arrays")
        return cls(
            records=records,
            mappings=[
                _ingredient_mapping_from_json(item)
                for item in mappings_payload
                if isinstance(item, dict)
            ],
            nutrient_mappings=[
                _nutrient_mapping_from_json(item)
                for item in nutrient_mappings_payload
                if isinstance(item, dict)
            ],
            source_metadata=[
                deepcopy(item) for item in sources_payload if isinstance(item, dict)
            ],
        )

    def adapters(self) -> list[NutritionSourceAdapter]:
        grouped: dict[str, list[AuthoritativeFoodRecord]] = {}
        versions: dict[str, str] = {}
        for record in self.records_by_key.values():
            grouped.setdefault(record.source_name, []).append(record)
            versions.setdefault(record.source_name, record.source_version)
        adapters: list[NutritionSourceAdapter] = []
        for source_name, records in sorted(grouped.items()):
            adapter_cls: type[JsonNutritionSource]
            if source_name == "FoodData Central":
                adapter_cls = FoodDataCentralSource
            elif source_name == "ANSES CIQUAL":
                adapter_cls = CiqualSource
            else:
                adapter_cls = JsonNutritionSource
            adapters.append(
                adapter_cls(
                    source_name=source_name,
                    source_version=versions[source_name],
                    records=records,
                )
            )
        return adapters

    def mapping_counts(self) -> dict[str, int]:
        counts = Counter(mapping.mapping_status for mapping in self.mappings)
        for status in (
            "verified_exact",
            "verified_alias",
            "probable_requires_confirmation",
            "ambiguous",
            "unmapped",
            "rejected",
        ):
            counts.setdefault(status, 0)
        return dict(sorted(counts.items()))

    def source_summary(self) -> dict[str, Any]:
        nutrient_count = sum(len(record.nutrients) for record in self.records_by_key.values())
        validation_issues = self.validate_records()
        return {
            "recordCount": len(self.records_by_key),
            "nutrientRowCount": nutrient_count,
            "sources": deepcopy(self.source_metadata),
            "mappingCounts": self.mapping_counts(),
            "nutrientMappingCount": len(self.nutrient_mappings),
            "validationIssueCount": len(validation_issues),
            "validationIssues": validation_issues[:25],
        }

    def validate_records(self) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        for record in self.records_by_key.values():
            source_rows = self._nutrition_rows(record)
            normalized = normalize_source_nutrients(source_rows)
            for issue in normalized.issues:
                issues.append(
                    {
                        **issue,
                        "source": record.source_name,
                        "sourceFoodId": record.source_food_id,
                        "sourceFoodName": record.original_food_name,
                    }
                )
        return issues

    def mapping_for(self, ingredient_name: str) -> IngredientMapping | None:
        return self._mapping_by_alias.get(normalize_ingredient_name(ingredient_name))

    def verified_ingredient_match(self, ingredient_name: str) -> dict[str, Any] | None:
        """Return lookup metadata only when the entered name is a reviewed exact or alias match."""
        mapping = self.mapping_for(ingredient_name)
        if mapping is None or mapping.mapping_status not in VERIFIED_MAPPING_STATUSES:
            return None
        record = self._record_for_mapping(mapping)
        if record is None:
            return None
        return self._lookup_item(record, mapping)

    def search_verified_ingredients(
        self,
        query: str = "",
        *,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        """Search reviewed ingredient mappings without promoting fuzzy matches to verified."""
        normalized_query = normalize_ingredient_name(query)
        bounded_limit = max(1, min(limit, 25))
        ranked: list[tuple[int, str, dict[str, Any]]] = []
        seen: set[tuple[str, str]] = set()

        for mapping in self.mappings:
            if mapping.mapping_status not in VERIFIED_MAPPING_STATUSES:
                continue
            record = self._record_for_mapping(mapping)
            if record is None:
                continue
            source_key = (record.source_name, record.source_food_id)
            if source_key in seen:
                continue

            labels = [mapping.canonical_display_name, *mapping.aliases]
            normalized_labels = [
                normalized
                for label in labels
                if (normalized := normalize_ingredient_name(label))
            ]
            score = self._lookup_score(normalized_query, normalized_labels)
            if score is None:
                continue

            seen.add(source_key)
            ranked.append(
                (
                    score,
                    mapping.canonical_display_name.casefold(),
                    self._lookup_item(record, mapping),
                )
            )

        ranked.sort(key=lambda item: (item[0], item[1]))
        return [item for _, _, item in ranked[:bounded_limit]]

    def verified_ingredient_items(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for mapping in self.mappings:
            if mapping.mapping_status not in VERIFIED_MAPPING_STATUSES:
                continue
            record = self._record_for_mapping(mapping)
            if record is None:
                continue
            source_key = (record.source_name, record.source_food_id)
            if source_key in seen:
                continue
            seen.add(source_key)
            items.append(self._lookup_item(record, mapping))
        return items

    @staticmethod
    def _lookup_score(query: str, labels: list[str]) -> int | None:
        if not query:
            return 4
        if query in labels:
            return 0
        if any(label.startswith(query) for label in labels):
            return 1
        if any(word.startswith(query) for label in labels for word in label.split()):
            return 2
        if any(query in label for label in labels):
            return 3
        return None

    def _record_for_mapping(
        self,
        mapping: IngredientMapping,
    ) -> AuthoritativeFoodRecord | None:
        if mapping.source is None or mapping.source_food_id is None:
            return None
        return self.records_by_key.get((mapping.source, mapping.source_food_id))

    @staticmethod
    def _lookup_item(
        record: AuthoritativeFoodRecord,
        mapping: IngredientMapping,
    ) -> dict[str, Any]:
        return {
            "name": mapping.canonical_display_name,
            "aliases": list(mapping.aliases),
            "source": record.source_name,
            "source_food_id": record.source_food_id,
            "source_food_name": record.original_food_name,
            "food_category": record.food_category,
            "preparation_state": record.preparation_state,
            "value_basis": record.value_basis,
            "mapping_status": mapping.mapping_status,
        }

    def find_verified_ingredient(self, ingredient_name: str) -> dict[str, Any] | None:
        mapping = self.mapping_for(ingredient_name)
        if mapping is None or mapping.mapping_status not in VERIFIED_MAPPING_STATUSES:
            return None
        record = self._record_for_mapping(mapping)
        if record is None:
            return None
        return self.to_ingredient_record(record, mapping)

    def source_for_ingredient_record(self, record: dict[str, Any]) -> str | None:
        source = record.get("_authoritativeSource")
        if not isinstance(source, dict):
            return None
        source_name = source.get("sourceName")
        source_food_id = source.get("sourceFoodId")
        if not isinstance(source_name, str) or not isinstance(source_food_id, str):
            return None
        return f"{source_name}:{source_food_id}"

    def to_ingredient_record(
        self,
        record: AuthoritativeFoodRecord,
        mapping: IngredientMapping,
    ) -> dict[str, Any]:
        return {
            "name": mapping.canonical_display_name,
            "nutritionValue": self._nutrition_rows(record),
            "_authoritativeSource": {
                "sourceName": record.source_name,
                "sourceVersion": record.source_version,
                "sourceFoodId": record.source_food_id,
                "sourceFoodName": record.original_food_name,
                "foodCategory": record.food_category,
                "preparationState": record.preparation_state,
                "valueBasis": record.value_basis,
                "retrievalDate": record.retrieval_date,
                "licence": record.licence,
                "sourceWarning": record.source_warning,
                "mappingStatus": mapping.mapping_status,
                "mappingConfidence": mapping.mapping_confidence,
                "reviewerNote": mapping.reviewer_note,
            },
        }

    def _nutrition_rows(self, record: AuthoritativeFoodRecord) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for nutrient in record.nutrients:
            if (
                record.source_name,
                nutrient.source_nutrient_id,
                nutrient.internal_code,
            ) not in self._verified_nutrient_pairs:
                continue
            rows.append(
                {
                    "name": nutrient.internal_name,
                    "label": nutrient.internal_code,
                    "value": nutrient.amount,
                    "unit": nutrient.source_nutrient_unit,
                    "sourceNutrientId": nutrient.source_nutrient_id,
                    "sourceNutrientName": nutrient.source_nutrient_name,
                    "sourceName": record.source_name,
                    "sourceFoodId": record.source_food_id,
                    "valueBasis": record.value_basis,
                }
            )
        return rows


class StrictIngredientCatalog:
    """Searchable STRICT choices from reviewed sources and safe local records."""

    def __init__(
        self,
        authoritative_index: AuthoritativeNutritionIndex | None = None,
        ingredient_dataset: IngredientDataset | None = None,
    ) -> None:
        self.authoritative_index = authoritative_index or get_authoritative_nutrition_index()
        self.ingredient_dataset = ingredient_dataset or IngredientDataset()
        self._items_by_name: dict[str, dict[str, Any]] = {}
        self._search_entries: list[tuple[list[str], dict[str, Any]]] = []
        self._load()

    @property
    def total_available(self) -> int:
        return len(self._items_by_name)

    def mapping_counts(self) -> dict[str, int]:
        return dict(
            Counter(str(item["mapping_status"]) for item in self._items_by_name.values())
        )

    def all_items(self) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self._items_by_name.values()]

    def _load(self) -> None:
        for item in self.authoritative_index.verified_ingredient_items():
            record = self.authoritative_index.find_verified_ingredient(str(item["name"]))
            if record is None or not strict_nutrition_eligibility(record)[0]:
                continue
            self._add_item(item)

        for record in self.ingredient_dataset.records:
            name = str(record.get("name", "")).strip()
            normalized_name = normalize_ingredient_name(name)
            if not normalized_name:
                continue

            # A reviewed mapping always wins. Non-verified mappings intentionally
            # block generic identities such as "milk" and "rice".
            if self.authoritative_index.mapping_for(name) is not None:
                continue

            eligible, _ = strict_dataset_eligibility(self.ingredient_dataset, record)
            if not eligible:
                continue

            self._add_item(
                {
                    "name": name,
                    "aliases": [],
                    "source": "Local nutrition dataset",
                    "source_food_id": normalized_name,
                    "source_food_name": name,
                    "food_category": "Local ingredient record",
                    "preparation_state": "As listed in the local dataset",
                    "value_basis": "per 100 g",
                    "mapping_status": LOCAL_MAPPING_STATUS,
                }
            )

    def _add_item(self, item: dict[str, Any]) -> None:
        normalized_name = normalize_ingredient_name(item.get("name"))
        if not normalized_name or normalized_name in self._items_by_name:
            return
        copied = deepcopy(item)
        self._items_by_name[normalized_name] = copied
        labels = [copied["name"], *copied.get("aliases", [])]
        normalized_labels = [
            normalized
            for label in labels
            if (normalized := normalize_ingredient_name(label))
        ]
        self._search_entries.append((normalized_labels, copied))

    def exact_match(self, ingredient_name: str) -> dict[str, Any] | None:
        authoritative_mapping = self.authoritative_index.mapping_for(ingredient_name)
        if authoritative_mapping is not None:
            if authoritative_mapping.mapping_status not in VERIFIED_MAPPING_STATUSES:
                return None
            item = self.authoritative_index.verified_ingredient_match(ingredient_name)
            record = self.authoritative_index.find_verified_ingredient(ingredient_name)
            if item is None or record is None or not strict_nutrition_eligibility(record)[0]:
                return None
            return item

        match = self.ingredient_dataset.match(ingredient_name)
        if not match.safe_for_nutrition or match.record is None:
            return None
        item = self._items_by_name.get(normalize_ingredient_name(match.record.get("name")))
        return deepcopy(item) if item is not None else None

    def search(self, query: str = "", *, limit: int = 8) -> list[dict[str, Any]]:
        normalized_query = normalize_ingredient_name(query)
        bounded_limit = max(1, min(limit, 25))
        ranked: list[tuple[int, str, dict[str, Any]]] = []
        for labels, item in self._search_entries:
            score = AuthoritativeNutritionIndex._lookup_score(normalized_query, labels)
            if score is None:
                continue
            ranked.append((score, str(item["name"]).casefold(), item))
        ranked.sort(key=lambda entry: (entry[0], entry[1]))
        return [deepcopy(item) for _, _, item in ranked[:bounded_limit]]


def get_authoritative_nutrition_index() -> AuthoritativeNutritionIndex:
    return AuthoritativeNutritionIndex.from_directory()


@lru_cache(maxsize=1)
def get_strict_ingredient_catalog() -> StrictIngredientCatalog:
    return StrictIngredientCatalog()
