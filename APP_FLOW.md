# NutriWell Kitchen - Application Flow Documentation

## Overview

NutriWell Kitchen is an AI-powered recipe generation application that creates detailed, nutritionally accurate recipes using a multi-agent AI system (CrewAI). The app allows users to input ingredients or recipe names, and it generates complete recipes with nutritional information, allergen data, and cooking instructions.

---

## How the Application Works - Step by Step

### 1. User Interface (Streamlit App - `app.py`)

**What happens:**
- User opens the web application in their browser
- The app displays a dark neon-themed interface with 4 main pages:
  - **Generate Recipe**: Main page for creating recipes
  - **Saved Recipes**: View previously generated recipes
  - **CSV Status**: Check data loading status
  - **About**: Information about the app

**Where it happens:**
- File: `app.py`
- The Streamlit framework handles all user interactions

---

### 2. User Input Collection (Step 1-4 Process)

**Step 1: Setup - Choose Your Approach**
- User selects a **validation mode**:
  - **STRICT**: Traditional cuisine authenticity (uses ingredients from directory)
  - **FLEXIBLE**: AI picks best cuisine for ingredients (dynamic generation)
  - **FUSION**: Creative cross-cuisine combinations (dynamic generation)
- If STRICT mode, user also selects a cuisine type (e.g., Italian, Bulgarian, etc.)
- User selects meal type (Breakfast, Lunch, Dinner, etc.)
- User sets number of servings

**Step 2: Ingredients or Recipe Name**
- User enters either:
  - A list of ingredients (e.g., "chicken, tomatoes, onions")
  - OR a recipe name (e.g., "Chicken Tikka Masala")
- The system can also suggest ingredients based on selected cuisine
- User can select from suggested ingredients or enter custom ones

**Step 3: AI Chef Validation**
- The system validates the ingredients using AI agents
- Shows validation result (approved/rejected)
- If rejected, provides suggestions for improvement

**Step 4: Recipe Generation**
- If validation passes, the system generates the complete recipe
- Shows progress messages while AI agents work
- Displays the final recipe with all details

**Where it happens:**
- File: `app.py` (lines 1300-2000+)
- Uses Streamlit session state to track user progress through steps

---

### 3. Data Loading (When App Starts)

**What gets loaded:**

1. **Nutrients Database** (`nw_nutrients.csv`)
   - Location: `src/recipe_appp/data/nw_nutrients.csv`
   - Contains approved nutrient codes (NW-EN-301, NW-PROT-01, etc.)
   - Used to validate and format nutrition data

2. **Ingredients Directory** (`airecipedata/Ingredients/`)
   - Location: `airecipedata/Ingredients/*.json`
   - Contains multiple JSON files with ingredient data
   - Each ingredient has:
     - Name
     - Nutrition values (with NW- codes)
     - Allergen labels
     - Other metadata
   - **Only loaded for STRICT mode validation**

3. **Dictionary Files** (for validation)
   - `coockingCT.txt`: Valid cooking methods (BAKED, FRIED, etc.)
   - `dictionaryDT.txt`: Valid dish types (MAIN_COURSE, SOUP, etc.)
   - `dictionaryMT.txt`: Valid meal types (BREAKFAST, LUNCH, etc.)

**Where it happens:**
- File: `src/recipe_appp/crew.py`
- Class: `CSVDataManager` (lines 15-400)
- Method: `load_ingredients()` loads all JSON files from Ingredients directory
- Method: `load_csv_data()` loads nutrients CSV

---

### 4. Ingredient Validation Process

**For STRICT Mode:**
1. System checks each ingredient against the Ingredients directory
2. Uses fuzzy matching to find similar ingredients:
   - Case-insensitive matching
   - Partial name matching
   - Word-based matching
   - Handles variations (e.g., "green beans" matches "Canned green beans")
3. If ingredient found, extracts its nutrition and allergen data
4. If not found exactly, tries fuzzy matching and proceeds anyway (lenient approach)
5. Only rejects if ingredient is completely unrelated

**For FLEXIBLE/FUSION Modes:**
- Skips directory validation
- Uses dynamic ingredient generation (AI creates ingredients as needed)
- Focuses on safety and compatibility instead

**Where it happens:**
- File: `src/recipe_appp/crew.py`
- Method: `validate_ingredients()` in `CSVDataManager` class
- Method: `find_ingredient()` does fuzzy matching
- Method: `run_validation_only()` runs AI validation

---

### 5. AI Agent System (CrewAI)

The app uses **5 AI agents** that work together sequentially:

#### Agent 1: Ingredient Validator
**Role:** Validates ingredient combinations
**What it does:**
- Checks if ingredients work together safely
- Validates against cuisine requirements (in STRICT mode)
- Checks for allergen compatibility
- Approves or rejects ingredient combinations
- Provides suggestions if rejected

**Configuration:** `src/recipe_appp/config/agents.yaml` (lines 1-98)

#### Agent 2: Recipe Generator
**Role:** Creates the actual recipe
**What it does:**
- Takes validated ingredients
- Creates recipe title, description, and instructions
- Generates cooking steps
- Determines cooking methods
- Creates ingredient list with quantities

**Configuration:** `src/recipe_appp/config/agents.yaml` (lines 99-200)

#### Agent 3: Quality Assurance
**Role:** Reviews recipe quality
**What it does:**
- Checks recipe completeness
- Validates structure
- Ensures all required fields are present
- Verifies recipe makes culinary sense

**Configuration:** `src/recipe_appp/config/agents.yaml` (lines 200-300)

#### Agent 4: Nutritionist
**Role:** Adds nutritional information
**What it does:**
- Calculates nutrition values for the recipe
- Adds nutrient codes (NW- format)
- Identifies allergens
- Creates allergen labels (_FREE format)
- Adds cross-contamination warnings

**Configuration:** `src/recipe_appp/config/agents.yaml` (lines 300-400)

#### Agent 5: Recipe Formatter
**Role:** Formats final JSON output
**What it does:**
- Structures recipe into proper JSON format
- Ensures all fields match `RecipeExample.json` structure
- Sets author to "InnovaLIving"
- Sets access to "PUBLIC"
- Validates cooking methods against approved list
- Formats nutrients correctly

**Configuration:** `src/recipe_appp/config/agents.yaml` (lines 400-542)

**Where it happens:**
- File: `src/recipe_appp/crew.py`
- Class: `RecipeAppCrew` (lines 510-880)
- Agents are defined using CrewAI framework
- Tasks are defined in `src/recipe_appp/config/tasks.yaml`

---

### 6. Recipe Generation Flow (Detailed)

**Step 0: Pre-Validation (STRICT mode only)**
- Checks ingredients against directory
- Uses fuzzy matching
- Extracts nutrition data from matched ingredients
- Prepares ingredient data for AI agents

**Step 1: Ingredient Validation (AI Agent)**
- AI agent validates ingredient combination
- Considers validation mode (strict/flexible/fusion)
- Returns approval or rejection
- If approved, proceeds to next step

**Step 2: Recipe Generation (AI Agent)**
- AI agent creates recipe content
- Uses validated ingredients
- Generates title, instructions, cooking methods
- Creates detailed recipe description

**Step 3: Quality Assurance (AI Agent)**
- AI agent reviews recipe
- Checks completeness and quality
- Ensures recipe meets standards

**Step 4: Nutrition Analysis (AI Agent)**
- AI agent calculates nutrition
- For STRICT mode: Uses aggregated data from ingredient directory
- For FLEXIBLE/FUSION: AI generates nutrition dynamically
- Adds allergen information
- Creates allergen warnings

**Step 5: Formatting (AI Agent)**
- AI agent formats final JSON
- Ensures structure matches `RecipeExample.json`
- Validates all fields
- Fixes any formatting issues

**Where it happens:**
- File: `src/recipe_appp/crew.py`
- Method: `run_recipe_generation()` (lines 1056-1300)
- Uses CrewAI's sequential process

---

### 7. Nutrition Data Processing

**For STRICT Mode:**
1. System extracts nutrition data from each ingredient in the directory
2. Each ingredient has a `nutritionValue` array with NW- codes
3. System aggregates nutrition from all ingredients
4. Combines values by NW- code (e.g., all "NW-EN-301" values are summed)
5. Formats as: `{name: "Energy", label: "NW-EN-301", quantity: 250, unit: "kcal"}`
6. Replaces AI-generated nutrition with aggregated data

**For FLEXIBLE/FUSION Modes:**
- AI agent generates nutrition dynamically
- Uses composite database approach
- Creates NW- codes as needed
- No directory lookup required

**Where it happens:**
- File: `src/recipe_appp/crew.py`
- Method: `aggregate_nutrition_from_ingredients()` in `CSVDataManager`
- Method: `_parse_recipe_result()` applies nutrition aggregation (STRICT mode only)

---

### 8. Recipe Saving

**What gets saved:**
- Complete recipe JSON
- User inputs (ingredients, cuisine, etc.)
- Validation result
- Validation mode used
- Timestamp
- Recipe ID

**Where it's saved:**
- File: `knowledge/recipes/generated_recipes.json`
- Format: Array of recipe objects
- Each recipe has: `id`, `timestamp`, `inputs`, `validation_result`, `result`, `status`

**Where it happens:**
- File: `src/recipe_appp/crew.py`
- Method: `_save_recipe_result()` (lines 1248-1300)

---

### 9. Recipe Display

**What gets displayed:**
- Recipe title and subtitle
- Images (if available)
- Servings, prep time, cook time
- Ingredients list
- Step-by-step instructions
- Nutrition information (per serving)
- Allergen information
- Dietary labels

**Where it happens:**
- File: `app.py`
- Function: `display_recipe()` (lines 435-700)
- Uses Streamlit components to show formatted recipe

---

## Key Components Explained

### CSVDataManager Class
**Purpose:** Manages all data loading and validation
**Key Methods:**
- `load_ingredients()`: Loads all ingredient JSON files
- `validate_ingredients()`: Validates ingredients against directory
- `find_ingredient()`: Fuzzy matching for ingredient names
- `aggregate_nutrition_from_ingredients()`: Combines nutrition data
- `get_ingredient_nutrition()`: Gets nutrition for specific ingredient
- `get_ingredient_allergen_labels()`: Gets allergens for ingredient

### RecipeAppCrew Class
**Purpose:** Main orchestrator for recipe generation
**Key Methods:**
- `run_validation_only()`: Runs just validation (Step 3)
- `run_recipe_generation()`: Full recipe generation (Step 4)
- `_parse_recipe_result()`: Processes AI output into proper format
- `_save_recipe_result()`: Saves recipe to JSON file

### Validation Modes Explained

**STRICT Mode:**
- Ingredients MUST come from Ingredients directory
- Nutrition data comes from ingredient files
- Validates cuisine authenticity
- Uses exact ingredient names from directory
- Most controlled and accurate

**FLEXIBLE Mode:**
- AI picks best cuisine for ingredients
- Dynamic ingredient generation allowed
- Focuses on safety and compatibility
- More creative, less restrictive

**FUSION Mode:**
- Allows cross-cuisine combinations
- Creative fusion concepts
- Dynamic ingredient generation
- Most creative and experimental

---

## Data Flow Diagram (Plain English)

```
1. User opens app → Streamlit loads → Shows interface

2. User selects mode & inputs → Stored in session state

3. User enters ingredients → Parsed into list

4. (STRICT mode only) Pre-validation:
   - Check ingredients against directory
   - Fuzzy match if not exact
   - Extract nutrition data
   - Prepare for AI

5. AI Validation Agent:
   - Receives ingredients + mode
   - Validates combination
   - Returns approval/rejection

6. If approved → Recipe Generation:
   - Agent 1: Creates recipe content
   - Agent 2: Quality checks
   - Agent 3: Adds nutrition
   - Agent 4: Formats JSON

7. Post-processing:
   - (STRICT mode) Replace ingredient names with exact directory names
   - (STRICT mode) Aggregate nutrition from directory
   - Fix cooking methods to match approved list
   - Set author = "InnovaLIving"
   - Set access = "PUBLIC"

8. Save recipe → JSON file

9. Display recipe → User sees formatted result
```

---

## File Structure Overview

```
recipe_appp/
├── app.py                          # Main Streamlit UI
├── src/recipe_appp/
│   ├── crew.py                     # CrewAI setup & orchestration
│   ├── models.py                   # Data models (Recipe, Ingredient, etc.)
│   ├── main.py                     # CLI interface (optional)
│   ├── token_tracker.py           # Token usage tracking
│   ├── config/
│   │   ├── agents.yaml            # AI agent definitions
│   │   └── tasks.yaml             # Task definitions
│   └── data/
│       └── nw_nutrients.csv       # Nutrient codes database
├── airecipedata/
│   ├── Ingredients/               # Ingredient JSON files
│   ├── RecipeExample.json         # Recipe structure template
│   ├── coockingCT.txt            # Cooking methods
│   ├── dictionaryDT.txt           # Dish types
│   └── dictionaryMT.txt           # Meal types
└── knowledge/recipes/
    └── generated_recipes.json     # Saved recipes
```

---

## Important Notes

1. **Ingredient Directory Priority:**
   - Only used in STRICT mode
   - FLEXIBLE and FUSION modes use dynamic generation
   - Ingredients are loaded once at startup
   - Fuzzy matching is very lenient (won't reject unless completely unrelated)

2. **Nutrition Data:**
   - STRICT mode: Aggregated from ingredient directory files
   - FLEXIBLE/FUSION: Generated by AI using composite database approach
   - All nutrients use NW- code format

3. **Allergen Handling:**
   - Extracted from ingredient directory (STRICT mode)
   - AI-generated for other modes
   - Uses _FREE format (e.g., GLUTEN_FREE, MILK_FREE)
   - Includes cross-contamination warnings

4. **Recipe Structure:**
   - Must match `RecipeExample.json` format
   - Author always "InnovaLIving"
   - Access always "PUBLIC"
   - Cooking methods must be from approved list

5. **Error Handling:**
   - System tries fuzzy matching before rejecting
   - Falls back gracefully if data missing
   - Shows user-friendly error messages
   - Continues with best available data

---

## How to Trace a Recipe Generation

1. **Start:** User clicks "Generate Recipe" in `app.py`
2. **Input:** `run_recipe_generation()` called in `crew.py`
3. **Pre-validation:** `validate_ingredients()` checks directory (STRICT only)
4. **AI Validation:** `run_validation_only()` → CrewAI validation agent
5. **Recipe Creation:** `crew().kickoff()` → All 5 agents work sequentially
6. **Processing:** `_parse_recipe_result()` formats output
7. **Nutrition:** `aggregate_nutrition_from_ingredients()` (STRICT only)
8. **Saving:** `_save_recipe_result()` writes to JSON
9. **Display:** `display_recipe()` shows to user

---

## Summary

The app is a sophisticated AI recipe generator that:
- Uses multiple AI agents working together
- Validates ingredients against a directory (in STRICT mode)
- Generates complete recipes with nutrition and allergen data
- Saves recipes for later viewing
- Provides a modern, user-friendly interface

The system is designed to be flexible (3 validation modes) while maintaining accuracy and safety standards.

