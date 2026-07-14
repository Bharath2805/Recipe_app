from __future__ import annotations

from copy import deepcopy

import pytest


@pytest.fixture
def recipe_factory():
    def build(**overrides):
        recipe = {
            "title": "Test Recipe",
            "subtitle": "A deterministic fixture",
            "titleImage": "",
            "additionalImages": [],
            "urls": [],
            "author": "InnovaLIving",
            "source": "NutriWell Kitchen",
            "access": "PUBLIC",
            "servings": "2",
            "mealType": "DINNER",
            "dishType": ["MAIN_COURSE"],
            "cuisine": ["WORLD"],
            "cookingMethod": ["BAKED"],
            "ingredients": [
                {
                    "text": "200 g flour",
                    "quantity": 200,
                    "measure": "g",
                    "food": "Flour",
                    "weight": 200,
                }
            ],
            "preparationDesc": "Bake the measured ingredients until cooked through.",
            "preparationLink": "",
            "preparationTimeMin": "10",
            "cookingTimeMin": "20",
            "otherInfo": "",
            "nutritionLabels": [],
            "allergies": [],
            "foodIntolerances": [],
            "allergenWarnings": [],
            "nutrients": [
                {
                    "name": "Energy",
                    "label": "NW-EN-302",
                    "quantity": 100,
                    "unit": "kcal",
                }
            ],
        }
        recipe.update(deepcopy(overrides))
        return recipe

    return build
