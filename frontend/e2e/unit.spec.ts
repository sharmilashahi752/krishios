import { expect, test } from "@playwright/test";

import { qrCode } from "../src/lib/qr";
import { fertilizer } from "../src/lib/fertilizer";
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
