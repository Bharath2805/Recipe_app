from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .datasets import normalize_ingredient_name
from .nutrition import normalize_source_nutrients
from .paths import AUTHORITATIVE_DATA_ROOT
from .serialization import strict_json_loads

VERIFIED_MAPPING_STATUSES = {"verified_exact", "verified_alias"}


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
        self._mapping_by_alias: dict[str, IngredientMapping] = {}
        for mapping in mappings:
            for alias in (mapping.canonical_display_name, *mapping.aliases):
                normalized = normalize_ingredient_name(alias)
                if normalized:
                    self._mapping_by_alias[normalized] = mapping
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

    def find_verified_ingredient(self, ingredient_name: str) -> dict[str, Any] | None:
        mapping = self.mapping_for(ingredient_name)
        if mapping is None or mapping.mapping_status not in VERIFIED_MAPPING_STATUSES:
            return None
        if mapping.source is None or mapping.source_food_id is None:
            return None
        record = self.records_by_key.get((mapping.source, mapping.source_food_id))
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


def get_authoritative_nutrition_index() -> AuthoritativeNutritionIndex:
    return AuthoritativeNutritionIndex.from_directory()
