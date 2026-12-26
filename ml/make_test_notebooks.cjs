// Draws made-up notebook pages (khata) with known numbers, to measure how well KrishiOS reads them (test_notebook_reading.py).
// Run from frontend/: node ../ml/make_test_notebooks.cjs <folder>. No real farm, person or page is used.
const fs = require("fs"), path = require("path");
const { chromium } = require(require.resolve("@playwright/test", { paths: [process.cwd()] }));
const out = process.argv[2];
const NE = (s) => String(s).replace(/\d/g, (d) => "०१२३४५६७८९"[d]);
const MONTHS = ["Baisakh", "Jestha", "Asar", "Saun", "Bhadau", "Asoj", "Kartik", "Mangsir", "Poush", "Magh", "Fagun", "Chait"];
// [date or null for a ditto mark or gap, English, Nepali, amount, direction, category, crop]
const A = [[[8, 3], "Urea 2 bags", "युरिया २ बोरा", 1900, "out", "fertilizer", ""], [null, "DAP 1 bag", "डीएपी १ बोरा", 2650, "out", "fertilizer", ""], [[8, 5], "Labour 3 people tomato", "ज्यामी ३ जना गोलभेंडा", 2400, "out", "labour", "Tomato"], [[8, 9], "Tomato seed", "गोलभेंडाको बीउ", 840, "out", "seed", "Tomato"], [[8, 12], "Diesel for pump", "पम्पको डिजेल", 1150, "out", "irrigation", ""]];
const B = [[[7, 2], "Cabbage sold 40 kg", "बन्दा बेचेको ४० केजी", 1600, "in", "", "Cabbage"], [[7, 4], "Mancozeb medicine", "म्यान्कोजेब औषधि", 920, "out", "pesticide", ""], [[7, 6], "Tractor hire", "ट्याक्टर भाडा", 3500, "out", "", ""], [null, "Cauliflower sold 25 kg", "काउली बेचेको २५ केजी", 1375, "in", "", "Cauliflower"]];
const C = [[[6, 11], "Potato seed 50 kg", "आलुको बीउ ५० केजी", 3750, "out", "seed", "Potato"], [[6, 13], "Compost 1 trolley", "कम्पोस्ट १ ट्रली", 4200, "out", "fertilizer", ""], [[6, 20], "Labour potato planting", "आलु रोप्ने ज्यामी", 5600, "out", "labour", "Potato"], [[6, 21], "Drip pipe", "थोपा सिँचाइ पाइप", 7800, "out", "irrigation", ""], [[6, 28], "Rope and sacks", "डोरी र बोरा", 460, "out", "", ""], [[6, 30], "Transport to market", "बजार ढुवानी", 1200, "out", "transport", ""]];
const cases = [
  { rows: A, year: 2083, how: "line", hand: "'Ink Free'" },
  { rows: A, year: 2083, how: "head", hand: "'Segoe Print'", total: true },
  { rows: A, year: 2083, how: "short", ne: true, total: true },
  { rows: B, year: 2083, how: "head", hand: "'Ink Free'" },
  { rows: B, year: 2083, how: "line", ne: true },
  { rows: B, year: 2083, how: "name", hand: "'Segoe Print'" },
  { rows: C, year: 2083, how: "line", hand: "'Segoe Print'", total: true },
  { rows: C, year: 2083, how: "head", ne: true, total: true },
  { rows: C, year: 0, how: "none", hand: "'Ink Free'" }, // no year anywhere: it must ask
  { rows: [...A, ...C].map((r, i) => [i === 1 ? null : [5, 1 + 2 * i], ...r.slice(1)]), year: 2083, how: "short", hand: "'Ink Free'", total: true },
];
const looks = ["", "transform:rotate(-5deg);filter:brightness(.78) contrast(.85)", "transform:perspective(1000px) rotateX(14deg) rotate(3deg);filter:blur(.9px) brightness(.9)"];

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ channel: "msedge" });
  const page = await browser.newPage({ viewport: { width: 760, height: 980 }, deviceScaleFactor: 1.5 });
  const truth = {};
  for (const [i, c] of cases.entries()) {
    const d = c.ne ? NE : String;
    const date = ([m, day]) => d(c.how === "line" ? `${c.year}/${m}/${day}` : c.how === "short" ? `0${c.year % 100}/${m}/${day}` : c.how === "name" ? `${MONTHS[m - 1]} ${day}` : `${m}/${day}`);
    const jitter = (k) => `position:relative;top:${((k * 7) % 5) - 2}px;left:${((k * 11) % 9) - 4}px`; // no two lines sit alike
    const html = c.rows.map(([when, en, ne, amount], k) => `<tr style="height:46px;border-bottom:1px solid #a9c4dd"><td style="width:140px"><span style="${jitter(k)}">${when ? date(when) : k % 2 ? "&nbsp;&nbsp;&quot;" : ""}</span></td><td><span style="${jitter(k + 3)}">${c.ne ? ne : en}</span></td><td style="text-align:right"><span style="${jitter(k + 5)}">${d(amount)}${k % 3 ? "" : "/-"}</span></td></tr>`).join("");
    const sum = c.rows.reduce((s, r) => s + r[3], 0);
    for (const [j, look] of looks.entries()) {
      if (j && (i + j) % 2) continue;
      await page.setContent(`<body style="margin:0;background:#6f5b45;padding:60px;font:23px ${c.hand ?? "'Nirmala UI'"},'Nirmala UI';color:#1b2f7a"><div style="background:#fdfcf4;padding:26px 30px 60px;border-left:3px solid #d88;${look}">
        <div style="text-align:center;margin-bottom:12px">${c.how === "head" || c.how === "name" ? (c.ne ? `खर्च ${NE(c.year)}` : `Farm khata ${c.year}`) : c.ne ? "खर्च" : "Farm khata"}</div>
        <table style="border-collapse:collapse;width:100%">${html}${c.total ? `<tr style="height:50px"><td></td><td style="text-align:right">${c.ne ? "जम्मा" : "Total"}</td><td style="text-align:right"><b>${d(sum)}</b></td></tr>` : ""}</table></div></body>`);
      const name = `page_${String(i).padStart(2, "0")}_${j}.jpg`;
      await page.screenshot({ path: path.join(out, name), type: "jpeg", quality: j ? 60 : 85 });
      let last = null;
      truth[name] = { kind: c.ne ? "Nepali" : "English", look: j, how: c.how, lines: c.rows.map(([when, , , amount, direction, category, crop]) => {
        last = when ?? last;
        return { date: c.year ? [c.year, ...last] : null, amount, direction, category, crop };
      }) };
    }
  }
  fs.writeFileSync(path.join(out, "truth.json"), JSON.stringify(truth, null, 1));
  console.log(Object.keys(truth).length, "pages");
  await browser.close();
})();
