from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[1]
DATA_ROOT = PROJECT_ROOT / "airecipedata"
INGREDIENTS_ROOT = DATA_ROOT / "Ingredients"
NUTRIENT_DATA_ROOT = PACKAGE_ROOT / "data"
AUTHORITATIVE_DATA_ROOT = NUTRIENT_DATA_ROOT / "authoritative"
RUNTIME_RECIPES_FILE = PROJECT_ROOT / "knowledge" / "recipes" / "generated_recipes.json"
ARCHIVE_ROOT = PROJECT_ROOT / "archive"
OUTPUTS_ROOT = PROJECT_ROOT / "outputs"
