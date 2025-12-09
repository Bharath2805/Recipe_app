#!/usr/bin/env python3
"""
Script to clean up generated_recipes.json - convert string results to proper JSON objects
"""
import json
from pathlib import Path

def parse_recipe_result(result):
    """Parse recipe result - handle both JSON strings and dict objects"""
    try:
        # If result is already a dict, return it
        if isinstance(result, dict):
            return result
        
        # If result is a string, try to parse it as JSON
        if isinstance(result, str):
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
                return json.loads(cleaned)
            except json.JSONDecodeError:
                # If parsing fails, return as string wrapped in dict
                return {"raw_result": cleaned}
        
        # For any other type, convert to dict
        return {"result": str(result)}
    except Exception as e:
        print(f"⚠️ Error parsing recipe result: {e}")
        return {"error": f"Failed to parse result: {str(e)}", "raw_result": str(result)}

def cleanup_recipes_file(file_path: Path):
    """Clean up the recipes JSON file"""
    if not file_path.exists():
        print(f"❌ File not found: {file_path}")
        return
    
    print(f"📖 Reading recipes from: {file_path}")
    
    # Load existing recipes
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            recipes = json.load(f)
        
        if not isinstance(recipes, list):
            recipes = [recipes]
        
        print(f"✅ Loaded {len(recipes)} recipes")
        
        # Clean up each recipe
        cleaned_count = 0
        for i, recipe in enumerate(recipes):
            if 'result' in recipe:
                original = recipe['result']
                parsed = parse_recipe_result(original)
                
                # Only update if it was a string and we successfully parsed it
                if isinstance(original, str) and isinstance(parsed, dict):
                    recipe['result'] = parsed
                    cleaned_count += 1
                    print(f"  ✅ Cleaned recipe {i+1}")
        
        # Save cleaned recipes
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(recipes, f, indent=2, ensure_ascii=False)
        
        print(f"✅ Cleaned {cleaned_count} recipes")
        print(f"💾 Saved cleaned recipes to: {file_path}")
        
    except Exception as e:
        print(f"❌ Error cleaning recipes: {e}")

if __name__ == "__main__":
    # Find the recipes file
    project_root = Path(__file__).parent
    recipes_file = project_root / "knowledge" / "recipes" / "generated_recipes.json"
    
    if not recipes_file.exists():
        # Try alternative location
        recipes_file = project_root / "src" / "recipe_appp" / "knowledge" / "recipes" / "generated_recipes.json"
    
    if recipes_file.exists():
        cleanup_recipes_file(recipes_file)
    else:
        print(f"❌ Could not find generated_recipes.json")
        print(f"   Searched in:")
        print(f"   - {project_root / 'knowledge' / 'recipes' / 'generated_recipes.json'}")
        print(f"   - {project_root / 'src' / 'recipe_appp' / 'knowledge' / 'recipes' / 'generated_recipes.json'}")

