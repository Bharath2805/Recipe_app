from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from .crew import RecipeAppCrewProtocol, build_recipe_storage_entry, create_recipe_crew
from .errors import ExternalServiceFailure
from .models import CuisineType, MealType, ValidationMode
from .parsing import MAX_INGREDIENT_QUANTITY, parse_ingredient_quantity, parse_serving_count
from .storage import RecipeRepository, RecipeStorageError

IssueSeverity = Literal["warning", "error"]


class ServiceConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    persist: bool = True


class RecipeServiceRequest(BaseModel):
    """UI-independent input contract for one isolated recipe workflow."""

    model_config = ConfigDict(extra="forbid", strict=True)

    ingredients: list[str] = Field(min_length=1, max_length=50)
    ingredient_amounts: list[str] = Field(default_factory=list, max_length=50)
    mode: ValidationMode = ValidationMode.STRICT
    cuisine: str = CuisineType.WORLD.value
    meal_type: str = MealType.DINNER.value
    dietary_preferences: list[str] = Field(default_factory=list, max_length=20)
    servings: str | int | float = "4"
    configuration: ServiceConfiguration = Field(default_factory=ServiceConfiguration)

    @field_validator("mode", mode="before")
    @classmethod
    def normalize_mode(cls, value: Any) -> ValidationMode:
        if isinstance(value, ValidationMode):
            return value
        if not isinstance(value, str):
            raise ValueError("mode must be STRICT, FLEXIBLE, or FUSION")
        candidate = value.strip().casefold()
        try:
            return ValidationMode(candidate)
        except ValueError as exc:
            raise ValueError("mode must be STRICT, FLEXIBLE, or FUSION") from exc

    @field_validator("cuisine", mode="before")
    @classmethod
    def normalize_cuisine(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("cuisine must be an approved cuisine name")
        candidate = re.sub(r"\s+", "_", value.strip()).upper()
        allowed = {item.value for item in CuisineType}
        if candidate not in allowed:
            raise ValueError("cuisine must be an approved cuisine name")
        return candidate

    @field_validator("meal_type", mode="before")
    @classmethod
    def normalize_meal_type(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("meal_type must be an approved meal type")
        candidate = value.strip().upper()
        allowed = {item.value for item in MealType}
        if candidate not in allowed:
            raise ValueError("meal_type must be an approved meal type")
        return candidate

    @field_validator("ingredients")
    @classmethod
    def validate_ingredients(cls, value: list[str]) -> list[str]:
        normalized: set[str] = set()
        for ingredient in value:
            if not isinstance(ingredient, str):
                raise ValueError("each ingredient must be text")
            stripped = ingredient.strip()
            if not stripped:
                raise ValueError("ingredients must not be empty")
            if len(stripped) > 200:
                raise ValueError("ingredient names must not exceed 200 characters")
            if re.search(r"[\x00-\x1f\x7f]", stripped):
                raise ValueError("ingredient names must not contain control characters")
            identity = re.sub(r"\s+", " ", stripped).casefold()
            if identity in normalized:
                raise ValueError("duplicate ingredient names are not supported")
            normalized.add(identity)
        return list(value)

    @field_validator("dietary_preferences")
    @classmethod
    def validate_dietary_preferences(cls, value: list[str]) -> list[str]:
        for preference in value:
            if not isinstance(preference, str) or not preference.strip():
                raise ValueError("dietary preferences must be non-empty text")
            if len(preference.strip()) > 80 or re.search(r"[\x00-\x1f\x7f]", preference):
                raise ValueError("dietary preference is too long or contains control characters")
        return list(value)

    @field_validator("ingredient_amounts")
    @classmethod
    def validate_ingredient_amounts(cls, value: list[str]) -> list[str]:
        for amount in value:
            if not isinstance(amount, str) or not amount.strip():
                raise ValueError("ingredient amounts must be non-empty text")
            if len(amount.strip()) > 40 or re.search(r"[\x00-\x1f\x7f]", amount):
                raise ValueError("ingredient amount is too long or contains control characters")
        return list(value)

    @field_validator("servings")
    @classmethod
    def validate_servings(cls, value: str | int | float) -> str | int | float:
        result = parse_serving_count(value)
        if not result.valid:
            raise ValueError(result.message or "serving count is invalid")
        return value

    @model_validator(mode="after")
    def validate_amount_alignment(self) -> RecipeServiceRequest:
        if not self.ingredient_amounts:
            return self
        if len(self.ingredient_amounts) != len(self.ingredients):
            raise ValueError("ingredient_amounts must align one-to-one with ingredients")
        for amount in self.ingredient_amounts:
            parsed = parse_ingredient_quantity(amount)
            if self.mode is ValidationMode.STRICT:
                invalid_amount = (
                    not parsed.valid
                    or parsed.grams is None
                    or parsed.grams <= 0
                    or parsed.grams > MAX_INGREDIENT_QUANTITY
                )
                message = (
                    "STRICT ingredient amounts must be positive g, kg, or mg values "
                    "within the recipe limit"
                )
            elif self.mode is ValidationMode.FUSION:
                invalid_amount = (
                    not parsed.valid
                    or parsed.value is None
                    or parsed.value <= 0
                    or parsed.value > MAX_INGREDIENT_QUANTITY
                    or (parsed.grams is not None and parsed.grams > MAX_INGREDIENT_QUANTITY)
                )
                message = (
                    "FUSION ingredient amounts must be positive supported mass or "
                    "volume values within the recipe limit"
                )
            else:
                continue
            if invalid_amount:
                raise ValueError(message)
        return self

    @property
    def canonical_ingredients(self) -> list[str]:
        return [re.sub(r"\s+", " ", item.strip()) for item in self.ingredients]

    @property
    def canonical_servings(self) -> str:
        parsed = parse_serving_count(self.servings)
        if parsed.value is None:  # guarded by the field validator
            raise ValueError("serving count is invalid")
        return f"{parsed.value:g}"


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)

    severity: IssueSeverity
    code: str
    message: str


class ExternalFailureContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    component: str
    code: str
    message: str
    retryable: bool

    @classmethod
    def from_failure(cls, failure: ExternalServiceFailure) -> ExternalFailureContract:
        return cls.model_validate(failure.to_dict())


class StorageResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    attempted: bool
    saved: bool
    saved_id: int | None = None
    error_code: str | None = None
    message: str | None = None


class RecipeServiceResponse(BaseModel):
    """Stable structured output contract for future UI, CLI, or API adapters."""

    model_config = ConfigDict(extra="forbid", strict=True)

    status: str
    mode: ValidationMode
    recipe: dict[str, Any] | None = None
    validation_issues: list[ValidationIssue] = Field(default_factory=list)
    nutrition: list[dict[str, Any]] = Field(default_factory=list)
    nutrition_provenance: dict[str, Any] = Field(default_factory=dict)
    nutrition_complete: bool = False
    allergen_observations: list[dict[str, str]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    external_service_failures: list[ExternalFailureContract] = Field(default_factory=list)
    storage_result: StorageResult
    validation_result: dict[str, Any] | None = None

    @property
    def successful(self) -> bool:
        return self.status in {"complete", "partial"} and self.recipe is not None

    def to_ui_dict(self) -> dict[str, Any]:
        metadata = dict(self.nutrition_provenance)
        recipe_json = json.dumps(self.recipe, indent=2, ensure_ascii=False) if self.recipe else ""
        first_error = next(
            (issue.message for issue in self.validation_issues if issue.severity == "error"),
            None,
        )
        return {
            "success": self.successful,
            "status": self.status,
            "partial": self.status == "partial",
            "recipe": recipe_json,
            "recipe_data": self.recipe,
            "validation_mode": self.mode.value,
            "validation_result": self.validation_result,
            "nutrition_metadata": metadata,
            "saved": self.storage_result.saved,
            "saved_id": self.storage_result.saved_id,
            "storage_error": self.storage_result.message,
            "error": first_error,
            "validation_failed": self.status.endswith("validation_failure"),
            "message": first_error,
            "suggested_cuisine": (self.validation_result or {}).get("suggested_cuisine"),
            "fusion_type": (self.validation_result or {}).get("fusion_type"),
        }


class ValidationServiceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: str
    mode: ValidationMode
    is_valid: bool
    message: str
    suggested_cuisine: str | None = None
    fusion_type: str | None = None
    validation_issues: list[ValidationIssue] = Field(default_factory=list)
    external_service_failures: list[ExternalFailureContract] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "validation_mode": self.mode.value,
            "is_valid": self.is_valid,
            "proceed_to_generation": self.is_valid,
            "validation_message": self.message,
            "suggested_cuisine": self.suggested_cuisine,
            "fusion_type": self.fusion_type,
            **self.details,
        }


CrewFactory = Callable[[dict[str, Any]], RecipeAppCrewProtocol]


class RecipeBackend:
    """Stateless-per-call adapter around the CrewAI workflow."""

    def __init__(
        self,
        *,
        crew_factory: CrewFactory = create_recipe_crew,
        require_openai_key: bool = True,
    ) -> None:
        self._crew_factory = crew_factory
        self._require_openai_key = require_openai_key

    @staticmethod
    def _inputs(request: RecipeServiceRequest) -> dict[str, Any]:
        ingredients = request.canonical_ingredients
        dietary_preferences = [item.strip() for item in request.dietary_preferences]
        return {
            "ingredients": ingredients,
            "ingredients_json": json.dumps(ingredients, ensure_ascii=False),
            "ingredient_amounts": list(request.ingredient_amounts),
            "ingredient_amounts_json": json.dumps(
                request.ingredient_amounts,
                ensure_ascii=False,
            ),
            "cuisine": request.cuisine,
            "validation_mode": request.mode.value,
            "meal_type": request.meal_type,
            "servings": request.canonical_servings,
            "dietary_preferences": dietary_preferences,
            "dietary_preferences_json": json.dumps(dietary_preferences, ensure_ascii=False),
        }

    def _missing_key_failure(self) -> ExternalFailureContract | None:
        if self._require_openai_key and not os.getenv("OPENAI_API_KEY", "").strip():
            return ExternalFailureContract(
                component="OpenAI",
                code="missing_configuration",
                message="OpenAI credentials are not configured.",
                retryable=False,
            )
        return None

    def validate(self, request: RecipeServiceRequest) -> ValidationServiceResponse:
        missing_key = self._missing_key_failure()
        if missing_key is not None:
            issue = ValidationIssue(
                severity="error",
                code="missing_external_configuration",
                message=missing_key.message,
            )
            return ValidationServiceResponse(
                status="external_service_failure",
                mode=request.mode,
                is_valid=False,
                message=missing_key.message,
                validation_issues=[issue],
                external_service_failures=[missing_key],
            )

        inputs = self._inputs(request)
        try:
            result = self._crew_factory(inputs).run_validation_only(inputs)
        except Exception:
            issue = ValidationIssue(
                severity="error",
                code="backend_initialization_failure",
                message="Recipe backend initialization failed.",
            )
            return ValidationServiceResponse(
                status="backend_initialization_failure",
                mode=request.mode,
                is_valid=False,
                message=issue.message,
                validation_issues=[issue],
            )

        status = str(result.get("status", "validation_failure"))
        message = str(result.get("validation_message", "Validation failed."))
        issues: list[ValidationIssue] = []
        failures: list[ExternalFailureContract] = []
        if not result.get("is_valid"):
            issues.append(ValidationIssue(severity="error", code=status, message=message))
        raw_failure = result.get("external_service_failure")
        if isinstance(raw_failure, dict):
            try:
                failures.append(ExternalFailureContract.model_validate(raw_failure))
            except ValidationError:
                pass
        return ValidationServiceResponse(
            status=status,
            mode=request.mode,
            is_valid=bool(result.get("is_valid")),
            message=message,
            suggested_cuisine=(
                str(result["suggested_cuisine"])
                if result.get("suggested_cuisine") is not None
                else None
            ),
            fusion_type=(
                str(result["fusion_type"]) if result.get("fusion_type") is not None else None
            ),
            validation_issues=issues,
            external_service_failures=failures,
            details={"dataset_validation": result.get("dataset_validation")},
        )

    def generate(self, request: RecipeServiceRequest) -> RecipeServiceResponse:
        storage = StorageResult(attempted=request.configuration.persist, saved=False)
        missing_key = self._missing_key_failure()
        if missing_key is not None:
            return RecipeServiceResponse(
                status="external_service_failure",
                mode=request.mode,
                validation_issues=[
                    ValidationIssue(
                        severity="error",
                        code="missing_external_configuration",
                        message=missing_key.message,
                    )
                ],
                external_service_failures=[missing_key],
                storage_result=storage,
            )

        inputs = self._inputs(request)
        try:
            result = self._crew_factory(inputs).run_recipe_generation(
                inputs,
                persist=request.configuration.persist,
            )
        except Exception:
            return RecipeServiceResponse(
                status="backend_initialization_failure",
                mode=request.mode,
                validation_issues=[
                    ValidationIssue(
                        severity="error",
                        code="backend_initialization_failure",
                        message="Recipe backend initialization failed.",
                    )
                ],
                storage_result=storage,
            )

        status = str(result.get("status", "workflow_failure"))
        recipe = result.get("recipe_data") if isinstance(result.get("recipe_data"), dict) else None
        metadata = (
            dict(result.get("nutrition_metadata", {}))
            if isinstance(result.get("nutrition_metadata"), dict)
            else {}
        )
        nutrition = (
            list(recipe.get("nutrients", []))
            if recipe and isinstance(recipe.get("nutrients"), list)
            else []
        )
        issues: list[ValidationIssue] = []
        for raw_issue in metadata.get("issues", []):
            if not isinstance(raw_issue, dict):
                continue
            severity: IssueSeverity = "error" if raw_issue.get("severity") == "error" else "warning"
            issues.append(
                ValidationIssue(
                    severity=severity,
                    code=str(raw_issue.get("code", "nutrition_issue")),
                    message=str(raw_issue.get("message", "Nutrition issue.")),
                    **{
                        key: value
                        for key, value in raw_issue.items()
                        if key not in {"severity", "code", "message"}
                    },
                )
            )
        if not result.get("success"):
            messages = result.get("contract_errors")
            if not isinstance(messages, list) or not messages:
                messages = [result.get("error", "Recipe workflow failed.")]
            for message in messages:
                issue_message = str(message)
                if any(
                    issue.severity == "error" and issue.message == issue_message for issue in issues
                ):
                    continue
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code=status,
                        message=issue_message,
                    )
                )

        warnings = (
            [str(item) for item in recipe.get("validationWarnings", []) if isinstance(item, str)]
            if recipe and isinstance(recipe.get("validationWarnings"), list)
            else []
        )
        if result.get("success") and recipe is not None:
            nutrient_sources = {
                str(item.get("source", "unknown")) for item in nutrition if isinstance(item, dict)
            }
            provenance_error: str | None = None
            if request.mode is ValidationMode.STRICT and nutrient_sources != {"dataset_derived"}:
                provenance_error = "STRICT output must contain only dataset-derived nutrition."
            elif request.mode is ValidationMode.FLEXIBLE and nutrient_sources != {"ai_estimate"}:
                provenance_error = "FLEXIBLE output must contain only AI-estimated nutrition."
            elif request.mode is ValidationMode.FUSION and len(nutrient_sources) > 1:
                provenance_error = "FUSION output cannot mix whole-recipe nutrient sources."
            if provenance_error is not None:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="nutrition_provenance_violation",
                        message=provenance_error,
                    )
                )
                status = "nutrition_policy_failure"
                recipe = None
                nutrition = []
                metadata["complete"] = False
            elif status == "complete" and not bool(metadata.get("complete", False)):
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="inconsistent_completeness_status",
                        message="Workflow completeness metadata is incomplete; status was reduced to partial.",
                    )
                )
                status = "partial"

        observations: list[dict[str, str]] = []
        if recipe:
            for field_name, kind in (
                ("allergies", "allergy"),
                ("foodIntolerances", "food_intolerance"),
                ("allergenWarnings", "warning"),
            ):
                values = recipe.get(field_name)
                if isinstance(values, list):
                    observations.extend(
                        {"kind": kind, "text": item} for item in values if isinstance(item, str)
                    )

        storage_error = result.get("storage_error")
        storage = StorageResult(
            attempted=request.configuration.persist,
            saved=bool(result.get("saved")),
            saved_id=(
                result.get("saved_id")
                if isinstance(result.get("saved_id"), int)
                and not isinstance(result.get("saved_id"), bool)
                else None
            ),
            error_code="storage_failure" if storage_error else None,
            message=str(storage_error) if storage_error else None,
        )
        if storage_error:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="storage_failure",
                    message=str(storage_error),
                )
            )
            if status == "complete":
                status = "partial"

        failures: list[ExternalFailureContract] = []
        raw_failure = result.get("external_service_failure")
        if isinstance(raw_failure, dict):
            try:
                failures.append(ExternalFailureContract.model_validate(raw_failure))
            except ValidationError:
                pass
        validation_result = (
            dict(result["validation_result"])
            if isinstance(result.get("validation_result"), dict)
            else None
        )
        return RecipeServiceResponse(
            status=status,
            mode=request.mode,
            recipe=recipe,
            validation_issues=issues,
            nutrition=nutrition,
            nutrition_provenance=metadata,
            nutrition_complete=bool(metadata.get("complete", False)),
            allergen_observations=observations,
            warnings=warnings,
            external_service_failures=failures,
            storage_result=storage,
            validation_result=validation_result,
        )

    def persist(
        self,
        request: RecipeServiceRequest,
        response: RecipeServiceResponse,
    ) -> RecipeServiceResponse:
        """Persist an already-generated response and return it with storage state.

        Intended for asynchronous callers that generate with persistence disabled
        and must defer the write until after a final cancellation check, so a
        cancelled job never leaves a saved recipe behind. Persistence is skipped
        when the request did not request it or when there is no successful recipe.
        """
        if not request.configuration.persist:
            return response
        if not response.successful or response.recipe is None:
            # Persistence was requested but there is nothing to save. Report the
            # attempt so storage_result matches the synchronous generate() path,
            # which sets attempted from the request regardless of success.
            return response.model_copy(
                update={"storage_result": StorageResult(attempted=True, saved=False)}
            )
        # Mirror the crew's own persistence: FLEXIBLE mode records the AI-suggested
        # cuisine the recipe was actually generated for, not the original request.
        inputs = self._inputs(request)
        suggested_cuisine = (response.validation_result or {}).get("suggested_cuisine")
        if request.mode is ValidationMode.FLEXIBLE and suggested_cuisine:
            inputs = {**inputs, "cuisine": suggested_cuisine}
        entry = build_recipe_storage_entry(
            inputs,
            response.recipe,
            response.validation_result,
        )
        try:
            saved = RecipeRepository().save_recipe(entry)
        except RecipeStorageError as exc:
            issues = list(response.validation_issues)
            issues.append(
                ValidationIssue(severity="error", code="storage_failure", message=str(exc))
            )
            return response.model_copy(
                update={
                    "status": "partial" if response.status == "complete" else response.status,
                    "validation_issues": issues,
                    "storage_result": StorageResult(
                        attempted=True,
                        saved=False,
                        error_code="storage_failure",
                        message=str(exc),
                    ),
                }
            )
        saved_id = saved.get("id")
        return response.model_copy(
            update={
                "storage_result": StorageResult(
                    attempted=True,
                    saved=True,
                    saved_id=(
                        saved_id
                        if isinstance(saved_id, int) and not isinstance(saved_id, bool)
                        else None
                    ),
                )
            }
        )


def validate_recipe_request(
    request: RecipeServiceRequest,
    *,
    backend: RecipeBackend | None = None,
) -> ValidationServiceResponse:
    return (backend or RecipeBackend()).validate(request)


def generate_recipe_request(
    request: RecipeServiceRequest,
    *,
    backend: RecipeBackend | None = None,
) -> RecipeServiceResponse:
    return (backend or RecipeBackend()).generate(request)
