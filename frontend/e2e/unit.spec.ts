import { expect, test } from "@playwright/test";

import { average, measure } from "../src/lib/geo";
import { qrCode } from "../src/lib/qr";
import { fertilizer } from "../src/lib/fertilizer";
import { readRecords } from "../src/lib/importRecords";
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
  const r = readRecords("expenses", 
    '\ufeffMy farm,,\r\nDate,Category,Crop,Description,Shop or person,Amount (Rs),Paid (Rs)\r\n' +
      '2026-10-01,Pesticide,Tomato,"Spray, ""big""\nbottle",Agrovet,"1,500.50",500\r\n' +
      "2026-05-01,Labour,tomato,Weeding,,Rs 800/-,800\r\n2026-08-01,seed,आलु,'-cut seed,,900,\r\n" +
      "2083-09-08,Diesel,Rice,Pump,,रु १२०,\r\n\r\nTotal,,,,,3320,\r\n2026-13-01,,,x,,5,\r\n2027-01-05,,,y,,5,\r\n2026-10-01,,,z,,abc,\r\n2026-10-01,,,z,,,\r\n2026-10-01,,,z,,5,9\r\n",
    crops, today)!;
  const ok = r.rows.filter((x) => !x.problem);
  expect(ok.map((x) => [x.date, x.values.category, x.cycle, x.values.description, x.values.amount_npr, x.values.paid_npr])).toEqual([
    ["2026-10-01", "pesticide", 2, 'Spray, "big"\nbottle', "1500.50", "500.00"],
    ["2026-05-01", "labour", 1, "Weeding", "800.00", null],
    ["2026-08-01", "seed", 3, "-cut seed", "900.00", null], // bought before planting
    ["2026-12-23", "other", null, "Pump, Diesel", "120.00", null],
  ]);
  expect(r.rows.filter((x) => x.problem).map((x) => x.problem)).toEqual(["bad_date", "bad_date", "future", "bad_amount", "no_amount", "bad_paid"]);
  expect(r.notes.sort()).toEqual(["bs_dates", "new_category", "new_crop"]);

  const dates = (...d: string[]) => readRecords("expenses", `मिति;रकम\n${d.map((x) => `${x};5`).join("\n")}`, [], today)!;
  expect(dates("03/04/2026", "25/12/2026").rows.map((x) => x.date)).toEqual(["2026-04-03", "2026-12-25"]);
  expect(dates("03/04/2026", "25/12/2026").notes).toEqual([]);
  expect(dates("03/04/2026", "12/25/2026").rows.map((x) => x.date)).toEqual(["2026-03-04", "2026-12-25"]);
  expect(dates("03/04/2026").rows[0].date).toBe("2026-04-03");
  expect(dates("03/04/2026").notes).toEqual(["day_first"]);
  expect(dates("03/04/2026", "25/12/2026", "12/25/2026").rows.map((x) => x.problem)).toEqual(["bad_date", undefined, undefined]);
  expect(dates("2026-02-30", "2083-10-31", "yesterday").rows.map((x) => x.problem)).toEqual(["bad_date", "bad_date", "bad_date"]);
  expect(readRecords("expenses", "a,b\n1,2", [], today)).toBeNull();
});

test("harvest and sale files are read in kg and Rs per kg", () => {
  const today = "2026-12-26";
  const crops = [{ id: 1, crop_name: "Tomato", start_date: "2026-02-15" }, { id: 2, crop_name: "Tomato", start_date: "2026-09-01" }];
  const h = readRecords("harvests", "Date,Crop,Quantity (quintal),Grade\n2026-06-01,Tomato,1.5,A\n2026-10-01,गोलभेडा,2,\n2026-01-01,Tomato,1,\n2026-10-01,Rice,1,\n2026-10-01,,1,\n2026-10-01,Tomato,,\n2026-10-01,Tomato,some,", crops, today)!;
  expect(h.rows.filter((x) => !x.problem).map((x) => [x.cycle, x.values.quantity_kg, x.values.grade])).toEqual([[1, "150", "A"], [2, "200", ""]]);
  expect(h.rows.filter((x) => x.problem).map((x) => x.problem)).toEqual(["no_cycle", "no_cycle", "no_crop", "no_kg", "bad_kg"]);
  expect(h.notes).toEqual(["other_unit"]);
  expect(readRecords("harvests", "Date,Crop,Quantity (crates)\n2026-10-01,Tomato,5", crops, today)!.rows[0].problem).toBe("bad_unit");
  expect(readRecords("harvests", "Date,Quantity\n2026-10-01,5", crops, today)).toBeNull();

  // Our own download, with a total that does not fit in the last row.
  const s = readRecords("sales", "Date,Crop,Buyer,Quantity (kg),Price (Rs/kg),Amount (Rs),Received (Rs),Still owed (Rs)\n2026-10-02,Tomato,Ram,40 kg,60,2400.00,1000,1400.00\n2026-10-02,Tomato,Ram,40,60,24000,,", crops, today)!;
  expect(s.rows[0]).toMatchObject({ cycle: 2, amount: 2400, due: 1400, values: { buyer: "Ram", quantity_kg: "40", price_npr_per_kg: "60.00", paid_npr: "1000.00" } });
  expect(s.rows[1].problem).toBe("bad_total");
  const t = readRecords("sales", "Date,Crop,Qty,Total,Paid\n2026-10-02,Tomato,30,1000,1000", crops, today)!;
  expect(t.rows[0]).toMatchObject({ due: 0, values: { price_npr_per_kg: "33.33", paid_npr: null } });
  expect(t.notes).toEqual(["price_from_total"]);
  expect(readRecords("sales", "Date,Crop,Quantity,Price (Rs/quintal)\n2026-10-02,Tomato,50,4000", crops, today)!.rows[0].values.price_npr_per_kg).toBe("40.00");
});

test("a field walked with GPS gets the right area, an honest error and a warning when the border crosses", () => {
  // Kohalpur, 28.2 degrees north. One degree north is 111.195 km; east it is that times cos(28.2).
  const at = (e: number, n: number, acc = 4) => ({ lat: 28.2 + n / 111195, lon: 81.69 + e / (111195 * Math.cos((28.2 * Math.PI) / 180)), acc });
  const field = [at(0, 0), at(100, 0), at(100, 50), at(0, 50)];
  const m = measure(field);
  expect(m.ha).toBeCloseTo(0.5, 3);
  expect(m.aroundM).toBeCloseTo(300, 0);
  expect(measure([...field].reverse()).ha).toBeCloseTo(0.5, 3);
  expect(m.crossed).toBe(false);
  expect(measure([field[0], field[2], field[1], field[3]]).crossed).toBe(true);
  expect(measure([]).ha).toBe(0);
  expect(measure(field.slice(0, 2)).ha).toBe(0);
  // Walk it 4,000 times with that much random error: about 95% must lie within the error that is shown.
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const normal = () => Math.sqrt(-2 * Math.log(random())) * Math.cos(2 * Math.PI * random());
  let inside = 0;
  for (let i = 0; i < 4000; i++) {
    const s = 4 / 2.45;
    const walk = measure([[0, 0], [100, 0], [100, 50], [0, 50]].map(([e, n]) => at(e + s * normal(), n + s * normal())));
    inside += Math.abs(walk.ha - 0.5) <= m.errorHa ? 1 : 0;
  }
  expect(inside / 4000).toBeGreaterThan(0.93);
  expect(inside / 4000).toBeLessThan(0.97);
  // The exact reading counts more than the rough one, and the error is not made smaller than it is.
  const a = average([at(0, 0, 3), at(30, 0, 30)])!;
  expect(a.acc).toBe(3);
  expect(measure([at(0, 0), a, at(0, 0)]).aroundM).toBeLessThan(1);
  expect(average([])).toBeNull();
});
