from __future__ import annotations

import json

from recipe_appp.crew import RecipeAppCrew
from recipe_appp.models import validate_recipe_json_structure


def test_parser_does_not_hide_invalid_enums(recipe_factory):
    app = RecipeAppCrew({"validation_mode": "flexible", "servings": "2", "meal_type": "DINNER"})
    recipe = recipe_factory(mealType="MIDNIGHT_SNACK", dishType=["YUMMY_THING"])

    parsed = app._parse_recipe_result(recipe, validation_mode="flexible")
    contract = validate_recipe_json_structure(parsed)

    assert parsed["mealType"] == "DINNER"  # request value is authoritative and recorded
    assert parsed["dishType"] == ["YUMMY_THING"]
    assert contract["valid"] is False
    assert any(item["field"] == "mealType" for item in parsed["normalizationMetadata"]["transformations"])


def test_auto_detect_meal_type_keeps_contract_valid_model_choice(recipe_factory):
    app = RecipeAppCrew(
        {"validation_mode": "flexible", "servings": "2", "meal_type": "AUTO_DETECT"}
    )

    parsed = app._parse_recipe_result(
        recipe_factory(mealType="LUNCH"), validation_mode="flexible"
    )

    assert parsed["mealType"] == "LUNCH"
    assert not any(
        item["field"] == "mealType"
        for item in parsed["normalizationMetadata"]["transformations"]
    )


def test_parser_removes_fake_urls_local_images_and_unsupported_cross_contact_claims(
    recipe_factory,
):
    app = RecipeAppCrew({"validation_mode": "flexible", "servings": "2", "meal_type": "DINNER"})
    recipe = recipe_factory(
        urls=["https://example.com/fake", "https://www.fda.gov/food"],
        titleImage="/etc/passwd",
        additionalImages=["fake.jpg", "https://www.fda.gov/logo.png"],
        allergenWarnings=["May contain nuts", "Contains milk from yogurt"],
    )

    parsed = app._parse_recipe_result(json.dumps(recipe), validation_mode="flexible")

    assert parsed["urls"] == ["https://www.fda.gov/food"]
    assert parsed["titleImage"] == ""
    assert parsed["additionalImages"] == ["https://www.fda.gov/logo.png"]
    assert parsed["allergenWarnings"] == ["Contains milk from yogurt"]


def test_parser_normalizes_qualitative_seasonings_from_live_provider_output(recipe_factory):
    app = RecipeAppCrew({"validation_mode": "fusion", "servings": "4", "meal_type": "DINNER"})
    recipe = recipe_factory(
        title="Asian Fusion Braised Chicken with Rice",
        cuisine=["Asian Fusion"],
        cookingMethod=["BRAISED"],
        ingredients=[
            {"text": "Chicken thighs", "quantity": 8, "measure": "pieces", "food": "Chicken", "weight": 1000},
            {"text": "Basmati rice", "quantity": 2, "measure": "cups", "food": "Rice", "weight": 400},
            {"text": "Salt", "quantity": "to taste", "food": "Salt", "weight": None},
            {"text": "Black pepper", "quantity": "to taste", "food": "Black pepper", "weight": None},
        ],
        nutrients=[
            {"name": "Energy (Total)", "label": "NW-EN-301", "quantity": 250, "unit": "kcal"},
            {"name": "Protein", "label": "NW-PRO-301", "quantity": 15, "unit": "g"},
            {"name": "Total Fat", "label": "NW-FAT-301", "quantity": 10, "unit": "g"},
        ],
    )

    parsed = app._parse_recipe_result(recipe, validation_mode="fusion")
    contract = validate_recipe_json_structure(parsed)

    assert contract["valid"] is True
    assert parsed["ingredients"][2]["quantity"] == 0
    assert parsed["ingredients"][2]["measure"] == "to taste"
    assert parsed["ingredients"][2]["weight"] == 0
    assert parsed["ingredients"][3]["measure"] == "to taste"
    assert any("qualitative quantity" in warning for warning in parsed["validationWarnings"])
    assert parsed["nutritionMetadata"]["source"] == "ai_estimate"
    assert parsed["nutritionMetadata"]["complete"] is False
    assert any(
        issue["code"] == "unapproved_nutrient_code"
        for issue in parsed["nutritionMetadata"]["issues"]
    )


def test_fusion_validation_parser_accepts_explicit_suggested_direction():
    app = RecipeAppCrew({"validation_mode": "fusion"})
    parsed = app._parse_validation_result(
        json.dumps(
            {
                "is_valid": True,
                "validation_message": "Coherent idea.",
                "suggested_cuisine": None,
                "fusion_type": "Korean-Mediterranean Fusion",
            }
        ),
        validation_mode="fusion",
    )

    assert parsed["is_valid"] is True
    assert parsed["fusion_type"] == "Korean-Mediterranean Fusion"


def test_ambiguous_validation_text_fails_closed():
    app = RecipeAppCrew({"validation_mode": "flexible"})

    parsed = app._parse_validation_result("This might work.", validation_mode="flexible")

    assert parsed["is_valid"] is False
    assert parsed["status"] == "output_parse_failure"
