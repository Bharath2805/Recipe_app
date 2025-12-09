# NutriWell Kitchen - Detailed Data Flow Documentation

## Overview

This document provides a comprehensive technical explanation of how data flows through the NutriWell Kitchen application, from user input in the Streamlit UI to the final recipe output from CrewAI agents. It details the exact data structures, transformations, and how data is passed between components.

---

## Table of Contents

1. [Data Flow Overview](#data-flow-overview)
2. [Stage 1: User Input Collection](#stage-1-user-input-collection)
3. [Stage 2: Input Preparation](#stage-2-input-preparation)
4. [Stage 3: Pre-Validation (STRICT Mode Only)](#stage-3-pre-validation-strict-mode-only)
5. [Stage 4: CrewAI Agent Data Passing](#stage-4-crewai-agent-data-passing)
6. [Stage 5: Agent Processing](#stage-5-agent-processing)
7. [Stage 6: Result Parsing and Post-Processing](#stage-6-result-parsing-and-post-processing)
8. [Data Structure Reference](#data-structure-reference)

---

## Data Flow Overview

```
User Input (Streamlit UI)
    ↓
Input Dictionary Creation
    ↓
Pre-Validation (STRICT mode only)
    ↓
Context Preparation for Agents
    ↓
CrewAI Kickoff (inputs dictionary)
    ↓
Agent 1: Ingredient Validator
    ↓
Agent 2: Recipe Generator
    ↓
Agent 3: Quality Assurance
    ↓
Agent 4: Nutritionist
    ↓
Agent 5: Recipe Formatter
    ↓
Result Parsing
    ↓
Post-Processing (STRICT mode)
    ↓
Final Recipe Dictionary
    ↓
Save to JSON File
```

---

## Stage 1: User Input Collection

### Location: `app.py` (Step 2-4)

### Data Collected from UI

The Streamlit UI collects the following data from the user:

```python
# Session State Variables
st.session_state.ingredients = ["chicken", "tomatoes", "onions"]  # List[str]
st.session_state.selected_cuisine = "ITALIAN"  # str (only for STRICT mode)
st.session_state.validation_mode = "strict"  # str: "strict" | "flexible" | "fusion"
st.session_state.meal_type = "DINNER"  # str: "BREAKFAST" | "LUNCH" | "DINNER" | "AUTO_DETECT"
st.session_state.servings = 4  # int
```

### Example User Input

**STRICT Mode:**
```python
{
    "ingredients": ["chicken breast", "tomatoes", "garlic", "olive oil"],
    "cuisine": "ITALIAN",
    "validation_mode": "strict",
    "meal_type": "DINNER",
    "servings": 4
}
```

**FLEXIBLE Mode:**
```python
{
    "ingredients": ["kimchi", "beef", "rice", "soy sauce"],
    "cuisine": "ITALIAN",  # Placeholder, will be ignored
    "validation_mode": "flexible",
    "meal_type": "DINNER",
    "servings": 4
}
```

**FUSION Mode:**
```python
{
    "ingredients": ["tortillas", "kimchi", "bulgogi", "cilantro"],
    "cuisine": "FUSION_CREATIVE",  # Placeholder
    "validation_mode": "fusion",
    "meal_type": "DINNER",
    "servings": 4
}
```

---

## Stage 2: Input Preparation

### Location: `app.py` → `run_recipe_generation()` → `crew.py`

### Function Call Chain

```python
# app.py (line ~2227)
result = run_recipe_generation(
    ingredients=st.session_state.ingredients,
    cuisine=backend_cuisine,
    validation_mode=st.session_state.validation_mode,
    meal_type=final_meal_type,
    servings=str(st.session_state.servings)
)

# crew.py (line ~1722)
def run_recipe_generation(ingredients, cuisine, validation_mode, **kwargs):
    inputs = {
        "ingredients": ingredients,
        "cuisine": cuisine,
        "validation_mode": validation_mode.lower(),
        **kwargs  # meal_type, servings, etc.
    }
    crew_instance = create_recipe_crew()
    return crew_instance.run_recipe_generation(inputs)
```

### Input Dictionary Structure

The `inputs` dictionary passed to `RecipeAppCrew.run_recipe_generation()`:

```python
inputs = {
    # Required fields
    "ingredients": ["chicken", "tomatoes", "onions"],  # List[str] or str
    "cuisine": "ITALIAN",  # str
    "validation_mode": "strict",  # str: "strict" | "flexible" | "fusion"
    "meal_type": "DINNER",  # str
    "servings": "4",  # str (converted from int)
    
    # Optional fields (with defaults)
    "dish_type": "MAIN_COURSE",  # str (default)
    "current_year": "2024",  # str (default)
}
```

### Default Values Applied

**Location:** `crew.py` line ~1229

```python
defaults = {
    "servings": "4",
    "meal_type": "DINNER",
    "dish_type": "MAIN_COURSE",
    "current_year": str(datetime.datetime.now().year),
    "validation_mode": "strict"
}

# Merge with user inputs
final_inputs = {**defaults, **inputs}
```

### Input Normalization

**Location:** `crew.py` line ~1240-1256

```python
# Handle AUTO_DETECT meal type
if final_inputs.get('meal_type') == 'AUTO_DETECT':
    final_inputs['meal_type'] = 'DINNER'

# Normalize validation_mode
validation_mode = final_inputs.get('validation_mode', 'strict').lower()
if validation_mode not in ['strict', 'flexible', 'fusion']:
    validation_mode = 'strict'
final_inputs['validation_mode'] = validation_mode

# Ensure ingredients is a list
if isinstance(final_inputs.get('ingredients'), str):
    final_inputs['ingredients'] = [final_inputs['ingredients']]
```

---

## Stage 3: Pre-Validation (STRICT Mode Only)

### Location: `crew.py` line ~1264-1306

### When It Runs

Pre-validation **only** runs when:
- `validation_mode == 'strict'`
- `self.csv_manager.ingredients_lookup` is not empty (ingredients loaded)

### Process

```python
if validation_mode == 'strict' and self.csv_manager.ingredients_lookup:
    ingredient_list = final_inputs.get('ingredients', [])
    
    # Validate against directory
    pre_validation = self.csv_manager.validate_ingredients(ingredient_list)
    
    # pre_validation structure:
    {
        "all_valid": bool,
        "valid_ingredients": ["chicken", "tomatoes"],  # List[str]
        "invalid_ingredients": ["unknown_item"],  # List[str]
        "matched_ingredients": [  # List[Dict]
            {
                "name": "Chicken breast, skinless",
                "nutritionValue": [...],
                "allergen_label": [...]
            },
            ...
        ]
    }
```

### Data Added to Inputs

If pre-validation finds matches, additional data is added to `final_inputs`:

```python
# Add matched ingredient data for agents to use
final_inputs['matched_ingredients_data'] = pre_validation['matched_ingredients']

# Optional: warnings and suggestions
final_inputs['ingredient_validation_warning'] = "Some ingredients not found exactly..."
final_inputs['ingredient_suggestions'] = ["suggestion1", "suggestion2"]
```

### Example: Pre-Validation Result

**Input:**
```python
ingredients = ["chicken", "tomatoes", "unknown_item"]
```

**Pre-Validation Result:**
```python
{
    "all_valid": False,
    "valid_ingredients": ["chicken", "tomatoes"],
    "invalid_ingredients": ["unknown_item"],
    "matched_ingredients": [
        {
            "name": "Chicken breast, skinless",
            "nutritionValue": [
                {"label": "NW-EN-302", "name": "Energy", "quantity": 165, "unit": "kcal"},
                {"label": "NW-PROT-01", "name": "Protein", "quantity": 31, "unit": "g"}
            ],
            "allergen_label": []
        },
        {
            "name": "Tomatoes, fresh",
            "nutritionValue": [...],
            "allergen_label": []
        }
    ]
}
```

**Updated final_inputs:**
```python
final_inputs = {
    "ingredients": ["chicken", "tomatoes", "unknown_item"],
    "cuisine": "ITALIAN",
    "validation_mode": "strict",
    "meal_type": "DINNER",
    "servings": "4",
    # NEW: Added by pre-validation
    "matched_ingredients_data": [...],  # Full ingredient data
    "ingredient_validation_warning": "Some ingredients (unknown_item) were not found..."
}
```

---

## Stage 4: CrewAI Agent Data Passing

### Location: `crew.py` line ~1365-1367

### Crew Creation and Kickoff

```python
# Create crew instance
crew_instance = self.crew()  # Returns Crew object with 5 agents

# Pass inputs to CrewAI
result = crew_instance.kickoff(inputs=final_inputs)
```

### How CrewAI Receives Data

CrewAI's `kickoff()` method receives the `inputs` dictionary and makes it available to all agents through the task system. Each task can access these inputs via template variables.

### Task Configuration

**Location:** `config/tasks.yaml`

Tasks are configured with template strings that reference input variables:

```yaml
validate_ingredients:
  description: >
    Analyze ingredients {ingredients} with validation mode: {validation_mode}
    ...
    
generate_recipe:
  description: >
    Create recipe for {ingredients} in {cuisine} cuisine
    ...
```

### Context Preparation for Agents

**Location:** `crew.py` line ~666-750

Before agents are created, context is prepared based on validation mode:

```python
def _prepare_csv_context(self, validation_mode: str = 'strict') -> str:
    """Prepares context string that gets added to agent backstories"""
    
    context_parts = []
    
    # Add ingredient directory info (STRICT mode only)
    if validation_mode == 'strict' and self.csv_manager.ingredients_list:
        sample_ingredients = self.csv_manager.get_available_ingredients_sample(50)
        context_parts.append("**AVAILABLE INGREDIENTS:**")
        context_parts.append("Use ONLY these ingredients from directory:")
        for ing in sample_ingredients[:20]:
            context_parts.append(f"- {ing}")
    
    # Add nutrition constraints
    if self.csv_manager.nutrients_df is not None:
        allowed_nutrients = self.csv_manager.get_allowed_nutrients()
        context_parts.append("**REQUIRED: CSV-CONSTRAINED NUTRIENTS**")
        for nutrient in allowed_nutrients[:10]:
            context_parts.append(f"- {nutrient['code']}: {nutrient['description']}")
    
    return "\n".join(context_parts)
```

### Agent Backstory Enhancement

**Location:** `crew.py` line ~800-813

Each agent's backstory is enhanced with the prepared context:

```python
def recipe_generator(self) -> Agent:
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
```

### Example: Enhanced Agent Context

**Base Backstory (from agents.yaml):**
```
You are Jamie GPT, a James Beard Award-winning chef...
```

**Enhanced Backstory (with context):**
```
You are Jamie GPT, a James Beard Award-winning chef...

**AVAILABLE INGREDIENTS:**
Use ONLY these ingredients from directory:
- Chicken breast, skinless
- Tomatoes, fresh
- Onions, yellow
...

**REQUIRED: CSV-CONSTRAINED NUTRIENTS**
- NW-EN-301: Energy (Atwater General Factors)
- NW-PROT-01: Protein
...
```

---

## Stage 5: Agent Processing

### Agent Execution Order

CrewAI executes agents sequentially based on task dependencies:

```
1. Ingredient Validator Agent
   ↓ (context passed)
2. Recipe Generator Agent
   ↓ (context passed)
3. Quality Assurance Agent
   ↓ (context passed)
4. Nutritionist Agent
   ↓ (context passed)
5. Recipe Formatter Agent
```

### How Each Agent Receives Data

#### Agent 1: Ingredient Validator

**Task:** `validate_ingredients_task`

**Inputs Available:**
```python
{
    "ingredients": ["chicken", "tomatoes", "onions"],
    "cuisine": "ITALIAN",
    "validation_mode": "strict",
    "meal_type": "DINNER",
    "servings": "4",
    "matched_ingredients_data": [...]  # If STRICT mode
}
```

**Task Description Template:**
```yaml
validate_ingredients:
  description: >
    Analyze ingredients {ingredients} with validation mode: {validation_mode}
    ...
```

**Agent Receives:**
- Full `inputs` dictionary via CrewAI's context system
- Enhanced backstory with ingredient directory info (STRICT mode)
- Task description with template variables filled in

**Agent Output:**
```python
"VALID: These ingredients work well for ITALIAN cuisine. 
The combination of chicken, tomatoes, and onions creates a 
classic Italian flavor profile..."
```

#### Agent 2: Recipe Generator

**Task:** `generate_recipe_task`

**Context:** Receives output from Agent 1 (validation result)

**Inputs Available:**
```python
{
    "ingredients": ["chicken", "tomatoes", "onions"],
    "cuisine": "ITALIAN",
    "validation_mode": "strict",
    "meal_type": "DINNER",
    "servings": "4",
    "validation_approved": True,  # Added after validation
    "validation_message": "Ingredients pre-approved...",
    "matched_ingredients_data": [...]  # If STRICT mode
}
```

**Agent Output:**
```python
{
    "title": "Italian Chicken with Tomatoes and Onions",
    "subtitle": "A classic Italian dish...",
    "ingredients": [
        {"food": "chicken", "quantity": 500, "measure": "g", ...},
        {"food": "tomatoes", "quantity": 400, "measure": "g", ...}
    ],
    "preparationDesc": "1. Heat olive oil...",
    ...
}
```

#### Agent 3: Quality Assurance

**Task:** `quality_assurance_check_task`

**Context:** Receives output from Agent 2 (recipe content)

**Inputs Available:**
- Previous agent outputs (via CrewAI context)
- Original inputs dictionary
- Enhanced backstory with allergen checking instructions

**Agent Output:**
```python
"Quality check passed. Recipe is complete and safe. 
All allergen labels verified..."
```

#### Agent 4: Nutritionist

**Task:** `analyze_nutrition_task`

**Context:** Receives output from Agent 3 (QA result)

**Inputs Available:**
- Recipe data from Agent 2
- Original inputs dictionary
- Enhanced backstory with nutrition constraints

**Agent Output:**
```python
{
    "nutrients": [
        {
            "name": "Energy (Atwater Specific Factors)",
            "label": "NW-EN-302",
            "quantity": 450.5,
            "unit": "kcal"
        },
        {
            "name": "Protein",
            "label": "NW-PROT-01",
            "quantity": 35.2,
            "unit": "g"
        },
        ...
    ],
    "allergies": ["GLUTEN_FREE", "DAIRY_FREE"],
    "allergenWarnings": []
}
```

#### Agent 5: Recipe Formatter

**Task:** `format_recipe_json_task`

**Context:** Receives outputs from all previous agents

**Inputs Available:**
- Complete recipe data from all agents
- Original inputs dictionary
- Enhanced backstory with JSON schema requirements

**Agent Output:**
```json
{
    "title": "Italian Chicken with Tomatoes and Onions",
    "subtitle": "A classic Italian dish...",
    "author": "InnovaLIving",
    "access": "PUBLIC",
    "servings": "4",
    "mealType": ["DINNER"],
    "cuisine": ["ITALIAN"],
    "cookingMethod": ["FRIED", "SIMMERED"],
    "ingredients": [...],
    "preparationDesc": "...",
    "nutrients": [...],
    "allergies": [...],
    ...
}
```

---

## Stage 6: Result Parsing and Post-Processing

### Location: `crew.py` line ~1302-1410

### Raw Agent Output

The `crew_instance.kickoff()` returns a CrewAI result object:

```python
result = crew_instance.kickoff(inputs=final_inputs)

# Result structure (CrewAI object):
# result.result may be:
# - A string containing JSON
# - A dictionary
# - Nested structure with result.result.result
```

### Parsing Process

**Location:** `crew.py` line ~1302`

```python
def _parse_recipe_result(self, result, validation_mode: str = 'strict') -> Dict:
    """Parse and process agent output"""
    
    # Step 1: Extract JSON from various formats
    if isinstance(result, dict):
        parsed = result.copy()
        # Handle nested 'result' strings
        if 'result' in parsed and isinstance(parsed['result'], str):
            nested_parsed = json.loads(parsed['result'])
            parsed.update(nested_parsed)
    elif isinstance(result, str):
        parsed = json.loads(result)  # After cleaning markdown, etc.
    
    # Step 2: STRICT mode post-processing
    if validation_mode == 'strict':
        # Update ingredient names to exact directory names
        if 'ingredients' in parsed:
            for ing in parsed['ingredients']:
                food_name = ing.get('food', '')
                exact_name = self.csv_manager.get_ingredient_exact_name(food_name)
                if exact_name:
                    ing['food'] = exact_name
        
        # Aggregate nutrition from ingredient directory
        if 'ingredients' in parsed:
            aggregated_nutrients = self.csv_manager.aggregate_nutrition_from_ingredients(
                parsed['ingredients']
            )
            parsed['nutrients'] = aggregated_nutrients
    
    # Step 3: Fix cooking methods
    valid_methods = ['BAKED', 'ROASTED', 'BOILED', ...]
    if 'cookingMethod' in parsed:
        methods = parsed['cookingMethod']
        fixed_methods = []
        for method in methods:
            if method == 'PAN_FRY':
                fixed_methods.append('FRIED')
            elif method == 'MIX':
                continue  # Skip non-cooking methods
            elif method in valid_methods:
                fixed_methods.append(method)
        parsed['cookingMethod'] = fixed_methods
    
    # Step 4: Set required fields
    parsed['author'] = 'InnovaLIving'
    parsed['access'] = 'PUBLIC'
    
    return parsed
```

### Example: Post-Processing Transformation

**Before (Agent Output):**
```json
{
    "title": "Italian Chicken",
    "ingredients": [
        {"food": "chicken", "quantity": 500, "measure": "g"}
    ],
    "cookingMethod": ["PAN_FRY", "MIX"],
    "nutrients": [
        {"name": "NW-EN-302", "label": "Energy", ...}  # Wrong format
    ],
    "author": "Jamie GPT"
}
```

**After (Post-Processing - STRICT Mode):**
```json
{
    "title": "Italian Chicken",
    "ingredients": [
        {"food": "Chicken breast, skinless", "quantity": 500, "measure": "g"}  # Exact name
    ],
    "cookingMethod": ["FRIED"],  # Fixed
    "nutrients": [
        {
            "name": "Energy (Atwater Specific Factors)",  # Descriptive
            "label": "NW-EN-302",  # NW- code
            "quantity": 825.0,  # Aggregated from directory
            "unit": "kcal"
        }
    ],
    "author": "InnovaLIving",  # Fixed
    "access": "PUBLIC"  # Fixed
}
```

---

## Data Structure Reference

### Input Dictionary (to CrewAI)

```python
{
    # Required
    "ingredients": List[str] | str,  # Ingredient names or recipe name
    "cuisine": str,  # Cuisine type
    "validation_mode": str,  # "strict" | "flexible" | "fusion"
    "meal_type": str,  # "BREAKFAST" | "LUNCH" | "DINNER" | "SNACK"
    "servings": str,  # Number as string
    
    # Optional (with defaults)
    "dish_type": str,  # Default: "MAIN_COURSE"
    "current_year": str,  # Default: current year
    
    # Added by pre-validation (STRICT mode only)
    "matched_ingredients_data": List[Dict],  # Full ingredient data from directory
    "ingredient_validation_warning": str,  # Warning message
    "ingredient_suggestions": List[str],  # Alternative suggestions
    
    # Added after validation
    "validation_approved": bool,  # True if validation passed
    "validation_message": str,  # Validation result message
    "validation_context": str,  # Context for agents
    
    # Mode-specific (FLEXIBLE/FUSION)
    "suggested_cuisine": str,  # FLEXIBLE mode: AI-suggested cuisine
    "fusion_type": str  # FUSION mode: Fusion type description
}
```

### Agent Output Structure

**Ingredient Validator Output:**
```python
str: "VALID: ..." or "INVALID: ..."
```

**Recipe Generator Output:**
```python
Dict | str: {
    "title": str,
    "subtitle": str,
    "ingredients": List[Dict],
    "preparationDesc": str,
    ...
}
```

**Final Recipe Output (after all agents):**
```python
{
    "title": str,
    "subtitle": str,
    "titleImage": str,
    "additionalImages": List[str],
    "author": str,  # "InnovaLIving"
    "source": str,  # "NutriWell Kitchen"
    "access": str,  # "PUBLIC"
    "servings": str,
    "mealType": List[str],
    "dishType": str,
    "cuisine": List[str],
    "cookingMethod": List[str],  # Valid methods only
    "ingredients": List[Dict],
    "preparationDesc": str,
    "preparationTimeMin": str,
    "cookingTimeMin": str,
    "otherInfo": str,
    "nutritionLabels": List[str],
    "allergies": List[str],  # _FREE format
    "foodIntolerances": List[str],  # _FREE format
    "allergenWarnings": List[str],
    "nutrients": List[Dict]  # Format: name=descriptive, label=NW-code
}
```

### Nutrient Data Format

**Correct Format (RecipeExample.json):**
```python
{
    "name": "Energy (Atwater Specific Factors)",  # Descriptive name
    "label": "NW-EN-302",  # NW- code
    "quantity": 450.5,  # Numeric value
    "unit": "kcal"  # Lowercase unit
}
```

**Incorrect Format (will be fixed):**
```python
{
    "name": "NW-EN-302",  # Wrong: NW-code in name
    "label": "Energy",  # Wrong: description in label
    "quantity": 450.5,
    "unit": "kcal"
}
```

---

## Validation Mode Impact on Data Flow

### STRICT Mode

1. **Pre-Validation:** Ingredients checked against directory
2. **Context:** Agents receive ingredient directory list
3. **Agent Instructions:** "Use ONLY ingredients from directory"
4. **Post-Processing:** 
   - Ingredient names updated to exact directory names
   - Nutrition aggregated from ingredient directory
   - Uses exact nutrition values from directory

### FLEXIBLE Mode

1. **Pre-Validation:** Skipped
2. **Context:** No ingredient directory constraints
3. **Agent Instructions:** "Generate ingredients dynamically, find best cuisine"
4. **Post-Processing:**
   - No ingredient name updates
   - Keeps AI-generated nutrition data
   - Cuisine may be updated based on agent suggestion

### FUSION Mode

1. **Pre-Validation:** Skipped
2. **Context:** No ingredient directory constraints
3. **Agent Instructions:** "Create fusion combinations, blend cuisines"
4. **Post-Processing:**
   - No ingredient name updates
   - Keeps AI-generated nutrition data
   - Fusion type added to recipe metadata

---

## Example: Complete Data Flow

### User Input (STRICT Mode)

```python
# UI collects:
ingredients = ["chicken", "tomatoes"]
cuisine = "ITALIAN"
validation_mode = "strict"
meal_type = "DINNER"
servings = 4
```

### Step 1: Input Dictionary

```python
inputs = {
    "ingredients": ["chicken", "tomatoes"],
    "cuisine": "ITALIAN",
    "validation_mode": "strict",
    "meal_type": "DINNER",
    "servings": "4"
}
```

### Step 2: Pre-Validation (STRICT Mode)

```python
pre_validation = {
    "all_valid": True,
    "valid_ingredients": ["chicken", "tomatoes"],
    "matched_ingredients_data": [
        {
            "name": "Chicken breast, skinless",
            "nutritionValue": [...]
        },
        {
            "name": "Tomatoes, fresh",
            "nutritionValue": [...]
        }
    ]
}

# Added to inputs:
inputs['matched_ingredients_data'] = pre_validation['matched_ingredients']
```

### Step 3: Context Preparation

```python
csv_context = """
**AVAILABLE INGREDIENTS:**
- Chicken breast, skinless
- Tomatoes, fresh
- Onions, yellow
...

**REQUIRED: CSV-CONSTRAINED NUTRIENTS**
- NW-EN-301: Energy (Atwater General Factors)
- NW-PROT-01: Protein
...
"""
```

### Step 4: CrewAI Kickoff

```python
result = crew_instance.kickoff(inputs=inputs)
# inputs dictionary is available to all agents via task templates
```

### Step 5: Agent Processing

**Agent 1 Output:**
```
"VALID: These ingredients work well for ITALIAN cuisine..."
```

**Agent 2 Output:**
```json
{
    "title": "Italian Chicken with Tomatoes",
    "ingredients": [
        {"food": "chicken", "quantity": 500, "measure": "g"}
    ],
    ...
}
```

**Agent 5 Output (Final):**
```json
{
    "title": "Italian Chicken with Tomatoes",
    "author": "InnovaLIving",
    "access": "PUBLIC",
    "cookingMethod": ["FRIED", "SIMMERED"],
    "nutrients": [
        {"name": "NW-EN-302", "label": "Energy", ...}
    ],
    ...
}
```

### Step 6: Post-Processing

```python
# After _parse_recipe_result():
{
    "title": "Italian Chicken with Tomatoes",
    "ingredients": [
        {"food": "Chicken breast, skinless", ...}  # Exact name
    ],
    "nutrients": [
        {
            "name": "Energy (Atwater Specific Factors)",  # Descriptive
            "label": "NW-EN-302",  # NW-code
            "quantity": 825.0,  # Aggregated
            "unit": "kcal"
        }
    ],
    "author": "InnovaLIving",
    "access": "PUBLIC",
    "cookingMethod": ["FRIED", "SIMMERED"]  # Fixed
}
```

### Step 7: Save to File

```python
recipe_entry = {
    "id": 116,
    "timestamp": "2024-01-15T10:30:00",
    "inputs": {
        "ingredients": ["chicken", "tomatoes"],
        "cuisine": "ITALIAN",
        "validation_mode": "strict",
        ...
    },
    "validation_result": {
        "mode": "strict",
        ...
    },
    "result": {...},  # Final parsed recipe
    "status": "enhanced_crewai_validated_strict_composite_nutrition_allergen_safe"
}
```

---

## Key Points

1. **Data Flow is Unidirectional:** User → Input Prep → Pre-Validation → CrewAI → Post-Processing → Save

2. **Validation Mode Determines:**
   - Whether pre-validation runs
   - What context agents receive
   - What post-processing is applied

3. **CrewAI Data Passing:**
   - Inputs dictionary passed via `kickoff(inputs=...)`
   - Available to all agents through task templates
   - Agents can access via `{variable_name}` in task descriptions

4. **Context Enhancement:**
   - Agent backstories enhanced with CSV/ingredient data
   - Different context for different validation modes
   - Context added at agent creation time

5. **Post-Processing:**
   - Only in STRICT mode: ingredient name updates, nutrition aggregation
   - All modes: cooking method fixes, author/access fixes
   - Ensures final output matches RecipeExample.json format

---

## Technical Details

### CrewAI Task Template Variables

Tasks in `config/tasks.yaml` use template variables that are filled from the `inputs` dictionary:

```yaml
validate_ingredients:
  description: >
    Analyze ingredients {ingredients} with validation mode: {validation_mode}
    for {cuisine} cuisine
```

When `kickoff(inputs={...})` is called, CrewAI replaces:
- `{ingredients}` → `inputs['ingredients']`
- `{validation_mode}` → `inputs['validation_mode']`
- `{cuisine}` → `inputs['cuisine']`

### Agent Memory

Agents have `memory=True`, which means:
- They remember previous interactions in the same session
- Context from earlier agents is available to later agents
- This enables sequential processing where each agent builds on previous work

### Error Handling

If any stage fails:
1. Error is caught and logged
2. User-friendly error message returned
3. Partial data may be saved for debugging
4. User sees error in UI with suggestions

---

## Summary

The data flow is a carefully orchestrated pipeline that:

1. **Collects** user input from Streamlit UI
2. **Prepares** input dictionary with defaults and normalization
3. **Pre-validates** ingredients (STRICT mode only)
4. **Enhances** agent context with directory/CSV data
5. **Passes** data to CrewAI via `kickoff(inputs=...)`
6. **Processes** through 5 sequential AI agents
7. **Parses** agent output (handles various formats)
8. **Post-processes** (STRICT mode: updates names/nutrition)
9. **Saves** final recipe to JSON file

Each stage transforms the data to prepare it for the next stage, ensuring consistency and correctness throughout the pipeline.

