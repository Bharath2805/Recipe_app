export type RecipeMode = "strict" | "flexible" | "fusion";

export type IngredientDraft = {
  id: string;
  name: string;
  quantity: string;
  unit: string;
};

export type BuilderForm = {
  ingredients: IngredientDraft[];
  mode: RecipeMode;
  cuisine: string;
  mealType: string;
  servings: string;
  dietaryPreferences: string;
  persist: boolean;
};

export type FormIssue = {
  field: string;
  message: string;
  severity: "error" | "warning";
};

const supportedQuantityPattern =
  /^(?:\d+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\s*\/\s*\d+|[¼½¾])\s*(?:g|kg|mg|ml|l|tbsp|tsp|cup|cups|pinch|pinches)?$/i;

export function normalizedIngredientName(value: string): string {
  return value.normalize("NFKC").trim().replace(/\s+/g, " ").toLocaleLowerCase();
}

export function validateQuantity(value: string): FormIssue | null {
  const text = value.normalize("NFKC").replace(/\u2044/g, "/").trim();
  if (!text) {
    return { field: "quantity", severity: "error", message: "Quantity is required." };
  }
  const lowered = text.toLocaleLowerCase();
  if (["nan", "infinity", "-infinity"].includes(lowered) || /^[-+]?Infinity$/i.test(text)) {
    return { field: "quantity", severity: "error", message: "Quantity must be finite." };
  }
  if (/^[-]/.test(text) || text === "0") {
    return { field: "quantity", severity: "error", message: "Quantity must be positive." };
  }
  if (/\d+\s*-\s*\d+/.test(text) || /\babout\b|\bto taste\b/i.test(text)) {
    return {
      field: "quantity",
      severity: "warning",
      message: "Approximate quantities are accepted as notes, but deterministic nutrition needs exact weights."
    };
  }
  if (!supportedQuantityPattern.test(text)) {
    return {
      field: "quantity",
      severity: "warning",
      message: "Quantity format is unusual; the backend will derive validated recipe weights."
    };
  }
  return null;
}

export function validateServings(value: string): FormIssue | null {
  const text = value.trim().toLocaleLowerCase();
  const match = text.match(/^(\d+(?:[.,]\d+)?)(?:\s*servings?)?$/);
  if (!match) {
    return { field: "servings", severity: "error", message: "Servings must be a positive number." };
  }
  const parsed = Number(match[1].replace(",", "."));
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return { field: "servings", severity: "error", message: "Servings must be positive and finite." };
  }
  return null;
}

export function validateBuilderForm(form: BuilderForm): FormIssue[] {
  const issues: FormIssue[] = [];
  const seen = new Set<string>();
  const validIngredients = form.ingredients.filter((ingredient) => ingredient.name.trim());

  if (validIngredients.length === 0) {
    issues.push({
      field: "ingredients",
      severity: "error",
      message: "Add at least one ingredient."
    });
  }

  for (const ingredient of validIngredients) {
    const normalized = normalizedIngredientName(ingredient.name);
    if (normalized.length < 2) {
      issues.push({
        field: `ingredient-${ingredient.id}`,
        severity: "error",
        message: "Ingredient names need at least two characters."
      });
    }
    if (normalized.length > 200) {
      issues.push({
        field: `ingredient-${ingredient.id}`,
        severity: "error",
        message: "Ingredient names must stay under 200 characters."
      });
    }
    if (/[\x00-\x1f\x7f]/.test(ingredient.name)) {
      issues.push({
        field: `ingredient-${ingredient.id}`,
        severity: "error",
        message: "Ingredient names cannot contain control characters."
      });
    }
    if (seen.has(normalized)) {
      issues.push({
        field: `ingredient-${ingredient.id}`,
        severity: "error",
        message: "Duplicate ingredients are not supported."
      });
    }
    seen.add(normalized);
    const quantityIssue = validateQuantity(ingredient.quantity);
    if (quantityIssue) {
      issues.push({ ...quantityIssue, field: `quantity-${ingredient.id}` });
    }
  }

  const servingIssue = validateServings(form.servings);
  if (servingIssue) {
    issues.push(servingIssue);
  }

  return issues;
}

export function buildBackendIngredients(form: BuilderForm): string[] {
  return form.ingredients
    .map((ingredient) => ingredient.name.trim().replace(/\s+/g, " "))
    .filter(Boolean);
}

export function parseDietaryPreferences(value: string): string[] {
  return value
    .split(/[,;\n]/)
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 20);
}

export function createIngredientDraft(overrides: Partial<IngredientDraft> = {}): IngredientDraft {
  return {
    id: globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`,
    name: "",
    quantity: "100 g",
    unit: "g",
    ...overrides
  };
}
