"""
================================================================================
NUTRIWELL KITCHEN - CREWAI ORCHESTRATION MODULE
================================================================================

This is the core orchestration module that manages:
1. Data loading (CSV nutrients, Ingredients directory)
2. CrewAI agent setup and configuration
3. Recipe generation workflow
4. Ingredient validation
5. Nutrition data aggregation
6. Recipe parsing and formatting

The module uses CrewAI framework to coordinate multiple AI agents that work
together to generate complete recipes. The workflow is:

1. CSVDataManager: Loads and manages ingredient/nutrition data
2. RecipeAppCrew: Orchestrates the AI agents and recipe generation
3. Multiple AI Agents: Work sequentially to create recipes

Key Classes:
- CSVDataManager: Handles all data loading and ingredient validation
- RecipeAppCrew: Main crew orchestrator using CrewAI framework

================================================================================
"""

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai_tools import SerperDevTool
from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any
import json
import pandas as pd
from pathlib import Path
import datetime
import os
from token_tracker import start_phase_tracking, log_phase_complete

# ============================================================================
# CSV DATA MANAGER CLASS
# ============================================================================
# This class handles all data loading and management:
# - Loads nutrients CSV (nw_nutrients.csv)
# - Loads ingredients from JSON files in Ingredients directory
# - Provides ingredient validation and fuzzy matching
# - Aggregates nutrition data from ingredients
# - Manages allergen information
# ============================================================================

class CSVDataManager:
    """
    Manages loading and accessing CSV nutrition data with enhanced allergen handling.
    
    This class is responsible for:
    1. Loading nutrients database from CSV
    2. Loading ingredients from JSON files in Ingredients directory
    3. Providing ingredient lookup and validation
    4. Aggregating nutrition data from ingredients
    5. Managing allergen labels and information
    
    The ingredients directory is only used in STRICT validation mode.
    For FLEXIBLE and FUSION modes, ingredients are generated dynamically.
    """
    
    def __init__(self):
        """
        Initialize the CSVDataManager.
        
        Sets up paths and data structures, then loads:
        1. Nutrients CSV file
        2. Ingredients from JSON files in Ingredients directory
        """
        # Path to data directory (contains nw_nutrients.csv)
        self.data_path = Path(__file__).parent / "data"
        
        # Nutrients DataFrame (loaded from CSV)
        self.nutrients_df = None
        
        # ====================================================================
        # INGREDIENT DATA STRUCTURES
        # ====================================================================
        # These store ingredients loaded from JSON files in Ingredients directory
        self.ingredients_list = []  # List of all ingredient dictionaries
        self.ingredients_lookup = {}  # Case-insensitive lookup: lowercase_name -> ingredient_dict
        self.ingredients_names_set = set()  # Set of all ingredient names for quick validation
        self._ingredients_loaded = False  # Flag to prevent multiple loads
        
        # Load data on initialization
        self.load_csv_data()  # Load nutrients CSV
        self.load_ingredients()  # Load ingredients from directory
    
    def load_csv_data(self):
        """
        Load nutrition CSV data.
        
        Loads the nw_nutrients.csv file which contains approved nutrient codes
        (like NW-EN-301, NW-PROT-01, etc.) and their descriptions.
        
        This CSV is used to validate and format nutrition data in recipes.
        If the CSV is not found, the system will use dynamic generation.
        """
        try:
            # Load nutrients CSV (required)
            nutrients_file = self.data_path / "nw_nutrients.csv"
            if nutrients_file.exists():
                self.nutrients_df = pd.read_csv(nutrients_file)
                print(f"✅ Loaded {len(self.nutrients_df)} nutrients from CSV")
            else:
                print(f"⚠️ Nutrients CSV not found at: {nutrients_file}")
                print("🤖 AI will generate nutrients dynamically using composite database approach")
                
        except Exception as e:
            print(f"❌ Error loading CSV data: {e}")
    
    def get_allowed_nutrients(self) -> List[Dict[str, str]]:
        """Get list of allowed nutrients with their codes and descriptions"""
        if self.nutrients_df is None:
            return []
        
        nutrients = []
        for _, row in self.nutrients_df.iterrows():
            # Assuming CSV has columns like: nutrient_code, description
            code = str(row.iloc[0])  # First column (e.g., NW-EN-301)
            description = str(row.iloc[1])  # Second column
            nutrients.append({
                "code": code,
                "description": description
            })
        return nutrients
    
    def is_valid_nutrient(self, nutrient_code: str) -> bool:
        """Check if nutrient code is valid"""
        if self.nutrients_df is None:
            return True  # Allow all if CSV not loaded - AI will handle dynamically
        
        return nutrient_code in self.nutrients_df.iloc[:, 0].values
    
    def get_sample_nutrients_for_ai(self) -> str:
        """Get sample nutrients for AI agents to use as examples with composite database approach"""
        if self.nutrients_df is None:
            return """=-0   
            Sample NW- nutrient codes (AI should generate similar codes using composite database approach):
            - NW-EN-301: Energy (Composite Database)
            - NW-PROT-01: Protein
            - NW-CARB-01: Total Carbohydrates
            - NW-FAT-01: Total Fat
            - NW-FIBER-01: Dietary Fiber
            - NW-SUGAR-01: Total Sugars
            - NW-SODIUM-01: Sodium
            - NW-VITA-01: Vitamin A
            - NW-VITC-01: Vitamin C
            - NW-CALC-01: Calcium
            - NW-IRON-01: Iron
            
            If CSV is not available, generate similar NW-prefixed codes with descriptive labels
            using composite database approach (FoodData Central + CIQUAL + NUTTAB + Generic databases).
            """
        
        # Get first 10 nutrients as examples
        sample_nutrients = self.get_allowed_nutrients()
        examples = []
        for nutrient in sample_nutrients:
            examples.append(f"- {nutrient['code']}: {nutrient['description']}")
        
        return f"""
        Available NW- nutrient codes (use ONLY these):
        {chr(10).join(examples)}
        {'... and more from the approved CSV list' if len(self.get_allowed_nutrients()) > 10 else ''}
        """
    
    # ==================== NEW: INGREDIENT LOADING AND VALIDATION ====================
    
    def _normalize_ingredient_name(self, name: str) -> str:
        """Normalize ingredient name for better matching"""
        # Convert to lowercase and strip
        normalized = name.lower().strip()
        
        # Normalize spaces (multiple spaces to single space)
        import re
        normalized = re.sub(r'\s+', ' ', normalized)
        
        # Normalize dashes (em dash, en dash, hyphen to simple hyphen)
        normalized = normalized.replace('–', '-').replace('—', '-')
        
        # Remove parentheses content (e.g., "Batat (Sweet potato)" -> "Batat")
        # But keep it for now as it might be useful
        # normalized = re.sub(r'\s*\([^)]*\)\s*', ' ', normalized)
        
        # Remove extra spaces again after normalization
        normalized = re.sub(r'\s+', ' ', normalized).strip()
        
        return normalized
    
    def load_ingredients(self):
        """
        Load all ingredients from Ingredients directory.
        
        This function:
        1. Finds all JSON files in airecipedata/Ingredients/
        2. Loads ingredients from each JSON file
        3. Creates lookup dictionaries for fast searching
        4. Builds a set of ingredient names for validation
        
        Ingredients are only loaded once (cached) to improve performance.
        Each ingredient has:
        - name: Ingredient name
        - nutritionValue: Array of nutrition data with NW- codes
        - allergen_label: Array of allergen labels
        
        This is a PRIORITY FEATURE for STRICT validation mode.
        """
        # Prevent multiple loads (cache the data)
        if self._ingredients_loaded:
            return
        
        try:
            # Find ingredients directory (relative to project root)
            project_root = Path(__file__).parent.parent.parent
            ingredients_dir = project_root / "airecipedata" / "Ingredients"
            
            if not ingredients_dir.exists():
                print(f"⚠️ Ingredients directory not found at: {ingredients_dir}")
                print("🤖 Ingredient validation will be disabled")
                return
            
            # Get all JSON files in Ingredients directory
            json_files = list(ingredients_dir.glob("*.json"))
            
            if not json_files:
                print(f"⚠️ No JSON files found in: {ingredients_dir}")
                print("🤖 Ingredient validation will be disabled")
                return
            
            print(f"📦 Loading ingredients from {len(json_files)} files...")
            
            # Load all ingredients from all files
            all_ingredients = []
            for json_file in json_files:
                try:
                    with open(json_file, 'r', encoding='utf-8') as f:
                        ingredients = json.load(f)
                        if isinstance(ingredients, list):
                            all_ingredients.extend(ingredients)
                            print(f"  ✅ Loaded {len(ingredients)} ingredients from {json_file.name}")
                        else:
                            print(f"  ⚠️ Skipped {json_file.name} - not a list")
                except Exception as e:
                    print(f"  ❌ Error loading {json_file.name}: {e}")
            
            # Store ingredients and create lookup
            self.ingredients_list = all_ingredients
            
            # Create case-insensitive lookup dictionary with normalized keys
            for ingredient in all_ingredients:
                if 'name' in ingredient:
                    name_lower = ingredient['name'].lower().strip()
                    # Store with original lowercase key
                    if name_lower not in self.ingredients_lookup:
                        self.ingredients_lookup[name_lower] = ingredient
                    # Also store with normalized key for faster lookup
                    name_normalized = self._normalize_ingredient_name(ingredient['name'])
                    if name_normalized not in self.ingredients_lookup:
                        self.ingredients_lookup[name_normalized] = ingredient
                    self.ingredients_names_set.add(name_lower)
                    self.ingredients_names_set.add(name_normalized)
            
            print(f"✅ Loaded {len(self.ingredients_list)} total ingredients")
            print(f"✅ Created lookup for {len(self.ingredients_lookup)} unique ingredient names")
            self._ingredients_loaded = True  # Mark as loaded
            
        except Exception as e:
            print(f"❌ Error loading ingredients: {e}")
            print("🤖 Ingredient validation will be disabled")
            self._ingredients_loaded = True  # Mark as loaded even on error to prevent retry loops
    
    def find_ingredient(self, ingredient_name: str) -> Optional[Dict]:
        """
        Find ingredient by name using case-insensitive fuzzy matching.
        
        This function uses multiple strategies to find ingredients:
        1. Exact match (normalized)
        2. Contains match (ingredient name contains search term or vice versa)
        3. Word-based matching (any significant word matches)
        4. Partial word matching (50% word match threshold)
        
        The matching is very lenient to allow for variations in naming
        (e.g., "green beans" matches "Canned green beans", "Fresh green beans", etc.)
        
        Args:
            ingredient_name: The ingredient name to search for
            
        Returns:
            dict or None: The ingredient dictionary if found, None otherwise
        """
        if not self.ingredients_lookup:
            return None
        
        # Normalize the search term
        search_normalized = self._normalize_ingredient_name(ingredient_name)
        
        # Strategy 1: Exact match (normalized)
        if search_normalized in self.ingredients_lookup:
            return self.ingredients_lookup[search_normalized]
        
        # Strategy 2: Try exact match with original (case-insensitive)
        name_lower = ingredient_name.lower().strip()
        if name_lower in self.ingredients_lookup:
            return self.ingredients_lookup[name_lower]
        
        # Strategy 3: Normalize all stored names and try exact match
        for stored_name, ingredient in self.ingredients_lookup.items():
            stored_normalized = self._normalize_ingredient_name(stored_name)
            if search_normalized == stored_normalized:
                return ingredient
        
        # Strategy 4: Partial matching (contains) - normalized - VERY LENIENT
        for stored_name, ingredient in self.ingredients_lookup.items():
            stored_normalized = self._normalize_ingredient_name(stored_name)
            # Check if search term is in stored name or vice versa
            if search_normalized in stored_normalized or stored_normalized in search_normalized:
                return ingredient
            
            # Also check if any significant word from search is in stored name
            search_words = search_normalized.split()
            for word in search_words:
                if len(word) > 3 and word in stored_normalized:  # Only words longer than 3 chars
                    return ingredient
        
        # Strategy 5: Word-based matching (normalized) - VERY LENIENT
        search_words = set(search_normalized.split())
        # Remove common words that don't affect matching
        common_words = {'canned', 'fresh', 'frozen', 'dried', 'raw', 'cooked', 'boiled', 'steamed', 'with', 'and', 'or', 'the', 'a', 'an'}
        search_words = search_words - common_words
        
        for stored_name, ingredient in self.ingredients_lookup.items():
            stored_normalized = self._normalize_ingredient_name(stored_name)
            stored_words = set(stored_normalized.split())
            stored_words = stored_words - common_words
            
            # If all significant search words are in stored name, it's a match
            if search_words and stored_words:
                matching_words = search_words & stored_words
                
                # VERY LENIENT: Match if at least 50% of search words match (was 80%)
                if len(search_words) > 0 and len(matching_words) >= max(1, len(search_words) * 0.5):
                    return ingredient
                
                # Or if stored name contains all search words
                if search_words.issubset(stored_words):
                    return ingredient
                
                # Or if any significant word matches (for single-word searches)
                if len(search_words) == 1 and len(matching_words) == 1:
                    return ingredient
                
                # Or if most stored words contain search words (reverse match)
                if len(stored_words) > 0 and len(matching_words) >= max(1, len(stored_words) * 0.5):
                    return ingredient
        
        # Strategy 6: Handle parentheses - try name without parentheses first, then content
        # e.g., "Batat (Sweet potato)" -> try "Batat" first, then "Sweet potato"
        import re
        paren_match = re.search(r'\(([^)]+)\)', ingredient_name)
        if paren_match:
            # First try the name without parentheses (e.g., "Batat")
            name_without_paren = re.sub(r'\s*\([^)]*\)\s*', ' ', ingredient_name).strip()
            if name_without_paren != ingredient_name:
                result = self.find_ingredient(name_without_paren)
                if result:
                    return result
            # Then try the content in parentheses (e.g., "Sweet potato")
            paren_content = paren_match.group(1).strip()
            result = self.find_ingredient(paren_content)
            if result:
                return result
        
        return None
    
    def validate_ingredients(self, ingredient_list: List[str]) -> Dict:
        """Validate list of ingredients against approved Ingredients directory - PRIORITY FEATURE with VERY LENIENT matching"""
        if not self.ingredients_lookup:
            return {
                "all_valid": True,
                "valid_ingredients": ingredient_list,
                "invalid_ingredients": [],
                "matched_ingredients": [],
                "message": "Ingredient validation disabled - ingredients directory not loaded"
            }
        
        valid_ingredients = []
        invalid_ingredients = []
        matched_ingredients = []
        
        for ingredient_name in ingredient_list:
            matched = self.find_ingredient(ingredient_name)
            if matched:
                valid_ingredients.append(ingredient_name)
                matched_ingredients.append(matched)
            else:
                # Try even more lenient matching - check if ANY word matches
                search_words = set(self._normalize_ingredient_name(ingredient_name).split())
                # Remove very common words
                search_words = search_words - {'canned', 'fresh', 'frozen', 'dried', 'raw', 'cooked', 'boiled', 'steamed', 'with', 'and', 'or', 'the', 'a', 'an', 'mix', 'powder', 'sauce'}
                
                # Try to find by any significant word
                found_by_word = False
                for stored_name, ingredient in self.ingredients_lookup.items():
                    stored_normalized = self._normalize_ingredient_name(stored_name)
                    stored_words = set(stored_normalized.split())
                    # If any significant word matches, consider it valid
                    if search_words & stored_words:
                        valid_ingredients.append(ingredient_name)
                        matched_ingredients.append(ingredient)
                        found_by_word = True
                        break
                
                if not found_by_word:
                    invalid_ingredients.append(ingredient_name)
        
        # Be VERY lenient - only mark as invalid if truly no match found
        # If we found matches (even partial), consider it valid
        return {
            "all_valid": len(invalid_ingredients) == 0,
            "valid_ingredients": valid_ingredients,
            "invalid_ingredients": invalid_ingredients,
            "matched_ingredients": matched_ingredients,
            "message": f"Found {len(valid_ingredients)}/{len(ingredient_list)} valid ingredients (lenient matching)" if invalid_ingredients else "All ingredients valid"
        }
    
    def get_ingredient_nutrition(self, ingredient_name: str) -> Optional[List[Dict]]:
        """Get nutrition data for an ingredient - PRIORITY FEATURE"""
        ingredient = self.find_ingredient(ingredient_name)
        if ingredient and 'nutritionValue' in ingredient:
            return ingredient['nutritionValue']
        return None
    
    def get_ingredient_exact_name(self, ingredient_name: str) -> Optional[str]:
        """Get the exact ingredient name from directory - PRIORITY FEATURE"""
        ingredient = self.find_ingredient(ingredient_name)
        if ingredient and 'name' in ingredient:
            return ingredient['name']
        return None
    
    def aggregate_nutrition_from_ingredients(self, recipe_ingredients: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Aggregate nutrition data from all ingredients in recipe.
        Returns nutrients in RecipeExample.json format:
        {
            "name": "Fatty Acids (Total Monounsaturated - MUFA)",
            "quantity": 55.312442499999996,
            "label": "NW-FATS-103",
            "unit": "g"
        }
        """
        if not recipe_ingredients:
            return []
        
        # Dictionary to aggregate nutrients by label
        nutrient_aggregate = {}
        
        for ing in recipe_ingredients:
            # Get ingredient name from food field
            food_name = ing.get('food', '').strip()
            if not food_name:
                continue
            
            # Find ingredient in directory
            ingredient_data = self.find_ingredient(food_name)
            if not ingredient_data or 'nutritionValue' not in ingredient_data:
                continue
            
            # Get weight/quantity of ingredient (default to 100g if not specified)
            weight = float(ing.get('weight', 100.0))
            multiplier = weight / 100.0  # Convert to per 100g basis
            
            # Aggregate nutrition values
            for nutrient in ingredient_data['nutritionValue']:
                label = nutrient.get('label', '')
                if not label:
                    continue
                
                # Get nutrient details
                name = nutrient.get('name', '')
                value_str = nutrient.get('value', '0')
                unit = nutrient.get('unit', '').upper()
                
                try:
                    value = float(value_str) * multiplier
                except (ValueError, TypeError):
                    continue
                
                # Normalize unit to lowercase (except for special cases)
                unit_lower = unit.lower()
                if unit_lower == 'kcal':
                    unit_lower = 'kcal'
                elif unit_lower == 'ug':
                    unit_lower = 'µg'
                
                # Aggregate by label (NW- code)
                # Format: name = full descriptive name, label = NW- code (matching RecipeExample.json)
                if label in nutrient_aggregate:
                    nutrient_aggregate[label]['quantity'] += value
                else:
                    nutrient_aggregate[label] = {
                        'name': name,  # Full descriptive name (e.g., "Energy (Atwater Specific Factors)")
                        'quantity': value,
                        'label': label,  # NW- code (e.g., "NW-EN-302")
                        'unit': unit_lower
                    }
        
        # Convert to list and sort by label
        nutrients_list = list(nutrient_aggregate.values())
        nutrients_list.sort(key=lambda x: x['label'])
        
        return nutrients_list
    
    def get_ingredient_allergen_labels(self, ingredient_name: str) -> Optional[List[str]]:
        """Get allergen labels for an ingredient - PRIORITY FEATURE"""
        ingredient = self.find_ingredient(ingredient_name)
        if ingredient and 'allergen_label' in ingredient:
            return ingredient['allergen_label']
        return None
    
    def get_ingredient_nutrients_labels(self, ingredient_name: str) -> Optional[List[str]]:
        """Get nutrients_label for an ingredient - PRIORITY FEATURE"""
        ingredient = self.find_ingredient(ingredient_name)
        if ingredient and 'nutrients_label' in ingredient:
            return ingredient['nutrients_label']
        return None
    
    def get_available_ingredients_sample(self, limit: int = 50) -> List[str]:
        """Get sample of available ingredient names for agent context - PRIORITY FEATURE"""
        if not self.ingredients_list:
            return []
        
        # Return sample of ingredient names
        sample = [ing['name'] for ing in self.ingredients_list[:limit] if 'name' in ing]
        return sample
    
    def find_similar_ingredients(self, ingredient_name: str, limit: int = 5) -> List[Dict]:
        """Find similar ingredients using fuzzy matching - PRIORITY FEATURE"""
        if not self.ingredients_list:
            return []
        
        name_lower = ingredient_name.lower().strip()
        name_words = set(name_lower.split())
        
        # Score ingredients by similarity
        scored = []
        for ing in self.ingredients_list:
            if 'name' not in ing:
                continue
            
            ing_name_lower = ing['name'].lower().strip()
            ing_words = set(ing_name_lower.split())
            
            # Calculate similarity score
            score = 0
            
            # Exact match
            if name_lower == ing_name_lower:
                score = 100
            # Contains match
            elif name_lower in ing_name_lower or ing_name_lower in name_lower:
                score = 80
            # Word overlap
            elif name_words & ing_words:  # Intersection
                common_words = len(name_words & ing_words)
                total_words = len(name_words | ing_words)
                score = int((common_words / total_words) * 60) if total_words > 0 else 0
            
            if score > 0:
                scored.append((score, ing))
        
        # Sort by score (descending) and return top matches
        scored.sort(key=lambda x: x[0], reverse=True)
        return [ing for _, ing in scored[:limit]]

# -------------------- Enhanced Pydantic Models --------------------

class ValidationResult(BaseModel):
    is_valid: bool
    validation_message: str
    proceed_to_generation: bool
    suggested_cuisine: Optional[str] = None
    fusion_type: Optional[str] = None

class RecipeOutput(BaseModel):
    title: str
    subtitle: str
    titleImage: str = Field(default="placeholder_main_image.jpg")  # NEW: Single main image
    additionalImages: List[str] = Field(default_factory=list)  # NEW: Additional images array
    urls: List[str] = Field(default_factory=list)
    author: str = Field(default="InnovaLIving")  # UPDATED: Changed to InnovaLIving
    source: str = Field(default="NutriWell Kitchen")  # UPDATED: New default source
    access: str = Field(default="PUBLIC")  # UPDATED: Changed to PUBLIC
    servings: str
    mealType: str
    dishType: str
    cuisine: str
    cookingMethod: List[str]
    ingredients: List[Dict[str, Any]]
    preparationDesc: str
    preparationLink: str = Field(default="")
    preparationTimeMin: str
    cookingTimeMin: str
    otherInfo: str = Field(default="")  # NEW: Additional recipe information
    nutritionLabels: List[str] = Field(default_factory=list)  # NEW: Dietary labels
    allergies: List[str]
    foodIntolerances: List[str]
    allergenWarnings: List[str] = Field(default_factory=list)  # NEW: Cross-contamination warnings
    nutrients: List[Dict[str, Any]]

# -------------------- Crew Setup --------------------

# ============================================================================
# RECIPE APP CREW CLASS
# ============================================================================
# This is the main orchestrator class that uses CrewAI framework to coordinate
# multiple AI agents for recipe generation. It:
# 1. Sets up 5 AI agents (validator, generator, QA, nutritionist, formatter)
# 2. Defines tasks for each agent
# 3. Orchestrates the sequential workflow
# 4. Handles validation and recipe generation
# 5. Parses and formats recipe results
# ============================================================================

@CrewBase
class RecipeAppCrew:
    """
    Recipe Generation Crew using CrewAI agents with enhanced allergen safety.
    
    This class orchestrates the entire recipe generation process using CrewAI
    framework. It coordinates 5 AI agents that work sequentially:
    
    1. Ingredient Validator: Validates ingredient combinations
    2. Recipe Generator: Creates recipe content
    3. Quality Assurance: Reviews recipe quality
    4. Nutritionist: Adds nutrition and allergen data
    5. Recipe Formatter: Formats final JSON output
    
    The crew supports 3 validation modes:
    - STRICT: Uses ingredients from directory, validates cuisine authenticity
    - FLEXIBLE: AI picks best cuisine, dynamic ingredient generation
    - FUSION: Creative cross-cuisine combinations, dynamic generation
    """
    
    agents_config = 'config/agents.yaml'
    tasks_config = 'config/tasks.yaml'

    def __init__(self, user_inputs: Dict = None):
        self.user_inputs = user_inputs or {}
        self.knowledge_path = Path("knowledge")
        self.recipes_path = self.knowledge_path / "recipes"
        self.recipes_path.mkdir(parents=True, exist_ok=True)
        
        # Initialize CSV data manager (only once, lazy load ingredients)
        self.csv_manager = CSVDataManager()
        # Don't load ingredients here - load them lazily when needed
        # This prevents multiple loads when crew is created multiple times
        
        # Prepare CSV/AI context for agents (default to strict mode)
        self.csv_context = self._prepare_csv_context('strict')

    def _prepare_csv_context(self, validation_mode: str = 'strict') -> str:
        """Prepare CSV data context for agents with enhanced allergen and nutrition information"""
        context_parts = []
        
        # Add enhanced nutrition context with composite database approach
        if self.csv_manager.nutrients_df is not None:
            allowed_nutrients = self.csv_manager.get_allowed_nutrients()
            context_parts.append("**REQUIRED: CSV-CONSTRAINED NUTRIENTS**")
            context_parts.append("You MUST ONLY use nutrients from this approved CSV list:")
            
            # Show first 10 nutrients as examples, then indicate more available
            sample_nutrients = allowed_nutrients[:10]
            for nutrient in sample_nutrients:
                context_parts.append(f"- {nutrient['code']}: {nutrient['description']}")
            
            if len(allowed_nutrients) > 10:
                context_parts.append(f"... and {len(allowed_nutrients) - 10} more approved nutrients")
            
            context_parts.append("**CRITICAL:** Only use nutrient codes that start with 'NW-' from the approved list!")
        else:
            # CSV not available - instruct AI to generate appropriate codes using composite database
            context_parts.append("**NUTRIENTS CSV NOT AVAILABLE - GENERATE USING COMPOSITE DATABASE APPROACH**")
            context_parts.append(self.csv_manager.get_sample_nutrients_for_ai())
            context_parts.append("**IMPORTANT:** Generate NW-prefixed codes with descriptive labels using composite database approach.")
            context_parts.append("**COMPOSITE DATABASE SOURCES:** FoodData Central (primary), CIQUAL, NUTTAB, Generic databases")
        
        # Enhanced allergen safety context
        context_parts.append("\n**ENHANCED ALLERGEN SAFETY SYSTEM**")
        context_parts.append("**MAJOR ALLERGENS (FDA + EU):**")
        context_parts.append("- FDA Major 9: milk, eggs, fish, crustacean shellfish, tree nuts, peanuts, wheat, soybeans, sesame")
        context_parts.append("- EU Additional: celery, mustard, sulphur dioxide, lupin, molluscs")
        
        context_parts.append("\n**HIDDEN ALLERGEN SOURCES:**")
        context_parts.append("- Gluten: wheat flour, barley malt, rye flour, spelt, kamut, bulgur, semolina, modified food starch")
        context_parts.append("- Dairy: casein, whey, lactose, milk powder, butter, cream, yogurt, cheese, ghee")
        context_parts.append("- Soy: soy sauce, tamari, miso, tempeh, tofu, lecithin, hydrolyzed vegetable protein")
        context_parts.append("- Egg: albumin, lysozyme, mayonnaise, lecithin, globulin, ovalbumin")
        context_parts.append("- Tree nuts: almond flour, coconut flour, nut oils, marzipan, nougat, praline")
        
        context_parts.append("\n**CROSS-CONTAMINATION ASSESSMENT:**")
        context_parts.append("- Shared equipment: grinders, mixers, conveyor belts, packaging lines, fryers, ovens")
        context_parts.append("- Shared facilities: manufacturing plants, warehouses, transport vehicles, storage silos")
        context_parts.append("- Ingredient sourcing: bulk suppliers, co-packers, farms with crop rotation")
        
        context_parts.append("\n**ALLERGEN LABELING RULES:**")
        context_parts.append("- Only assign _FREE labels after rigorous ingredient-by-ingredient verification")
        context_parts.append("- Decompose all processed ingredients into base components")
        context_parts.append("- Check for cross-contamination risks in production/preparation")
        context_parts.append("- Document specific allergen-containing ingredients when rejecting labels")
        context_parts.append("- Add 'May contain' warnings for cross-contamination risks")
        context_parts.append("- Block _FREE labels for ingredients with unknown sub-components")

        # ========== PRIORITY: INGREDIENT VALIDATION FROM DIRECTORY (STRICT MODE ONLY) ==========
        # Only enforce strict ingredient validation for STRICT mode
        # For FLEXIBLE and FUSION modes, use old method (dynamic generation)
        validation_mode_lower = validation_mode.lower() if validation_mode else 'strict'
        
        if validation_mode_lower == 'strict':
            # Ensure ingredients are loaded before accessing
            if not self.csv_manager._ingredients_loaded:
                self.csv_manager.load_ingredients()
            
            if self.csv_manager.ingredients_list:
                context_parts.append("\n**🚨 PRIORITY: INGREDIENT VALIDATION - MANDATORY (STRICT MODE ONLY)**")
                context_parts.append("**CRITICAL RULE: ALL INGREDIENTS MUST COME FROM APPROVED INGREDIENTS DIRECTORY**")
                context_parts.append(f"✅ Loaded {len(self.csv_manager.ingredients_list)} approved ingredients from Ingredients directory")
                context_parts.append(f"✅ Available ingredient names: {len(self.csv_manager.ingredients_lookup)} unique ingredients")
                
                # Show sample of available ingredients
                sample_ingredients = self.csv_manager.get_available_ingredients_sample(limit=100)
                if sample_ingredients:
                    context_parts.append("\n**AVAILABLE INGREDIENTS (use EXACT names from directory):**")
                    context_parts.append(f"Total ingredients in directory: {len(self.csv_manager.ingredients_list)}")
                    context_parts.append("\n**CRITICAL: Use EXACT ingredient names from this list in your recipes!**")
                    context_parts.append("**Example:** If user says 'potato', use 'Potato' (exact name from directory)")
                    context_parts.append("**Example:** If user says 'green beans', find and use exact name like 'Green beans' or 'Green beans frozen'")
                    context_parts.append("\n**Sample ingredients (first 100):**")
                    for i, ing in enumerate(sample_ingredients[:100], 1):
                        context_parts.append(f"  {i}. {ing}")
                    if len(self.csv_manager.ingredients_list) > 100:
                        context_parts.append(f"  ... and {len(self.csv_manager.ingredients_list) - 100} more approved ingredients")
                    
                    context_parts.append("\n**IMPORTANT: Ingredient matching is case-insensitive and supports partial matching:**")
                    context_parts.append("- 'chicken' will match 'Chicken with skin'")
                    context_parts.append("- 'amaranth' will match 'Amaranth'")
                    context_parts.append("- 'puree' will match 'Puree – plums and apples'")
                    context_parts.append("- Check the sample list above to find exact ingredient names")
                
                context_parts.append("\n**MANDATORY INGREDIENT RULES (STRICT MODE):**")
                context_parts.append("1. ❌ REJECT any ingredient NOT found in the Ingredients directory")
                context_parts.append("2. ✅ ONLY use ingredients that exist in the approved Ingredients directory")
                context_parts.append("3. ✅ Use ingredient nutrition data from the directory for calculations")
                context_parts.append("4. ✅ Use ingredient allergen labels from the directory")
                context_parts.append("5. ✅ Match ingredient names case-insensitively (e.g., 'chicken' matches 'Chicken with skin')")
                context_parts.append("6. ⚠️ If user provides ingredient not in directory, REJECT and suggest closest match from directory")
                
                context_parts.append("\n**INGREDIENT DATA USAGE:**")
                context_parts.append("- Each ingredient has nutritionValue array with NW- codes")
                context_parts.append("- Each ingredient has allergen_label array for allergen information")
                context_parts.append("- Use this data directly in recipe generation - DO NOT generate nutrition data independently")
            else:
                context_parts.append("\n**⚠️ INGREDIENT VALIDATION DISABLED**")
                context_parts.append("Ingredients directory not loaded - using dynamic generation")
        else:
            # FLEXIBLE or FUSION mode - use old method (dynamic generation)
            context_parts.append("\n**📝 FLEXIBLE/FUSION MODE: DYNAMIC INGREDIENT GENERATION**")
            context_parts.append("**NOTE: In FLEXIBLE and FUSION modes, ingredients can be generated dynamically**")
            context_parts.append("- Validate ingredient combinations for safety and compatibility")
            context_parts.append("- Suggest appropriate ingredients for the selected cuisine")
            context_parts.append("- Generate comprehensive ingredient lists for recipes")
            context_parts.append("- Focus on fresh, whole ingredients when possible for NutriWell Kitchen standards")
            context_parts.append("- Perform comprehensive allergen analysis including hidden sources")
            context_parts.append("- You can use any ingredients that make culinary sense (not restricted to directory)")
        
        return "\n".join(context_parts)

    # -------------------- Enhanced Agents --------------------
    @agent
    def ingredient_validator(self) -> Agent:
        # Get base config and add enhanced CSV context
        # Get validation mode from user inputs to determine context
        validation_mode = self.user_inputs.get('validation_mode', 'strict').lower()
        csv_context = self._prepare_csv_context(validation_mode)
        base_config = self.agents_config['ingredient_validator'].copy()
        base_config['backstory'] = base_config['backstory'] + "\n\n" + csv_context
        
        return Agent(
            config=base_config,
            tools=[SerperDevTool()],
            verbose=True,
            memory=True
        )

    @agent
    def recipe_generator(self) -> Agent:
        # Get base config and add enhanced CSV context
        # Get validation mode from user inputs to determine context
        validation_mode = self.user_inputs.get('validation_mode', 'strict').lower()
        csv_context = self._prepare_csv_context(validation_mode)
        base_config = self.agents_config['recipe_generator'].copy()
        base_config['backstory'] = base_config['backstory'] + "\n\n" + csv_context
        
        return Agent(
            config=base_config,
            tools=[SerperDevTool()],
            verbose=True,
            memory=True
        )

    @agent
    def recipe_quality_assurance(self) -> Agent:
        # Get base config and add allergen checking context
        base_config = self.agents_config['recipe_quality_assurance'].copy()
        allergen_qa_context = f"""
        
**ENHANCED QUALITY ASSURANCE WITH ALLERGEN VERIFICATION:**
{self.csv_context}

**ALLERGEN QUALITY CHECKS:**
- Verify all _FREE labels are accurate based on complete ingredient analysis
- Check for hidden allergen sources in processed ingredients
- Ensure cross-contamination warnings are appropriate
- Validate that ambiguous ingredients are properly flagged
"""
        base_config['backstory'] = base_config['backstory'] + allergen_qa_context
        
        return Agent(
            config=base_config,
            tools=[SerperDevTool()],
            verbose=True,
            memory=True
        )

    @agent
    def nutritionist(self) -> Agent:
        # Get base config and add enhanced nutrient and allergen constraints
        base_config = self.agents_config['nutritionist'].copy()
        
        # Add specific nutrient and allergen constraints
        nutrient_context = f"""
        
**ENHANCED NUTRITIONIST CONSTRAINTS:**
{self.csv_context}

**COMPOSITE DATABASE NUTRITION ANALYSIS:**
- Primary: FoodData Central (USDA's current system)
- Secondary: CIQUAL (French), NUTTAB (Australian), Generic databases
- Method: Composite database approach with weighted averages
- Calculate realistic nutrition values using multiple database cross-validation

**ADVANCED ALLERGEN SAFETY ANALYSIS:**
- Perform comprehensive allergen detection including hidden sources
- Assess cross-contamination risks from shared equipment and facilities
- Generate specific error messages for rejected _FREE labels
- Add precautionary labeling when risks identified
- Block _FREE labels for ambiguous ingredients with warnings

**NUTRITION ANALYSIS RULES:**
{self.csv_manager.get_sample_nutrients_for_ai()}

**IMPORTANT FORMATTING:**
- Use exact format: {{"name": "NW-CODE", "label": "Description (Composite Database)", "quantity": number, "unit": "unit"}}
- Calculate realistic nutrition values using composite database approach
- Include key macronutrients: energy, protein, carbohydrates, fats
- Add relevant micronutrients based on ingredients
- Cross-validate with multiple nutrition databases for accuracy
"""
        
        base_config['backstory'] = base_config['backstory'] + nutrient_context
        
        return Agent(
            config=base_config,
            tools=[SerperDevTool()],
            verbose=True,
            memory=True
        )

    @agent
    def recipe_formatter(self) -> Agent:
        # Get base config and add updated schema requirements with enhanced allergen fields
        base_config = self.agents_config['recipe_formatter'].copy()
        
        schema_context = f"""
        
**ENHANCED JSON SCHEMA REQUIREMENTS:**
        
**NEW FIELDS TO INCLUDE:**
- titleImage: "placeholder_main_image.jpg" (single main image placeholder)
- additionalImages: ["placeholder_image2.jpg", "placeholder_image3.jpg"] (array of image placeholders)
- otherInfo: "Additional recipe information, tips, storage instructions, allergen warnings"
- nutritionLabels: ["GLUTEN_FREE", "DAIRY_FREE", "HIGH_PROTEIN"] (dietary labels array)
- allergenWarnings: ["May contain traces of nuts", "Processed in facility that also handles wheat"] (NEW: cross-contamination warnings)

**UPDATED DEFAULTS:**
- author: "Jamie GPT" (NEVER "AI Chef Assistant")
- source: "NutriWell Kitchen" (NEVER "CrewAI Recipe Generator")

**IMAGE HANDLING:**
- Use descriptive placeholder names (e.g., "mediterranean_lamb_bowl_main.jpg")
- titleImage is a single string, additionalImages is an array
- Generate 2-4 additional image placeholders with descriptive names

**ENHANCED ALLERGEN FORMAT:**
- allergies: Use _FREE suffix format only when verified: ["GLUTEN_FREE", "MILK_DAIRY_FREE", "EGG_FREE"]
- foodIntolerances: Same verification standards: ["LACTOSE_FREE", "FRUCTOSE_FREE"]
- allergenWarnings: Include all cross-contamination and precautionary statements
- otherInfo: Include detailed allergen warnings and ambiguity statements

**NUTRITION FIELD FORMAT (COMPOSITE DATABASE):**
{self.csv_manager.get_sample_nutrients_for_ai()}

**CRITICAL ALLERGEN VALIDATION:**
- Only include _FREE labels that have been verified by nutritionist
- Include cross-contamination warnings from allergen analysis
- Add ambiguity warnings for incomplete ingredient disclosure
- Cross-check all allergen labels against ingredient analysis

{self.csv_context}
"""
        
        base_config['backstory'] = base_config['backstory'] + schema_context
        
        return Agent(
            config=base_config,
            tools=[],
            verbose=True,
            memory=True
        )

    # -------------------- Enhanced Tasks --------------------
    @task
    def validate_ingredients_task(self) -> Task:
        return Task(
            config=self.tasks_config['validate_ingredients'],
            agent=self.ingredient_validator()
        )

    @task
    def generate_recipe_task(self) -> Task:
        return Task(
            config=self.tasks_config['generate_recipe'],
            agent=self.recipe_generator(),
            context=[self.validate_ingredients_task()]
        )

    @task
    def quality_assurance_check_task(self) -> Task:
        return Task(
            config=self.tasks_config['quality_assurance_check'],
            agent=self.recipe_quality_assurance(),
            context=[self.generate_recipe_task()]
        )

    @task
    def analyze_nutrition_task(self) -> Task:
        return Task(
            config=self.tasks_config['analyze_nutrition'],
            agent=self.nutritionist(),
            context=[self.quality_assurance_check_task()]
        )

    @task
    def format_recipe_json_task(self) -> Task:
        return Task(
            config=self.tasks_config['format_recipe_json'],
            agent=self.recipe_formatter(),
            context=[
                self.validate_ingredients_task(),
                self.generate_recipe_task(),
                self.quality_assurance_check_task(),
                self.analyze_nutrition_task()
            ]
        )

    # -------------------- Crews --------------------
    def validation_crew(self) -> Crew:
        """Create validation-only crew"""
        return Crew(
            agents=[self.ingredient_validator()],
            tasks=[self.validate_ingredients_task()],
            process=Process.sequential,
            verbose=True,
            memory=True
        )

    @crew
    def crew(self) -> Crew:
        """Create and return the full recipe generation crew"""
        return Crew(
            agents=[
                self.ingredient_validator(),
                self.recipe_generator(),
                self.recipe_quality_assurance(),
                self.nutritionist(),
                self.recipe_formatter()
            ],
            tasks=[
                self.validate_ingredients_task(),
                self.generate_recipe_task(),
                self.quality_assurance_check_task(),
                self.analyze_nutrition_task(),
                self.format_recipe_json_task()
            ],
            process=Process.sequential,
            verbose=True,
            memory=True
        )

    # -------------------- Enhanced Validation Methods --------------------
    def validate_basic_ingredient_safety(self, ingredients: List[str]) -> Dict:
        """Enhanced ingredient safety validation with allergen pre-screening"""
        # Enhanced safety checks with allergen awareness
        unsafe_combinations = [
            # Basic food safety combinations to avoid
            ["bleach", "ammonia"],  # Obviously unsafe
            ["raw_chicken", "no_cooking"],  # Food safety
            ["raw_eggs", "no_cooking"],  # Food safety
        ]
        
        # Pre-screen for obvious allergen conflicts (will be validated more thoroughly by nutritionist)
        allergen_risk_ingredients = [
            "wheat", "flour", "bread", "pasta",  # Gluten sources
            "milk", "cheese", "butter", "cream",  # Dairy sources
            "eggs", "mayonnaise",  # Egg sources
            "soy_sauce", "tofu", "miso",  # Soy sources
            "nuts", "peanuts", "almond"  # Nut sources
        ]
        
        # Check for obviously unsafe combinations
        ingredients_lower = [ing.lower() for ing in ingredients]
        for unsafe_combo in unsafe_combinations:
            if all(unsafe in ' '.join(ingredients_lower) for unsafe in unsafe_combo):
                return {
                    "valid": False,
                    "message": f"Unsafe combination detected: {', '.join(unsafe_combo)}",
                    "invalid_ingredients": unsafe_combo
                }
        
        # Note allergen risks for downstream processing (not blocking, just informational)
        detected_allergen_risks = []
        for ingredient in ingredients_lower:
            for risk_ingredient in allergen_risk_ingredients:
                if risk_ingredient in ingredient:
                    detected_allergen_risks.append(risk_ingredient)
        
        result = {"valid": True, "message": "Basic safety checks passed"}
        if detected_allergen_risks:
            result["allergen_risks_detected"] = list(set(detected_allergen_risks))
            result["message"] += f" (Allergen risks detected: {', '.join(set(detected_allergen_risks))} - will be validated by nutritionist)"
        
        return result

    # -------------------- Validation-Only Methods --------------------
    def run_validation_only(self, inputs: Dict) -> Dict:
        """Run only validation using CrewAI with enhanced validation mode support"""
        try:
            # Ensure validation_mode is present
            validation_mode = inputs.get('validation_mode', 'strict').lower()
            
            print(f"🔍 Enhanced CrewAI Validation Starting...")
            print(f"   Validation Mode: {validation_mode.upper()}")
            print(f"   Ingredients: {inputs['ingredients']}")
            print(f"   Cuisine: {inputs['cuisine']}")
            
            # Enhanced safety validation first
            safety_validation = self.validate_basic_ingredient_safety(inputs['ingredients'])
            if not safety_validation['valid']:
                print(f"❌ Basic Safety Failed: {safety_validation['message']}")
                return {
                    "is_valid": False,
                    "validation_message": f"INVALID: {safety_validation['message']}",
                    "proceed_to_generation": False,
                    "validation_mode": validation_mode
                }
            
            # Note any allergen risks detected
            if 'allergen_risks_detected' in safety_validation:
                print(f"⚠️ Pre-screening detected allergen risks: {safety_validation['allergen_risks_detected']}")
            
            # Create validation-only crew
            validation_crew = self.validation_crew()
            
            # Let CrewAI agents decide based on validation mode
            result = validation_crew.kickoff(inputs=inputs)
            result_text = str(result).strip()
            
            print(f"✅ Enhanced CrewAI Validation Result: {result_text[:100]}...")
            
            # Parse the agent's decision with mode-specific logic
            return self._parse_validation_result(result_text, validation_mode)
                    
        except Exception as e:
            print(f"❌ Enhanced validation error: {str(e)}")
            return {
                "is_valid": False,
                "validation_message": f"INVALID: Enhanced validation system error - {str(e)}. Please try different ingredients.",
                "proceed_to_generation": False,
                "validation_mode": inputs.get('validation_mode', 'strict')
            }

    def _parse_validation_result(self, result_text: str, validation_mode: str) -> Dict:
        """Enhanced validation result parsing with mode awareness and allergen considerations"""
        result_lower = result_text.lower()
        
        # Check for explicit VALID/INVALID responses
        if result_text.startswith("INVALID:"):
            return {
                "is_valid": False,
                "validation_message": result_text,
                "proceed_to_generation": False,
                "validation_mode": validation_mode,
                "suggested_cuisine": None,
                "fusion_type": None
            }
        elif result_text.startswith("VALID:"):
            # Extract mode-specific information
            suggested_cuisine = None
            fusion_type = None
            
            # Look for FLEXIBLE mode cuisine suggestion
            if "SUGGESTED CUISINE:" in result_text:
                try:
                    cuisine_start = result_text.find("SUGGESTED CUISINE:") + len("SUGGESTED CUISINE:")
                    cuisine_line = result_text[cuisine_start:].split('\n')[0].strip()
                    suggested_cuisine = cuisine_line
                except:
                    pass
            
            # Look for FUSION mode description
            if "FUSION TYPE:" in result_text:
                try:
                    fusion_start = result_text.find("FUSION TYPE:") + len("FUSION TYPE:")
                    fusion_line = result_text[fusion_start:].split('\n')[0].strip()
                    fusion_type = fusion_line
                except:
                    pass
            
            return {
                "is_valid": True,
                "validation_message": result_text,
                "proceed_to_generation": True,
                "validation_mode": validation_mode,
                "suggested_cuisine": suggested_cuisine,
                "fusion_type": fusion_type
            }
        
        # Enhanced fallback parsing with allergen awareness
        positive_indicators = ["valid", "good", "works", "compatible", "harmonious", "excellent", "perfect", "safe"]
        negative_indicators = ["invalid", "bad", "doesn't work", "incompatible", "conflicting", "poor", "inappropriate", "unsafe", "allergen concern"]
        
        positive_count = sum(1 for indicator in positive_indicators if indicator in result_lower)
        negative_count = sum(1 for indicator in negative_indicators if indicator in result_lower)
        
        # Let the agent's sentiment determine the result
        if negative_count > positive_count:
            return {
                "is_valid": False,
                "validation_message": f"INVALID: {result_text}",
                "proceed_to_generation": False,
                "validation_mode": validation_mode,
                "suggested_cuisine": None,
                "fusion_type": None
            }
        elif positive_count > 0:
            return {
                "is_valid": True,
                "validation_message": f"VALID: {result_text}",
                "proceed_to_generation": True,
                "validation_mode": validation_mode,
                "suggested_cuisine": None,
                "fusion_type": None
            }
        else:
            # If unclear, be conservative and let user decide
            return {
                "is_valid": False,
                "validation_message": f"UNCLEAR: Agent response unclear - {result_text[:200]}. Please review your ingredients.",
                "proceed_to_generation": False,
                "validation_mode": validation_mode,
                "suggested_cuisine": None,
                "fusion_type": None
            }

    def run_recipe_generation(self, inputs: Dict) -> Dict:
        """
        Enhanced main method for full recipe generation workflow.
        
        This is the main entry point for generating a complete recipe. It:
        
        1. Pre-validates ingredients (STRICT mode only)
           - Checks ingredients against directory
           - Uses fuzzy matching
           - Extracts nutrition data
        
        2. Runs AI validation
           - Ingredient Validator agent validates combination
           - Returns approval/rejection
        
        3. If approved, runs full recipe generation
           - All 5 agents work sequentially
           - Creates complete recipe with all details
        
        4. Post-processes result
           - Parses JSON from agent output
           - Updates ingredient names (STRICT mode)
           - Aggregates nutrition (STRICT mode)
           - Fixes cooking methods
           - Sets author/access fields
        
        5. Saves recipe to JSON file
        
        Args:
            inputs: Dictionary containing:
                - ingredients: List of ingredient names
                - cuisine: Cuisine type (for STRICT mode)
                - validation_mode: 'strict', 'flexible', or 'fusion'
                - meal_type: Meal type (BREAKFAST, LUNCH, etc.)
                - servings: Number of servings
        
        Returns:
            dict: Result dictionary with success status and recipe data
        """
        # Set default values including validation_mode
        defaults = {
            "servings": "4",
            "meal_type": "DINNER",
            "dish_type": "MAIN_COURSE",
            "current_year": str(datetime.datetime.now().year),
            "validation_mode": "strict"
        }
        
        # Merge inputs with defaults
        final_inputs = {**defaults, **inputs}
        
        # Handle AUTO_DETECT meal type
        if final_inputs.get('meal_type') == 'AUTO_DETECT' or not final_inputs.get('meal_type'):
            final_inputs['meal_type'] = 'DINNER'
            print(f"🤖 AUTO_DETECT meal type - defaulting to DINNER")
        
        # Validate required inputs
        if not final_inputs.get('ingredients'):
            return {"success": False, "error": "Ingredients are required"}
        
        if not final_inputs.get('cuisine'):
            return {"success": False, "error": "Cuisine type is required"}
        
        # Normalize validation_mode
        validation_mode = final_inputs.get('validation_mode', 'strict').lower()
        if validation_mode not in ['strict', 'flexible', 'fusion']:
            validation_mode = 'strict'
        final_inputs['validation_mode'] = validation_mode
        
        try:
            print(f"📄 Starting Enhanced CrewAI validation for: {final_inputs['ingredients']}")
            print(f"🎯 Validation Mode: {validation_mode.upper()}")
            print(f"🍽️ Meal Type: {final_inputs['meal_type']}")
            print(f"🛡️ Enhanced allergen safety and composite nutrition enabled")
            
            # STEP 0: PRE-VALIDATE INGREDIENTS AGAINST DIRECTORY (CODE-BASED VALIDATION)
            # ONLY for STRICT mode - skip for FLEXIBLE and FUSION modes
            if validation_mode == 'strict' and self.csv_manager.ingredients_lookup:
                ingredient_list = final_inputs.get('ingredients', [])
                if isinstance(ingredient_list, str):
                    ingredient_list = [ingredient_list]
                
                print(f"🔍 Pre-validating {len(ingredient_list)} ingredients against directory (STRICT MODE)...")
                pre_validation = self.csv_manager.validate_ingredients(ingredient_list)
                
                if not pre_validation['all_valid']:
                    invalid = pre_validation['invalid_ingredients']
                    valid = pre_validation['valid_ingredients']
                    
                    print(f"⚠️ Pre-validation: {len(invalid)} ingredient(s) not found exactly, but proceeding with generation")
                    print(f"   Not found exactly: {invalid}")
                    print(f"   Found: {valid}")
                    print(f"   💡 System will use fuzzy matching and generate recipe anyway")
                    
                    # Try to find suggestions for invalid ingredients (for reference)
                    suggestions = []
                    for inv_ing in invalid:
                        # Try to find similar ingredients
                        similar = self.csv_manager.find_similar_ingredients(inv_ing, limit=3)
                        if similar:
                            suggestions.extend([s['name'] for s in similar])
                    
                    # Don't block - just warn and proceed
                    # Add matched ingredient data to inputs for agents to use
                    final_inputs['matched_ingredients_data'] = pre_validation['matched_ingredients']
                    final_inputs['ingredient_validation_warning'] = f"Some ingredients ({', '.join(invalid)}) were not found exactly in directory, but similar matches exist. Proceed with generation using fuzzy matching."
                    if suggestions:
                        final_inputs['ingredient_suggestions'] = suggestions[:5]
                else:
                    valid_ingredients = pre_validation['valid_ingredients']
                    print(f"✅ Pre-validation passed: All {len(valid_ingredients)} ingredients found in directory")
                    # Add matched ingredient data to inputs for agents to use
                    final_inputs['matched_ingredients_data'] = pre_validation['matched_ingredients']
            else:
                # FLEXIBLE or FUSION mode - skip strict ingredient validation
                if validation_mode != 'strict':
                    print(f"📝 {validation_mode.upper()} MODE: Skipping strict ingredient directory validation")
                    print(f"   Using dynamic ingredient generation (old method)")
            
            # STEP 1: Track validation phase
            start_phase_tracking("INGREDIENT_VALIDATION")
            validation_result = self.run_validation_only(final_inputs)
            log_phase_complete("INGREDIENT_VALIDATION", final_inputs, validation_result)
            
            print(f"{'✅' if validation_result['is_valid'] else '❌'} Enhanced CrewAI Decision: {validation_result['validation_message'][:100]}...")
            
            # STEP 2: Respect CrewAI agent's decision
            if not validation_result.get('is_valid'):
                return {
                    "success": False,
                    "error": "Enhanced CrewAI validation failed",
                    "message": validation_result.get('validation_message'),
                    "validation_failed": True,
                    "validation_mode": validation_mode,
                    "suggested_cuisine": validation_result.get('suggested_cuisine'),
                    "fusion_type": validation_result.get('fusion_type'),
                    "suggestions": self._get_mode_specific_suggestions(validation_mode)
                }
            
            print(f"🚀 Enhanced CrewAI approved! Proceeding with full recipe generation...")
            
            # STEP 3: Handle mode-specific cuisine adjustments for recipe generation
            if validation_mode == 'flexible' and validation_result.get('suggested_cuisine'):
                print(f"🔄 FLEXIBLE mode: Using suggested cuisine: {validation_result['suggested_cuisine']}")
                final_inputs['cuisine'] = validation_result['suggested_cuisine']
            elif validation_mode == 'fusion' and validation_result.get('fusion_type'):
                print(f"🔄 FUSION mode: Creating fusion recipe: {validation_result['fusion_type']}")
                final_inputs['fusion_type'] = validation_result['fusion_type']
            
            # STEP 4: Add validation context to prevent re-validation
            final_inputs['validation_approved'] = True
            final_inputs['validation_message'] = "Ingredients pre-approved by validation system"
            final_inputs['validation_context'] = f"These ingredients have been validated and approved for {validation_mode.upper()} mode recipe generation. Do not re-validate or question ingredient combinations."
            
            # STEP 5: Track full recipe generation
            start_phase_tracking("FULL_RECIPE_GENERATION")
            try:
                print(f"🔧 Creating crew and starting recipe generation...")
                print(f"📋 Inputs: ingredients={final_inputs.get('ingredients')}, cuisine={final_inputs.get('cuisine')}, meal_type={final_inputs.get('meal_type')}")
                
                # Ensure ingredients is a list (not string)
                if isinstance(final_inputs.get('ingredients'), str):
                    final_inputs['ingredients'] = [final_inputs['ingredients']]
                
                # Ensure all required fields are present
                required_fields = ['ingredients', 'cuisine', 'meal_type', 'servings']
                for field in required_fields:
                    if field not in final_inputs:
                        print(f"⚠️ Warning: Missing field '{field}', using default")
                        if field == 'servings':
                            final_inputs[field] = '4'
                        elif field == 'meal_type':
                            final_inputs[field] = 'DINNER'
                        elif field == 'cuisine':
                            final_inputs[field] = 'BULGARIAN'
                
                crew_instance = self.crew()
                print(f"✅ Crew created successfully, starting kickoff...")
                result = crew_instance.kickoff(inputs=final_inputs)
                print(f"✅ Recipe generation completed")
                log_phase_complete("FULL_RECIPE_GENERATION", final_inputs, result)
            except Exception as crew_error:
                print(f"❌ Error in crew execution: {str(crew_error)}")
                import traceback
                print(f"📋 Full traceback:")
                traceback.print_exc()
                # Don't raise - return error response instead
                return {
                    "success": False,
                    "error": str(crew_error),
                    "message": f"Error during recipe generation: {str(crew_error)}",
                    "validation_passed": True,  # Validation passed, but generation failed
                    "validation_mode": validation_mode
                }
            
            # Save and return result with enhanced metadata
            self._save_recipe_result(result, final_inputs, validation_result)
            return {
                "success": True,
                "recipe": str(result),
                "message": "Recipe generated successfully with enhanced allergen safety!",
                "validation_passed": True,
                "validation_mode": validation_mode,
                "suggested_cuisine": validation_result.get('suggested_cuisine'),
                "fusion_type": validation_result.get('fusion_type'),
                "enhanced_features": ["allergen_safety", "composite_nutrition", "cross_contamination_analysis"]
            }
                
        except Exception as e:
            print(f"❌ Error during enhanced recipe generation: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "An error occurred during enhanced recipe generation",
                "validation_mode": validation_mode
            }

    def _get_mode_specific_suggestions(self, validation_mode: str) -> str:
        """Get enhanced mode-specific suggestions for validation failures"""
        suggestions = {
            'strict': "The AI chef determined these ingredients don't work together for this specific cuisine. Try ingredients that are traditional to your selected cuisine. Enhanced allergen analysis may have also detected safety concerns.",
            'flexible': "The AI chef couldn't find a safe and delicious way to combine these ingredients. Try ingredients that complement each other naturally. Enhanced safety checks include comprehensive allergen screening.",
            'fusion': "The AI chef thinks this fusion concept needs work. Try combinations that blend cuisines more harmoniously. Enhanced allergen safety analysis ensures all fusion combinations are safe."
        }
        return suggestions.get(validation_mode, suggestions['strict'])

    # -------------------- Enhanced Helper Methods --------------------
    def _save_recipe_result(self, result, inputs, validation_result=None):
        """Save recipe result to JSON file with enhanced metadata including validation mode and allergen info"""
        recipes_file = self.recipes_path / "generated_recipes.json"
        recipes = []
        
        # Load existing recipes
        if recipes_file.exists():
            try:
                with open(recipes_file, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                    if content:
                        recipes = json.loads(content)
                        if not isinstance(recipes, list):
                            recipes = [recipes]
            except (json.JSONDecodeError, FileNotFoundError):
                recipes = []
        
        # Get validation mode for parsing
        validation_mode = inputs.get('validation_mode', 'strict').lower()
        
        # Add new recipe with enhanced metadata including validation mode and allergen info
        recipe_entry = {
            "id": len(recipes) + 1,
            "timestamp": datetime.datetime.now().isoformat(),
            "inputs": {
                "ingredients": inputs.get('ingredients'),
                "cuisine": inputs.get('cuisine'),
                "meal_type": inputs.get('meal_type'),
                "servings": inputs.get('servings'),
                "validation_mode": validation_mode
            },
            "validation_result": {
                "mode": validation_mode,
                "suggested_cuisine": validation_result.get('suggested_cuisine') if validation_result else None,
                "fusion_type": validation_result.get('fusion_type') if validation_result else None,
                "original_cuisine": inputs.get('cuisine') if validation_result and validation_result.get('suggested_cuisine') else None
            },
            "enhanced_features": {
                "allergen_safety": True,
                "composite_nutrition": True,
                "cross_contamination_analysis": True,
                "hidden_allergen_detection": True,
                "precautionary_labeling": True
            },
            "result": self._parse_recipe_result(result, validation_mode),  # Parse JSON string to object with validation mode
            "status": f"enhanced_crewai_validated_{validation_mode}_composite_nutrition_allergen_safe"
        }
        
        recipes.append(recipe_entry)
        
        # Save back to file with proper formatting
        with open(recipes_file, 'w', encoding='utf-8') as f:
            json.dump(recipes, f, indent=2, ensure_ascii=False)
    
    def _parse_recipe_result(self, result, validation_mode: str = 'strict') -> Dict:
        """
        Parse recipe result from AI agent output.
        
        This function handles multiple possible formats of agent output:
        - Direct JSON dictionaries
        - JSON strings
        - Nested JSON strings (result.result)
        - Markdown-wrapped JSON
        
        It also performs post-processing:
        - STRICT mode: Updates ingredient names to exact directory names
        - STRICT mode: Aggregates nutrition from ingredient directory
        - All modes: Fixes cooking methods to match approved list
        - All modes: Sets author="InnovaLIving" and access="PUBLIC"
        
        Args:
            result: The raw result from CrewAI agents (can be dict, string, etc.)
            validation_mode: 'strict', 'flexible', or 'fusion'
            
        Returns:
            dict: Parsed and processed recipe dictionary
        """
        try:
            parsed = None
            
            # If result is already a dict, use it
            if isinstance(result, dict):
                parsed = result.copy()  # Make a copy to avoid modifying original
                # Check if it has a nested 'result' field that's a string
                if 'result' in parsed and isinstance(parsed['result'], str):
                    try:
                        nested_parsed = json.loads(parsed['result'])
                        # Merge nested content into main parsed dict
                        parsed.update(nested_parsed)
                        # Remove the nested 'result' string
                        if 'result' in parsed:
                            del parsed['result']
                    except json.JSONDecodeError:
                        pass  # Keep original if parsing fails
            # If result is a string, try to parse it as JSON
            elif isinstance(result, str):
                # Remove markdown code blocks if present
                cleaned = result.strip()
                if cleaned.startswith("```json"):
                    cleaned = cleaned[7:]  # Remove ```json
                if cleaned.startswith("```"):
                    cleaned = cleaned[3:]  # Remove ```
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]  # Remove closing ```
                cleaned = cleaned.strip()
                
                # Try to parse as JSON
                try:
                    parsed = json.loads(cleaned)
                except json.JSONDecodeError:
                    # If parsing fails, return as string wrapped in dict
                    return {"raw_result": cleaned}
            elif hasattr(result, 'result') and isinstance(result.result, str):
                # Handle CrewAI result object with string result
                try:
                    parsed = json.loads(result.result)
                except (json.JSONDecodeError, AttributeError):
                    parsed = {"result": str(result)}
            else:
                # For any other type, convert to dict
                parsed = {"result": str(result)}
            
            if not parsed or not isinstance(parsed, dict):
                return parsed
            
            # Handle nested result structure (if result has a 'result' field that's a string)
            if 'result' in parsed and isinstance(parsed['result'], str):
                try:
                    nested_parsed = json.loads(parsed['result'])
                    # Merge nested content into main parsed dict
                    parsed.update(nested_parsed)
                    # Remove the nested 'result' string
                    if 'result' in parsed:
                        del parsed['result']
                except json.JSONDecodeError:
                    pass  # Keep original if parsing fails
            
            # Only apply strict ingredient validation and nutrition aggregation for STRICT mode
            validation_mode_lower = validation_mode.lower() if validation_mode else 'strict'
            
            if validation_mode_lower == 'strict':
                # Update ingredient names to exact names from directory (STRICT MODE ONLY)
                if 'ingredients' in parsed and isinstance(parsed['ingredients'], list):
                    updated_ingredients = []
                    for ing in parsed['ingredients']:
                        if isinstance(ing, dict):
                            food_name = ing.get('food', '').strip()
                            if food_name:
                                # Find exact ingredient name from directory
                                exact_name = self.csv_manager.get_ingredient_exact_name(food_name)
                                if exact_name:
                                    ing['food'] = exact_name
                            updated_ingredients.append(ing)
                        else:
                            updated_ingredients.append(ing)
                    parsed['ingredients'] = updated_ingredients
                
                # Aggregate nutrition from ingredients (in RecipeExample.json format) - STRICT MODE ONLY
                if 'ingredients' in parsed and isinstance(parsed['ingredients'], list):
                    aggregated_nutrients = self.csv_manager.aggregate_nutrition_from_ingredients(parsed['ingredients'])
                    if aggregated_nutrients:
                        # Replace or merge nutrients
                        parsed['nutrients'] = aggregated_nutrients
            # For FLEXIBLE and FUSION modes, keep the nutrition data from the agent (old method)
            
            # Ensure author and access are correct
            if 'author' not in parsed or parsed.get('author') != 'InnovaLIving':
                parsed['author'] = 'InnovaLIving'
            if 'access' not in parsed or parsed.get('access') != 'PUBLIC':
                parsed['access'] = 'PUBLIC'
            
            # Fix cookingMethod to use approved values
            if 'cookingMethod' in parsed and isinstance(parsed['cookingMethod'], list):
                approved_methods = ['BAKED', 'ROASTED', 'BOILED', 'BRAISED', 'BROILED', 'GRILLED', 
                                   'FRIED', 'GRIDDLED', 'MICROWAVE', 'SIMMERED', 'POACHED', 'STEWED', 
                                   'STEAMED', 'TOASTED', 'SMOKED', 'PANNED', 'BREADED', 'POPPING', 
                                   'OWN_FAT', 'STEEPED']
                fixed_methods = []
                for method in parsed['cookingMethod']:
                    method_upper = str(method).upper().strip()
                    # Map invalid methods to valid ones
                    if method_upper in ['PAN_FRY', 'PANFRY', 'SAUTE', 'SAUTÉ']:
                        fixed_methods.append('FRIED')
                    elif method_upper in ['BAKE', 'BAKING']:
                        fixed_methods.append('BAKED')
                    elif method_upper in ['MIX', 'MIXING', 'LAYER', 'LAYERING']:
                        # Skip - these are preparation, not cooking methods
                        continue
                    elif method_upper in approved_methods:
                        fixed_methods.append(method_upper)
                parsed['cookingMethod'] = fixed_methods if fixed_methods else ['BAKED']  # Default if empty
            
            return parsed
        except Exception as e:
            print(f"⚠️ Error parsing recipe result: {e}")
            import traceback
            traceback.print_exc()
            return {"error": f"Failed to parse result: {str(e)}", "raw_result": str(result)}
        
        print(f"💾 Enhanced recipe saved to: {recipes_file}")

    def get_saved_recipes(self) -> List[Dict]:
        """Retrieve all saved recipes"""
        recipes_file = self.recipes_path / "generated_recipes.json"
        
        if not recipes_file.exists():
            return []
        
        try:
            with open(recipes_file, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    return []
                    
                recipes = json.loads(content)
                return recipes if isinstance(recipes, list) else [recipes]
        except (json.JSONDecodeError, FileNotFoundError):
            return []

    # -------------------- Enhanced CSV Info Methods --------------------
    def get_csv_info(self) -> Dict:
        """Get information about loaded CSV data with enhanced features"""
        return {
            "nutrients_loaded": self.csv_manager.nutrients_df is not None,
            "nutrients_count": len(self.csv_manager.nutrients_df) if self.csv_manager.nutrients_df is not None else 0,
            "ingredients_loaded": False,  # No longer using ingredients CSV
            "ingredients_count": 0,  # Dynamic generation
            "data_path": str(self.csv_manager.data_path),
            "ingredients_note": "Ingredients are generated dynamically by AI - no CSV constraint",
            "enhanced_features": {
                "allergen_safety": "Advanced FDA + EU allergen detection with hidden sources",
                "nutrition_database": "Composite database approach (FoodData Central + CIQUAL + NUTTAB + Generic)",
                "cross_contamination": "Shared equipment and facility risk assessment",
                "precautionary_labeling": "May contain warnings for cross-contamination risks",
                "validation_modes": ["strict", "flexible", "fusion"]
            }
        }

    # -------------------- Enhanced Allergen Analysis Methods --------------------
    def get_allergen_info(self) -> Dict:
        """Get comprehensive allergen analysis information"""
        return {
            "major_allergens": {
                "fda_major_9": ["milk", "eggs", "fish", "crustacean_shellfish", "tree_nuts", "peanuts", "wheat", "soybeans", "sesame"],
                "eu_additional": ["celery", "mustard", "sulphur_dioxide", "lupin", "molluscs"]
            },
            "hidden_sources": {
                "gluten": ["wheat_flour", "barley_malt", "rye_flour", "spelt", "kamut", "bulgur", "semolina", "modified_food_starch"],
                "dairy": ["casein", "whey", "lactose", "milk_powder", "butter", "cream", "yogurt", "cheese", "ghee"],
                "soy": ["soy_sauce", "tamari", "miso", "tempeh", "tofu", "lecithin", "hydrolyzed_vegetable_protein"],
                "egg": ["albumin", "lysozyme", "mayonnaise", "lecithin", "globulin", "ovalbumin"],
                "tree_nuts": ["almond_flour", "coconut_flour", "nut_oils", "marzipan", "nougat", "praline"]
            },
            "cross_contamination_risks": {
                "shared_equipment": ["grinders", "mixers", "conveyor_belts", "packaging_lines", "fryers", "ovens"],
                "shared_facilities": ["manufacturing_plants", "warehouses", "transport_vehicles", "storage_silos"],
                "ingredient_sourcing": ["bulk_suppliers", "co_packers", "farms_with_crop_rotation"]
            },
            "labeling_standards": {
                "free_label_requirements": "Only assigned after ingredient-by-ingredient verification",
                "precautionary_labeling": "May contain warnings for cross-contamination risks",
                "ambiguity_handling": "Block _FREE labels for unknown sub-components"
            }
        }

    def get_nutrition_database_info(self) -> Dict:
        """Get comprehensive nutrition database information"""
        return {
            "composite_approach": {
                "primary": "FoodData Central (USDA's current system)",
                "secondary": ["CIQUAL (French)", "NUTTAB (Australian)", "Generic databases"],
                "method": "Weighted averages with confidence intervals",
                "accuracy": "High - cross-validated across multiple databases"
            },
            "nutrient_codes": {
                "format": "NW-[CATEGORY]-[NUMBER]",
                "examples": {
                    "NW-EN-301": "Energy (Composite Database)",
                    "NW-PROT-01": "Protein",
                    "NW-CARB-01": "Total Carbohydrates",
                    "NW-FAT-01": "Total Fat",
                    "NW-FIBER-01": "Dietary Fiber"
                }
            },
            "calculation_method": {
                "ingredient_decomposition": "Break down composite ingredients into base components",
                "portion_accuracy": "Realistic portion sizes validated against databases",
                "cross_validation": "Multiple database sources for accuracy verification"
            }
        }

    # -------------------- Enhanced Entry Point --------------------
def create_recipe_crew(user_inputs: Optional[Dict] = None) -> RecipeAppCrew:
    """Create and return a RecipeAppCrew instance.
    
    Factory function for creating recipe generation crew instances with
    optional user inputs for initialization.
    
    Args:
        user_inputs: Optional dictionary of user inputs for crew initialization.
        
    Returns:
        Initialized RecipeAppCrew instance.
    """
    return RecipeAppCrew(user_inputs)

def run_recipe_generation(ingredients: List[str], cuisine: str, 
                         validation_mode: str = "strict", **kwargs) -> Dict:
    """Generate complete recipe with validation mode support.
    
    Convenience function that creates a crew instance and generates a complete
    recipe with specified validation mode and allergen safety features.
    
    Args:
        ingredients: List of ingredient names or recipe name.
        cuisine: Cuisine type (required for STRICT mode).
        validation_mode: Validation mode ('strict', 'flexible', or 'fusion').
        **kwargs: Additional parameters (meal_type, servings, etc.).
        
    Returns:
        Dictionary containing recipe generation result with success status
        and recipe data.
    """
    inputs = {
        "ingredients": ingredients,
        "cuisine": cuisine,
        "validation_mode": validation_mode.lower(),
        **kwargs
    }
    
    crew_instance = create_recipe_crew()
    return crew_instance.run_recipe_generation(inputs)

def validate_ingredients(ingredients: List[str], cuisine: str, 
                       validation_mode: str = "strict") -> Dict:
    """Validate ingredient combination using CrewAI agents.
    
    Runs validation-only workflow using AI agents to determine if ingredient
    combination is valid for specified validation mode. Does not generate
    full recipe, only validates ingredients.
    
    Args:
        ingredients: List of ingredient names to validate.
        cuisine: Cuisine type (used in STRICT mode).
        validation_mode: Validation mode ('strict', 'flexible', or 'fusion').
        
    Returns:
        Dictionary containing validation result with is_valid flag,
        validation_message, and mode-specific suggestions.
    """
    try:
        print(f"🔍 Enhanced Pure CrewAI validation starting...")
        print(f"🎯 Mode: {validation_mode.upper()}")
        print(f"🛡️ Enhanced allergen safety enabled")
        
        crew_instance = create_recipe_crew()
        
        # Create validation inputs with mode
        inputs = {
            "ingredients": ingredients,
            "cuisine": cuisine,
            "validation_mode": validation_mode.lower(),
            "servings": "1",  # dummy value for validation
            "meal_type": "DINNER"  # dummy value for validation
        }
        
        # Let enhanced CrewAI agents decide based on validation mode
        validation_result = crew_instance.run_validation_only(inputs)
        
        print(f"✅ Enhanced Pure CrewAI validation complete ({validation_mode.upper()} mode)")
        
        return validation_result
        
    except Exception as e:
        print(f"❌ Enhanced CrewAI validation error: {str(e)}")
        return {
            "is_valid": False,
            "validation_message": f"INVALID: Enhanced CrewAI validation system error - {str(e)}. Please try different ingredients.",
            "proceed_to_generation": False,
            "validation_mode": validation_mode,
            "suggested_cuisine": None,
            "fusion_type": None
        }

# -------------------- Enhanced Utility Functions --------------------
def get_allergen_analysis_info() -> Dict:
    """Get comprehensive allergen analysis capabilities.
    
    Returns:
        Dictionary containing allergen detection capabilities, standards
        used (FDA + EU), and analysis features.
    """
    crew_instance = create_recipe_crew()
    return crew_instance.get_allergen_info()

def get_nutrition_database_capabilities() -> Dict:
    """Get nutrition database capabilities and composite approach information.
    
    Returns:
        Dictionary containing nutrition database information, composite
        approach details, and calculation methods.
    """
    crew_instance = create_recipe_crew()
    return crew_instance.get_nutrition_database_info()

def get_enhanced_system_info() -> Dict:
    """Get comprehensive information about enhanced system capabilities.
    
    Aggregates information from CSV data, allergen analysis, nutrition
    databases, and validation modes.
    
    Returns:
        Dictionary containing complete system information including CSV status,
        allergen capabilities, nutrition database info, validation modes, and
        enhanced features list.
    """
    crew_instance = create_recipe_crew()
    return {
        "csv_info": crew_instance.get_csv_info(),
        "allergen_info": crew_instance.get_allergen_info(),
        "nutrition_info": crew_instance.get_nutrition_database_info(),
        "validation_modes": {
            "strict": "Traditional cuisine authenticity with enhanced safety",
            "flexible": "Best-fit cuisine selection with safety focus",
            "fusion": "Creative cross-cuisine combinations with safety validation"
        },
        "enhanced_features": [
            "Advanced allergen detection (FDA + EU standards)",
            "Hidden allergen source identification",
            "Cross-contamination risk assessment",
            "Precautionary labeling generation",
            "Composite nutrition database approach",
            "Multi-database cross-validation",
            "Enhanced ingredient safety screening",
            "Comprehensive _FREE label verification"
        ]
    }