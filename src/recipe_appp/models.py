"""
================================================================================
NUTRIWELL KITCHEN - DATA MODELS
================================================================================

This module defines all the data structures and models used throughout the
application:

1. Enums: ValidationMode, CuisineType, DishType, MealType, CookingMethod
2. Data Classes: Ingredient, Nutrient, Recipe
3. Utility Functions: JSON extraction, validation, label generation

These models ensure consistent data structure across the application and
provide type safety for recipe data.

================================================================================
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Union
from enum import Enum
import json
import re

# ============================================================================
# ENUMS AND CONSTANTS
# ============================================================================
# These enums define all the valid values for various recipe fields.
# They ensure data consistency and prevent invalid values.
# ============================================================================

class ValidationMode(str, Enum):
    """
    Validation mode enum.
    
    Defines the three validation modes available:
    - STRICT: Traditional cuisine authenticity, uses ingredient directory
    - FLEXIBLE: AI picks best cuisine, dynamic ingredient generation
    - FUSION: Creative cross-cuisine combinations, dynamic generation
    """
    STRICT = "strict"
    FLEXIBLE = "flexible"
    FUSION = "fusion"

class CuisineType(Enum):
    """
    Cuisine type enum.
    
    Defines all supported cuisine types for recipe generation.
    Used in STRICT mode to validate ingredient authenticity.
    """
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
    # FIXED: Bulgarian was defined twice with different cases
    CENTRAL_EUROPE = "CENTRAL_EUROPE"

class DishType(Enum):
    PANCAKE = "PANCAKE"
    CONDIMENTS_AND_SAUCES = "CONDIMENTS_AND_SAUCES"
    STARTER = "STARTER"
    DESSERTS = "DESSERTS"
    MAIN_COURSE = "MAIN_COURSE"
    BREAKFAST = "BREAKFAST"
    VEGETABLE = "VEGETABLE"
    DINNER_MAIN_COURSE = "DINNER_MAIN_COURSE"  # Fixed: was "DINNER_MAIN COURSE" in file
    LUNCH_MAIN_COURSE = "LUNCH_MAIN_COURSE"  # Fixed: was "LUNCH_MAIN COURSE" in file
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

class MealType(Enum):
    LUNCH = "LUNCH"
    DINNER = "DINNER"
    BREAKFAST = "BREAKFAST"
    SNACK = "SNACK"
    TEATIME = "TEATIME"
    BRUNCH = "BRUNCH"

class CookingMethod(Enum):
    """
    Cooking method enum.
    
    Defines all valid cooking methods that can be used in recipes.
    These must match the values in coockingCT.txt file.
    All values are UPPERCASE for consistency.
    """
    # Updated to match coockingCT.txt values (UPPERCASE output format)
    BAKED = "BAKED"  # from bake,BAKED
    ROASTED = "ROASTED"  # from roast,ROASTED
    BOILED = "BOILED"  # from boil,BOILED (fixed: was BIOLED in file)
    BRAISED = "BRAISED"  # from braise,BRAISED
    BROILED = "BROILED"  # from broil,BROILED
    GRILLED = "GRILLED"  # from grill,GRILLED
    FRIED = "FRIED"  # from fry,FRIED
    GRIDDLED = "GRIDDLED"  # from griddle,GRIDDLED
    MICROWAVE = "MICROWAVE"  # from microwave,MYCROWAVE (fixed: was MYCROWAVE in file)
    OWN_FAT = "OWN_FAT"  # from own_fat,OWN_FAT
    POPPING = "POPPING"  # from popping,POPPING
    BREADED = "BREADED"  # from bread,BREADDED (fixed: was BREADDED in file)
    SIMMERED = "SIMMERED"  # from simmer,SIMMERED
    POACHED = "POACHED"  # from poach,POACHED
    STEWED = "STEWED"  # from stew,STEWED
    STEAMED = "STEAMED"  # from steam,STEAMED
    STEEPED = "STEEPED"  # from steep,STEEPPED (fixed: was STEEPPED in file)
    TOASTED = "TOASTED"  # from toast,TOASTED
    SMOKED = "SMOKED"  # from smoke,SMOKED
    PANNED = "PANNED"  # from pann,PANNED

# ============================================================================
# DATA MODELS
# ============================================================================
# These dataclasses define the structure of recipe data.
# They ensure type safety and consistent data format.
# ============================================================================

@dataclass
class Ingredient:
    """
    Ingredient data model.
    
    Represents a single ingredient in a recipe with:
    - text: Full ingredient description (e.g., "2 cups chopped tomatoes")
    - quantity: Numeric quantity
    - measure: Unit of measurement (e.g., "cups", "tbsp")
    - food: Ingredient name (e.g., "tomatoes")
    - weight: Weight in grams
    """
    text: str
    quantity: float = 0.0
    measure: str = ""
    food: str = ""
    weight: float = 0.0

@dataclass
class Nutrient:
    """
    Nutrient data model.
    
    Represents a single nutrient in the recipe nutrition data.
    Note: The name and label fields follow RecipeExample.json format:
    - name: Descriptive name (e.g., "Energy (Atwater Specific Factors)")
    - label: NW- code (e.g., "NW-EN-302")
    - quantity: Numeric value
    - unit: Lowercase unit (e.g., "kcal", "g")
    """
    name: str  # Descriptive name (NOT NW- code)
    label: str  # NW-prefixed code (e.g., "NW-EN-302")
    quantity: float = 0.0
    unit: str = ""

@dataclass
class Recipe:
    """
    Complete recipe data model.
    
    This is the main data structure for a recipe. It contains all information
    needed to display and use a recipe:
    - Basic info: title, subtitle, images
    - Metadata: author, source, access
    - Recipe details: servings, meal type, cuisine, cooking methods
    - Content: ingredients, preparation description
    - Nutrition: nutrients, allergen information
    - Labels: dietary labels, allergen warnings
    
    The structure matches RecipeExample.json format for consistency.
    """
    title: str
    subtitle: str = ""
    titleImage: str = "placeholder_main_image.jpg"  # Single main image
    additionalImages: List[str] = field(default_factory=list)  # Additional images
    urls: List[str] = field(default_factory=list)
    author: str = "InnovaLIving"  # Always set to InnovaLIving
    source: str = "NutriWell Kitchen"  # Source of the recipe
    access: str = "PUBLIC"  # Always set to PUBLIC
    servings: str = "4"
    mealType: str = ""
    dishType: str = ""
    cuisine: str = ""
    cookingMethod: List[str] = field(default_factory=list)
    ingredients: List[Ingredient] = field(default_factory=list)
    preparationDesc: str = ""
    preparationLink: str = ""
    preparationTimeMin: str = "0"
    cookingTimeMin: str = "0"
    otherInfo: str = ""  # Additional recipe information
    nutritionLabels: List[str] = field(default_factory=list)  # Dietary labels
    allergies: List[str] = field(default_factory=list)  # _FREE format
    foodIntolerances: List[str] = field(default_factory=list)  # _FREE format
    # ADDED: Missing allergenWarnings field
    allergenWarnings: List[str] = field(default_factory=list)  # Cross-contamination warnings
    nutrients: List[Nutrient] = field(default_factory=list)  # NW-prefixed codes

    def to_dict(self) -> Dict[str, Any]:
        """Convert Recipe object to dictionary for JSON serialization with enhanced structure"""
        try:
            return {
                "title": self.title or "Unknown Recipe",
                "subtitle": self.subtitle or "",
                "titleImage": self.titleImage or "placeholder_main_image.jpg",
                "additionalImages": self.additionalImages or [],
                "urls": self.urls or [],
                "author": self.author or "InnovaLIving",
                "source": self.source or "NutriWell Kitchen",
                "access": self.access or "PUBLIC",
                "servings": self.servings or "4",
                # ENHANCED: Ensure array format for these fields
                "mealType": [self.mealType] if isinstance(self.mealType, str) and self.mealType else ["DINNER"],
                "dishType": self.dishType or "MAIN_COURSE",
                "cuisine": [self.cuisine] if isinstance(self.cuisine, str) and self.cuisine else ["WORLD"],
                "cookingMethod": self.cookingMethod or ["BAKED"],
                "ingredients": [
                    {
                        "text": getattr(ing, 'text', str(ing)) if hasattr(ing, 'text') else str(ing),
                        "quantity": getattr(ing, 'quantity', 0.0) if hasattr(ing, 'quantity') else 0.0,
                        "measure": getattr(ing, 'measure', '') if hasattr(ing, 'measure') else '',
                        "food": getattr(ing, 'food', '') if hasattr(ing, 'food') else '',
                        "weight": getattr(ing, 'weight', 0.0) if hasattr(ing, 'weight') else 0.0
                    } for ing in (self.ingredients or [])
                ],
                "preparationDesc": self.preparationDesc or "",
                "preparationLink": self.preparationLink or "",
                "preparationTimeMin": self.preparationTimeMin or "0",
                "cookingTimeMin": self.cookingTimeMin or "0",
                # ENHANCED: New required fields
                "otherInfo": self.otherInfo or "",
                "nutritionLabels": self.nutritionLabels or [],
                "allergies": self.allergies or [],
                "foodIntolerances": self.foodIntolerances or [],
                # FIXED: Now uses the actual allergenWarnings field
                "allergenWarnings": self.allergenWarnings or [],
                "nutrients": [
                    {
                        "name": getattr(nut, 'name', '') if hasattr(nut, 'name') else '',
                        "label": getattr(nut, 'label', '') if hasattr(nut, 'label') else '',
                        "quantity": getattr(nut, 'quantity', 0.0) if hasattr(nut, 'quantity') else 0.0,
                        "unit": getattr(nut, 'unit', '') if hasattr(nut, 'unit') else ''
                    } for nut in (self.nutrients or [])
                ]
            }
        except Exception as e:
            print(f"Error converting recipe to dict: {e}")
            # Return minimal valid enhanced structure
            return {
                "title": "Error in Recipe",
                "subtitle": "",
                "titleImage": "placeholder_main_image.jpg",
                "additionalImages": [],
                "urls": [],
                "author": "Jamie GPT",
                "source": "NutriWell Kitchen",
                "access": "isPublic",
                "servings": "4",
                "mealType": ["DINNER"],
                "dishType": "MAIN_COURSE",
                "cuisine": ["WORLD"],
                "cookingMethod": ["BAKED"],
                "ingredients": [],
                "preparationDesc": "",
                "preparationLink": "",
                "preparationTimeMin": "0",
                "cookingTimeMin": "0",
                "otherInfo": "",
                "nutritionLabels": [],
                "allergies": [],
                "foodIntolerances": [],
                "allergenWarnings": [],
                "nutrients": []
            }

    def to_json(self, filepath: str = None) -> str:
        """Convert Recipe to JSON string or save to file with error handling"""
        try:
            json_data = json.dumps(self.to_dict(), indent=2, ensure_ascii=False)
            if filepath:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(json_data)
            return json_data
        except Exception as e:
            print(f"Error converting recipe to JSON: {e}")
            return json.dumps({"error": f"Failed to serialize recipe: {str(e)}"}, indent=2)

# ================================
# ALLERGEN AND INTOLERANCE CONSTANTS
# ================================

# Updated to use _FREE format consistently
COMMON_ALLERGIES = [
    "CELERY_FREE",
    "GLUTEN_FREE", 
    "CRUSTACEAN_FREE",
    "EGG_FREE",
    "FISH_FREE",
    "PEANUT_FREE",
    "SOY_FREE",
    "MILK_FREE",
    "MILK_DAIRY_FREE",  # Alternative format
    "NUTS_FREE",
    "TREE_NUT_FREE",
    "MUSTARD_FREE",
    "SESAME_FREE",
    "SULPHITES_FREE",
    "LUPINE_FREE",
    "MOLLUSK_FREE",
    "SHELLFISH_FREE",
    "WHEAT_FREE"
]

COMMON_FOOD_INTOLERANCES = [
    "LACTOSE_FREE",
    "FRUCTOSE_FREE",
    "HISTAMINE_FREE",
    "CAFFEINE_FREE",
    "MSG_FREE",
    "MUSHROOM_FREE",
    "TOMATO_FREE"
]

# Common nutrition labels for dietary compatibility
COMMON_NUTRITION_LABELS = [
    "GLUTEN_FREE",
    "DAIRY_FREE",
    "VEGAN",
    "VEGETARIAN",
    "KETO_FRIENDLY",
    "LOW_CARB",
    "HIGH_PROTEIN",
    "HIGH_FIBER",
    "LOW_SODIUM",
    "SUGAR_FREE",
    "PALEO_FRIENDLY",
    "WHOLE30_COMPLIANT",
    "MEDITERRANEAN_DIET",
    "HEART_HEALTHY",
    "DIABETIC_FRIENDLY"
]

# ================================
# UTILITY FUNCTIONS
# ================================

def get_cuisine_suggestions(cuisine: CuisineType) -> List[str]:
    """Get common ingredients for a specific cuisine type.
    
    Returns a list of traditional ingredients associated with the given
    cuisine type. Used for ingredient suggestions in the UI.
    
    Args:
        cuisine: CuisineType enum value.
        
    Returns:
        List of common ingredient names for the cuisine, or default list
        if cuisine not found.
    """
    try:
        cuisine_ingredients = {
            CuisineType.ITALIAN: ["tomatoes", "basil", "mozzarella", "olive oil", "garlic", "pasta", "parmesan", "oregano"],
            CuisineType.INDIAN: ["onions", "garlic", "ginger", "turmeric", "cumin", "coriander", "chili", "yogurt", "ghee"],
            CuisineType.MEXICAN: ["tomatoes", "onions", "chili peppers", "cilantro", "lime", "avocado", "corn", "beans"],
            CuisineType.CHINESE: ["soy sauce", "ginger", "garlic", "scallions", "rice", "sesame oil", "chili", "star anise"],
            CuisineType.MEDITERRANEAN: ["olive oil", "tomatoes", "herbs", "garlic", "lemon", "olives", "feta", "lamb"],
            CuisineType.FRENCH: ["butter", "herbs", "garlic", "onions", "wine", "cream", "cheese", "shallots"],
            CuisineType.JAPANESE: ["soy sauce", "miso", "rice", "nori", "wasabi", "ginger", "sake", "dashi"],
            CuisineType.THAI: ["coconut milk", "lemongrass", "chili", "lime", "fish sauce", "garlic", "ginger", "basil"],
            CuisineType.AMERICAN: ["beef", "cheese", "potatoes", "corn", "barbecue sauce", "bacon", "butter", "onions"],
            CuisineType.KOREAN: ["kimchi", "gochujang", "soy sauce", "sesame oil", "garlic", "ginger", "rice", "seaweed"],
            CuisineType.GERMAN: ["pork", "sauerkraut", "potatoes", "beer", "mustard", "sausage", "onions", "herbs"],
            CuisineType.GREEK: ["olive oil", "feta", "olives", "tomatoes", "oregano", "lemon", "garlic", "lamb"],
            CuisineType.MIDDLE_EASTERN: ["chickpeas", "tahini", "olive oil", "garlic", "lemon", "parsley", "cumin", "lamb"],
            CuisineType.CARIBBEAN: ["coconut", "lime", "chili", "allspice", "ginger", "garlic", "plantain", "rum"],
            CuisineType.BRITISH: ["beef", "potatoes", "onions", "herbs", "butter", "cream", "fish", "vegetables"],
            CuisineType.SOUTH_AMERICAN: ["corn", "beans", "chili", "cilantro", "lime", "avocado", "quinoa", "potatoes"],
            CuisineType.NORDIC: ["salmon", "dill", "potatoes", "cream", "butter", "berries", "rye", "herbs"],
            CuisineType.BULGARIAN: ["yogurt", "peppers", "tomatoes", "onions", "herbs", "cheese", "meat", "vegetables"],
            CuisineType.SOUTH_EAST_ASIAN: ["coconut milk", "curry", "lemongrass", "chili", "garlic", "ginger", "lime"],
            CuisineType.EASTERN_EUROPE: ["cabbage", "potatoes", "onions", "sour cream", "dill", "meat", "beets"],
            CuisineType.CENTRAL_EUROPE: ["potatoes", "sausage", "cabbage", "onions", "herbs", "cream", "pork"],
            CuisineType.ASIAN: ["soy sauce", "ginger", "garlic", "rice", "sesame oil", "chili", "vegetables"],
            CuisineType.WORLD: ["salt", "pepper", "oil", "onions", "garlic", "herbs", "spices"]
        }
        return cuisine_ingredients.get(cuisine, ["salt", "pepper", "oil", "onions", "garlic"])
    except Exception as e:
        print(f"Error getting cuisine suggestions: {e}")
        return ["salt", "pepper", "oil", "onions", "garlic"]

def extract_json_from_text(text: str) -> Optional[Dict]:
    """Extract JSON object from text using multiple parsing strategies.
    
    Attempts multiple strategies to extract valid JSON from text that may
    contain markdown code blocks, escaped characters, or other formatting.
    
    Args:
        text: Text string that may contain JSON data.
        
    Returns:
        Parsed JSON dictionary, or None if all parsing strategies fail.
    """
    if not text or not isinstance(text, str):
        return None
    
    try:
        # Strategy 1: Try to parse as direct JSON first
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 2: Try to find JSON within the text
        start = text.find('{')
        end = text.rfind('}') + 1
        
        if start != -1 and end > start:
            json_str = text[start:end]
            return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 3: Try to find JSON with markdown code blocks
        json_match = re.search(r'```json\s*(\{.*?\})\s*```', text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(1))
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 4: Try to find any JSON-like structure with more flexible regex
        json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(0))
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 5: Try to clean up common JSON issues and parse
        # Remove common prefixes/suffixes
        clean_text = text.strip()
        for prefix in ['```json', '```', 'json:', 'JSON:', 'Result:', 'Output:']:
            if clean_text.startswith(prefix):
                clean_text = clean_text[len(prefix):].strip()
        
        for suffix in ['```', '```json']:
            if clean_text.endswith(suffix):
                clean_text = clean_text[:-len(suffix)].strip()
        
        return json.loads(clean_text)
    except json.JSONDecodeError:
        pass
    
    print(f"Failed to extract JSON from text. Text preview: {text[:200]}...")
    return None

def safe_get_dict_value(data: Dict, key: str, default: Any = None, 
                        value_type: Optional[type] = None) -> Any:
    """Safely get value from dictionary with type checking and conversion.
    
    Retrieves value from dictionary with optional type conversion. Handles
    type mismatches gracefully by converting or returning default.
    
    Args:
        data: Dictionary to extract value from.
        key: Key to look up in dictionary.
        default: Default value if key not found or conversion fails.
        value_type: Optional type to convert value to (list, str, int, float).
        
    Returns:
        Value from dictionary (possibly converted), or default if not found.
    """
    try:
        value = data.get(key, default)
        if value_type and value is not None:
            if value_type == list and not isinstance(value, list):
                return [value] if value else []
            elif value_type == str and not isinstance(value, str):
                return str(value)
            elif value_type in [int, float] and not isinstance(value, (int, float)):
                try:
                    return value_type(value)
                except (ValueError, TypeError):
                    return default
        return value
    except Exception as e:
        print(f"Error getting dict value for key '{key}': {e}")
        return default

def validate_recipe_json_structure(recipe_data: Dict) -> Dict[str, Any]:
    """Validate recipe JSON structure against required schema.
    
    Checks that recipe data contains all required fields, correct types,
    and follows the expected structure. Returns validation results with
    errors, warnings, and a quality score.
    
    Args:
        recipe_data: Dictionary containing recipe data to validate.
        
    Returns:
        Dictionary with 'valid' (bool), 'errors' (list), 'warnings' (list),
        and 'score' (int) fields.
    """
    errors = []
    warnings = []
    
    if not isinstance(recipe_data, dict):
        errors.append("Recipe data must be a dictionary")
        return {'valid': False, 'errors': errors, 'warnings': warnings, 'score': 0}
    
    # Check required fields for enhanced structure
    required_fields = [
        'title', 'subtitle', 'titleImage', 'additionalImages', 'author', 'source',
        'servings', 'mealType', 'dishType', 'cuisine', 'cookingMethod', 'ingredients', 
        'preparationDesc', 'preparationTimeMin', 'cookingTimeMin', 'otherInfo', 
        'nutritionLabels', 'allergies', 'foodIntolerances', 'allergenWarnings', 'nutrients'
    ]
    
    for field in required_fields:
        if field not in recipe_data:
            errors.append(f"Missing required field: {field}")
    
    # Check field types and formats with safe access
    author = safe_get_dict_value(recipe_data, 'author', 'Jamie GPT', str)
    if author != "Jamie GPT":
        warnings.append("Author should be 'Jamie GPT' for consistency")
    
    source = safe_get_dict_value(recipe_data, 'source', 'NutriWell Kitchen', str)
    if source != "NutriWell Kitchen":
        warnings.append("Source should be 'NutriWell Kitchen' for consistency")
    
    access = safe_get_dict_value(recipe_data, 'access', 'isPublic', str)
    if access not in ['isPublic', 'private']:
        warnings.append("Access should be 'isPublic' or 'private'")
    
    # Check array fields - CRITICAL for new structure
    array_fields = {
        'additionalImages': 'Additional images array',
        'mealType': 'Meal type array', 
        'cuisine': 'Cuisine array',
        'cookingMethod': 'Cooking method array',
        'ingredients': 'Ingredients array',
        'nutritionLabels': 'Nutrition labels array',
        'allergies': 'Allergies array',
        'foodIntolerances': 'Food intolerances array',
        'allergenWarnings': 'Allergen warnings array',
        'nutrients': 'Nutrients array'
    }
    
    for field, description in array_fields.items():
        value = safe_get_dict_value(recipe_data, field, [], list)
        if not isinstance(value, list):
            errors.append(f"Field '{field}' ({description}) should be an array")
    
    # Enhanced nutrient format validation (NW- prefix)
    nutrients = safe_get_dict_value(recipe_data, 'nutrients', [], list)
    for i, nutrient in enumerate(nutrients):
        if isinstance(nutrient, dict):
            name = safe_get_dict_value(nutrient, 'name', '', str)
            if name and not name.startswith('NW-'):
                errors.append(f"Nutrient {i+1} code '{name}' should start with 'NW-'")
    
    # Enhanced allergen format validation (_FREE suffix)
    allergies = safe_get_dict_value(recipe_data, 'allergies', [], list)
    for allergen in allergies:
        if isinstance(allergen, str) and not allergen.endswith('_FREE'):
            warnings.append(f"Allergen '{allergen}' should use _FREE format")
    
    return {
        'valid': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
        'score': max(0, 100 - len(errors) * 20 - len(warnings) * 5)
    }

def create_sample_recipe() -> Recipe:
    """Create a sample recipe instance for testing purposes.
    
    Returns:
        Recipe object with sample data including ingredients, nutrients,
        and all required fields populated.
    """
    try:
        ingredients = [
            Ingredient("750g lamb shoulder, roasted", 750, "g", "lamb shoulder", 750),
            Ingredient("300g zucchini, grilled", 300, "g", "zucchini", 300),
            Ingredient("2 tbsp olive oil", 2.0, "tablespoon", "olive oil", 27)
        ]
        
        # Example nutrients with NW- prefix
        nutrients = [
            Nutrient("NW-EN-301", "Energy (Atwater General Factors)", 245.2, "kcal"),
            Nutrient("NW-PROT-01", "Protein", 32.1, "g"),
            Nutrient("NW-CARB-01", "Carbohydrate", 12.5, "g"),
            Nutrient("NW-FAT-01", "Total Fat", 15.8, "g")
        ]
        
        return Recipe(
            title="Mediterranean Lamb & Zucchini Bowl",
            subtitle="A healthy, protein-rich Mediterranean dish with roasted lamb and grilled vegetables",
            titleImage="mediterranean_lamb_bowl_main.jpg",
            additionalImages=["lamb_prep.jpg", "zucchini_grill.jpg", "final_plating.jpg"],
            mealType=MealType.DINNER.value,
            dishType=DishType.MAIN_COURSE.value,
            cuisine=CuisineType.MEDITERRANEAN.value,
            cookingMethod=[CookingMethod.ROASTED.value, CookingMethod.GRILLED.value],
            ingredients=ingredients,
            preparationDesc="Roast lamb shoulder at 375°F for 45 minutes, then grill zucchini until tender. Drizzle with olive oil and season to taste.",
            preparationTimeMin="15",
            cookingTimeMin="45",
            otherInfo="For best results, let lamb rest for 10 minutes before slicing. Can be served with tzatziki or hummus.",
            nutritionLabels=["HIGH_PROTEIN", "MEDITERRANEAN_DIET", "GLUTEN_FREE"],
            allergies=["GLUTEN_FREE"],
            foodIntolerances=["LACTOSE_FREE"],
            # ADDED: Sample allergen warnings
            allergenWarnings=["May contain traces of nuts due to shared processing equipment"],
            nutrients=nutrients
        )
    except Exception as e:
        print(f"Error creating sample recipe: {e}")
        return Recipe(title="Sample Recipe Error", subtitle="Error creating sample recipe")

def generate_nutrition_labels(recipe_data: Dict) -> List[str]:
    """Generate dietary nutrition labels based on recipe content.
    
    Analyzes recipe ingredients and content to automatically generate
    appropriate dietary labels (e.g., GLUTEN_FREE, VEGAN, HIGH_PROTEIN).
    
    Args:
        recipe_data: Dictionary containing recipe data with ingredients.
        
    Returns:
        List of nutrition label strings (e.g., ['GLUTEN_FREE', 'VEGAN']).
    """
    labels = []
    
    try:
        # Check ingredients for common dietary patterns
        ingredients_text = json.dumps(safe_get_dict_value(recipe_data, 'ingredients', [], list)).lower()
        prep_desc = safe_get_dict_value(recipe_data, 'preparationDesc', '', str).lower()
        allergies = safe_get_dict_value(recipe_data, 'allergies', [], list)
        
        # Gluten-free check
        gluten_ingredients = ['wheat', 'flour', 'bread', 'pasta', 'barley', 'rye']
        if not any(ingredient in ingredients_text for ingredient in gluten_ingredients):
            labels.append("GLUTEN_FREE")
        
        # Dairy-free check
        dairy_ingredients = ['milk', 'cheese', 'butter', 'cream', 'yogurt']
        if not any(ingredient in ingredients_text for ingredient in dairy_ingredients):
            labels.append("DAIRY_FREE")
        
        # Vegan check
        animal_ingredients = ['meat', 'chicken', 'beef', 'pork', 'fish', 'egg', 'honey']
        if not any(ingredient in ingredients_text for ingredient in animal_ingredients):
            labels.append("VEGAN")
            labels.append("VEGETARIAN")
        elif not any(ingredient in ingredients_text for ingredient in ['meat', 'chicken', 'beef', 'pork', 'fish']):
            labels.append("VEGETARIAN")
        
        # High protein check (simplified)
        protein_ingredients = ['chicken', 'beef', 'fish', 'beans', 'lentils', 'tofu', 'eggs']
        if any(ingredient in ingredients_text for ingredient in protein_ingredients):
            labels.append("HIGH_PROTEIN")
        
        # Mediterranean diet check
        med_ingredients = ['olive oil', 'tomatoes', 'herbs', 'fish', 'vegetables']
        if sum(1 for ingredient in med_ingredients if ingredient in ingredients_text) >= 2:
            labels.append("MEDITERRANEAN_DIET")
        
        return list(set(labels))  # Remove duplicates
    except Exception as e:
        print(f"Error generating nutrition labels: {e}")
        return []

if __name__ == "__main__":
    # Test the updated data models
    try:
        sample_recipe = create_sample_recipe()
        print("Sample Recipe JSON (Enhanced Schema):")
        print(sample_recipe.to_json())
        
        # Test validation
        recipe_dict = sample_recipe.to_dict()
        validation_result = validate_recipe_json_structure(recipe_dict)
        print(f"\nValidation Result: {validation_result}")
        
        # Test cuisine suggestions
        print("\nItalian Cuisine Suggestions:")
        print(get_cuisine_suggestions(CuisineType.ITALIAN))
        
        # Test nutrition label generation
        print("\nGenerated Nutrition Labels:")
        print(generate_nutrition_labels(recipe_dict))
        
        # Test JSON extraction
        test_text = '{"title": "Test Recipe", "subtitle": "Test"}'
        print(f"\nJSON Extraction Test: {extract_json_from_text(test_text)}")
        
    except Exception as e:
        print(f"Error in main test: {e}")