import { createHmac } from "node:crypto";

import { expect } from "@playwright/test";

import { login, openFarm, PASSWORD, test } from "./helpers";
import { readQr } from "./qr-reader";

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
  await page.locator('input[type="file"]').first().setInputFiles("public/icon-512.png");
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

/** The squares of a QR code drawn by components/BuyerPage.tsx. */
function readSvg(svg: Element): boolean[][] {
  const size = Number(svg.getAttribute("viewBox")!.split(" ")[2]) - 8;
  const m = Array.from({ length: size }, () => Array<boolean>(size).fill(false));
  for (const [, x, y] of svg.querySelector("path")!.getAttribute("d")!.matchAll(/M(\d+) (\d+)/g)) m[Number(y) - 4][Number(x) - 4] = true;
  return m;
}

/** What an authenticator app shows for this key (RFC 6238). */
function phoneCode(key: string, later = 0) {
  const bits = [...key.replace(/\s/g, "")].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const secret = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const step = Buffer.alloc(8);
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + later));
  const mac = createHmac("sha1", secret).update(step).digest();
  return String((mac.readUInt32BE(mac[19] & 15) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

test("two-step sign-in asks for the code from the phone", async ({ page }) => {
  await login(page, "gita");
  await page.goto("/account");
  await page.getByRole("button", { name: "Switch on two-step sign-in" }).click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Your password").fill(PASSWORD);
  await box.getByRole("button", { name: "Continue" }).click();
  const key = (await box.locator(".font-mono").textContent())!;
  const dark = await box.getByRole("img", { name: "QR code" }).evaluate(readSvg);
  expect(readQr(dark)).toContain(`secret=${key.replace(/\s/g, "")}`); // what a phone reads from the square
  await box.getByLabel("Code from your phone").fill(phoneCode(key, -1));
  await box.getByRole("button", { name: "Switch on" }).click();
  await expect(box.getByLabel("Recovery codes").getByRole("listitem")).toHaveCount(8);
  await box.getByRole("button", { name: "I have written them down" }).click();
  await page.context().clearCookies();
  await page.goto("/login");
  await page.getByLabel("Username").fill("gita");
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("Code from your phone").fill("000000");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("The code is not right.")).toBeVisible();
  await page.getByLabel("Code from your phone").fill(phoneCode(key));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/farms/);
});

test("an order is delivered in parts, and each part is a sale", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.getByRole("link", { name: "Orders" }).click();
  const box = page.getByRole("dialog");
  await page.getByRole("button", { name: "Add order" }).click();
  await box.getByLabel("Buyer").fill("Hotel Test");
  await box.getByLabel(/^Crop/).selectOption({ label: "Cauliflower" });
  await box.getByLabel("Quantity (kg)").fill("50");
  await box.getByLabel(/^Agreed price/).fill("40");
  await box.getByRole("button", { name: "Save" }).click();
  await expect(box).toHaveCount(0);
  const row = page.getByRole("row", { name: /Hotel Test/ });
  await expect(row).toContainText("Open");
  await expect(page.getByText("Is there enough?")).toBeVisible();
  await row.getByRole("button", { name: "Deliver" }).click();
  await expect(box.getByLabel("Quantity (kg)")).toHaveValue("50");
  await box.getByLabel("Quantity (kg)").fill("20");
  await box.getByRole("button", { name: "Save delivery" }).click();
  await expect(box).toHaveCount(0);
  await expect(row).toContainText("30 kg");
  await row.getByRole("button", { name: "Deliver" }).click();
  await box.getByRole("button", { name: "Save delivery" }).click();
  await expect(row).toContainText("Delivered");
  await page.goto(page.url().replace("/orders", "/harvests"));
  await expect(page.getByRole("row", { name: /Hotel Test.*20 kg.*Rs 800/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /Hotel Test.*30 kg.*Rs 1,200/ })).toBeVisible();
});

test("the season review explains the profit, and marks numbers the AI made up", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.getByRole("link", { name: "Crop cycles", exact: true }).click();
  const answer = page.waitForResponse((r) => r.url().includes("/review/"));
  await page.getByRole("row").getByRole("link", { name: "Season review" }).first().click();
  const real = await (await answer).json();
  await expect(page.getByRole("row", { name: /Compared with the plan/ })).toContainText(/[+−]Rs/);
  const parts = Object.values(real.figures.why_profit_differs as Record<string, number>).reduce((a, b) => a + b, 0);
  expect(Math.abs(parts - real.figures.profit_difference)).toBeLessThan(4); // each part is rounded

  const headers = { "access-control-allow-origin": new URL(page.url()).origin, "access-control-allow-credentials": "true", "access-control-allow-headers": "authorization,content-type,idempotency-key" };
  const review = { content: "### Next time\n- Plan with Rs 99,999.", citations: [], strange_numbers: ["99,999"], old: false, created_at: "2026-12-26T00:00:00Z" };
  await page.route("**/review/**", (r) => r.fulfill({ headers, json: r.request().method() === "POST" ? review : { ...real, ai: true, review: null } }));
  await page.reload();
  await page.getByRole("button", { name: "Write the review" }).click();
  await expect(page.getByText("they are not in your records: 99,999")).toBeVisible();
  await expect(page.getByText("Plan with Rs 99,999.")).toBeVisible();
});

test("a photo of a soil report fills in the form for the person to check", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/fertilizer"));
  const headers = { "access-control-allow-origin": new URL(page.url()).origin, "access-control-allow-credentials": "true" };
  const sample = (name: string, ph: number, notes: string[] = []) => ({ name, notes, values: { ph, organic_matter_pct: 2.1, nitrogen_pct: null, phosphorus_kg_ha: null, potash_kg_ha: 180 } });
  await page.route("**/read-soil-report/", (r) =>
    r.request().method() === "OPTIONS"
      ? r.fulfill({ headers: { ...headers, "access-control-allow-headers": "authorization,content-type,idempotency-key" } })
      : r.fulfill({ headers, json: { is_report: true, lab: "Test Soil Lab", date: "2026-12-01", warnings: ["unsure"], samples: [sample("A", 5.1), sample("B", 6.3, ["phosphorus_unit"])] } }),
  );
  await page.getByRole("button", { name: "Photo of a report" }).click();
  const box = page.getByRole("dialog");
  await page.getByLabel("Photo of a report", { exact: true }).setInputFiles("public/icon-192.png");
  await expect(box.getByText("Some numbers were hard to read.")).toBeVisible();
  await expect(box.getByLabel("pH (optional)")).toHaveValue("5.1");
  await box.getByRole("button", { name: "B", exact: true }).click();
  await expect(box.getByLabel("pH (optional)")).toHaveValue("6.3");
  await expect(box.getByText("Phosphorus is not in kg per hectare")).toBeVisible();
  await box.getByLabel("pH (optional)").fill("6.4");
  await box.getByRole("button", { name: "Save" }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByRole("row", { name: /6.4 \(near neutral\)/ })).toBeVisible();
});

test("the harvest page says how much may still come, also to a worker", async ({ page }) => {
  await login(page, "ram");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/harvests"));
  const rows = page.locator("section", { hasText: "What may still come" }).getByRole("row");
  await expect(rows.nth(1)).toBeVisible();
  const before = await rows.nth(1).getByRole("cell").nth(1).innerText();
  await page.getByRole("button", { name: "Record harvest" }).click();
  const box = page.getByRole("dialog");
  const crop = (await rows.nth(1).getByRole("cell").first().innerText()).split(" · ")[0];
  const option = await box.getByRole("combobox").locator("option", { hasText: crop }).first().getAttribute("value");
  await box.getByRole("combobox").selectOption(option!);
  await box.getByLabel("Quantity (kg)").fill("7");
  await box.getByRole("button", { name: "Save" }).click();
  await expect(rows.nth(1).getByRole("cell").nth(1)).not.toHaveText(before); // counted at once
});

test("an expense whose answer got lost is saved once when Save is pressed again", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/expenses"));
  let sent = 0;
  await page.route("**/api/expenses/", async (r) => {
    if (r.request().method() !== "POST") return r.continue();
    if (sent++) return r.continue();
    // Saved by the server, but on the way back something answers with an error. Made outside the browser, so with the test server's own port.
    const saved = await r.fetch({ url: r.request().url().replace("localhost:8000", `127.0.0.1:${process.env.E2E_API_PORT ?? "8000"}`) });
    expect(saved.status()).toBe(201);
    return r.fulfill({ status: 504, headers: { "access-control-allow-origin": "*" }, body: "" });
  });
  const what = `Lost answer ${Date.now()}`;
  await page.getByRole("button", { name: "Add expense" }).click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Category").selectOption("other");
  await box.getByLabel("Description").fill(what);
  await box.getByLabel(/^Amount/).fill("321");
  await box.getByRole("button", { name: "Save" }).click();
  await expect(box.getByText("Request failed (504)")).toBeVisible();
  await box.getByRole("button", { name: "Save" }).click();
  await expect(box).toHaveCount(0);
  expect(sent).toBe(2);
  await expect(page.getByRole("row", { name: new RegExp(what) })).toHaveCount(1);
});

test("a new farm says what to do first where nothing can be recorded yet", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Your name").fill("Nita");
  await page.getByLabel("Farm business name").fill("Nita Tarkari");
  await page.getByLabel("Username").fill(`nita${Date.now()}`);
  await page.getByLabel("Password").fill("Str0ngpass!x");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "New farm" }).click();
  await page.getByLabel("Farm name").fill("Nita farm");
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByText("Nita farm").first().click();
  await expect(page.getByText("Namaste, Nita")).toBeVisible();
  const farm = page.url().replace(/\/$/, "");
  for (const [path, text] of [["season", /belong to a crop/], ["report", /belong to a crop/], ["rotation", /field by field/], ["fertilizer", /belongs to a field/], ["inventory", /Add an item to the store/], ["loans", /Add a loan above/]] as const) {
    await page.goto(`${farm}/${path}`);
    await expect(page.getByText(text).first()).toBeVisible();
  }
  await page.goto(`${farm}/harvests`);
  await expect(page.getByText(/belong to a crop/)).toHaveCount(2); // harvests and sales
  await page.getByRole("button", { name: "Add a growing crop" }).first().click();
  await page.getByRole("button", { name: "Add crop cycle" }).click();
  await expect(page.getByRole("dialog").getByText("Crop", { exact: true })).toBeVisible();
});

test("an error message names the field in plain words, in both languages", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.goto(`${page.url().replace(/\/$/, "")}/expenses`);
  await page.getByRole("button", { name: "Add expense" }).click();
  await page.getByLabel("Amount (Rs)").fill("100");
  await page.getByLabel("Paid so far (Rs)").fill("500");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Amount paid: Paid amount cannot be more than the total (Rs 100).")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "नेपाली" }).first().click();
  await page.getByRole("button", { name: "खर्च थप्नुहोस्" }).click();
  await page.getByLabel(/^रकम/).fill("123456789012");
  await page.getByRole("button", { name: "सेभ गर्नुहोस्" }).click();
  await expect(page.getByText("रकम: यो संख्या धेरै ठूलो भयो।")).toBeVisible();
});

test("expenses and sales made without internet are sent later, each once", async ({ page, context }) => {
  await login(page, "sita");
  await openFarm(page);
  const farm = page.url().replace(/\/?$/, "");
  const what = `Rope ${Date.now()}`;
  await page.goto(`${farm}/harvests`);
  await expect(page.locator("table").nth(1)).toBeVisible();
  await expect.poll(() => page.evaluate(async (u) => !!(await caches.match(new URL(u).pathname + "/expenses")) && !!(await caches.match(new URL(u).pathname + "/harvests")), farm)).toBe(true);
  await page.waitForLoadState("networkidle");

  await context.setOffline(true);
  await page.goto(`${farm}/expenses`);
  await expect(page.getByText("This list needs internet.")).toBeVisible(); // the amounts are not kept on the phone
  // Two ropes for the same price on one day are two records.
  for (let i = 0; i < 2; i++) {
    await page.getByRole("button", { name: "Add expense" }).click();
    await page.getByLabel("Description").fill(what);
    await page.getByLabel("Amount (Rs)").fill("120");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  }
  await page.goto(`${farm}/harvests`);
  await page.getByRole("button", { name: "Record sale" }).click();
  await page.getByLabel("Buyer (optional)").fill(what);
  await page.getByLabel("Quantity (kg)").fill("1");
  await page.getByLabel("Price you received (Rs/kg)").fill("31");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("3 records are waiting to be sent.")).toBeVisible();

  await context.setOffline(false);
  await expect(async () => {
    const again = page.getByRole("button", { name: "Send now" });
    if (await again.isVisible()) await again.click({ timeout: 1000 }).catch(() => {});
    await expect(page.getByText(/waiting to be sent/)).toHaveCount(0, { timeout: 2000 });
  }).toPass({ timeout: 30_000 });
  await expect(page.getByText(what)).toHaveCount(1);
  await page.goto(`${farm}/expenses`);
  await expect(page.getByText(what)).toHaveCount(2);
});

test("expenses kept in Excel are brought in, and not twice", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/expenses"));
  const what = `Net ${Date.now()}`;
  const file = (text: string, name = "costs.csv") => ({ name, mimeType: "text/csv", buffer: Buffer.from(text) });
  const csv = `Date,Item,Cost\n2026-11-02,${what},750\n2026-11-03,${what} poles,1200\nTotal,,1950\n`;
  const input = page.getByLabel("Expenses file");
  const box = page.getByRole("dialog");

  await page.getByRole("button", { name: "From Excel" }).click();
  await input.setInputFiles(file("PK", "costs.xlsx"));
  await expect(box.getByText("This is an Excel workbook.")).toBeVisible();
  await input.setInputFiles(file("one,two\n1,2"));
  await expect(box.getByText("No columns for the date and the amount were found.")).toBeVisible();
  await input.setInputFiles(file(csv));
  await expect(box.getByText("Row 4: the date is not clear")).toBeVisible();
  await expect(box.getByText("Rs 1,950.00")).toBeVisible();
  await box.getByLabel("Row 3").uncheck();
  await box.getByRole("button", { name: "Save 1 row" }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByText(what)).toHaveCount(1);

  // The same file again: the saved row is not ticked, the other one is.
  await page.getByRole("button", { name: "From Excel" }).click();
  await input.setInputFiles(file(csv));
  await expect(box.getByText("Rows that you already have: 1.")).toBeVisible();
  await expect(box.getByLabel("Row 2")).not.toBeChecked();
  await box.getByRole("button", { name: "Save 1 row" }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByText(what)).toHaveCount(2);
});

test("harvests and then sales are brought in from Excel", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/harvests"));
  const buyer = `Hotel ${Date.now()}`;
  const file = (text: string) => ({ name: "records.csv", mimeType: "text/csv", buffer: Buffer.from(text) });
  const box = page.getByRole("dialog");
  const sales = `Date,Crop,Buyer,Quantity,Rate,Received\n2026-12-20,Potato,${buyer},9876543,30,\n`;
  await page.getByRole("button", { name: "From Excel" }).nth(1).click();
  await page.getByLabel("Sales file").setInputFiles(file(sales));
  await box.getByRole("button", { name: "Save 1 row" }).click();
  await expect(box.getByText(/Row 2: Quantity \(kg\): Only .* kg of this crop is harvested/i)).toBeVisible(); // more than was picked
  await page.getByLabel("Sales file").setInputFiles(file(""));
  await expect(box.getByText("The columns date, crop, quantity and price were not all found.")).toBeVisible();
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: "From Excel" }).first().click();
  await page.getByLabel("Harvests file").setInputFiles(file(`Date,Crop,Quantity (quintal),Grade\n2026-12-20,Potato,1.27,Z9\n`));
  await expect(box.getByText("127 kg").first()).toBeVisible();
  await box.getByRole("button", { name: "Save 1 row" }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByRole("row", { name: /127 kg Z9/ })).toBeVisible();

  await page.getByRole("button", { name: "From Excel" }).nth(1).click();
  await page.getByLabel("Sales file").setInputFiles(file(sales.replace("9876543", "127")));
  await expect(box.getByText("Rs 3,810.00")).toBeVisible();
  await box.getByRole("button", { name: "Save 1 row" }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByText(buyer)).toHaveCount(1);
});

test("a photo of a notebook page fills in expenses, and money received is left out", async ({ page }) => {
  const base = { category: "other", crop: "", direction: "out", hard: false, saved_before: false };
  const lines = [
    { ...base, date: "2026-11-19", what: "Urea 2 bags", amount: 1900, category: "fertilizer", crop: "Potato" },
    { ...base, date: "2026-11-19", what: "Cabbage sold", amount: 1600, direction: "in" },
    { ...base, date: null, what: "Rope", amount: 460, hard: true },
  ];
  await page.route("**/read-notebook/", (r) => r.fulfill({ headers: { "access-control-allow-origin": "*" }, json: { is_notebook: true, lines, total: 2360, dates_were_bs: true, warnings: ["no_date"] } }));
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/expenses"));
  await page.getByRole("button", { name: "Photo of a notebook" }).click();
  const box = page.getByRole("dialog");
  await expect(box.getByText(/goes to Google Gemini/)).toBeVisible();
  await page.getByLabel("Photo of a notebook").setInputFiles("public/icon-512.png");
  await expect(box.getByText(/looks like money you received/)).toBeVisible();
  await expect(box.getByLabel("Save line 2")).not.toBeChecked();
  await expect(box.getByLabel("Crop, line 1")).not.toHaveValue(""); // the potato of this farm
  const save = box.getByRole("button", { name: "Save 2 expenses" });
  await expect(save).toBeDisabled(); // the rope has no date
  await box.getByRole("group", { name: "Date, line 3" }).locator("input").first().fill("2026-11-20");
  const item = `Rope ${Date.now()}`;
  await box.getByLabel("Item, line 3").fill(item);
  await save.click();
  await expect(box).toHaveCount(0);
  await expect(page.getByRole("row", { name: item })).toContainText("460");
});

test("on a small phone every button is fully on the screen, in both languages", async ({ page }) => {
  test.setTimeout(240_000);
  await login(page, "sita");
  await openFarm(page);
  const farm = new URL(page.url()).pathname.replace(/\/$/, "");
  await expect(page.locator('a[href$="/expenses"]').first()).toBeAttached();
  const links = await page.locator("aside a, nav a").evaluateAll((all) => all.map((a) => new URL((a as HTMLAnchorElement).href).pathname));
  const paths = [...new Set(["/dashboard", farm, `${farm}/expenses`, `${farm}/harvests`, ...links])].filter((p) => p !== "/");
  expect(paths.length).toBeGreaterThan(15);
  await page.setViewportSize({ width: 360, height: 800 });
  for (const lang of ["English", "नेपाली"]) {
    await page.getByRole("button", { name: lang }).first().click();
    for (const path of paths) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      const cut = await page.locator("main button:visible, main a:visible, main h1, main h2").evaluateAll((all) =>
        all
          .filter((e) => {
            for (let p = e.parentElement; p; p = p.parentElement) if (["auto", "scroll"].includes(getComputedStyle(p).overflowX)) return false; // a table that scrolls
            const r = e.getBoundingClientRect();
            return r.width > 0 && (r.right > innerWidth + 1 || r.left < -1 || (e.tagName === "BUTTON" && (e.scrollHeight > e.clientHeight + 4 || e.scrollWidth > e.clientWidth + 4)));
          })
          .map((e) => e.textContent!.slice(0, 40)),
      );
      expect.soft(cut, `${path} in ${lang}`).toEqual([]);
    }
  }
});

test("a soil sensor is connected, taught what is dry and wet, and warns", async ({ page, request }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/sensors"));
  await page.getByRole("button", { name: "Add sensor" }).click();
  const name = `Probe ${Date.now()}`;
  await page.getByLabel("Name").fill(name);
  await page.getByLabel(/^Water below/).fill("40");
  await page.getByRole("button", { name: "Save" }).click();
  const card = page.locator("section", { hasText: name });
  await expect(card.getByText(/Nothing received yet/)).toBeVisible();
  await card.getByRole("button", { name: "Connect the board" }).click();
  const box = page.getByRole("dialog");
  await box.getByRole("button", { name: "Make a key" }).click();
  const program = await box.getByLabel("Program for the board").innerText();
  const key = program.match(/KEY = "(.+?)"/)![1], url = program.match(/URL = "(.+?)"/)![1].replace(":8000", `:${process.env.E2E_API_PORT ?? 8000}`);
  await page.keyboard.press("Escape");
  const send = async (raw: number) => {
    const r = await request.post(url, { headers: { "X-Sensor-Key": key }, data: { raw } });
    expect(r.status()).toBe(200);
    await page.reload();
  };
  expect((await request.post(url, { headers: { "X-Sensor-Key": "wrong" }, data: { raw: 1 } })).status()).toBe(401);
  await send(2900);
  await card.getByRole("button", { name: "Dry now" }).click();
  await send(1300);
  await card.getByRole("button", { name: "Wet now" }).click();
  await expect(card.getByText("100%")).toBeVisible();
  await expect(card.getByText("Moist enough")).toBeVisible();
  await send(2500);
  await expect(card.getByText("25%")).toBeVisible();
  await expect(card.getByText("Too dry: water this field")).toBeVisible();
  await page.getByRole("button", { name: /notifications/i }).first().click();
  await expect(page.getByText(/is dry: the sensor reads 25%, and you water below 40%/).first()).toBeVisible();
});

test("a price alert is added, changed and listed on the market page", async ({ page }) => {
  await login(page, "sita");
  await openFarm(page);
  await page.goto(page.url().replace(/\/?$/, "/market"));
  await page.getByRole("button", { name: "Add price alert" }).click();
  await page.getByLabel("Crop").selectOption({ index: 1 });
  await page.getByLabel("Tell me when").selectOption("true");
  await page.getByLabel("Price in Rs per kg").fill("12");
  await page.getByRole("button", { name: "Save" }).click();
  const row = page.getByRole("row", { name: /it falls to Rs 12/ });
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "Edit" }).click();
  await expect(page.getByLabel("Tell me when")).toHaveValue("true");
  await page.getByLabel("Price in Rs per kg").fill("13");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("row", { name: /it falls to Rs 13/ })).toBeVisible();
});

test("a field is measured by walking its corners, and the position never leaves the phone", async ({ page, context }) => {
  await context.grantPermissions(["geolocation"]);
  const go = (e: number, n: number, accuracy = 3) =>
    context.setGeolocation({ latitude: 28.2 + n / 111195, longitude: 81.69 + e / (111195 * Math.cos((28.2 * Math.PI) / 180)), accuracy });
  const sent: string[] = [];
  page.on("request", (r) => sent.push(r.url() + (r.postData() ?? "")));
  await go(0, 0);
  await login(page, "sita");
  await openFarm(page);
  await page.getByRole("button", { name: "Add field" }).first().click();
  await page.getByLabel("Field name").fill("Walked");
  await page.getByRole("button", { name: "Measure by walking" }).click();
  await expect(page.getByText("0 corners marked")).toBeVisible();
  const corner = page.getByRole("button", { name: "Mark this corner" });
  // The test browser reports a place once, so it is told again while the farmer stands there.
  const mark = async (e: number, n: number, acc = 3) => {
    await go(e, n, acc);
    await corner.click();
    await page.waitForTimeout(500);
    await go(e + 0.01, n, acc);
    await expect(corner).toBeEnabled({ timeout: 15000 });
  };
  await mark(0, 0);
  await mark(100, 0);
  await mark(50, 50, 60);
  await expect(page.getByText(/this corner was not marked/)).toBeVisible();
  await mark(100, 50);
  // Closing the window by mistake loses nothing.
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Add field" }).first().click();
  await page.getByLabel("Field name").fill("Walked");
  await page.getByRole("button", { name: "Measure by walking" }).click();
  await mark(0, 50);
  await expect(page.getByText(/4 corners marked/)).toBeVisible();
  await page.screenshot({ path: process.env.SHOT ?? "test-results/walk.png" });
  await page.getByRole("button", { name: "Use this area" }).click();
  const value = Number(await page.getByLabel(/^Area/).inputValue());
  expect([0.5, 0.5 / 0.050872, 0.5 / 0.0338632, 0.5 / 0.677263].some((x) => Math.abs(value - x) / x < 0.01)).toBe(true);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("cell", { name: "Walked" })).toBeVisible();
  expect(sent.filter((s) => s.includes("28.2") || s.includes("81.69"))).toEqual([]);
});
