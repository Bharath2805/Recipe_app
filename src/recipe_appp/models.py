from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .nutrition import NUTRIENT_CODE_PATTERN, normalize_unit, parse_number
from .parsing import MAX_INGREDIENT_QUANTITY, parse_serving_count
from .serialization import extract_json_value


class ValidationMode(str, Enum):
    STRICT = "strict"
    FLEXIBLE = "flexible"
    FUSION = "fusion"


class CuisineType(str, Enum):
    ITALIAN = "ITALIAN"
    GERMAN = "GERMAN"
    AMERICAN = "AMERICAN"
    NORDIC = "NORDIC"
    SOUTH_AMERICAN = "SOUTH_AMERICAN"
    CHINESE = "CHINESE"
    MEDITERRANEAN = "MEDITERRANEAN"
    FRENCH = "FRENCH"
    BULGARIAN = "BULGARIAN"
    INDIAN = "INDIAN"
    BRITISH = "BRITISH"
    JAPANESE = "JAPANESE"
    ASIAN = "ASIAN"
    MEXICAN = "MEXICAN"
    MIDDLE_EASTERN = "MIDDLE_EASTERN"
    SOUTH_EAST_ASIAN = "SOUTH_EAST_ASIAN"
    CARIBBEAN = "CARIBBEAN"
    GREEK = "GREEK"
    EASTERN_EUROPE = "EASTERN_EUROPE"
    WORLD = "WORLD"
    KOREAN = "KOREAN"
    KOSHER = "KOSHER"
    THAI = "THAI"
    CENTRAL_EUROPE = "CENTRAL_EUROPE"


class DishType(str, Enum):
    PANCAKE = "PANCAKE"
    CONDIMENTS_AND_SAUCES = "CONDIMENTS_AND_SAUCES"
    STARTER = "STARTER"
    DESSERTS = "DESSERTS"
    MAIN_COURSE = "MAIN_COURSE"
    BREAKFAST = "BREAKFAST"
    VEGETABLE = "VEGETABLE"
    DINNER_MAIN_COURSE = "DINNER_MAIN_COURSE"
    LUNCH_MAIN_COURSE = "LUNCH_MAIN_COURSE"
    EGG = "EGG"
    SOUP = "SOUP"
    DRINKS = "DRINKS"
    SMOOTHIE = "SMOOTHIE"
    FRUIT = "FRUIT"
    JUICE = "JUICE"
    ALCOHOL_COCKTAIL = "ALCOHOL_COCKTAIL"
    PRESERVE = "PRESERVE"
    OMELET = "OMELET"
    CEREALS = "CEREALS"
    BISCUITS_AND_COOKIES = "BISCUITS_AND_COOKIES"
    SANDWICHES = "SANDWICHES"
    CHRISTMAS = "CHRISTMAS"
    SPECIAL_OCCASIONS = "SPECIAL_OCCASIONS"
    BREAD = "BREAD"
    THANKSGIVING = "THANKSGIVING"
    SNACK = "SNACK"
    SIDE_DISH = "SIDE_DISH"
    PREPS = "PREPS"
    SALAD = "SALAD"
    CINCO_DE_MAYO = "CINCO_DE_MAYO"


class MealType(str, Enum):
    LUNCH = "LUNCH"
    DINNER = "DINNER"
    BREAKFAST = "BREAKFAST"
    SNACK = "SNACK"
    TEATIME = "TEATIME"
    BRUNCH = "BRUNCH"


class CookingMethod(str, Enum):
    BAKED = "BAKED"
    ROASTED = "ROASTED"
    BOILED = "BOILED"
    BRAISED = "BRAISED"
    BROILED = "BROILED"
    GRILLED = "GRILLED"
    FRIED = "FRIED"
    GRIDDLED = "GRIDDLED"
    MICROWAVE = "MICROWAVE"
    OWN_FAT = "OWN_FAT"
    POPPING = "POPPING"
    BREADED = "BREADED"
    SIMMERED = "SIMMERED"
    POACHED = "POACHED"
    STEWED = "STEWED"
    STEAMED = "STEAMED"
    STEEPED = "STEEPED"
    TOASTED = "TOASTED"
    SMOKED = "SMOKED"
    PANNED = "PANNED"


CANONICAL_NUTRIENT_UNITS = {"g", "mg", "\u00b5g", "kg", "kcal", "kJ"}
REQUIRED_RECIPE_FIELDS = (
    "title",
    "subtitle",
    "titleImage",
    "additionalImages",
    "urls",
    "author",
    "source",
    "access",
    "servings",
    "mealType",
    "dishType",
    "cuisine",
    "cookingMethod",
    "ingredients",
    "preparationDesc",
    "preparationLink",
    "preparationTimeMin",
    "cookingTimeMin",
    "otherInfo",
    "nutritionLabels",
    "allergies",
    "foodIntolerances",
    "allergenWarnings",
    "nutrients",
)


class IngredientContract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    text: str = Field(max_length=500)
    quantity: int | float = Field(ge=0, le=MAX_INGREDIENT_QUANTITY)
    measure: str = Field(max_length=40)
    food: str = Field(max_length=200)
    weight: int | float = Field(ge=0, le=MAX_INGREDIENT_QUANTITY)

    @field_validator("text", "food", "measure")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        if re.search(r"[\x00-\x1f\x7f]", value):
            raise ValueError("must not contain control characters")
        return value


class NutrientContract(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow", allow_inf_nan=False)

    name: str = Field(max_length=300)
    label: str = Field(max_length=80)
    quantity: int | float = Field(ge=0, le=1_000_000_000)
    unit: str
    source: Literal["dataset_derived", "ai_estimate", "unknown"] | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip() or NUTRIENT_CODE_PATTERN.fullmatch(value.strip()):
            raise ValueError("must be a human-readable nutrient description")
        return value

    @field_validator("label")
    @classmethod
    def validate_label(cls, value: str) -> str:
        if not NUTRIENT_CODE_PATTERN.fullmatch(value.strip()):
            raise ValueError("must be a stable NW nutrient code")
        return value

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value: str) -> str:
        normalized = normalize_unit(value)
        if normalized is None or normalized not in CANONICAL_NUTRIENT_UNITS:
            raise ValueError("must be a supported nutrient unit")
        if value != normalized:
            raise ValueError(f"must use canonical unit {normalized!r}")
        return value


class RecipeContract(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow", allow_inf_nan=False)

    title: str = Field(max_length=300)
    subtitle: str = Field(max_length=1000)
    titleImage: str
    additionalImages: list[str] = Field(max_length=20)
    urls: list[str] = Field(max_length=50)
    author: Literal["InnovaLIving"]
    source: Literal["NutriWell Kitchen"]
    access: Literal["PUBLIC"]
    servings: str
    mealType: str
    dishType: list[str] = Field(min_length=1)
    cuisine: list[str] = Field(min_length=1)
    cookingMethod: list[str] = Field(min_length=1)
    ingredients: list[IngredientContract] = Field(min_length=1, max_length=100)
    preparationDesc: str = Field(max_length=50_000)
    preparationLink: str
    preparationTimeMin: str
    cookingTimeMin: str
    otherInfo: str
    nutritionLabels: list[str]
    allergies: list[str]
    foodIntolerances: list[str]
    allergenWarnings: list[str]
    nutrients: list[NutrientContract] = Field(min_length=1, max_length=1000)
    nutritionMetadata: dict[str, Any] | None = None
    validationWarnings: list[str] = Field(default_factory=list)

    @field_validator("title", "preparationDesc")
    @classmethod
    def require_nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("servings")
    @classmethod
    def validate_servings(cls, value: str) -> str:
        if not re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+)", value.strip()):
            raise ValueError("must be a positive numeric string")
        parsed = parse_serving_count(value)
        if not parsed.valid:
            raise ValueError("must be a positive numeric string")
        return value

    @field_validator("mealType")
    @classmethod
    def validate_meal_type(cls, value: str) -> str:
        if value not in {item.value for item in MealType}:
            raise ValueError("must be an approved meal type")
        return value

    @field_validator("dishType")
    @classmethod
    def validate_dish_types(cls, value: list[str]) -> list[str]:
        allowed = {item.value for item in DishType}
        if not value or any(item not in allowed for item in value):
            raise ValueError("must contain approved dish types")
        return value

    @field_validator("cuisine")
    @classmethod
    def validate_cuisines(cls, value: list[str]) -> list[str]:
        if not value or any(not item.strip() for item in value):
            raise ValueError("must contain at least one cuisine")
        return value

    @field_validator("cookingMethod")
    @classmethod
    def validate_cooking_methods(cls, value: list[str]) -> list[str]:
        allowed = {item.value for item in CookingMethod}
        if not value or any(item not in allowed for item in value):
            raise ValueError("must contain approved cooking methods")
        return value

    @field_validator("preparationTimeMin", "cookingTimeMin")
    @classmethod
    def validate_minutes(cls, value: str) -> str:
        number = parse_number(value)
        if number is None or number < 0 or number > 10080 or not math.isfinite(number):
            raise ValueError("must be a non-negative numeric string")
        return value


@dataclass
class Ingredient:
    text: str
    quantity: float = 0.0
    measure: str = ""
    food: str = ""
    weight: float = 0.0


@dataclass
class Nutrient:
    name: str
    label: str
    quantity: float = 0.0
    unit: str = ""
    source: str | None = None


@dataclass
class Recipe:
    title: str
    subtitle: str = ""
    titleImage: str = "placeholder_main_image.jpg"
    additionalImages: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    author: str = "InnovaLIving"
    source: str = "NutriWell Kitchen"
    access: str = "PUBLIC"
    servings: str = "4"
    mealType: str = "DINNER"
    dishType: str = "MAIN_COURSE"
    cuisine: str = "WORLD"
    cookingMethod: list[str] = field(default_factory=lambda: ["BAKED"])
    ingredients: list[Ingredient] = field(default_factory=list)
    preparationDesc: str = "No preparation instructions supplied."
    preparationLink: str = ""
    preparationTimeMin: str = "0"
    cookingTimeMin: str = "0"
    otherInfo: str = ""
    nutritionLabels: list[str] = field(default_factory=list)
    allergies: list[str] = field(default_factory=list)
    foodIntolerances: list[str] = field(default_factory=list)
    allergenWarnings: list[str] = field(default_factory=list)
    validationWarnings: list[str] = field(default_factory=list)
    nutrients: list[Nutrient] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "subtitle": self.subtitle,
            "titleImage": self.titleImage,
            "additionalImages": list(self.additionalImages),
            "urls": list(self.urls),
            "author": self.author,
            "source": self.source,
            "access": self.access,
            "servings": self.servings,
            "mealType": self.mealType,
            "dishType": [self.dishType],
            "cuisine": [self.cuisine],
            "cookingMethod": list(self.cookingMethod),
            "ingredients": [asdict(item) for item in self.ingredients],
            "preparationDesc": self.preparationDesc,
            "preparationLink": self.preparationLink,
            "preparationTimeMin": self.preparationTimeMin,
            "cookingTimeMin": self.cookingTimeMin,
            "otherInfo": self.otherInfo,
            "nutritionLabels": list(self.nutritionLabels),
            "allergies": list(self.allergies),
            "foodIntolerances": list(self.foodIntolerances),
            "allergenWarnings": list(self.allergenWarnings),
            "validationWarnings": list(self.validationWarnings),
            "nutrients": [
                {key: value for key, value in asdict(item).items() if value is not None}
                for item in self.nutrients
            ],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)


def validate_recipe_json_structure(recipe_data: Any) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(recipe_data, dict):
        return {
            "valid": False,
            "errors": ["Recipe data must be a dictionary"],
            "warnings": [],
            "score": 0,
        }

    for field_name in REQUIRED_RECIPE_FIELDS:
        if field_name not in recipe_data:
            errors.append(f"Missing required field: {field_name}")

    array_fields = {
        "additionalImages": "Additional images array",
        "urls": "Source URL array",
        "dishType": "Dish type array",
        "cuisine": "Cuisine array",
        "cookingMethod": "Cooking method array",
        "ingredients": "Ingredients array",
        "nutritionLabels": "Nutrition labels array",
        "allergies": "Allergies array",
        "foodIntolerances": "Food intolerances array",
        "allergenWarnings": "Allergen warnings array",
        "nutrients": "Nutrients array",
    }
    for field_name, description in array_fields.items():
        if field_name in recipe_data and not isinstance(recipe_data[field_name], list):
            errors.append(f"Field '{field_name}' ({description}) should be an array")

    if "mealType" in recipe_data and not isinstance(recipe_data["mealType"], str):
        errors.append("Field 'mealType' should be a string")

    nutrients = recipe_data.get("nutrients")
    if isinstance(nutrients, list):
        for index, nutrient in enumerate(nutrients, start=1):
            if not isinstance(nutrient, dict):
                errors.append(f"Nutrient {index} should be an object")
                continue
            label = nutrient.get("label")
            if not isinstance(label, str) or not NUTRIENT_CODE_PATTERN.fullmatch(label.strip()):
                errors.append(f"Nutrient {index} label '{label or ''}' should contain a valid NW code")

    if not errors:
        try:
            RecipeContract.model_validate(recipe_data, strict=True)
        except ValidationError as exc:
            for detail in exc.errors(include_url=False):
                location = ".".join(str(part) for part in detail["loc"])
                errors.append(f"{location}: {detail['msg']}")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "score": max(0, 100 - len(errors) * 10 - len(warnings) * 2),
    }


def extract_json_from_text(text: str) -> dict[str, Any] | None:
    value = extract_json_value(text)
    return value if isinstance(value, dict) else None


def get_cuisine_suggestions(cuisine: CuisineType) -> list[str]:
    suggestions = {
        CuisineType.ITALIAN: ["tomatoes", "basil", "mozzarella", "olive oil", "garlic", "pasta"],
        CuisineType.INDIAN: ["onions", "garlic", "ginger", "turmeric", "cumin", "coriander"],
        CuisineType.MEXICAN: ["tomatoes", "onions", "chili peppers", "cilantro", "lime", "corn"],
        CuisineType.CHINESE: ["soy sauce", "ginger", "garlic", "scallions", "rice", "sesame oil"],
        CuisineType.MEDITERRANEAN: ["olive oil", "tomatoes", "herbs", "garlic", "lemon", "olives"],
        CuisineType.FRENCH: ["butter", "herbs", "garlic", "onions", "wine", "cream"],
        CuisineType.JAPANESE: ["soy sauce", "miso", "rice", "nori", "wasabi", "ginger"],
        CuisineType.THAI: ["coconut milk", "lemongrass", "chili", "lime", "fish sauce", "basil"],
        CuisineType.AMERICAN: ["beef", "cheese", "potatoes", "corn", "barbecue sauce", "onions"],
        CuisineType.KOREAN: ["kimchi", "gochujang", "soy sauce", "sesame oil", "garlic", "rice"],
        CuisineType.GERMAN: ["pork", "sauerkraut", "potatoes", "mustard", "sausage", "onions"],
        CuisineType.GREEK: ["olive oil", "feta", "olives", "tomatoes", "oregano", "lemon"],
        CuisineType.MIDDLE_EASTERN: ["chickpeas", "tahini", "olive oil", "garlic", "lemon", "cumin"],
        CuisineType.CARIBBEAN: ["coconut", "lime", "chili", "allspice", "ginger", "plantain"],
        CuisineType.BRITISH: ["beef", "potatoes", "onions", "herbs", "butter", "fish"],
        CuisineType.SOUTH_AMERICAN: ["corn", "beans", "chili", "cilantro", "lime", "quinoa"],
        CuisineType.NORDIC: ["salmon", "dill", "potatoes", "cream", "berries", "rye"],
        CuisineType.BULGARIAN: ["yogurt", "peppers", "tomatoes", "onions", "cheese", "vegetables"],
        CuisineType.SOUTH_EAST_ASIAN: ["coconut milk", "curry", "lemongrass", "chili", "garlic", "lime"],
        CuisineType.EASTERN_EUROPE: ["cabbage", "potatoes", "onions", "sour cream", "dill", "beets"],
        CuisineType.CENTRAL_EUROPE: ["potatoes", "sausage", "cabbage", "onions", "cream", "pork"],
        CuisineType.ASIAN: ["soy sauce", "ginger", "garlic", "rice", "sesame oil", "vegetables"],
        CuisineType.WORLD: ["salt", "pepper", "oil", "onions", "garlic", "herbs"],
    }
    return suggestions.get(cuisine, suggestions[CuisineType.WORLD])


def create_sample_recipe() -> Recipe:
    return Recipe(
        title="Mediterranean Lamb and Zucchini Bowl",
        subtitle="Roasted lamb with grilled vegetables",
        titleImage="placeholder_main_image.jpg",
        mealType=MealType.DINNER.value,
        dishType=DishType.MAIN_COURSE.value,
        cuisine=CuisineType.MEDITERRANEAN.value,
        cookingMethod=[CookingMethod.ROASTED.value, CookingMethod.GRILLED.value],
        ingredients=[
            Ingredient("750 g lamb shoulder", 750.0, "g", "lamb shoulder", 750.0),
            Ingredient("300 g zucchini", 300.0, "g", "zucchini", 300.0),
            Ingredient("27 g olive oil", 27.0, "g", "olive oil", 27.0),
        ],
        preparationDesc="Roast the lamb, grill the zucchini, then portion the finished dish.",
        preparationTimeMin="15",
        cookingTimeMin="45",
        otherInfo="Nutrition values in this sample are illustrative.",
        nutritionLabels=["HIGH_PROTEIN"],
        allergenWarnings=["Check packaged ingredient labels before serving."],
        nutrients=[
            Nutrient("Energy (Atwater General Factors)", "NW-EN-301", 245.2, "kcal", "unknown"),
            Nutrient("Protein", "NW-PROT-101", 32.1, "g", "unknown"),
            Nutrient("Carbohydrate (By Difference)", "NW-CARB-101", 12.5, "g", "unknown"),
            Nutrient("Fats (Total Lipid, Fat)", "NW-FATS-101", 15.8, "g", "unknown"),
        ],
    )
