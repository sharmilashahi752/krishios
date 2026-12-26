import { expect, test as base, type Page } from "@playwright/test";

// Demo logins come from backend seed_demo (all records are made up).
export const PASSWORD = "krishios-demo-2026";

export async function login(page: Page, user: string) {
  await page.goto("/login");
  await page.getByLabel("Username").fill(user);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/farms/);
}

export async function openFarm(page: Page) {
  await page.getByText("Kohalpur farm").first().click();
  await expect(page.getByText(/Namaste/)).toBeVisible();
}

// The browser rules in next.config.ts must not block anything the pages need.
export const test = base.extend<{ rules: void }>({
  rules: [
    async ({ page }, use) => {
      const blocked: string[] = [];
      page.on("console", (m) => m.text().includes("Content Security Policy") && blocked.push(m.text()));
      await use();
      expect(blocked).toEqual([]);
    },
    { auto: true },
  ],
});
