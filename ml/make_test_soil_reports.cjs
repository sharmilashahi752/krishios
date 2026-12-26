// Draws made-up soil test reports with known numbers, to measure how well KrishiOS reads them (test_soil_reading.py).
// Run from frontend/: node ../ml/make_test_soil_reports.cjs <folder>. No real laboratory, person or report is used.
const fs = require("fs"), path = require("path");
const { chromium } = require(require.resolve("@playwright/test", { paths: [process.cwd()] }));
const out = process.argv[2];
const NE = (s) => String(s).replace(/\d/g, (d) => "०१२३४५६७८९"[d]);
const S = (name, ph, om, n, p, k, dose) => ({ name, ph, om, n, p, k, dose });
// pu, ku: unit; pis, kis: how the report names it. dose: [N, P2O5, K2O, land unit, crop]
const cases = [
  { samples: [S("S-101", 5.8, 2.1, 0.11, 34.2, 182, [200, 180, 100, "ha", "Tomato"])], date: [2026, 11, 18] },
  { samples: [S("१", 6.4, 3.05, 0.15, 58.6, 241.5, [10, 9, 5, "ropani", "काउली"])], date: [2083, 8, 3], ne: true },
  { samples: [S("North field", 7.7, 1.2, 0.06, 12.8, 96, null)], date: [2083, 7, 21], font: "hand" },
  { samples: [S("A", 5.2, 1.9, 0.09, 21, 150, null), S("B", 6.1, 2.6, 0.13, 47, 210, null), S("C", 6.9, 3.4, 0.17, 66, 305, null)], date: [2026, 10, 2] },
  { samples: [S("Lab 77", 6.0, 2.4, 0.12, 18, 140, null)], date: [2083, 6, 14], pu: "ppm", ku: "ppm", pis: "P", kis: "K" },
  { samples: [S("K-5", 5.5, 2.0, 0.1, 15.3, 118, [7, 6, 3.5, "kattha", "Cabbage"])], date: [2026, 9, 25], pis: "P", kis: "K" },
  { samples: [S("३", 4.9, 1.45, 0.07, 9.5, 88, [150, 100, 80, "ha", "आलु"])], date: [2083, 5, 29], ne: true },
  { samples: [S("Plot 2", 6.7, null, 0.14, 40, null, null)], date: null, font: "hand", words: true },
  { samples: [S("T-9", 8.1, 0.95, 0.05, 28.4, 330, null)], date: [2083, 4, 8], words: true, bags: true },
  { samples: [S("Upper", 5.9, 2.75, 0.14, 51, 199, [12, 8, 6, "ropani", "Cucumber"])], date: [2083, 8, 27], font: "hand2" },
];
const FONTS = { print: "Arial", hand: "'Ink Free'", hand2: "'Segoe Print'", ne: "'Nirmala UI'" };
const UNIT = { "kg/ha": ["kg/ha", "के.जी./हे."], ppm: ["ppm", "पी.पी.एम."] };
const LAND = { ha: ["hectare", "हेक्टर"], ropani: ["ropani", "रोपनी"], kattha: ["kattha", "कठ्ठा"] };
const photo = ["", "transform:rotate(3deg)", "transform:perspective(900px) rotateX(16deg) rotate(-4deg);filter:brightness(.72) contrast(.85)", "transform:rotate(-7deg);filter:blur(1.1px) brightness(.85)"];
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ channel: "msedge" });
  const page = await browser.newPage({ viewport: { width: 860, height: 900 }, deviceScaleFactor: 1.5 });
  const truth = {};
  for (const [i, c] of cases.entries()) {
    const t = (en, ne) => (c.ne ? ne : en), d = c.ne ? NE : String;
    const pu = c.pu ?? "kg/ha", ku = c.ku ?? "kg/ha", pis = c.pis ?? "P2O5", kis = c.kis ?? "K2O", lab = t("Namuna Test Soil Laboratory", "नमुना परीक्षण माटो प्रयोगशाला");
    const nice = (x) => x.replace(/(\d)/g, "<sub>$1</sub>"), v = (x) => (x == null ? "-" : d(x));
    const word = c.words ? `<th>Rating</th>` : "";
    for (const [j, look] of photo.entries()) {
      if (j && (i + j) % 2) continue;
      await page.setContent(`<body style="margin:0;background:#777;padding:70px 50px;font:18px ${FONTS[c.font ?? (c.ne ? "ne" : "print")]},'Nirmala UI'"><div style="background:#fdfdf8;padding:28px;${look}">
        <h2 style="text-align:center;margin:0">${lab}</h2><p style="text-align:center;margin:4px">${t("Soil test report", "माटो परीक्षण प्रतिवेदन")}</p>
        <p>${t("Farmer", "कृषक")}: ${t("Test Person", "परीक्षण व्यक्ति")} <span style="float:right">${t("Date", "मिति")}: ${c.date ? d(c.date.map((x) => String(x).padStart(2, "0")).join(i % 2 ? "/" : "-")) : "________"}</span></p>
        <table border=1 cellpadding=6 style="border-collapse:collapse;width:100%;text-align:center"><tr><th>${t("Sample", "नमुना")}</th><th>pH</th><th>${t("Organic matter", "प्राङ्गारिक पदार्थ")} %</th><th>${t("Total N", "नाइट्रोजन")} %</th><th>${t("Available", "फस्फोरस")} ${nice(pis)} (${t(...UNIT[pu])})</th><th>${t("Available", "पोटास")} ${nice(kis)} (${t(...UNIT[ku])})</th>${word}</tr>
        ${c.samples.map((s) => `<tr><td>${s.name}</td><td>${v(s.ph)}</td><td>${v(s.om)}</td><td>${v(s.n)}</td><td>${v(s.p)}</td><td>${v(s.k)}</td>${c.words ? "<td>Medium</td>" : ""}</tr>`).join("")}</table>
        ${c.samples[0].dose ? `<p>${t("Recommended dose for", "सिफारिस मात्रा, बाली")} ${c.samples[0].dose[4]}: N ${d(c.samples[0].dose[0])}, P<sub>2</sub>O<sub>5</sub> ${d(c.samples[0].dose[1])}, K<sub>2</sub>O ${d(c.samples[0].dose[2])} ${t("kg per", "के.जी. प्रति")} ${t(...LAND[c.samples[0].dose[3]])}</p>` : ""}
        ${c.bags ? "<p>Advice: use 2 bags of urea and 1 bag of DAP with well rotted compost.</p>" : ""}<p>${t("Signature", "दस्तखत")} ............</p></div></body>`);
      const name = `soil_${String(i).padStart(2, "0")}_${j}.jpg`;
      await page.screenshot({ path: path.join(out, name), type: "jpeg", quality: j ? 55 : 85 });
      truth[name] = { lab, date: c.date, pu, ku, pis, kis, samples: c.samples, look: j };
    }
  }
  fs.writeFileSync(path.join(out, "truth.json"), JSON.stringify(truth, null, 1));
  console.log(Object.keys(truth).length, "reports");
  await browser.close();
})();
