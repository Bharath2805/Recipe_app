from __future__ import annotations

import json
import math
import os
import threading
import uuid
from collections.abc import Callable, MutableMapping
from concurrent.futures import Future, ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from time import monotonic, sleep
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .crew import RecipeAppCrew, RecipeAppCrewProtocol
from .datasets import normalize_ingredient_name
from .models import Ingredient, Nutrient, Recipe, ValidationMode, validate_recipe_json_structure
from .nutrition_sources import (
    get_authoritative_nutrition_index,
    get_strict_ingredient_catalog,
)
from .parsing import MAX_INGREDIENT_QUANTITY, parse_ingredient_quantity, parse_serving_count
from .service import (
    RecipeBackend,
    RecipeServiceRequest,
    RecipeServiceResponse,
    ServiceConfiguration,
    ValidationServiceResponse,
)
from .storage import RecipeRepository, RecipeStorageError

API_VERSION = "v1"
DEFAULT_ALLOWED_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)
MAX_PAYLOAD_BYTES = 128 * 1024
MAX_RECIPES_PAGE_SIZE = 100

GenerationStage = Literal[
    "queued",
    "validating request",
    "matching ingredients",
    "generating recipe",
    "reviewing recipe",
    "processing nutrition",
    "formatting result",
    "completed",
    "failed",
    "cancelled",
]
JobState = Literal["queued", "running", "succeeded", "failed", "cancelled"]


class ApiError(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["ok"]
    request_id: str
    service: str
    version: str


class SystemStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str
    status: Literal["ready", "degraded"]
    openai_configured: bool
    mock_backend_enabled: bool
    mock_provider_enabled: bool
    nutrition: dict[str, Any]
    allergen: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)


class DataSourcesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str
    sources: list[dict[str, Any]]
    mapping_counts: dict[str, int]
    nutrient_mapping_count: int
    validation_issue_count: int
    strict_ingredient_count: int
    warnings: list[str] = Field(default_factory=list)


class StrictIngredientOption(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str
    aliases: list[str]
    source: str
    source_food_id: str
    source_food_name: str
    food_category: str
    preparation_state: str
    value_basis: str
    mapping_status: Literal["verified_exact", "verified_alias", "local_exact"]


class StrictIngredientLookupResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str
    query: str
    items: list[StrictIngredientOption]
    count: int
    total_available: int
    exact_match: StrictIngredientOption | None = None


class ValidationApiResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str
    response: ValidationServiceResponse


class GenerationJobResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str
    job_id: str
    status: JobState
    stage: GenerationStage
    stages: list[str]
    created_at: str
    updated_at: str
    cancellable: bool
    result: RecipeServiceResponse | None = None
    error: ApiError | None = None


class SavedRecipesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str
    items: list[dict[str, Any]]
    count: int
    pagination: dict[str, Any] = Field(default_factory=dict)


class SavedRecipeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: str
    item: dict[str, Any]


class _MockWorkflow:
    def __init__(self, inputs: dict[str, Any]) -> None:
        self.inputs = deepcopy(inputs)

    def run_validation_only(self, inputs: dict[str, Any]) -> dict[str, Any]:
        _apply_mock_delay("validation")
        failure = _mock_failure_mode()
        if failure in {
            "provider_timeout",
            "provider_refusal",
            "invalid_provider_json",
            "rate_limit",
        }:
            return _mock_external_failure_response(failure)
        ingredients = [str(item).casefold() for item in inputs.get("ingredients", [])]
        mode = str(inputs.get("validation_mode", "strict"))
        ambiguous = [item for item in ingredients if item in {"milk", "rice"}]
        unknown = [
            item
            for item in ingredients
            if item in {"unknown", "dragonfruit", "mystery ingredient"} or "unknown" in item
        ]
        if mode == ValidationMode.STRICT.value and (ambiguous or unknown):
            missing = ambiguous + unknown
            return {
                "is_valid": False,
                "status": "dataset_validation_failure",
                "validation_message": f"STRICT mode requires unambiguous mapped ingredients: {', '.join(missing)}",
                "dataset_validation": {
                    "invalid_ingredients": missing,
                    "ambiguous_ingredients": ambiguous,
                },
            }
        return {
            "is_valid": True,
            "status": "validated",
            "validation_message": f"{mode.upper()} validation passed for this local run.",
            "suggested_cuisine": "WORLD" if mode == ValidationMode.FLEXIBLE.value else None,
            "fusion_type": "controlled test fusion"
            if mode == ValidationMode.FUSION.value
            else None,
            "dataset_validation": {"invalid_ingredients": [], "ambiguous_ingredients": []},
        }

    def run_recipe_generation(
        self, inputs: dict[str, Any], *, persist: bool = True
    ) -> dict[str, Any]:
        _apply_mock_delay("generation")
        failure = _mock_failure_mode()
        if failure in {
            "provider_timeout",
            "provider_refusal",
            "invalid_provider_json",
            "rate_limit",
        }:
            external_failure = _mock_external_failure(failure)
            return {
                "success": False,
                "status": external_failure["code"],
                "error": external_failure["message"],
                "recipe_data": None,
                "nutrition_metadata": {"source": "unavailable", "complete": False, "issues": []},
                "saved": False,
                "saved_id": None,
                "storage_error": None,
                "validation_result": {
                    "is_valid": False,
                    "validation_message": external_failure["message"],
                },
                "external_service_failure": external_failure,
            }
        validation = self.run_validation_only(inputs)
        mode = str(inputs.get("validation_mode", "strict"))
        if not validation.get("is_valid"):
            return {
                "success": False,
                "status": validation["status"],
                "error": validation["validation_message"],
                "validation_result": validation,
                "saved": False,
                "saved_id": None,
                "storage_error": None,
            }
        source = "ai_estimate" if mode == ValidationMode.FLEXIBLE.value else "dataset_derived"
        complete = mode != ValidationMode.FLEXIBLE.value
        if mode == ValidationMode.FUSION.value and any(
            "dragonfruit" in str(item).casefold() or "unknown" in str(item).casefold()
            for item in inputs.get("ingredients", [])
        ):
            source = "ai_estimate"
            complete = False
        recipe = Recipe(
            title="Apple Provenance Bowl",
            subtitle="A simple generated recipe with visible nutrition provenance",
            mealType=str(inputs.get("meal_type", "DINNER")),
            cuisine=str(inputs.get("cuisine", "WORLD")),
            ingredients=[
                Ingredient(
                    text=f"100 g {ingredient}",
                    quantity=100,
                    measure="g",
                    food=str(ingredient),
                    weight=100,
                )
                for ingredient in inputs.get("ingredients", ["apple"])
            ],
            preparationDesc=(
                "Combine the prepared ingredients, cook gently until safe, and portion evenly. "
                "Review the nutrition source before relying on the result."
            ),
            preparationTimeMin="10",
            cookingTimeMin="20",
            nutritionLabels=[],
            allergenWarnings=(
                ["Potential allergen: milk"]
                if any("milk" in str(item).casefold() for item in inputs.get("ingredients", []))
                else []
            ),
            nutrients=[
                Nutrient("Energy (Atwater General Factors)", "NW-EN-301", 130, "kcal", source),
                Nutrient("Protein", "NW-PROT-101", 8.5, "g", source),
                Nutrient("Carbohydrate (By Difference)", "NW-CARB-101", 24, "g", source),
                Nutrient("Fats (Total Lipid, Fat)", "NW-FATS-101", 3.2, "g", source),
            ],
        ).to_dict()
        recipe["servings"] = str(inputs.get("servings", "4"))
        metadata = {
            "source": source,
            "basis": "per_serving",
            "complete": complete,
            "strategy": (
                "deterministic_mock_dataset"
                if source == "dataset_derived"
                else "deterministic_mock_ai_estimate"
            ),
            "issues": []
            if complete
            else [
                {
                    "severity": "warning",
                    "code": "mock_partial_nutrition",
                    "message": "Estimated nutrition is approximate and was not verified against the ingredient dataset.",
                }
            ],
            "nutrientProvenance": {item["label"]: source for item in recipe["nutrients"]},
        }
        recipe["nutritionMetadata"] = metadata
        saved_entry = None
        storage_error = None
        if persist:
            try:
                saved_entry = RecipeRepository().save_recipe(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "inputs": deepcopy(inputs),
                        "validation_result": validation,
                        "status": "partial" if not complete else "complete",
                        "nutrition_metadata": metadata,
                        "result": recipe,
                    }
                )
            except RecipeStorageError as exc:
                storage_error = str(exc)
        return {
            "success": True,
            "status": "partial" if not complete else "complete",
            "recipe_data": recipe,
            "nutrition_metadata": metadata,
            "saved": saved_entry is not None,
            "saved_id": saved_entry.get("id") if saved_entry else None,
            "storage_error": storage_error,
            "validation_result": validation,
        }

    def get_saved_recipes(self) -> list[dict[str, Any]]:
        return RecipeRepository().list_recipes()

    def get_csv_info(self) -> dict[str, Any]:
        return {}

    def get_allergen_info(self) -> dict[str, Any]:
        return {}

    def get_nutrition_database_info(self) -> dict[str, Any]:
        return {}


class _LocalProviderWorkflow:
    """Exercise local validation/nutrition while mocking only provider output."""

    def __init__(self, inputs: dict[str, Any]) -> None:
        self.inputs = deepcopy(inputs)
        self._crew = RecipeAppCrew(self.inputs)

    def run_validation_only(self, inputs: dict[str, Any]) -> dict[str, Any]:
        _apply_mock_delay("validation")
        mode = RecipeAppCrew._validated_mode(inputs.get("validation_mode"))
        if mode is None:
            return {
                "is_valid": False,
                "proceed_to_generation": False,
                "validation_message": f"Unsupported validation mode: {inputs.get('validation_mode')!r}",
                "validation_mode": inputs.get("validation_mode"),
                "status": "input_validation_failure",
            }

        ingredients = inputs.get("ingredients")
        if (
            not isinstance(ingredients, list)
            or not ingredients
            or not all(
                isinstance(item, str)
                and item.strip()
                and len(item.strip()) <= 200
                and not any(ord(char) < 32 or ord(char) == 127 for char in item)
                for item in ingredients
            )
        ):
            return {
                "is_valid": False,
                "proceed_to_generation": False,
                "validation_message": "Ingredients must be a non-empty list of names.",
                "validation_mode": mode,
                "status": "input_validation_failure",
            }

        servings = parse_serving_count(inputs.get("servings", "4"))
        if not servings.valid:
            return {
                "is_valid": False,
                "proceed_to_generation": False,
                "validation_message": servings.message,
                "validation_mode": mode,
                "status": "input_validation_failure",
            }

        raw_amounts = inputs.get("ingredient_amounts", [])
        if raw_amounts is None:
            raw_amounts = []
        if not isinstance(raw_amounts, list) or (
            raw_amounts and len(raw_amounts) != len(ingredients)
        ):
            return {
                "is_valid": False,
                "proceed_to_generation": False,
                "validation_message": "Ingredient amounts must align one-to-one with ingredients.",
                "validation_mode": mode,
                "status": "input_validation_failure",
            }
        if mode in {ValidationMode.STRICT.value, ValidationMode.FUSION.value} and raw_amounts:
            parsed_amounts = [parse_ingredient_quantity(amount) for amount in raw_amounts]
            if mode == ValidationMode.STRICT.value:
                invalid_amount = any(
                    not parsed.valid
                    or parsed.grams is None
                    or parsed.grams <= 0
                    or parsed.grams > MAX_INGREDIENT_QUANTITY
                    for parsed in parsed_amounts
                )
                amount_policy = "positive g, kg, or mg values"
            else:
                invalid_amount = any(
                    not parsed.valid
                    or parsed.value is None
                    or parsed.value <= 0
                    or parsed.value > MAX_INGREDIENT_QUANTITY
                    or (parsed.grams is not None and parsed.grams > MAX_INGREDIENT_QUANTITY)
                    for parsed in parsed_amounts
                )
                amount_policy = "positive supported mass or volume values"
            if invalid_amount:
                return {
                    "is_valid": False,
                    "proceed_to_generation": False,
                    "validation_message": (
                        f"{mode.upper()} ingredient amounts must be {amount_policy}."
                    ),
                    "validation_mode": mode,
                    "status": "input_validation_failure",
                }

        normalized_ingredients = [normalize_ingredient_name(item) for item in ingredients]
        if len(normalized_ingredients) != len(set(normalized_ingredients)):
            return {
                "is_valid": False,
                "proceed_to_generation": False,
                "validation_message": "Duplicate ingredient names are not supported.",
                "validation_mode": mode,
                "status": "input_validation_failure",
            }

        basic = self._crew.validate_basic_ingredient_safety(ingredients)
        if not basic["is_safe"]:
            return {
                "is_valid": False,
                "proceed_to_generation": False,
                "validation_message": "; ".join(basic["issues"]),
                "validation_mode": mode,
                "status": "input_validation_failure",
            }

        dataset_validation = self._crew.csv_manager.validate_ingredients(
            ingredients,
            require_clean_nutrition=mode
            in {ValidationMode.STRICT.value, ValidationMode.FUSION.value},
        )
        if mode == ValidationMode.STRICT.value and not dataset_validation["all_valid"]:
            missing = ", ".join(dataset_validation["invalid_ingredients"])
            validation_kind = (
                "nutrition source validation"
                if dataset_validation["nutrition_issues"]
                else "dataset validation"
            )
            return {
                "is_valid": False,
                "proceed_to_generation": False,
                "validation_message": f"STRICT {validation_kind} failed for: {missing}",
                "validation_mode": mode,
                "status": "dataset_validation_failure",
                "dataset_validation": dataset_validation,
            }
        duplicate_identities = dataset_validation["duplicate_mapped_ingredients"]
        if mode == ValidationMode.FUSION.value and duplicate_identities:
            duplicate_summary = "; ".join(
                f"{item['input']} duplicates {item['duplicatesInput']}"
                for item in duplicate_identities
            )
            return {
                "is_valid": False,
                "proceed_to_generation": False,
                "validation_message": (
                    f"FUSION duplicate ingredient identities are not supported: {duplicate_summary}"
                ),
                "validation_mode": mode,
                "status": "input_validation_failure",
                "dataset_validation": dataset_validation,
            }

        return {
            "is_valid": True,
            "proceed_to_generation": True,
            "validation_message": f"{mode.upper()} local deterministic validation passed.",
            "validation_mode": mode,
            "suggested_cuisine": "WORLD" if mode == ValidationMode.FLEXIBLE.value else None,
            "fusion_type": "controlled local fusion"
            if mode == ValidationMode.FUSION.value
            else None,
            "status": "validated",
            "dataset_validation": dataset_validation,
        }

    def run_recipe_generation(
        self, inputs: dict[str, Any], *, persist: bool = True
    ) -> dict[str, Any]:
        _apply_mock_delay("generation")
        mode = RecipeAppCrew._validated_mode(inputs.get("validation_mode"))
        if mode is None:
            return {
                "success": False,
                "status": "input_validation_failure",
                "error": f"Unsupported validation mode: {inputs.get('validation_mode')!r}",
                "validation_mode": inputs.get("validation_mode"),
            }

        validation = self.run_validation_only(inputs)
        if not validation.get("is_valid"):
            return {
                "success": False,
                "status": validation.get("status", "validation_failure"),
                "validation_failed": True,
                "error": validation.get("validation_message", "Ingredient validation failed"),
                "message": validation.get("validation_message", "Ingredient validation failed"),
                "validation_mode": mode,
                "suggested_cuisine": validation.get("suggested_cuisine"),
                "fusion_type": validation.get("fusion_type"),
                "validation_result": validation,
            }

        failure = _mock_failure_mode()
        if failure in {
            "provider_timeout",
            "provider_refusal",
            "invalid_provider_json",
            "rate_limit",
        }:
            external_failure = _mock_external_failure(failure)
            return {
                "success": False,
                "status": external_failure["code"],
                "error": external_failure["message"],
                "recipe_data": None,
                "nutrition_metadata": {"source": "unavailable", "complete": False, "issues": []},
                "saved": False,
                "saved_id": None,
                "storage_error": None,
                "validation_result": validation,
                "external_service_failure": external_failure,
            }

        final_inputs = dict(inputs)
        final_inputs["validation_mode"] = mode
        final_inputs["ingredients_json"] = json.dumps(
            final_inputs.get("ingredients")
            if isinstance(final_inputs.get("ingredients"), list)
            else [],
            ensure_ascii=False,
        )
        preferences = final_inputs.get("dietary_preferences")
        final_inputs["dietary_preferences_json"] = json.dumps(
            preferences if isinstance(preferences, list) else [],
            ensure_ascii=False,
        )
        amounts = final_inputs.get("ingredient_amounts")
        final_inputs["ingredient_amounts_json"] = json.dumps(
            amounts if isinstance(amounts, list) else [],
            ensure_ascii=False,
        )
        if mode == ValidationMode.FLEXIBLE.value and validation.get("suggested_cuisine"):
            final_inputs["cuisine"] = validation["suggested_cuisine"]
        if mode == ValidationMode.FUSION.value and validation.get("fusion_type"):
            final_inputs["fusion_type"] = validation["fusion_type"]
        validation_context = str(validation.get("validation_message", ""))
        final_inputs["validation_context"] = validation_context
        final_inputs["validation_context_json"] = json.dumps(
            validation_context,
            ensure_ascii=False,
        )
        dataset_validation = validation.get("dataset_validation") or {}
        matched_ingredients = dataset_validation.get("matched_ingredients", [])
        final_inputs["matched_ingredients_data"] = matched_ingredients
        strict_choices: list[dict[str, Any]] = []
        if mode == ValidationMode.STRICT.value and isinstance(matched_ingredients, list):
            raw_amounts = amounts if isinstance(amounts, list) else []
            for index, record in enumerate(matched_ingredients):
                if not isinstance(record, dict):
                    continue
                choice: dict[str, Any] = {
                    "canonical_name": str(record.get("name", "")).strip(),
                }
                if index < len(raw_amounts):
                    choice["requested_amount"] = raw_amounts[index]
                strict_choices.append(choice)
        final_inputs["strict_allowed_ingredients_json"] = json.dumps(
            strict_choices,
            ensure_ascii=False,
        )
        fusion_evidence: list[dict[str, Any]] = []
        if mode == ValidationMode.FUSION.value:
            fusion_evidence = self._crew._build_fusion_ingredient_evidence(
                final_inputs.get("ingredients"),
                amounts,
                dataset_validation,
            )
        final_inputs["fusion_ingredient_evidence"] = fusion_evidence
        final_inputs["fusion_required_ingredients_json"] = json.dumps(
            fusion_evidence,
            ensure_ascii=False,
        )
        self._crew.user_inputs = final_inputs

        draft = _local_provider_recipe(final_inputs)
        parsed = self._crew._parse_recipe_result(json.dumps(draft), mode)
        if parsed.get("_parse_error"):
            return {
                "success": False,
                "status": "output_parse_failure",
                "error": parsed["_parse_error"],
                "output_error_code": parsed.get("_parse_error_code"),
                "validation_mode": mode,
                "validation_result": validation,
            }

        if mode == ValidationMode.FUSION.value:
            fusion_audit = self._crew._audit_fusion_output(
                parsed.get("ingredients"),
                parsed,
            )
            fusion_issues = fusion_audit["issues"]
            if fusion_issues:
                return {
                    "success": False,
                    "status": "fusion_input_consistency_failure",
                    "error": (
                        "FUSION output did not preserve the requested ingredients and amounts."
                    ),
                    "contract_errors": [
                        str(issue.get("message", "Invalid FUSION ingredient output."))
                        for issue in fusion_issues
                        if isinstance(issue, dict)
                    ],
                    "partial_recipe": parsed,
                    "validation_mode": mode,
                    "validation_result": validation,
                    "nutrition_metadata": parsed.get("nutritionMetadata") or {},
                }

        metadata = parsed.get("nutritionMetadata") or {}
        if mode == ValidationMode.FLEXIBLE.value:
            _mark_estimated_metadata(
                metadata,
                "mock_provider_estimate",
                "Estimated nutrition is approximate and was not verified against the ingredient dataset.",
            )
        elif mode == ValidationMode.FUSION.value and metadata.get("source") == "ai_estimate":
            _mark_estimated_metadata(
                metadata,
                "fusion_partial_dataset_estimate",
                "FUSION used a whole-recipe estimate because dataset support was incomplete.",
            )
        parsed["nutritionMetadata"] = metadata

        contract = validate_recipe_json_structure(parsed)
        if not contract["valid"]:
            return {
                "success": False,
                "status": "output_contract_failure",
                "error": "Generated recipe did not satisfy the recipe contract",
                "contract_errors": contract["errors"],
                "partial_recipe": parsed,
                "validation_mode": mode,
                "validation_result": validation,
            }

        partial = not bool(metadata.get("complete", False))
        if mode == ValidationMode.STRICT.value and partial:
            return {
                "success": False,
                "status": "nutrition_policy_failure",
                "error": "STRICT nutrition could not be derived completely from the dataset.",
                "contract_errors": [
                    str(issue.get("message", "Incomplete STRICT nutrition."))
                    for issue in metadata.get("issues", [])
                    if isinstance(issue, dict) and issue.get("severity") == "error"
                ],
                "partial_recipe": parsed,
                "validation_mode": mode,
                "validation_result": validation,
                "nutrition_metadata": metadata,
            }

        saved_entry = None
        storage_error = None
        if persist:
            try:
                saved_entry = self._crew._save_recipe_result(parsed, final_inputs, validation)
            except RecipeStorageError as exc:
                storage_error = str(exc)

        return {
            "success": True,
            "status": "partial" if partial else "complete",
            "partial": partial,
            "recipe": json.dumps(parsed, indent=2, ensure_ascii=False),
            "recipe_data": parsed,
            "validation_mode": mode,
            "suggested_cuisine": validation.get("suggested_cuisine"),
            "fusion_type": validation.get("fusion_type"),
            "validation_result": validation,
            "nutrition_metadata": metadata,
            "saved": saved_entry is not None,
            "saved_id": saved_entry.get("id") if saved_entry else None,
            "storage_error": storage_error,
        }

    def get_saved_recipes(self) -> list[dict[str, Any]]:
        return RecipeRepository().list_recipes()

    def get_csv_info(self) -> dict[str, Any]:
        return self._crew.get_csv_info()

    def get_allergen_info(self) -> dict[str, Any]:
        return self._crew.get_allergen_info()

    def get_nutrition_database_info(self) -> dict[str, Any]:
        return self._crew.get_nutrition_database_info()


def _local_provider_recipe(inputs: dict[str, Any]) -> dict[str, Any]:
    raw_ingredients = inputs.get("ingredients")
    ingredients = (
        raw_ingredients if isinstance(raw_ingredients, list) and raw_ingredients else ["apple"]
    )
    raw_amounts = inputs.get("ingredient_amounts")
    amounts = raw_amounts if isinstance(raw_amounts, list) else []
    ingredient_rows: list[Ingredient] = []
    for index, ingredient in enumerate(ingredients):
        raw_amount = amounts[index] if index < len(amounts) else "100 g"
        parsed_amount = parse_ingredient_quantity(raw_amount)
        quantity = parsed_amount.value if parsed_amount.value is not None else 100
        measure = parsed_amount.unit or "g"
        weight = parsed_amount.grams if parsed_amount.grams is not None else 100
        ingredient_rows.append(
            Ingredient(
                text=f"{raw_amount} {ingredient}",
                quantity=quantity,
                measure=measure,
                food=str(ingredient),
                weight=weight,
            )
        )
    recipe = Recipe(
        title="Validated Provenance Bowl",
        subtitle="A simple generated recipe with visible nutrition provenance",
        mealType=str(inputs.get("meal_type", "DINNER")),
        cuisine=str(inputs.get("cuisine", "WORLD")),
        ingredients=ingredient_rows,
        preparationDesc=(
            "Combine the prepared ingredients, cook gently until safe, and portion evenly. "
            "Review the nutrition source before relying on the result."
        ),
        preparationTimeMin="10",
        cookingTimeMin="20",
        nutritionLabels=[],
        allergenWarnings=(
            ["Potential allergen: milk"]
            if any("milk" in str(item).casefold() for item in ingredients)
            else []
        ),
        nutrients=[
            Nutrient("Energy (Atwater General Factors)", "NW-EN-301", 130, "kcal"),
            Nutrient("Protein", "NW-PROT-101", 8.5, "g"),
            Nutrient("Carbohydrate (By Difference)", "NW-CARB-101", 24, "g"),
            Nutrient("Fats (Total Lipid, Fat)", "NW-FATS-101", 3.2, "g"),
        ],
    ).to_dict()
    recipe["servings"] = str(inputs.get("servings", "4"))
    return recipe


def _mark_estimated_metadata(metadata: dict[str, Any], code: str, message: str) -> None:
    metadata["complete"] = False
    issues = metadata.get("issues")
    if not isinstance(issues, list):
        issues = []
    issues.append({"severity": "warning", "code": code, "message": message})
    metadata["issues"] = issues


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_safe_detail(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe_detail(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe_detail(item) for item in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if value is None or isinstance(value, (str, int, bool)):
        return value
    return str(value)


def _mock_delay_ms() -> int:
    raw = os.getenv("RECIPE_APPP_MOCK_DELAY_MS", "").strip()
    if not raw:
        return 0
    try:
        value = int(raw)
    except ValueError:
        return 0
    return max(0, min(value, 10_000))


def _apply_mock_delay(_phase: str) -> None:
    delay = _mock_delay_ms()
    if delay:
        sleep(delay / 1000)


def _mock_failure_mode() -> str:
    return os.getenv("RECIPE_APPP_MOCK_FAILURE", "").strip().lower()


def _mock_external_failure(mode: str) -> dict[str, Any]:
    messages = {
        "provider_timeout": ("provider_timeout", "The recipe provider timed out.", True),
        "provider_refusal": ("provider_refusal", "The recipe provider refused the request.", False),
        "invalid_provider_json": (
            "invalid_provider_json",
            "The recipe provider returned invalid JSON.",
            True,
        ),
        "rate_limit": ("rate_limited", "The recipe provider rate limit was reached.", True),
    }
    code, message, retryable = messages.get(
        mode, ("provider_failure", "The recipe provider failed.", True)
    )
    return {
        "component": "RecipeProvider",
        "code": code,
        "message": message,
        "retryable": retryable,
    }


def _mock_external_failure_response(mode: str) -> dict[str, Any]:
    failure = _mock_external_failure(mode)
    return {
        "is_valid": False,
        "status": failure["code"],
        "validation_message": failure["message"],
        "external_service_failure": failure,
        "dataset_validation": {"invalid_ingredients": [], "ambiguous_ingredients": []},
    }


def _request_id(request: Request) -> str:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else uuid.uuid4().hex


def _env_truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes"}


def _production_mode_enabled() -> bool:
    return os.getenv("RECIPE_APPP_ENV", "").strip().lower() in {
        "prod",
        "production",
    } or os.getenv("ENVIRONMENT", "").strip().lower() in {"prod", "production"}


def _assert_production_runtime_configuration() -> None:
    if _production_mode_enabled() and (_mock_backend_enabled() or _mock_provider_enabled()):
        raise RuntimeError("Production runtime cannot start with local provider modes enabled.")


def _mock_backend_enabled() -> bool:
    return _env_truthy("RECIPE_APPP_MOCK_BACKEND")


def _mock_provider_enabled() -> bool:
    return _env_truthy("RECIPE_APPP_MOCK_PROVIDER")


def _backend() -> RecipeBackend:
    if _mock_provider_enabled():
        return RecipeBackend(
            crew_factory=lambda inputs: _LocalProviderWorkflow(inputs),
            require_openai_key=False,
        )
    if _mock_backend_enabled():
        return RecipeBackend(
            crew_factory=lambda inputs: _MockWorkflow(inputs),
            require_openai_key=False,
        )
    return RecipeBackend()


class _JobRecord:
    def __init__(self, *, job_id: str, request_id: str, request: RecipeServiceRequest) -> None:
        self.job_id = job_id
        self.request_id = request_id
        self.request = request
        self.status: JobState = "queued"
        self.stage: GenerationStage = "queued"
        self.created_at = _utc_now()
        self.updated_at = self.created_at
        self.result: RecipeServiceResponse | None = None
        self.error: ApiError | None = None
        self.future: Future[RecipeServiceResponse] | None = None
        self.cancel_requested = False
        # Monotonic timestamp set when the job reaches a terminal state; drives
        # retention pruning. None while queued or running.
        self.finished_at: float | None = None

    def snapshot(self) -> GenerationJobResponse:
        return GenerationJobResponse(
            request_id=self.request_id,
            job_id=self.job_id,
            status=self.status,
            stage=self.stage,
            stages=[
                "validating request",
                "matching ingredients",
                "generating recipe",
                "reviewing recipe",
                "processing nutrition",
                "formatting result",
                "completed",
            ],
            created_at=self.created_at,
            updated_at=self.updated_at,
            cancellable=self.status in {"queued", "running"},
            result=self.result,
            error=self.error,
        )


_TERMINAL_JOB_STATES: frozenset[str] = frozenset({"succeeded", "failed", "cancelled"})


class _JobManager:
    def __init__(
        self,
        *,
        backend_factory: Callable[[], RecipeBackend] | None = None,
        max_workers: int = 2,
        max_completed_jobs: int = 256,
        completed_ttl_seconds: float = 3600.0,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="recipe-api"
        )
        self._jobs: dict[str, _JobRecord] = {}
        self._lock = threading.Lock()
        # Resolved lazily so a module-level monkeypatch of ``_backend`` (used in
        # tests) still takes effect; callers may inject a factory explicitly.
        self._backend_factory = backend_factory
        self._max_completed_jobs = max_completed_jobs
        self._completed_ttl_seconds = completed_ttl_seconds
        self._clock = clock

    def create(self, request_id: str, request: RecipeServiceRequest) -> GenerationJobResponse:
        job = _JobRecord(job_id=uuid.uuid4().hex, request_id=request_id, request=request)
        with self._lock:
            self._prune_locked()
            self._jobs[job.job_id] = job
            job.future = self._executor.submit(self._run, job.job_id)
            # Snapshot under the lock so the returned 202 payload can never reflect
            # a half-applied state written concurrently by the worker thread.
            return job.snapshot()

    def get(self, job_id: str) -> GenerationJobResponse | None:
        with self._lock:
            self._prune_locked()
            job = self._jobs.get(job_id)
            return job.snapshot() if job else None

    def cancel(self, job_id: str) -> GenerationJobResponse | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.status not in {"queued", "running"}:
                return job.snapshot()
            job.cancel_requested = True
            if job.future is not None and job.future.cancel():
                self._mark_terminal_locked(job, "cancelled", "cancelled")
            return job.snapshot()

    def _mark_terminal_locked(
        self, job: _JobRecord, status: JobState, stage: GenerationStage
    ) -> None:
        job.status = status
        job.stage = stage
        job.updated_at = _utc_now()
        job.finished_at = self._clock()

    def _prune_locked(self) -> None:
        """Drop terminal jobs past the TTL or beyond the retained-count cap.

        Must run under ``self._lock``. Queued and running jobs are never pruned.
        """
        now = self._clock()
        expired = [
            job_id
            for job_id, record in self._jobs.items()
            if record.status in _TERMINAL_JOB_STATES
            and record.finished_at is not None
            and now - record.finished_at >= self._completed_ttl_seconds
        ]
        for job_id in expired:
            del self._jobs[job_id]

        terminal = [
            (job_id, record.finished_at or 0.0)
            for job_id, record in self._jobs.items()
            if record.status in _TERMINAL_JOB_STATES
        ]
        overflow = len(terminal) - self._max_completed_jobs
        if overflow > 0:
            terminal.sort(key=lambda item: item[1])  # oldest finished first
            for job_id, _ in terminal[:overflow]:
                del self._jobs[job_id]

    def _set_stage(self, job: _JobRecord, stage: GenerationStage) -> None:
        job.stage = stage
        job.updated_at = _utc_now()

    def _run(self, job_id: str) -> RecipeServiceResponse:
        with self._lock:
            job = self._jobs[job_id]
            if job.cancel_requested:
                self._mark_terminal_locked(job, "cancelled", "cancelled")
                raise RuntimeError("Job cancelled before start")
            job.status = "running"
            self._set_stage(job, "validating request")
        try:
            backend = (self._backend_factory or _backend)()
            with self._lock:
                if job.cancel_requested:
                    self._mark_terminal_locked(job, "cancelled", "cancelled")
                    raise RuntimeError("Job cancelled")
                self._set_stage(job, "matching ingredients")
                self._set_stage(job, "generating recipe")
            # Generate with persistence disabled; the recipe is written only after
            # the final cancellation checkpoint below, so a cancelled job can never
            # leave a saved recipe behind.
            generation_request = job.request.model_copy(
                update={"configuration": ServiceConfiguration(persist=False)}
            )
            response = backend.generate(generation_request)
            with self._lock:
                # Final cancellation checkpoint / commit point. Nothing has been
                # persisted yet, so discarding here leaves storage untouched.
                if job.cancel_requested:
                    job.result = None
                    self._mark_terminal_locked(job, "cancelled", "cancelled")
                    raise RuntimeError("Job cancelled")
                self._set_stage(job, "reviewing recipe")
                self._set_stage(job, "processing nutrition")
                self._set_stage(job, "formatting result")
            # Past the commit point: persist (if requested) then finalize. A cancel
            # arriving now is a no-op because the result is already being committed.
            if job.request.configuration.persist:
                response = backend.persist(job.request, response)
            with self._lock:
                job.result = response
                job.status = "succeeded" if response.successful else "failed"
                job.finished_at = self._clock()
                self._set_stage(job, "completed" if response.successful else "failed")
            return response
        except Exception as exc:
            with self._lock:
                # Reuse the record bound at start: a cancelled job may already
                # have been pruned from the map, so re-fetching it here would
                # raise KeyError and mask the original failure.
                if job.status != "cancelled":
                    job.status = "failed"
                    job.error = ApiError(
                        code="generation_job_failure",
                        message="Recipe generation failed without exposing internal details.",
                        details={"type": exc.__class__.__name__},
                    )
                    self._mark_terminal_locked(job, "failed", "failed")
            raise


job_manager = _JobManager()


class _BodySizeLimitMiddleware:
    """Reject over-limit request bodies based on the actual bytes received.

    A ``Content-Length`` header alone is advisory: it can be missing (chunked
    transfer encoding), malformed, or dishonest. This middleware first rejects an
    obviously over-limit or malformed declared length, then enforces the same cap
    against the streamed bytes, buffering them so the endpoint can still read the
    body afterwards.
    """

    def __init__(self, app: Any, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: MutableMapping[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        request_id = headers.get("x-request-id") or uuid.uuid4().hex

        declared = headers.get("content-length")
        if declared is not None:
            try:
                declared_length = int(declared)
            except ValueError:
                await self._reject(
                    send,
                    request_id,
                    status.HTTP_400_BAD_REQUEST,
                    "invalid_content_length",
                    "The Content-Length header is not a valid integer.",
                )
                return
            if declared_length < 0:
                await self._reject(
                    send,
                    request_id,
                    status.HTTP_400_BAD_REQUEST,
                    "invalid_content_length",
                    "The Content-Length header must not be negative.",
                )
                return
            if declared_length > self.max_bytes:
                await self._reject(
                    send,
                    request_id,
                    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    "payload_too_large",
                    "Request payload exceeds the local API limit.",
                )
                return

        body_chunks: list[bytes] = []
        total = 0
        pending: dict[str, Any] | None = None
        while True:
            message = await receive()
            if message["type"] != "http.request":
                pending = message
                break
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > self.max_bytes:
                await self._reject(
                    send,
                    request_id,
                    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    "payload_too_large",
                    "Request payload exceeds the local API limit.",
                )
                return
            body_chunks.append(chunk)
            if not message.get("more_body", False):
                break

        buffered = b"".join(body_chunks)
        replay_state = {"sent": False}

        async def replay_receive() -> dict[str, Any]:
            if not replay_state["sent"]:
                replay_state["sent"] = True
                return {"type": "http.request", "body": buffered, "more_body": False}
            if pending is not None:
                return pending
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)

    async def _reject(
        self,
        send: Any,
        request_id: str,
        status_code: int,
        code: str,
        message: str,
    ) -> None:
        details: dict[str, Any] = {}
        if status_code == status.HTTP_413_REQUEST_ENTITY_TOO_LARGE:
            details = {"maxBytes": self.max_bytes}
        body = json.dumps(
            {
                "request_id": request_id,
                "error": {"code": code, "message": message, "details": details},
            }
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("latin-1")),
                    (b"x-request-id", request_id.encode("latin-1")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


def create_app() -> FastAPI:
    _assert_production_runtime_configuration()
    app = FastAPI(
        title="NutriWell Kitchen API",
        version="0.2.0",
        description="Local API wrapper around the typed recipe service.",
    )
    origins = (
        tuple(
            origin.strip()
            for origin in os.getenv("RECIPE_APPP_CORS_ORIGINS", "").split(",")
            if origin.strip()
        )
        or DEFAULT_ALLOWED_ORIGINS
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next: Any) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        return response

    # Enforce the request-size cap before any body parsing runs (rejects over-limit
    # bodies up front). Registered before CORS below so CORS wraps *outside* it and
    # the 413/400 rejections still carry Access-Control-Allow-Origin — browsers
    # discard a cross-origin error response that lacks it.
    app.add_middleware(_BodySizeLimitMiddleware, max_bytes=MAX_PAYLOAD_BYTES)

    # Registered last so it is the outermost layer: every response, including the
    # size-limit rejections above, flows back out through the CORS send-wrapper.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["content-type", "x-request-id"],
        expose_headers=["x-request-id"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "request_id": _request_id(request),
                "error": {
                    "code": "request_validation_error",
                    "message": "Request validation failed.",
                    "details": {"errors": _json_safe_detail(exc.errors())},
                },
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        detail: dict[str, Any] = exc.detail if isinstance(exc.detail, dict) else {}
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "request_id": _request_id(request),
                "error": {
                    "code": str(detail.get("code", "http_error")),
                    "message": str(detail.get("message", "The request could not be completed.")),
                    "details": {
                        key: value
                        for key, value in detail.items()
                        if key not in {"code", "message"}
                    },
                },
            },
        )

    @app.get("/api/health", response_model=HealthResponse)
    def health(request: Request) -> HealthResponse:
        return HealthResponse(
            status="ok",
            request_id=_request_id(request),
            service="recipe_appp",
            version="0.2.0",
        )

    @app.get("/api/v1/system/status", response_model=SystemStatusResponse)
    def system_status(request: Request) -> SystemStatusResponse:
        warnings: list[str] = []
        try:
            crew: RecipeAppCrewProtocol = RecipeAppCrew()
            nutrition = crew.get_nutrition_database_info()
            nutrition.pop("data_path", None)
            allergen = crew.get_allergen_info()
        except Exception:
            nutrition = {}
            allergen = {}
            warnings.append("Backend status was partially unavailable.")
        openai_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
        local_provider = _mock_provider_enabled()
        local_backend = _mock_backend_enabled()
        return SystemStatusResponse(
            request_id=_request_id(request),
            status="ready" if openai_configured or local_backend or local_provider else "degraded",
            openai_configured=openai_configured,
            mock_backend_enabled=local_backend,
            mock_provider_enabled=local_provider,
            nutrition=nutrition,
            allergen=allergen,
            warnings=warnings,
        )

    @app.get("/api/v1/data-sources", response_model=DataSourcesResponse)
    def data_sources(request: Request) -> DataSourcesResponse:
        summary = get_authoritative_nutrition_index().source_summary()
        catalog = get_strict_ingredient_catalog()
        mapping_counts = dict(summary["mappingCounts"])
        catalog_counts = catalog.mapping_counts()
        for status_name in ("verified_exact", "verified_alias", "local_exact"):
            mapping_counts[status_name] = catalog_counts.get(status_name, 0)
        sources = list(summary["sources"])
        sources.append(
            {
                "name": "Local nutrition dataset",
                "authority": "Project-local runtime ingredient files",
                "version": f"{len(catalog.ingredient_dataset.filenames)} active files",
                "access": "Local JSON",
                "licence": "Source-specific; review before redistribution",
                "usableStrictRecords": catalog_counts.get("local_exact", 0),
                "resolvedRuntimeRecords": len(catalog.ingredient_dataset.records),
            }
        )
        return DataSourcesResponse(
            request_id=_request_id(request),
            sources=sources,
            mapping_counts=mapping_counts,
            nutrient_mapping_count=int(summary["nutrientMappingCount"]),
            validation_issue_count=int(summary["validationIssueCount"]),
            strict_ingredient_count=catalog.total_available,
            warnings=[
                "Authoritative fixtures are curated; unmapped and ambiguous foods remain explicit.",
                "Local exact matches exclude conflicts, raw or resolved source errors, and records without usable nutrition.",
            ],
        )

    @app.get(
        "/api/v1/ingredients/search",
        response_model=StrictIngredientLookupResponse,
    )
    def search_strict_ingredients(
        request: Request,
        q: str = Query(default="", max_length=200),
        limit: int = Query(default=8, ge=1, le=25),
    ) -> StrictIngredientLookupResponse:
        catalog = get_strict_ingredient_catalog()
        items = [
            StrictIngredientOption.model_validate(item) for item in catalog.search(q, limit=limit)
        ]
        exact_payload = catalog.exact_match(q) if q.strip() else None
        exact_match = (
            StrictIngredientOption.model_validate(exact_payload)
            if exact_payload is not None
            else None
        )
        return StrictIngredientLookupResponse(
            request_id=_request_id(request),
            query=q,
            items=items,
            count=len(items),
            total_available=catalog.total_available,
            exact_match=exact_match,
        )

    @app.post("/api/v1/recipes/validate", response_model=ValidationApiResponse)
    def validate_recipe(request: Request, payload: RecipeServiceRequest) -> ValidationApiResponse:
        response = _backend().validate(payload)
        return ValidationApiResponse(request_id=_request_id(request), response=response)

    @app.post(
        "/api/v1/recipes/generate",
        response_model=GenerationJobResponse,
        status_code=status.HTTP_202_ACCEPTED,
    )
    def generate_recipe(request: Request, payload: RecipeServiceRequest) -> GenerationJobResponse:
        return job_manager.create(_request_id(request), payload)

    @app.get("/api/v1/jobs/{job_id}", response_model=GenerationJobResponse)
    def get_job(job_id: str) -> GenerationJobResponse:
        snapshot = job_manager.get(job_id)
        if snapshot is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "job_not_found", "message": "Generation job was not found."},
            )
        return snapshot

    @app.post("/api/v1/jobs/{job_id}/cancel", response_model=GenerationJobResponse)
    def cancel_job(job_id: str) -> GenerationJobResponse:
        snapshot = job_manager.cancel(job_id)
        if snapshot is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "job_not_found", "message": "Generation job was not found."},
            )
        return snapshot

    @app.get("/api/v1/recipes", response_model=SavedRecipesResponse)
    def recipes(
        request: Request,
        limit: int | None = Query(default=None, ge=1, le=MAX_RECIPES_PAGE_SIZE),
        offset: int = Query(default=0, ge=0),
    ) -> SavedRecipesResponse:
        try:
            items = RecipeRepository().list_recipes()
        except RecipeStorageError:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "code": "recipe_store_unavailable",
                    "message": "Saved recipes are unavailable or corrupt.",
                },
            ) from None
        # Deterministic ordering by ascending numeric id (insertion order), so
        # pages are stable and never drop or duplicate entries across requests.
        ordered = sorted(
            items,
            key=lambda item: (
                item["id"]
                if isinstance(item.get("id"), int) and not isinstance(item.get("id"), bool)
                else -1
            ),
        )
        total = len(ordered)
        # limit is None -> return the full remainder (backward compatible); when a
        # limit is supplied it is capped by the Query ``le`` bound above.
        page = ordered[offset : offset + limit] if limit is not None else ordered[offset:]
        has_more = offset + len(page) < total
        return SavedRecipesResponse(
            request_id=_request_id(request),
            items=page,
            count=total,
            pagination={
                "limit": limit,
                "offset": offset,
                "count": len(page),
                "total": total,
                "has_more": has_more,
            },
        )

    @app.get("/api/v1/recipes/{recipe_id}", response_model=SavedRecipeResponse)
    def recipe_detail(request: Request, recipe_id: int) -> SavedRecipeResponse:
        try:
            repository = RecipeRepository()
            item = repository.get_recipe(recipe_id)
        except RecipeStorageError:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "code": "recipe_store_unavailable",
                    "message": "Saved recipes are unavailable or corrupt.",
                },
            ) from None
        if item is not None:
            return SavedRecipeResponse(request_id=_request_id(request), item=item)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "recipe_not_found", "message": "Saved recipe was not found."},
        )

    return app


app = create_app()


def mocked_recipe_request(
    *,
    ingredients: list[str] | None = None,
    mode: ValidationMode = ValidationMode.STRICT,
    persist: bool = False,
) -> RecipeServiceRequest:
    return RecipeServiceRequest(
        ingredients=ingredients or ["apple"],
        mode=mode,
        cuisine="WORLD",
        meal_type="DINNER",
        servings="4",
        configuration=ServiceConfiguration(persist=persist),
    )
