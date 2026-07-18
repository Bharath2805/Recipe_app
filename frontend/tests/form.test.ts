import { describe, expect, it } from "vitest";
import {
  BuilderForm,
  buildBackendIngredientAmounts,
  buildBackendIngredients,
  buildBackendServings,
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
  it.each(["250 g", "250g", "0.25 kg", "0,25 kg", "1,000 g", "1/2 kg", "1 / 2 kg", "2 1/2 cups", "1/2", "½ kg", "⅓ kg"])(
    "accepts exact quantity %s",
    (quantity) => {
      expect(validateQuantity(quantity)).toBeNull();
    }
  );

  it.each(["200-250 g", "about 200 g", "to taste", "a pinch", "1e999", "1.000 g", "1,000.5 g"])(
    "warns on uncertain quantity %s",
    (quantity) => {
      expect(validateQuantity(quantity)).toMatchObject({ severity: "warning" });
    }
  );

  it.each(["", "0", "0.0 g", "0/2 kg", "1/0 kg", "-1", "NaN", "Infinity", "-Infinity"])("rejects invalid quantity %s", (quantity) => {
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

  it("requires an available lookup choice only in strict mode", () => {
    const form = formWith([{ name: "milk" }]);
    form.ingredients[0].strictMatch = null;

    expect(validateBuilderForm(form)).toContainEqual({
      field: `ingredient-${form.ingredients[0].id}`,
      severity: "error",
      message: "Choose an available ingredient from the Strict list."
    });

    form.mode = "flexible";
    expect(validateBuilderForm(form).some((issue) => issue.message.includes("Strict list"))).toBe(false);
  });

  it("requires every ingredient row and exact mass amounts in strict mode", () => {
    const form = formWith([{ name: "apple", quantity: "2 cups" }, { name: "" }]);

    const issues = validateBuilderForm(form);

    expect(issues.some((issue) => issue.message === "Ingredient name is required.")).toBe(true);
    expect(issues.some((issue) => issue.message === "Strict mode quantities must use g, kg, or mg.")).toBe(true);
  });

  it("serializes ingredient amounts in row order without duplicating embedded units", () => {
    const form = formWith([
      { name: "apple", quantity: "100" },
      { name: "rice", quantity: "0.25 kg" }
    ]);
    form.ingredients[1].unit = "kg";

    expect(buildBackendIngredientAmounts(form)).toEqual(["100 g", "0.25 kg"]);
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

  it("escalates approximate quantities to errors in fusion mode", () => {
    const form = formWith([{ name: "apple", quantity: "200-250 g" }]);
    form.mode = "fusion";

    const issues = validateBuilderForm(form);

    expect(issues.some(
      (issue) =>
        issue.severity === "error" &&
        issue.message === "Fusion mode needs an exact numeric quantity with a supported unit."
    )).toBe(true);
  });

  it("keeps approximate quantities as warnings in flexible mode", () => {
    const form = formWith([{ name: "apple", quantity: "about 200 g" }]);
    form.mode = "flexible";

    const issues = validateBuilderForm(form);

    expect(issues.filter((issue) => issue.severity === "error")).toHaveLength(0);
    expect(issues.some((issue) => issue.severity === "warning")).toBe(true);
  });

  it("rejects quantity text that exceeds the backend amount limit", () => {
    const form = formWith([{ name: "apple", quantity: `${"1".repeat(45)} g` }]);
    form.mode = "flexible";

    expect(validateBuilderForm(form)).toContainEqual(
      expect.objectContaining({
        severity: "error",
        message: "Quantity text must stay under 40 characters."
      })
    );
  });

  it("rejects over-long dietary preferences before the backend does", () => {
    const form = formWith([{ name: "apple" }]);
    form.mode = "flexible";
    form.dietaryPreferences = `vegan, ${"very ".repeat(20)}high protein`;

    expect(validateBuilderForm(form)).toContainEqual(
      expect.objectContaining({ field: "dietary", severity: "error" })
    );
  });

  it("normalizes comma-decimal servings for the backend", () => {
    const form = formWith([{ name: "apple" }], "0,5");

    expect(buildBackendServings(form)).toBe("0.5");
    expect(buildBackendServings(formWith([{ name: "apple" }], " 4 servings "))).toBe("4 servings");
  });

  it("limits dietary preferences and removes blanks", () => {
    expect(parseDietaryPreferences("gluten free, high protein;\n vegetarian")).toEqual([
      "gluten free",
      "high protein",
      "vegetarian"
    ]);
    expect(parseDietaryPreferences("vegan, vegan; high protein")).toEqual(["vegan", "high protein"]);
    expect(parseDietaryPreferences(Array.from({ length: 24 }, (_, index) => `p${index}`).join(","))).toHaveLength(20);
  });
});
