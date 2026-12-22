import { expect, test, type Page } from "@playwright/test";

// Demo logins come from backend seed_demo (all records are made up).
const PASSWORD = "krishios-demo-2026";

async function login(page: Page, user: string) {
  await page.goto("/login");
  await page.getByLabel("Username").fill(user);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/farms/);
}

async function openFarm(page: Page) {
  await page.getByText("Kohalpur farm").first().click();
  await expect(page.getByText(/Namaste/)).toBeVisible();
}

test("wrong password is refused", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Username").fill("sita");
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Wrong username or password.")).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("owner sees the season figures on the dashboard", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await expect(page.getByText("Winter 2026 plan").first()).toBeVisible();
  // Totals of the records seed_demo creates (a fresh copy is made for every run).
  await expect(page.getByText("Rs 5,49,536")).toBeVisible(); // total spent
  await expect(page.getByText("Rs 6,09,187")).toBeVisible(); // sales recorded
  await expect(page.getByText("Low stock: Urea (10 kg)")).toBeVisible();
});

test("worker does not see money", async ({ page }) => {
  await login(page, "ram");
  await openFarm(page);
  await expect(page.getByText("Harvested so far")).toBeVisible();
  await expect(page.getByText("Total spent")).toHaveCount(0);
  await expect(page.getByText("Rs 5,49,536")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Expenses" })).toHaveCount(0);
});

test("planner offers three plans and saves the safer one", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.getByRole("link", { name: "Crop planner" }).click();
  await page.getByLabel("Budget for this season (Rs)").fill("200000");
  await page.getByRole("button", { name: "Find the best plans" }).click();
  await expect(page.getByRole("radio")).toHaveCount(3, { timeout: 30_000 });
  await expect(page.getByRole("radio", { name: /Balanced/ })).toHaveAttribute("aria-checked", "true");
  await expect(page.getByText("Chance of loss").first()).toBeVisible();
  await page.getByRole("radio", { name: /Safer/ }).click();
  await page.getByRole("button", { name: "Save as draft plan" }).click();
  await expect(page).toHaveURL(/\/plans\/\d+/);
  await expect(page.getByText(/Safer/).first()).toBeVisible();
});

test("Copilot answers from the farm records without Gemini", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.getByRole("main").getByRole("link", { name: "Ask Copilot" }).click();
  await page.getByPlaceholder("Ask in English or नेपाली…").fill("How much have I spent on cauliflower?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/Spent on Cauliflower: Rs [\d,]+/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Offline mode/).first()).toBeVisible();
});

test("the app switches to Nepali", async ({ page }) => {
  await login(page, "sita");
  await page.getByRole("button", { name: "नेपाली" }).click();
  await openFarmNe(page);
});

async function openFarmNe(page: Page) {
  await page.getByText("Kohalpur farm").first().click();
  await expect(page.getByText("नमस्ते", { exact: false }).first()).toBeVisible();
  await expect(page.getByText("ड्यासबोर्ड", { exact: false }).first()).toBeVisible();
}
