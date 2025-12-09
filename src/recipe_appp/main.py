#!/usr/bin/env python
import sys
import warnings
import json
from datetime import datetime
from typing import List, Dict, Optional

from crew import RecipeAppCrew, create_recipe_crew, run_recipe_generation, validate_ingredients, get_enhanced_system_info
from models import CuisineType, MealType, DishType, get_cuisine_suggestions

warnings.filterwarnings("ignore", category=SyntaxWarning, module="pysbd")

# ================== ENHANCED SAMPLE DATA FOR TESTING ==================

SAMPLE_RECIPES = {
    "italian_pasta": {
        "ingredients": ["pasta", "tomatoes", "basil", "mozzarella", "olive oil", "garlic"],
        "cuisine": "ITALIAN",
        "meal_type": "DINNER",
        "servings": "4",
        "validation_mode": "strict"
    },
    "indian_curry": {
        "ingredients": ["chicken", "onions", "tomatoes", "ginger", "garlic", "turmeric", "coconut milk"],
        "cuisine": "INDIAN", 
        "meal_type": "DINNER",
        "servings": "6",
        "validation_mode": "strict"
    },
    "mexican_tacos": {
        "ingredients": ["ground beef", "corn tortillas", "onions", "cilantro", "lime", "chili peppers"],
        "cuisine": "MEXICAN",
        "meal_type": "LUNCH",
        "servings": "4",
        "validation_mode": "strict"
    },
    "mediterranean_salad": {
        "ingredients": ["lamb", "zucchini", "bell peppers", "olive oil", "feta cheese"],
        "cuisine": "MEDITERRANEAN",
        "meal_type": "DINNER", 
        "servings": "5",
        "validation_mode": "strict"
    },
    # Enhanced test cases for different validation modes
    "fusion_korean_italian": {
        "ingredients": ["pasta", "kimchi", "gochujang", "parmesan", "sesame oil", "garlic"],
        "cuisine": "ITALIAN",
        "meal_type": "DINNER",
        "servings": "4",
        "validation_mode": "fusion"
    },
    "flexible_ingredients": {
        "ingredients": ["chicken", "coconut milk", "curry powder", "rice", "vegetables"],
        "cuisine": "ITALIAN",  # Will be overridden by flexible mode
        "meal_type": "DINNER",
        "servings": "4",
        "validation_mode": "flexible"
    },
    # Test case for validation failure with allergen concerns
    "bad_combination": {
        "ingredients": ["ice cream", "curry powder", "beef", "wheat flour", "soy sauce"],
        "cuisine": "ITALIAN",
        "meal_type": "LUNCH",
        "servings": "1",
        "validation_mode": "strict"
    },
    # Test case for allergen analysis
    "allergen_test": {
        "ingredients": ["wheat flour", "eggs", "milk", "peanuts", "soy sauce"],
        "cuisine": "AMERICAN",
        "meal_type": "BREAKFAST",
        "servings": "2",
        "validation_mode": "strict"
    }
}

# ================== ENHANCED MAIN FUNCTIONS ==================

# Add to main.py, app.py, and crew.py
import time

def log_tokens(phase, data, start_time=None):
    estimated_tokens = len(str(data)) // 4  # Rough estimate
    current_time = time.time()
    
    print(f"📊 {phase}:")
    print(f"   Data size: {len(str(data))} chars")
    print(f"   Estimated tokens: ~{estimated_tokens:,}")
    if start_time:
        print(f"   Duration: {current_time - start_time:.2f}s")
    print(f"   Time: {time.strftime('%H:%M:%S')}")
    return current_time

# Usage in your functions:
start = log_tokens("INPUT", inputs)
# ... processing ...
log_tokens("VALIDATION_RESULT", validation_result, start)

# Add this import at the top of main.py
from token_tracker import start_recipe_tracking, start_phase_tracking, log_phase_complete, end_recipe_tracking

# Replace your existing run() function with this:
def run():
    print("🍳 Welcome to Enhanced AI Recipe Generator!")
    print("🛡️ Now with Advanced Allergen Safety & Composite Nutrition!")
    print("=" * 60)
    
    # Check if running with command line arguments
    if len(sys.argv) > 1:
        recipe_key = sys.argv[1]
        if recipe_key in SAMPLE_RECIPES:
            print(f"📄 Generating sample recipe: {recipe_key}")
            inputs = SAMPLE_RECIPES[recipe_key]
        else:
            print(f"❌ Unknown sample recipe: {recipe_key}")
            print(f"Available samples: {list(SAMPLE_RECIPES.keys())}")
            return
    else:
        # Enhanced interactive mode with validation mode selection
        inputs = get_enhanced_user_inputs()
        if not inputs:
            return
    
    # START TOKEN TRACKING
    recipe_id = start_recipe_tracking(inputs)
    
    try:
        print(f"\n🚀 Starting enhanced recipe generation...")
        print(f"📋 Ingredients: {inputs['ingredients']}")
        print(f"🌍 Cuisine: {inputs['cuisine']}")
        print(f"🍽️ Meal Type: {inputs['meal_type']}")
        print(f"👥 Servings: {inputs['servings']}")
        print(f"🎯 Validation Mode: {inputs.get('validation_mode', 'strict').upper()}")
        print(f"🛡️ Enhanced Features: Allergen Safety, Composite Nutrition")
        print("-" * 60)
        
        # Track crew creation and execution
        start_phase_tracking("CREW_EXECUTION")
        crew_instance = create_recipe_crew()
        result = crew_instance.run_recipe_generation(inputs)
        log_phase_complete("CREW_EXECUTION", inputs, result)
        
        # Display enhanced results
        if result.get('success'):
            print("\n✅ Recipe Generated Successfully!")
            display_enhanced_recipe_from_result(result)
            print(f"\n💾 Recipe saved to: knowledge/recipes/generated_recipes.json")
            
            # Show enhanced features used
            enhanced_features = result.get('enhanced_features', [])
            if enhanced_features:
                print(f"🛡️ Enhanced Features Applied: {', '.join(enhanced_features)}")
        else:
            print("\n❌ Recipe Generation Failed!")
            print(f"Error: {result.get('error', result.get('message', 'Unknown error'))}")
            
            # Handle validation failure specifically with mode awareness
            if result.get('validation_failed'):
                print("\n🔍 Enhanced Validation Details:")
                print(f"Mode: {result.get('validation_mode', 'strict').upper()}")
                print(f"Reason: {result.get('message', 'Ingredients not compatible')}")
                
                # Show mode-specific suggestions
                if result.get('suggested_cuisine'):
                    print(f"💡 Suggested Cuisine: {result['suggested_cuisine']}")
                if result.get('fusion_type'):
                    print(f"🔄 Fusion Type: {result['fusion_type']}")
                if result.get('suggestions'):
                    print(f"💡 Suggestion: {result['suggestions']}")
                
    except Exception as e:
        print(f"❌ Error during enhanced recipe generation: {str(e)}")
        raise Exception(f"An error occurred while running the enhanced crew: {e}")
    finally:
        # END TOKEN TRACKING AND SHOW COMPREHENSIVE REPORT
        report = end_recipe_tracking()

def validate():
    """
    Enhanced validate ingredients with validation mode support.
    """
    print("🔍 Enhanced Ingredient Validation Mode")
    print("🛡️ With Allergen Safety & Cross-Contamination Analysis")
    print("=" * 50)
    
    if len(sys.argv) > 3:
        # Command line mode: validate <cuisine> <ingredient1,ingredient2,...> <validation_mode>
        cuisine = sys.argv[1].upper()
        ingredients = sys.argv[2].split(',')
        ingredients = [ing.strip() for ing in ingredients]
        validation_mode = sys.argv[3].lower() if len(sys.argv) > 3 else 'strict'
    else:
        # Enhanced interactive mode
        cuisine = get_cuisine_input()
        if not cuisine:
            return
        ingredients = get_ingredients_input()
        if not ingredients:
            return
        validation_mode = get_validation_mode_input()
    
    try:
        print(f"\n🔄 Validating ingredients for {cuisine} cuisine...")
        print(f"📋 Ingredients: {ingredients}")
        print(f"🎯 Validation Mode: {validation_mode.upper()}")
        print(f"🛡️ Enhanced allergen safety enabled")
        print("-" * 50)
        
        result = validate_ingredients(ingredients, cuisine, validation_mode)
        
        print(f"\n{'✅' if result.get('is_valid') else '❌'} Enhanced Validation Result:")
        print(f"Status: {'VALID' if result.get('is_valid') else 'INVALID'}")
        print(f"Mode: {result.get('validation_mode', 'strict').upper()}")
        print(f"Message: {result.get('validation_message', 'No message')}")
        
        # Show mode-specific results
        if result.get('suggested_cuisine'):
            print(f"💡 Suggested Cuisine: {result['suggested_cuisine']}")
        if result.get('fusion_type'):
            print(f"🔄 Fusion Type: {result['fusion_type']}")
        
        if not result.get('is_valid'):
            print(f"\n💡 Enhanced Suggestions for {validation_mode.upper()} mode:")
            if validation_mode == 'strict':
                print("  - Choose ingredients traditional to your selected cuisine")
                print("  - Avoid mixing ingredients from different culinary traditions")
            elif validation_mode == 'flexible':
                print("  - Try ingredients that naturally complement each other")
                print("  - Focus on flavor compatibility rather than cultural boundaries")
            elif validation_mode == 'fusion':
                print("  - Consider more harmonious cross-cultural combinations")
                print("  - Ensure fusion concepts make culinary sense")
            print("  - Enhanced allergen analysis may have detected safety concerns")
                    
    except Exception as e:
        print(f"❌ Enhanced validation error: {e}")

def list_recipes():
    """
    List all saved recipes with enhanced metadata.
    """
    print("📚 Saved Recipes (Enhanced System)")
    print("=" * 40)
    
    try:
        crew_instance = create_recipe_crew()
        recipes = crew_instance.get_saved_recipes()
        
        if not recipes:
            print("No recipes found. Generate some recipes first!")
            return
        
        for i, recipe_entry in enumerate(recipes, 1):
            # Handle both old and new recipe storage formats
            if 'inputs' in recipe_entry:
                # New format with enhanced metadata
                inputs = recipe_entry.get('inputs', {})
                validation_result = recipe_entry.get('validation_result', {})
                enhanced_features = recipe_entry.get('enhanced_features', {})
                
                print(f"{i}. Recipe from {inputs.get('ingredients', 'Unknown ingredients')}")
                print(f"   Cuisine: {inputs.get('cuisine', 'Unknown')}")
                print(f"   Validation Mode: {inputs.get('validation_mode', 'strict').upper()}")
                print(f"   Servings: {inputs.get('servings', 'Unknown')}")
                print(f"   Created: {recipe_entry.get('timestamp', 'Unknown time')}")
                
                # Show enhanced features
                if enhanced_features:
                    features = [f for f, enabled in enhanced_features.items() if enabled]
                    if features:
                        print(f"   🛡️ Enhanced Features: {', '.join(features)}")
                
                # Show validation mode specific info
                if validation_result.get('suggested_cuisine'):
                    print(f"   💡 Suggested Cuisine: {validation_result['suggested_cuisine']}")
                if validation_result.get('fusion_type'):
                    print(f"   🔄 Fusion Type: {validation_result['fusion_type']}")
            else:
                # Old format - try to parse from result
                print(f"{i}. Recipe {i}")
                print(f"   Created: {recipe_entry.get('timestamp', 'Unknown time')}")
            print()
            
    except Exception as e:
        print(f"❌ Error listing recipes: {e}")

def show_recipe():
    """
    Show details of a specific recipe by number with enhanced information.
    """
    if len(sys.argv) < 2:
        print("Usage: python main.py show_recipe <recipe_number>")
        return
    
    try:
        recipe_num = int(sys.argv[1])
    except ValueError:
        print("❌ Please provide a valid recipe number")
        return
    
    try:
        crew_instance = create_recipe_crew()
        recipes = crew_instance.get_saved_recipes()
        
        if not recipes:
            print("❌ No recipes found.")
            return
            
        if recipe_num < 1 or recipe_num > len(recipes):
            print(f"❌ Recipe number must be between 1 and {len(recipes)}")
            return
            
        recipe_entry = recipes[recipe_num - 1]
        display_enhanced_recipe_details_from_entry(recipe_entry)
            
    except Exception as e:
        print(f"❌ Error showing recipe: {e}")

def test_validation():
    """
    Enhanced test validation with different validation modes and allergen safety.
    """
    print("🧪 Testing Enhanced Validation System")
    print("🛡️ With Allergen Safety & Validation Modes")
    print("=" * 50)
    
    test_cases = [
        {
            "name": "Good - Italian Classic (Strict)",
            "ingredients": ["pasta", "tomatoes", "basil", "mozzarella"],
            "cuisine": "ITALIAN",
            "validation_mode": "strict",
            "expected": True
        },
        {
            "name": "Bad - Ice Cream + Curry (Strict)",
            "ingredients": ["ice cream", "curry powder", "beef"],
            "cuisine": "ITALIAN", 
            "validation_mode": "strict",
            "expected": False
        },
        {
            "name": "Good - Indian Ingredients, Flexible Mode",
            "ingredients": ["chicken", "coconut milk", "curry powder", "rice"],
            "cuisine": "ITALIAN",  # Should suggest Indian
            "validation_mode": "flexible",
            "expected": True
        },
        {
            "name": "Good - Korean-Italian Fusion",
            "ingredients": ["pasta", "kimchi", "gochujang", "parmesan"],
            "cuisine": "ITALIAN",
            "validation_mode": "fusion",
            "expected": True
        },
        {
            "name": "Allergen Test - Multiple Allergens",
            "ingredients": ["wheat flour", "eggs", "milk", "peanuts", "soy sauce"],
            "cuisine": "AMERICAN",
            "validation_mode": "strict",
            "expected": True  # Should pass validation but flag allergens
        },
        {
            "name": "Bad - Chocolate + Seafood (Enhanced)",
            "ingredients": ["chocolate", "fish", "prawns"],
            "cuisine": "AMERICAN",
            "validation_mode": "strict",
            "expected": False
        }
    ]
    
    for test in test_cases:
        print(f"\n🔬 Testing: {test['name']}")
        print(f"   Ingredients: {test['ingredients']}")
        print(f"   Cuisine: {test['cuisine']}")
        print(f"   Mode: {test['validation_mode'].upper()}")
        
        try:
            result = validate_ingredients(test['ingredients'], test['cuisine'], test['validation_mode'])
            actual = result.get('is_valid', False)
            
            if actual == test['expected']:
                print(f"   ✅ PASS - Expected {test['expected']}, Got {actual}")
            else:
                print(f"   ❌ FAIL - Expected {test['expected']}, Got {actual}")
            
            # Show enhanced results
            print(f"   Message: {result.get('validation_message', 'No message')[:100]}...")
            if result.get('suggested_cuisine'):
                print(f"   💡 Suggested: {result['suggested_cuisine']}")
            if result.get('fusion_type'):
                print(f"   🔄 Fusion: {result['fusion_type']}")
            
        except Exception as e:
            print(f"   ❌ ERROR - {str(e)}")

def show_system_info():
    """
    Show comprehensive enhanced system information.
    """
    print("🛡️ Enhanced AI Recipe Generator - System Information")
    print("=" * 60)
    
    try:
        system_info = get_enhanced_system_info()
        
        # CSV Info
        csv_info = system_info.get('csv_info', {})
        print("📊 Data Sources:")
        print(f"   Nutrients CSV: {'✅' if csv_info.get('nutrients_loaded') else '❌'} ({csv_info.get('nutrients_count', 0)} entries)")
        print(f"   Ingredients: {csv_info.get('ingredients_note', 'Dynamic generation')}")
        
        # Enhanced Features
        enhanced_features = system_info.get('enhanced_features', [])
        print(f"\n🛡️ Enhanced Features ({len(enhanced_features)}):")
        for feature in enhanced_features:
            print(f"   ✅ {feature}")
        
        # Allergen Info
        allergen_info = system_info.get('allergen_info', {})
        major_allergens = allergen_info.get('major_allergens', {})
        print(f"\n🚫 Allergen Detection:")
        print(f"   FDA Major 9: {len(major_allergens.get('fda_major_9', []))} allergens")
        print(f"   EU Additional: {len(major_allergens.get('eu_additional', []))} allergens")
        print(f"   Hidden Sources: {len(allergen_info.get('hidden_sources', {}))} categories")
        
        # Nutrition Info
        nutrition_info = system_info.get('nutrition_info', {})
        composite_approach = nutrition_info.get('composite_approach', {})
        print(f"\n🔬 Nutrition Database:")
        print(f"   Primary: {composite_approach.get('primary', 'Unknown')}")
        print(f"   Secondary: {len(composite_approach.get('secondary', []))} databases")
        print(f"   Method: {composite_approach.get('method', 'Unknown')}")
        print(f"   Accuracy: {composite_approach.get('accuracy', 'Unknown')}")
        
        # Validation Modes
        validation_modes = system_info.get('validation_modes', {})
        print(f"\n🎯 Validation Modes ({len(validation_modes)}):")
        for mode, description in validation_modes.items():
            print(f"   {mode.upper()}: {description}")
        
    except Exception as e:
        print(f"❌ Error getting system info: {e}")

def train():
    """
    Train the crew for a given number of iterations.
    """
    if len(sys.argv) < 3:
        print("Usage: python main.py train <n_iterations> <filename>")
        return
    
    inputs = SAMPLE_RECIPES["italian_pasta"]  # Use sample data for training
    
    try:
        RecipeAppCrew().crew().train(
            n_iterations=int(sys.argv[1]), 
            filename=sys.argv[2], 
            inputs=inputs
        )
    except Exception as e:
        raise Exception(f"An error occurred while training the crew: {e}")

def test():
    """
    Test the crew execution and returns the results.
    """
    if len(sys.argv) < 3:
        print("Usage: python main.py test <iterations> <eval_llm>")
        return
    
    inputs = SAMPLE_RECIPES["mediterranean_salad"]  # Use sample data for testing
    
    try:
        RecipeAppCrew().crew().test(
            n_iterations=int(sys.argv[1]), 
            eval_llm=sys.argv[2], 
            inputs=inputs
        )
    except Exception as e:
        raise Exception(f"An error occurred while testing the crew: {e}")

def replay():
    """
    Replay the crew execution from a specific task.
    """
    if len(sys.argv) < 2:
        print("Usage: python main.py replay <task_id>")
        return
    
    try:
        RecipeAppCrew().crew().replay(task_id=sys.argv[1])
    except Exception as e:
        raise Exception(f"An error occurred while replaying the crew: {e}")

# ================== ENHANCED HELPER FUNCTIONS ==================

def display_enhanced_recipe_from_result(result: Dict):
    """Display recipe from crew result with enhanced information"""
    try:
        recipe_text = result.get('recipe', '')
        
        # Try to extract JSON from the text
        if isinstance(recipe_text, str):
            # Find JSON in the text
            start = recipe_text.find('{')
            end = recipe_text.rfind('}') + 1
            if start != -1 and end != 0:
                json_str = recipe_text[start:end]
                recipe = json.loads(json_str)
                display_enhanced_recipe_summary(recipe, result)
            else:
                # If no JSON found, display the text as is
                print("📄 Raw Recipe Output:")
                print(recipe_text[:500] + ("..." if len(recipe_text) > 500 else ""))
        else:
            display_enhanced_recipe_summary(recipe_text, result)
            
    except json.JSONDecodeError as e:
        print(f"⚠️ Could not parse recipe JSON: {e}")
        print("📄 Raw Recipe Output:")
        print(str(result.get('recipe', 'No recipe data'))[:500])

def display_enhanced_recipe_details_from_entry(recipe_entry: Dict):
    """Display full recipe details from saved entry with enhanced metadata"""
    try:
        result_text = recipe_entry.get('result', '')
        
        # Show enhanced metadata first
        print("🛡️ Enhanced Recipe Metadata:")
        enhanced_features = recipe_entry.get('enhanced_features', {})
        if enhanced_features:
            features = [f for f, enabled in enhanced_features.items() if enabled]
            print(f"   Features: {', '.join(features)}")
        
        validation_result = recipe_entry.get('validation_result', {})
        if validation_result:
            print(f"   Validation Mode: {validation_result.get('mode', 'unknown').upper()}")
            if validation_result.get('suggested_cuisine'):
                print(f"   Suggested Cuisine: {validation_result['suggested_cuisine']}")
            if validation_result.get('fusion_type'):
                print(f"   Fusion Type: {validation_result['fusion_type']}")
        
        print(f"   Status: {recipe_entry.get('status', 'unknown')}")
        print()
        
        if isinstance(result_text, str):
            # Try to extract JSON
            start = result_text.find('{')
            end = result_text.rfind('}') + 1
            if start != -1 and end != 0:
                json_str = result_text[start:end]
                recipe = json.loads(json_str)
                display_enhanced_recipe_details(recipe)
            else:
                print("📄 Raw Recipe Data:")
                print(result_text)
        else:
            display_enhanced_recipe_details(result_text)
            
    except json.JSONDecodeError as e:
        print(f"⚠️ Could not parse recipe: {e}")
        print("📄 Raw Recipe Entry:")
        print(str(recipe_entry))

def get_enhanced_user_inputs() -> Optional[Dict]:
    """Get recipe inputs from user interactively with validation mode selection."""
    try:
        # Get cuisine
        cuisine = get_cuisine_input()
        if not cuisine:
            return None
        
        # Get ingredients
        ingredients = get_ingredients_input()
        if not ingredients:
            return None
        
        # Get validation mode
        validation_mode = get_validation_mode_input()
        
        # Get optional parameters
        meal_type = input(f"Enter meal type (default: DINNER): ").strip().upper() or "DINNER"
        servings = input(f"Enter servings (default: 4): ").strip() or "4"
        
        return {
            "ingredients": ingredients,
            "cuisine": cuisine,
            "meal_type": meal_type,
            "servings": servings,
            "validation_mode": validation_mode
        }
        
    except KeyboardInterrupt:
        print("\n👋 Goodbye!")
        return None

def get_validation_mode_input() -> str:
    """Get validation mode input from user."""
    print("\n🎯 Validation Modes:")
    print("1. STRICT    - Traditional cuisine authenticity")
    print("2. FLEXIBLE  - Best-fit cuisine selection")
    print("3. FUSION    - Creative cross-cuisine combinations")
    
    while True:
        try:
            choice = input("Enter validation mode (1-3 or name, default: STRICT): ").strip().lower()
            
            if not choice or choice in ['1', 'strict']:
                return 'strict'
            elif choice in ['2', 'flexible']:
                return 'flexible'
            elif choice in ['3', 'fusion']:
                return 'fusion'
            else:
                print("❌ Invalid choice. Please enter 1-3 or mode name.")
                
        except KeyboardInterrupt:
            return 'strict'

def get_cuisine_input() -> Optional[str]:
    """Get cuisine input from user."""
    print("\n🌍 Available Cuisines:")
    cuisines = [c.value for c in CuisineType]
    for i, cuisine in enumerate(cuisines, 1):
        if i % 4 == 1:
            print()
        print(f"{i:2d}. {cuisine:<15}", end=" ")
    print("\n")
    
    while True:
        try:
            choice = input("Enter cuisine number or name: ").strip()
            
            # Try as number
            if choice.isdigit():
                idx = int(choice) - 1
                if 0 <= idx < len(cuisines):
                    return cuisines[idx]
            
            # Try as name
            choice_upper = choice.upper()
            if choice_upper in cuisines:
                return choice_upper
            
            print("❌ Invalid choice. Please try again.")
            
        except KeyboardInterrupt:
            return None

def get_ingredients_input() -> Optional[List[str]]:
    """Get ingredients input from user."""
    print("\n📋 Enter ingredients (comma-separated):")
    print("Example: chicken, onions, tomatoes, garlic, spices")
    
    try:
        ingredients_str = input("Ingredients: ").strip()
        if not ingredients_str:
            print("❌ No ingredients provided.")
            return None
        
        ingredients = [ing.strip() for ing in ingredients_str.split(',')]
        ingredients = [ing for ing in ingredients if ing]  # Remove empty strings
        
        if len(ingredients) < 2:
            print("❌ Please provide at least 2 ingredients.")
            return None
        
        return ingredients
        
    except KeyboardInterrupt:
        return None

def display_enhanced_recipe_summary(recipe: Dict, result: Dict = None):
    """Display a summary of the generated recipe with enhanced information."""
    # Handle both flat and nested JSON structures
    if 'basicInformation' in recipe:
        # Nested structure
        title = recipe['basicInformation'].get('title', 'Unknown')
        subtitle = recipe['basicInformation'].get('subtitle', '')
        cuisine = recipe['basicInformation'].get('cuisine', ['Unknown'])
        servings = recipe['basicInformation'].get('servings', 'Unknown')
        
        prep_time = recipe.get('detailedRecipeData', {}).get('preparationTimeMin', 0)
        cook_time = recipe.get('detailedRecipeData', {}).get('cookingTimeMin', 0)
        ingredients = recipe.get('detailedRecipeData', {}).get('ingredients', [])
    else:
        # Flat structure
        title = recipe.get('title', 'Unknown')
        subtitle = recipe.get('subtitle', '')
        cuisine = recipe.get('cuisine', 'Unknown')
        servings = recipe.get('servings', 'Unknown')
        prep_time = recipe.get('preparationTimeMin', 0)
        cook_time = recipe.get('cookingTimeMin', 0)
        ingredients = recipe.get('ingredients', [])
    
    print(f"\n📖 Recipe: {title}")
    print(f"📝 {subtitle}")
    print(f"🌍 Cuisine: {cuisine[0] if isinstance(cuisine, list) else cuisine}")
    print(f"⏱️  Prep: {prep_time} min | Cook: {cook_time} min")
    print(f"👥 Servings: {servings}")
    
    # Show enhanced features if available
    if result:
        validation_mode = result.get('validation_mode', 'strict')
        print(f"🎯 Validation Mode: {validation_mode.upper()}")
        
        if result.get('suggested_cuisine'):
            print(f"💡 Suggested Cuisine: {result['suggested_cuisine']}")
        if result.get('fusion_type'):
            print(f"🔄 Fusion Type: {result['fusion_type']}")
    
    if ingredients:
        print(f"\n🛒 Ingredients ({len(ingredients)}):")
        for ing in ingredients[:5]:  # Show first 5 ingredients
            print(f"  • {ing.get('text', 'Unknown ingredient')}")
        if len(ingredients) > 5:
            print(f"  ... and {len(ingredients) - 5} more")
    
    # Show allergen information if available
    allergies = recipe.get('allergies', [])
    if allergies:
        print(f"\n🚫 Allergen Information:")
        print(f"  Free from: {', '.join(allergies)}")
    
    allergen_warnings = recipe.get('allergenWarnings', [])
    if allergen_warnings:
        print(f"  ⚠️ Warnings: {', '.join(allergen_warnings)}")

def display_enhanced_recipe_details(recipe: Dict):
    """Display full recipe details with enhanced allergen and nutrition information."""
    print(f"\n{'='*60}")
    print(f"📖 {recipe.get('title', 'Unknown Recipe')}")
    print(f"📝 {recipe.get('subtitle', '')}")
    print(f"{'='*60}")
    
    print(f"🌍 Cuisine: {recipe.get('cuisine', 'Unknown')}")
    print(f"🍽️ Meal Type: {recipe.get('mealType', 'Unknown')}")
    print(f"👥 Servings: {recipe.get('servings', 'Unknown')}")
    print(f"⏱️ Prep Time: {recipe.get('preparationTimeMin', 0)} min")
    print(f"🔥 Cook Time: {recipe.get('cookingTimeMin', 0)} min")
    
    # Ingredients
    ingredients = recipe.get('ingredients', [])
    if ingredients:
        print(f"\n🛒 Ingredients:")
        for ing in ingredients:
            print(f"  • {ing.get('text', 'Unknown ingredient')}")
    
    # Enhanced allergen information
    allergies = recipe.get('allergies', [])
    if allergies:
        print(f"\n🚫 Allergen Information:")
        print(f"  Free from: {', '.join(allergies)}")
    
    food_intolerances = recipe.get('foodIntolerances', [])
    if food_intolerances:
        print(f"  Intolerance-free: {', '.join(food_intolerances)}")
    
    allergen_warnings = recipe.get('allergenWarnings', [])
    if allergen_warnings:
        print(f"  ⚠️ Cross-contamination warnings:")
        for warning in allergen_warnings:
            print(f"    - {warning}")
    
    # Enhanced nutrition information
    nutrition_labels = recipe.get('nutritionLabels', [])
    if nutrition_labels:
        print(f"\n🏷️ Nutrition Labels:")
        print(f"  {', '.join(nutrition_labels)}")
    
    nutrients = recipe.get('nutrients', [])
    if nutrients:
        print(f"\n🔬 Nutritional Information (per serving):")
        for nutrient in nutrients[:8]:  # Show first 8 nutrients
            name = nutrient.get('name', 'Unknown')
            label = nutrient.get('label', 'Unknown')
            quantity = nutrient.get('quantity', 0)
            unit = nutrient.get('unit', '')
            print(f"  {label}: {quantity} {unit}")
        if len(nutrients) > 8:
            print(f"  ... and {len(nutrients) - 8} more nutrients")
    
    # Preparation
    prep = recipe.get('preparationDesc', '')
    if prep:
        print(f"\n👨‍🍳 Preparation:")
        print(f"  {prep[:300]}{'...' if len(prep) > 300 else ''}")
    
    # Additional information
    other_info = recipe.get('otherInfo', '')
    if other_info:
        print(f"\n💡 Additional Information:")
        print(f"  {other_info[:200]}{'...' if len(other_info) > 200 else ''}")

def show_help():
    """Show enhanced help information."""
    print("""
🍳 Enhanced AI Recipe Generator - Help
=====================================
🛡️ Now with Advanced Allergen Safety & Composite Nutrition!

Available commands:

1. Generate Recipe:
   python main.py [sample_name]
   python main.py                    # Interactive mode with validation modes
   python main.py italian_pasta      # Use predefined sample (strict mode)
   python main.py fusion_korean_italian  # Test fusion mode
   python main.py flexible_ingredients    # Test flexible mode
   python main.py allergen_test      # Test allergen analysis

2. Enhanced Validate Ingredients:
   python main.py validate
   python main.py validate ITALIAN chicken,tomatoes,basil strict
   python main.py validate ITALIAN kimchi,pasta,gochujang fusion

3. Manage Recipes:
   python main.py list_recipes       # List all saved recipes with enhanced info
   python main.py show_recipe <number> # Show specific recipe with allergen details

4. System Information:
   python main.py system_info        # Show enhanced system capabilities

5. Testing:
   python main.py test_validation    # Test enhanced validation system
   python main.py train <iterations> <filename>
   python main.py test <iterations> <eval_llm>
   python main.py replay <task_id>

6. Help:
   python main.py help

Enhanced sample recipes available:
- italian_pasta (strict mode)
- indian_curry (strict mode)
- mexican_tacos (strict mode)
- mediterranean_salad (strict mode)
- fusion_korean_italian (fusion mode example)
- flexible_ingredients (flexible mode example)
- bad_combination (validation failure test)
- allergen_test (allergen analysis test)

🎯 Validation Modes:
- STRICT: Traditional cuisine authenticity
- FLEXIBLE: Best-fit cuisine selection (AI suggests best cuisine)
- FUSION: Creative cross-cuisine combinations

🛡️ Enhanced Features:
- Advanced allergen detection (FDA + EU standards)
- Hidden allergen source identification
- Cross-contamination risk assessment
- Precautionary labeling generation
- Composite nutrition database approach
- Multi-database cross-validation
""")

# ================== ENHANCED MAIN ENTRY POINT ==================

if __name__ == "__main__":
    if len(sys.argv) == 1:
        # No arguments - run interactive mode
        run()
    else:
        command = sys.argv[1].lower()
        
        if command == "help":
            show_help()
        elif command == "validate":
            validate()
        elif command == "test_validation":
            test_validation()
        elif command == "list_recipes":
            list_recipes()
        elif command == "show_recipe":
            show_recipe()
        elif command == "system_info":
            show_system_info()
        elif command == "train":
            train()
        elif command == "test":
            test()
        elif command == "replay":
            replay()
        elif command in SAMPLE_RECIPES:
            # Run with specific sample
            run()
        else:
            print(f"❌ Unknown command: {command}")
            print("Use 'python main.py help' for available commands.")