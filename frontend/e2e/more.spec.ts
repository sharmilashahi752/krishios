import { expect } from "@playwright/test";

import { login, openFarm, test } from "./helpers";

test("a photo of a bill fills in expenses, and only what the person leaves is saved", async ({ page }) => {
  // No Gemini in the tests: what it read is made up here, checking and saving are real.
  const lines = [
    { what: "Urea 2 bags", category: "fertilizer", amount: 1500 },
    { what: "Tomato seed", category: "seed", amount: 580 },
    { what: "Tea", category: "other", amount: 20 },
  ];
  let read = 0;
  await page.route("**/read-bill/", (r) => {
    read += 1;
    return r.fulfill({ headers: { "access-control-allow-origin": "*" }, json: { is_bill: true, shop: "Test Agrovet", date: "2026-12-20", date_was_bs: true, lines, total: 2020, paid: null, warnings: ["does_not_add_up"] } });
  });
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/expenses"));
  await page.getByRole("button", { name: "Photo of a bill" }).click();
  const box = page.getByRole("dialog");
  await expect(box.getByText(/goes to Google Gemini/)).toBeVisible();
  expect(read).toBe(0);
  await page.locator('input[type="file"]').setInputFiles("public/icon-512.png");
  await expect(box.getByText(/was read as Rs 2,020.00/)).toBeVisible();
  await box.getByLabel("Amount in Rs, line 2").fill("500"); // the misread number
  await expect(box.getByText(/was read as/)).toHaveCount(0);
  await box.getByRole("button", { name: "Leave this line out" }).last().click();
  await box.getByLabel("Paid so far (Rs)").fill("1600");
  await box.getByRole("button", { name: "Save 2 expenses" }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByRole("row", { name: /Urea 2 bags.*Test Agrovet.*Rs 1,500/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /Tomato seed.*Test Agrovet.*Rs 500.*Rs 400/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /Tea/ })).toHaveCount(0);
});

test("the dose of a soil test goes into the fertiliser calculator", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/fertilizer"));
  await page.getByRole("button", { name: "Add soil test" }).click();
  const box = page.getByRole("dialog");
  await box.getByRole("button", { name: "Save" }).click();
  await expect(box.getByText("Fill in at least one number from the soil test.")).toBeVisible();
  await box.getByLabel("pH (optional)").fill("5.6");
  await box.getByLabel(/^Nitrogen \(N\)/).fill("100");
  await box.getByLabel(/^Phosphorus/).fill("46");
  await box.getByLabel(/^Potash/).fill("60");
  await box.getByRole("button", { name: "Save" }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByRole("row", { name: /5.6 \(acid\)/ })).toBeVisible();
  await page.getByRole("button", { name: /Use the dose from your soil test/ }).click();
  await expect(page.getByLabel(/^Nitrogen \(N\)/)).toHaveValue("100");
  await expect(page.getByText("Urea (46-0-0)")).toBeVisible();
});

test("the farm statement adds up, prints on its own, and keeps a chosen period", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.getByRole("link", { name: "Farm statement" }).click();
  await expect(page.getByText("Statement of farm income and costs")).toBeVisible();
  await page.getByLabel("Period").selectOption("own");
  await page.getByLabel("From").fill("2020-01-01");
  await expect(page.getByText("Rs 6,34,187")).toBeVisible(); // all sales of the demo farm and its subsidy
  await page.emulateMedia({ media: "print" });
  await expect(page.getByLabel("Period")).toBeHidden();
  await expect(page.getByRole("link", { name: "Expenses" })).toBeHidden();
  await expect(page.getByText("Signature")).toBeVisible();
});

test("an owner of two farms sees them together, a worker does not", async ({ page }) => {
  await login(page, "sita");
  await expect(page.getByText("All farms together")).toHaveCount(0);
  await page.getByRole("button", { name: "New farm" }).click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Farm name").fill("River farm");
  await box.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("All farms together")).toBeVisible();
  const total = page.getByRole("row", { name: /^Together/ });
  await expect(total).toContainText("Rs 6,09,187");
  await page.getByRole("link", { name: "River farm" }).first().click();
  await expect(page.getByText(/Namaste/)).toBeVisible();
  await page.context().clearCookies();
  await login(page, "ram");
  await expect(page.getByText("River farm").first()).toBeVisible();
  await expect(page.getByText("All farms together")).toHaveCount(0);
});
