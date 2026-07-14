import { describe, expect, it } from "vitest";
import {
  BuilderForm,
  buildBackendIngredients,
  createIngredientDraft,
  parseDietaryPreferences,
  validateBuilderForm,
  validateQuantity,
  validateServings
} from "../src/lib/form";

function formWith(ingredients: Array<{ name: string; quantity?: string }>, servings = "4"): BuilderForm {
  return {
    ingredients: ingredients.map((ingredient) =>
      createIngredientDraft({
        name: ingredient.name,
        quantity: ingredient.quantity ?? "100 g"
      })
    ),
    mode: "strict",
    cuisine: "WORLD",
    mealType: "DINNER",
    servings,
    dietaryPreferences: "",
    persist: false
  };
}

describe("form validation", () => {
  it.each(["250 g", "250g", "0.25 kg", "0,25 kg", "1,000 g", "1.000 g", "1/2 kg", "1 / 2 kg", "1/2", "½ kg"])(
    "accepts exact quantity %s",
    (quantity) => {
      expect(validateQuantity(quantity)).toBeNull();
    }
  );

  it.each(["200-250 g", "about 200 g", "to taste", "a pinch", "1e999"])(
    "warns on uncertain quantity %s",
    (quantity) => {
      expect(validateQuantity(quantity)).toMatchObject({ severity: "warning" });
    }
  );

  it.each(["", "0", "-1", "NaN", "Infinity", "-Infinity"])("rejects invalid quantity %s", (quantity) => {
    expect(validateQuantity(quantity)).toMatchObject({ severity: "error" });
  });

  it.each(["4", "4 servings", "0,5"])("accepts serving value %s", (servings) => {
    expect(validateServings(servings)).toBeNull();
  });

  it.each(["0", "-1", "1/2", "two", "4-6", "NaN", "Infinity"])("rejects serving value %s", (servings) => {
    expect(validateServings(servings)).toMatchObject({ severity: "error" });
  });

  it("detects duplicates, control characters, and too-short names", () => {
    const issues = validateBuilderForm(formWith([{ name: "apple" }, { name: " Apple " }, { name: "a" }, { name: "milk\ncream" }]));

    expect(issues.some((issue) => issue.message === "Duplicate ingredients are not supported.")).toBe(true);
    expect(issues.some((issue) => issue.message === "Ingredient names need at least two characters.")).toBe(true);
    expect(issues.some((issue) => issue.message === "Ingredient names cannot contain control characters.")).toBe(true);
  });

  it("keeps potentially hostile text as text and preserves backend ingredient names", () => {
    const form = formWith([
      { name: '<script>alert("test")</script>' },
      { name: "<img src=x onerror=alert(test)>" },
      { name: "äpple" }
    ]);

    expect(validateBuilderForm(form).filter((issue) => issue.severity === "error")).toHaveLength(0);
    expect(buildBackendIngredients(form)).toEqual([
      '<script>alert("test")</script>',
      "<img src=x onerror=alert(test)>",
      "äpple"
    ]);
  });

  it("limits dietary preferences and removes blanks", () => {
    expect(parseDietaryPreferences("gluten free, high protein;\n vegetarian")).toEqual([
      "gluten free",
      "high protein",
      "vegetarian"
    ]);
    expect(parseDietaryPreferences(Array.from({ length: 24 }, (_, index) => `p${index}`).join(","))).toHaveLength(20);
  });
});
