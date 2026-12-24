import { expect, test } from "@playwright/test";

import { qrCode } from "../src/lib/qr";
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
