// Gregorian (AD) to Bikram Sambat (B.S.) dates. B.S. month lengths follow no
// formula, so they come from a table. 2079-2087 were compared with the Hamro Patro
// calendar on 2026-12-20; earlier years are from nepali-date-converter (MIT).
// Keep in step with backend/config/bikram_sambat.py (a backend test compares them).
export const BS_FIRST_YEAR = 2070;
const FIRST_DAY = Date.UTC(2013, 3, 14); // 1 Baisakh 2070
const MONTH_DAYS = [
  [31, 31, 31, 32, 31, 31, 29, 30, 30, 29, 30, 30], // 2070
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2071
  [31, 32, 31, 32, 31, 30, 30, 29, 30, 29, 30, 30], // 2072
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 31], // 2073
  [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30], // 2074
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2075
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30], // 2076
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31], // 2077
  [31, 31, 31, 32, 31, 31, 30, 29, 30, 29, 30, 30], // 2078
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2079
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 29, 30, 30], // 2080
  [31, 32, 31, 32, 31, 30, 30, 30, 29, 30, 29, 31], // 2081
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2082
  [31, 31, 32, 31, 31, 31, 30, 29, 30, 29, 30, 30], // 2083
  [31, 31, 32, 31, 31, 30, 30, 30, 29, 30, 30, 30], // 2084
  [31, 32, 31, 32, 30, 31, 30, 30, 29, 30, 30, 30], // 2085
  [30, 32, 31, 32, 31, 30, 30, 30, 29, 30, 30, 30], // 2086
  [31, 31, 32, 31, 31, 31, 30, 30, 29, 30, 30, 30], // 2087
];
export const BS_YEARS = MONTH_DAYS.map((_, i) => BS_FIRST_YEAR + i);
export const BS_MONTHS = ["वैशाख", "जेठ", "असार", "साउन", "भदौ", "असोज", "कात्तिक", "मंसिर", "पुस", "माघ", "फागुन", "चैत"];

const DAY_MS = 86400000;
export interface BsDate { y: number; m: number; d: number }

export const bsMonthDays = (y: number, m: number) => MONTH_DAYS[y - BS_FIRST_YEAR][m - 1];

/** B.S. date of a "YYYY-MM-DD" AD date, or null outside the table. */
export function toBs(iso: string): BsDate | null {
  let left = Math.round((Date.parse(`${iso.slice(0, 10)}T00:00Z`) - FIRST_DAY) / DAY_MS);
  if (!(left >= 0)) return null;
  for (let i = 0; i < MONTH_DAYS.length; i++)
    for (let m = 0; m < 12; m++) {
      if (left < MONTH_DAYS[i][m]) return { y: BS_FIRST_YEAR + i, m: m + 1, d: left + 1 };
      left -= MONTH_DAYS[i][m];
    }
  return null;
}

/** The "YYYY-MM-DD" AD date. A day past the end of the month becomes its last day. */
export function fromBs({ y, m, d }: BsDate) {
  let days = Math.min(d, bsMonthDays(y, m)) - 1;
  for (let i = 0; i < y - BS_FIRST_YEAR; i++) days += MONTH_DAYS[i].reduce((a, b) => a + b, 0);
  for (let k = 0; k < m - 1; k++) days += MONTH_DAYS[y - BS_FIRST_YEAR][k];
  return new Date(FIRST_DAY + days * DAY_MS).toISOString().slice(0, 10);
}

/** "5 पुस 2083" of a "YYYY-MM-DD" date, or the date unchanged outside the table. */
export function bsLabel(iso: string, withYear = true) {
  const b = toBs(iso);
  return b ? `${b.d} ${BS_MONTHS[b.m - 1]}${withYear ? ` ${b.y}` : ""}` : iso;
}
