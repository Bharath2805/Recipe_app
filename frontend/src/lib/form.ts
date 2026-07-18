export type RecipeMode = "strict" | "flexible" | "fusion";

export type IngredientDraft = {
  id: string;
  name: string;
  quantity: string;
  unit: string;
  strictMatch?: string | null;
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
  /^(?:\d+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+|\d+\s+\d+\s*\/\s*\d+|\d+\s*\/\s*\d+|[¼½¾⅓⅔⅛⅜⅝⅞])\s*(?:g|kg|mg|ml|l|tbsp|tsp|cup|cups|pinch|pinches)?$/i;
const quantityUnitPattern = /\s*(g|kg|mg|ml|l|tbsp|tsp|cup|cups|pinch|pinches)$/i;
const strictMassUnits = new Set(["g", "kg", "mg"]);
const vulgarFractions: Record<string, number> = {
  "¼": 0.25,
  "½": 0.5,
  "¾": 0.75,
  "⅓": 1 / 3,
  "⅔": 2 / 3,
  "⅛": 0.125,
  "⅜": 0.375,
  "⅝": 0.625,
  "⅞": 0.875
};

function parseQuantityNumber(value: string): number | null {
  const text = value.replace(quantityUnitPattern, "").trim();
  if (text in vulgarFractions) return vulgarFractions[text];
  const mixed = text.match(/^(\d+)\s+(\d+)\s*\/\s*(\d+)$/);
  if (mixed) {
    const denominator = Number(mixed[3]);
    return denominator ? Number(mixed[1]) + Number(mixed[2]) / denominator : null;
  }
  const fraction = text.match(/^(\d+)\s*\/\s*(\d+)$/);
  if (fraction) {
    const denominator = Number(fraction[2]);
    return denominator ? Number(fraction[1]) / denominator : null;
  }
  if (/^[1-9]\d{0,2}(?:,\d{3})+$/.test(text)) return Number(text.replaceAll(",", ""));
  const number = Number(text.replace(",", "."));
  return Number.isFinite(number) ? number : null;
}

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
  const fraction = text.match(/(?:^|\s)(\d+)\s*\/\s*(\d+)/);
  if (fraction && Number(fraction[2]) === 0) {
    return { field: "quantity", severity: "error", message: "Quantity fraction cannot divide by zero." };
  }
  if (/^[-]/.test(text) || /^0+(?:[.,]0+)?(?:\s*[a-z]+)?$/i.test(text) || /^0+\s*\/\s*\d+/.test(text)) {
    return { field: "quantity", severity: "error", message: "Quantity must be positive." };
  }
  if (/\d+\s*-\s*\d+/.test(text) || /\babout\b|\bto taste\b/i.test(text)) {
    return {
      field: "quantity",
      severity: "warning",
      message: "Approximate quantities are accepted as notes, but deterministic nutrition needs exact weights."
    };
  }
  const numberPart = text.replace(quantityUnitPattern, "").trim();
  if ((numberPart.includes(",") && numberPart.includes(".")) || /^\d{1,3}(?:\.\d{3})+$/.test(numberPart)) {
    return {
      field: "quantity",
      severity: "warning",
      message: "Quantity separators are ambiguous; use a plain decimal value."
    };
  }
  if (!supportedQuantityPattern.test(text)) {
    return {
      field: "quantity",
      severity: "warning",
      message: "Quantity format is unusual; the backend will derive validated recipe weights."
    };
  }
  const quantity = parseQuantityNumber(text);
  if (quantity === null || quantity <= 0) {
    return { field: "quantity", severity: "error", message: "Quantity must be positive." };
  }
  if (quantity > 1_000_000) {
    return { field: "quantity", severity: "error", message: "Quantity exceeds the supported recipe limit." };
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
  if (parsed > 10_000) {
    return { field: "servings", severity: "error", message: "Servings exceed the supported limit." };
  }
  return null;
}

export function validateBuilderForm(form: BuilderForm): FormIssue[] {
  const issues: FormIssue[] = [];
  const seen = new Set<string>();

  if (form.ingredients.length === 0) {
    issues.push({
      field: "ingredients",
      severity: "error",
      message: "Add at least one ingredient."
    });
  }
  if (form.ingredients.length > 50) {
    issues.push({
      field: "ingredients",
      severity: "error",
      message: "A recipe can contain at most 50 requested ingredients."
    });
  }

  for (const ingredient of form.ingredients) {
    if (!ingredient.name.trim()) {
      issues.push({
        field: `ingredient-${ingredient.id}`,
        severity: "error",
        message: "Ingredient name is required."
      });
      continue;
    }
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
    if (form.mode === "strict" && ingredient.strictMatch === null) {
      issues.push({
        field: `ingredient-${ingredient.id}`,
        severity: "error",
        message: "Choose an available ingredient from the Strict list."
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
      // Strict and Fusion amounts are parsed server-side at request time, so an
      // approximate or ambiguous quantity would be rejected with a generic 422.
      const escalate = form.mode !== "flexible" && quantityIssue.severity === "warning";
      issues.push({
        ...quantityIssue,
        field: `quantity-${ingredient.id}`,
        severity: escalate ? "error" : quantityIssue.severity,
        message: escalate
          ? `${form.mode === "strict" ? "Strict" : "Fusion"} mode needs an exact numeric quantity with a supported unit.`
          : quantityIssue.message
      });
    }
    const backendAmount = buildBackendIngredientAmount(ingredient);
    if (backendAmount.length > 40) {
      issues.push({
        field: `quantity-${ingredient.id}`,
        severity: "error",
        message: "Quantity text must stay under 40 characters."
      });
    }
    if (form.mode === "strict") {
      const embeddedUnit = ingredient.quantity.trim().match(quantityUnitPattern)?.[1]?.toLocaleLowerCase();
      const selectedUnit = ingredient.unit.toLocaleLowerCase();
      const effectiveUnit = embeddedUnit === "cups" ? "cup" : embeddedUnit ?? selectedUnit;
      if (!strictMassUnits.has(effectiveUnit)) {
        issues.push({
          field: `unit-${ingredient.id}`,
          severity: "error",
          message: "Strict mode quantities must use g, kg, or mg."
        });
      } else if (embeddedUnit && effectiveUnit !== selectedUnit) {
        issues.push({
          field: `unit-${ingredient.id}`,
          severity: "error",
          message: "The quantity unit must match the selected unit."
        });
      } else {
        const quantity = parseQuantityNumber(ingredient.quantity);
        const gramsFactor = effectiveUnit === "kg" ? 1000 : effectiveUnit === "mg" ? 0.001 : 1;
        if (quantity !== null && quantity * gramsFactor > 1_000_000) {
          issues.push({
            field: `quantity-${ingredient.id}`,
            severity: "error",
            message: "Strict ingredient weight exceeds the supported recipe limit."
          });
        }
      }
    }
  }

  const servingIssue = validateServings(form.servings);
  if (servingIssue) {
    issues.push(servingIssue);
  }

  for (const preference of parseDietaryPreferences(form.dietaryPreferences)) {
    if (preference.length > 80) {
      issues.push({
        field: "dietary",
        severity: "error",
        message: "Each dietary preference must stay under 80 characters. Separate preferences with commas."
      });
      break;
    }
  }

  return issues;
}

export function buildBackendIngredients(form: BuilderForm): string[] {
  return form.ingredients
    .map((ingredient) => ingredient.name.trim().replace(/\s+/g, " "))
    .filter(Boolean);
}

function buildBackendIngredientAmount(ingredient: IngredientDraft): string {
  const quantity = ingredient.quantity.normalize("NFKC").replace(/\u2044/g, "/").trim();
  return quantityUnitPattern.test(quantity) ? quantity : `${quantity} ${ingredient.unit}`;
}

export function buildBackendIngredientAmounts(form: BuilderForm): string[] {
  return form.ingredients.map(buildBackendIngredientAmount);
}

export function buildBackendServings(form: BuilderForm): string {
  // The backend serving parser only accepts dot decimals; the form also allows
  // a comma decimal such as "0,5", so normalize before sending.
  return form.servings.trim().replace(",", ".");
}

export function parseDietaryPreferences(value: string): string[] {
  return Array.from(new Set(value
    .split(/[,;\n]/)
    .map((item) => item.trim())
    .filter(Boolean)))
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
