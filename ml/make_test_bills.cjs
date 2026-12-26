// Draws made-up shop bills with known numbers, to measure how well KrishiOS reads them (test_bill_reading.py).
// Run from frontend/: node ../ml/make_test_bills.cjs <folder>. No real shop, person or bill is used.
const fs = require("fs"), path = require("path");
const { chromium } = require(require.resolve("@playwright/test", { paths: [process.cwd()] }));
const out = process.argv[2];
const NE = (s) => String(s).replace(/\d/g, (d) => "०१२३४५६७८९"[d]);
const money = (n) => n.toLocaleString("en-IN");
const L = (what, ne, category, qty, unit, price) => ({ what, ne, category, qty, unit, price, amount: qty * price });
const UREA = L("Urea", "युरिया", "fertilizer", 2, "bag", 950), DAP = L("DAP", "डीएपी", "fertilizer", 1, "bag", 2650);
const SEED = L("Tomato seed 10 g", "गोलभेंडाको बीउ १० ग्राम", "seed", 3, "pkt", 420), CAB = L("Cabbage seed", "बन्दाको बीउ", "seed", 2, "pkt", 285);
const MANC = L("Mancozeb 75 WP 500 g", "म्यान्कोजेब ५०० ग्राम", "pesticide", 2, "pkt", 460), SPRAY = L("Knapsack sprayer 16 L", "स्प्रेयर १६ लिटर", "equipment", 1, "pc", 3850);
const PIPE = L("Drip pipe 16 mm", "थोपा सिँचाइ पाइप", "irrigation", 100, "m", 18), TRACTOR = L("Transport by tractor", "ट्याक्टर भाडा", "transport", 1, "trip", 1500);
const SHOPS = [["Sunaulo Test Agrovet", "सुनौलो परीक्षण एग्रोभेट"], ["Hariyo Namuna Krishi Pasal", "हरियो नमुना कृषि पसल"]];
const FONTS = { print: "Arial", mono: "Consolas", hand: "'Ink Free'", hand2: "'Segoe Print'", ne: "'Nirmala UI'" };
const cases = [
  { lines: [UREA, DAP], date: [2026, 11, 18] },
  { lines: [SEED, CAB, MANC], date: [2083, 8, 3] },
  { lines: [UREA, SEED, MANC], date: [2083, 7, 21], lang: "ne" },
  { lines: [DAP, CAB], date: [2083, 6, 14], lang: "ne", discount: 120 },
  { lines: [SPRAY], date: [2026, 10, 2], vat: true, font: "mono" },
  { lines: [PIPE, TRACTOR], date: [2083, 5, 29], font: "hand" },
  { lines: [UREA, DAP, TRACTOR], date: [2083, 8, 11], font: "hand2", paid: 3000 },
  { lines: [SEED], date: [2083, 4, 8], lang: "ne", paid: 1000 },
  { lines: [UREA, DAP, SEED, CAB, MANC, PIPE], date: [2026, 9, 25], discount: 250, font: "mono" },
  { lines: [MANC, SPRAY], date: [2083, 8, 27], lang: "ne", vat: true },
  { lines: [CAB, TRACTOR], date: null, font: "hand" },
  { lines: [UREA], date: [2083, 9, 1], font: "hand2" },
];
const photo = ["", "transform:rotate(3deg)", "transform:perspective(900px) rotateX(16deg) rotate(-4deg);filter:brightness(.72) contrast(.85)", "transform:rotate(-7deg);filter:blur(1.1px) brightness(.85)"];

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ channel: "msedge" });
  const page = await browser.newPage({ viewport: { width: 760, height: 900 }, deviceScaleFactor: 1.5 });
  const truth = {};
  let n = 0;
  for (const [i, c] of cases.entries()) {
    const sum = c.lines.reduce((s, l) => s + l.amount, 0), after = sum - (c.discount ?? 0);
    const vat = c.vat ? Math.round(after * 0.13) : 0, total = after + vat, ne = c.lang === "ne", d = ne ? NE : String;
    const t = (en, x) => (ne ? x : en), shop = SHOPS[i % 2][ne ? 1 : 0];
    const row = (k, v) => `<tr><td colspan=4 style="text-align:right">${k}</td><td style="text-align:right">${d(money(v))}</td></tr>`;
    for (const [j, look] of photo.entries()) {
      if (j && (i + j) % 2) continue; // half of the bad looks for each bill
      await page.setContent(`<body style="margin:0;background:#8b7355;padding:70px 60px;font:19px ${FONTS[c.font ?? (ne ? "ne" : "print")]},'Nirmala UI'"><div style="background:#fbfaf3;padding:28px;${look}">
        <h2 style="text-align:center;margin:0">${shop}</h2><p style="text-align:center;margin:4px">${t("Test Bazaar-1, PAN 000000000", "परीक्षण बजार-१, प्यान ०००००००००")}</p>
        <p>${t("Bill no", "बिल नं")}: ${d(100 + i)} <span style="float:right">${t("Date", "मिति")}: ${c.date ? d(c.date.map((x) => String(x).padStart(2, "0")).join(i % 3 ? "/" : "-")) : "__________"}</span></p>
        <table border=1 cellpadding=6 style="border-collapse:collapse;width:100%"><tr><th>#</th><th>${t("Item", "सामान")}</th><th>${t("Qty", "परिमाण")}</th><th>${t("Rate", "दर")}</th><th>${t("Amount", "रकम")}</th></tr>
        ${c.lines.map((l, k) => `<tr><td>${d(k + 1)}</td><td>${ne ? l.ne : l.what}</td><td>${d(l.qty)} ${ne ? "" : l.unit}</td><td>${d(money(l.price))}</td><td style="text-align:right">${d(money(l.amount))}</td></tr>`).join("")}
        ${c.discount || vat ? row(t("Sub total", "जम्मा"), sum) : ""}${c.discount ? row(t("Discount", "छुट"), c.discount) : ""}${vat ? row(t("VAT 13%", "मु.अ.कर १३%"), vat) : ""}${row(`<b>${t("Total Rs", "कुल रु")}</b>`, total)}
        ${c.paid ? row(t("Paid", "भुक्तानी"), c.paid) + row(t("Due", "बाँकी"), total - c.paid) : ""}</table><p>${t("Thank you", "धन्यवाद")}</p></div></body>`);
      const name = `bill_${String(i).padStart(2, "0")}_${j}.jpg`;
      await page.screenshot({ path: path.join(out, name), type: "jpeg", quality: j ? 55 : 85 });
      truth[name] = { shop, date: c.date, total, paid: c.paid ?? null, lines: c.lines.map((l) => ({ what: ne ? l.ne : l.what, category: l.category, amount: l.amount })), kind: `${ne ? "Nepali" : "English"} ${(c.font ?? "").startsWith("hand") ? "handwriting font" : "print"}`, look: j };
      n++;
    }
  }
  fs.writeFileSync(path.join(out, "truth.json"), JSON.stringify(truth, null, 1));
  console.log(n, "bills");
  await browser.close();
})();
