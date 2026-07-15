import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const recipeTitle = /Validated Provenance Bowl/i;
const flexibleEstimateWarning =
  /Estimated nutrition is approximate and was not verified against the ingredient dataset/i;

async function collectConsoleErrors(page: import("@playwright/test").Page) {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") {
      errors.push(message.text());
    }
  });
  page.on("pageerror", (error) => {
    errors.push(error.message);
  });
  return errors;
}

test("root loads with accessible landmarks and no console errors", async ({ page }) => {
  const errors = await collectConsoleErrors(page);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: /build recipes with nutrition provenance/i })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Mode" })).toBeVisible();
  const accessibilityScanResults = await new AxeBuilder({ page }).analyze();

  expect(accessibilityScanResults.violations).toEqual([]);
  expect(errors).toEqual([]);
});

test("strict flow generates dataset-derived provenance", async ({ page }) => {
  const errors = await collectConsoleErrors(page);

  await page.goto("/");
  await page.getByRole("button", { name: /generate recipe/i }).click();

  await expect(page.getByRole("heading", { name: recipeTitle })).toBeVisible();
  await expect(page.getByText("Validated dataset").first()).toBeVisible();
  await expect(page.getByText(/Calculation complete/i)).toBeVisible();
  expect(errors).toEqual([]);
});

test("strict flow rejects unknown ingredients without AI fallback", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("combobox", { name: "Ingredient 1" }).fill("unknown ingredient");
  await expect(page.getByText("Not found in the Strict ingredient list")).toBeVisible();
  await page.getByRole("button", { name: /generate recipe/i }).click();

  await expect(page.getByText("Choose an available ingredient from the Strict list.")).toBeVisible();
  await expect(page.getByRole("heading", { name: recipeTitle })).toHaveCount(0);
});

test("strict lookup suggests a supported ingredient and uses the selected value", async ({ page }) => {
  await page.goto("/");
  const ingredient = page.getByRole("combobox", { name: "Ingredient 1" });
  await ingredient.fill("chicken");
  await page.getByRole("option", { name: /Chicken breast, raw, skinless and boneless/i }).click();

  await expect(ingredient).toHaveValue("Chicken breast, raw, skinless and boneless");
  await expect(page.getByText(/Available in Strict: Chicken breast, raw, skinless and boneless/i)).toBeVisible();
  await page.getByRole("button", { name: /generate recipe/i }).click();
  await expect(page.getByRole("heading", { name: recipeTitle })).toBeVisible();
});

test("strict lookup exposes usable ingredients from the local dataset", async ({ page }) => {
  await page.goto("/");
  const ingredient = page.getByRole("combobox", { name: "Ingredient 1" });
  await ingredient.fill("sug");
  await page.getByRole("option", { name: /^Sugar/ }).click();

  await expect(ingredient).toHaveValue("Sugar");
  await expect(page.getByText("Available in Strict: Sugar")).toBeVisible();
});

test("strict lookup excludes a local ingredient with source nutrition errors", async ({ page }) => {
  await page.goto("/");
  const ingredient = page.getByRole("combobox", { name: "Ingredient 1" });
  await ingredient.fill("Rolled oats");

  await expect(page.getByText("Not found in the Strict ingredient list")).toBeVisible();
  await page.getByRole("button", { name: /generate recipe/i }).click();
  await expect(page.getByText("Choose an available ingredient from the Strict list.")).toBeVisible();
});

test("strict form blocks non-mass amounts before starting a job", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("radio", { name: /FLEXIBLE/i }).click();
  await page.getByLabel("Unit").first().selectOption("ml");
  await page.getByRole("radio", { name: /STRICT/i }).click();

  await page.getByRole("button", { name: /generate recipe/i }).click();

  await expect(page.getByText("Strict mode quantities must use g, kg, or mg.")).toBeVisible();
  await expect(page.getByRole("heading", { name: recipeTitle })).toHaveCount(0);
});

test("flexible flow labels AI-estimated nutrition", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("radio", { name: /FLEXIBLE/i }).click();
  await page.getByRole("textbox", { name: "Ingredient 1" }).fill("unknown ingredient");
  await page.getByRole("button", { name: /generate recipe/i }).click();

  await expect(page.getByRole("heading", { name: recipeTitle })).toBeVisible();
  await expect(page.getByText("Estimated nutrition").first()).toBeVisible();
  await expect(page.getByText(flexibleEstimateWarning)).toBeVisible();
});

test("generation loading state disables duplicate submit and then clears", async ({ page }) => {
  await page.goto("/");
  const generate = page.getByRole("button", { name: /generate recipe/i });

  await generate.click();

  await expect(generate).toBeDisabled();
  await expect(page.getByText(/Validating ingredients|Matching nutrition data|Creating the recipe/i).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: recipeTitle })).toBeVisible();
  await expect(generate).toBeEnabled();
});

test("mobile layout avoids horizontal overflow", async ({ page, isMobile }) => {
  await page.setViewportSize(isMobile ? { width: 390, height: 844 } : { width: 320, height: 568 });
  await page.goto("/");

  const hasOverflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
  expect(hasOverflow).toBe(false);
});
