import { expect, test } from "@playwright/test";

import { qrCode } from "../src/lib/qr";
import { fertilizer } from "../src/lib/fertilizer";
import { readExpenses } from "../src/lib/importExpenses";
import { readQr } from "./qr-reader";

test("a QR code of any length reads back as the same text", () => {
  const url = "https://krishios.example.com/h/";
  const masks = new Set<string>();
  for (let n = 1; n <= 106; n++) {
    const text = (url + "aB3-_xY9".repeat(20)).slice(0, n);
    const m = qrCode(text);
    expect(readQr(m)).toBe(text);
    masks.add(m[8].slice(0, 6).join());
  }
  expect(masks.size).toBeGreaterThan(3); // several masks were really used
  expect(readQr(qrCode("खेत"))).toBe("खेत");
  expect(() => qrCode("x".repeat(107))).toThrow();
});

test("fertiliser bags give back the dose that was asked", () => {
  const r = fertilizer({ n: 200, p: 180, k: 80 }, 0.5);
  expect(r.dap * 0.18 + r.urea * 0.46).toBeCloseTo(100);
  expect(r.dap * 0.46).toBeCloseTo(90);
  expect(r.mop * 0.6).toBeCloseTo(40);
  expect(r.extraN).toBe(0);
  // Much phosphorus and little nitrogen: no urea, and the surplus is said.
  const s = fertilizer({ n: 10, p: 92, k: 0 }, 1);
  expect([s.dap, s.urea, s.mop]).toEqual([200, 0, 0]);
  expect(s.extraN).toBeCloseTo(26);
});

test("an expense file is read, and unclear rows are not guessed", () => {
  const today = "2026-12-26";
  const crops = [
    { id: 1, crop_name: "Tomato", start_date: "2026-02-15" },
    { id: 2, crop_name: "Tomato", start_date: "2026-09-01" },
    { id: 3, crop_name: "Potato", start_date: "2026-09-18" },
  ];
  // A title above, quotes, a line break in a cell, our own column names and a total below.
  const r = readExpenses(
    '\ufeffMy farm,,\r\nDate,Category,Crop,Description,Shop or person,Amount (Rs),Paid (Rs)\r\n' +
      '2026-10-01,Pesticide,Tomato,"Spray, ""big""\nbottle",Agrovet,"1,500.50",500\r\n' +
      "2026-05-01,Labour,tomato,Weeding,,Rs 800/-,800\r\n2026-08-01,seed,आलु,'-cut seed,,900,\r\n" +
      "2083-09-08,Diesel,Rice,Pump,,रु १२०,\r\n\r\nTotal,,,,,3320,\r\n2026-13-01,,,x,,5,\r\n2027-01-05,,,y,,5,\r\n2026-10-01,,,z,,abc,\r\n2026-10-01,,,z,,,\r\n2026-10-01,,,z,,5,9\r\n",
    crops, today)!;
  const ok = r.rows.filter((x) => !x.problem);
  expect(ok.map((x) => [x.date, x.category, x.cycle, x.description, x.amount_npr, x.paid_npr])).toEqual([
    ["2026-10-01", "pesticide", 2, 'Spray, "big"\nbottle', "1500.50", "500.00"],
    ["2026-05-01", "labour", 1, "Weeding", "800.00", null],
    ["2026-08-01", "seed", 3, "-cut seed", "900.00", null], // bought before planting
    ["2026-12-23", "other", null, "Pump, Diesel", "120.00", null],
  ]);
  expect(r.rows.filter((x) => x.problem).map((x) => x.problem)).toEqual(["bad_date", "bad_date", "future", "bad_amount", "no_amount", "bad_paid"]);
  expect(r.notes.sort()).toEqual(["bs_dates", "new_category", "new_crop"]);

  const dates = (...d: string[]) => readExpenses(`मिति;रकम\n${d.map((x) => `${x};5`).join("\n")}`, [], today)!;
  expect(dates("03/04/2026", "25/12/2026").rows.map((x) => x.date)).toEqual(["2026-04-03", "2026-12-25"]);
  expect(dates("03/04/2026", "25/12/2026").notes).toEqual([]);
  expect(dates("03/04/2026", "12/25/2026").rows.map((x) => x.date)).toEqual(["2026-03-04", "2026-12-25"]);
  expect(dates("03/04/2026").rows[0].date).toBe("2026-04-03");
  expect(dates("03/04/2026").notes).toEqual(["day_first"]);
  expect(dates("03/04/2026", "25/12/2026", "12/25/2026").rows.map((x) => x.problem)).toEqual(["bad_date", undefined, undefined]);
  expect(dates("2026-02-30", "2083-10-31", "yesterday").rows.map((x) => x.problem)).toEqual(["bad_date", "bad_date", "bad_date"]);
  expect(readExpenses("a,b\n1,2", [], today)).toBeNull();
});
