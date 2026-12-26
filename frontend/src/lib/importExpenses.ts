// Reads the expenses of a CSV file (Excel: Save as, CSV). Nothing is guessed silently: a row that is not
// clear is given back with its problem and is not saved.
import { BS_FIRST_YEAR, BS_YEARS, bsMonthDays, fromBs } from "./bs";
import { ne } from "./i18n/ne";
import { neServer } from "./i18n/ne-server";
import { CATEGORIES } from "./expenses";

export const MAX_ROWS = 500; // as in backend/diary/serializers.py

export type Problem = "no_date" | "bad_date" | "future" | "no_amount" | "bad_amount" | "bad_paid";
export type Note = "day_first" | "month_first" | "bs_dates" | "new_category" | "new_crop";

export interface Row {
  line: number; // in the file, as Excel counts
  date: string;
  category: string;
  cycle: number | null;
  description: string;
  supplier: string;
  amount_npr: string;
  paid_npr: string | null;
  problem?: Problem;
}
export interface Crop {
  id: number;
  crop_name: string;
  start_date: string;
}

/** Cells of a CSV file. Excel writes ; or a tab instead of a comma in some countries. */
export function cells(text: string): string[][] {
  const first = text.replace(/^\ufeff/, "").split(/\r?\n/).find((l) => l.trim()) ?? "";
  const by = [",", ";", "\t"].reduce((a, b) => (first.split(b).length > first.split(a).length ? b : a));
  const rows: string[][] = [[]];
  let cell = "", quoted = false;
  const t = text.replace(/^\ufeff/, "");
  for (let i = 0; i < t.length; i++) {
    const c = t[i];
    if (quoted) {
      if (c !== '"') cell += c;
      else if (t[i + 1] === '"') cell += t[++i];
      else quoted = false;
    } else if (c === '"' && !cell) quoted = true;
    else if (c === by || c === "\n") {
      rows[rows.length - 1].push(cell.replace(/\r$/, ""));
      cell = "";
      if (c === "\n") rows.push([]);
    } else cell += c;
  }
  rows[rows.length - 1].push(cell.replace(/\r$/, ""));
  return rows;
}

const HEADS: Record<string, string[]> = {
  date: ["date", "expense date", "bill date", "मिति"],
  amount: ["amount", "total", "cost", "price", "expense", "total amount", "रकम", "जम्मा", "खर्च"],
  paid: ["paid", "paid amount", "amount paid", "paid so far", "तिरेको", "तिरेको रकम"],
  description: ["description", "item", "details", "particulars", "what", "remarks", "विवरण", "सामान"],
  supplier: ["shop or person", "shop", "supplier", "vendor", "paid to", "shop or supplier", "पसल", "पसल वा व्यक्ति"],
  category: ["category", "type", "kind", "किसिम", "वर्ग"],
  crop: ["crop", "बाली"],
};
/** "Amount (Rs)" -> "amount" */
const plain = (s: string) => s.toLowerCase().replace(/\(.*?\)/g, "").replace(/\b(rs|npr)\b\.?|रु\.?/g, "").replace(/[_\s.:]+/g, " ").trim();

const digits = (s: string) => s.replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x966));

/** 1500, "1,500.50", "Rs 1,500/-" or "रु १५००"; NaN for anything else. */
export function amount(s: string) {
  const t = digits(s).replace(/^\s*(rs|npr|रु)\.?\s*/i, "").replace(/\s*\/-\s*$/, "").trim();
  return /^\d[\d,]*(\.\d+)?$/.test(t) ? Number(t.replace(/,/g, "")) : NaN;
}

const pad = (n: number) => String(n).padStart(2, "0");
type Parts = { y: number; a: number; b: number; yearFirst: boolean };
function parts(s: string): Parts | null {
  const t = digits(s).trim().replace(/[ T]\d{1,2}:\d{2}.*$/, "");
  let m = t.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/);
  if (m) return { y: +m[1], a: +m[2], b: +m[3], yearFirst: true };
  m = t.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/);
  return m ? { y: +m[3], a: +m[1], b: +m[2], yearFirst: false } : null;
}
function iso(y: number, m: number, d: number) {
  if (m < 1 || m > 12 || d < 1) return null;
  if (y >= BS_FIRST_YEAR) return BS_YEARS.includes(y) && d <= bsMonthDays(y, m) ? fromBs({ y, m, d }) : null;
  return y >= 2000 && d <= new Date(Date.UTC(y, m, 0)).getUTCDate() ? `${y}-${pad(m)}-${pad(d)}` : null;
}

const NAMES: Record<string, string> = { ...neServer, ...ne };
const same = (typed: string, name: string) => typed.toLowerCase() === name.toLowerCase() || typed === NAMES[name];

/** Null when the file has no column for the date or the amount. */
export function readExpenses(text: string, crops: Crop[], today: string): { rows: Row[]; notes: Note[] } | null {
  const table = cells(text);
  const at: Record<string, number> = {};
  // The heads may stand under a title.
  const top = table.findIndex((r) => {
    const heads = r.map(plain);
    for (const [k, names] of Object.entries(HEADS)) at[k] = names.map((n) => heads.indexOf(n)).find((i) => i >= 0) ?? -1;
    return at.date >= 0 && at.amount >= 0;
  });
  if (top < 0) return null;

  const notes = new Set<Note>();
  const body = table.map((r, i) => ({ r, line: i + 1 })).slice(top + 1).filter(({ r }) => r.some((c) => c.trim()));
  // 25/12/2026 tells how the whole file writes its dates; 03/04/2026 alone does not.
  const dates = body.map(({ r }) => parts(r[at.date] ?? ""));
  const slashed = dates.filter((p): p is Parts => !!p && !p.yearFirst);
  // Nepali months have up to 32 days, so both numbers can be told apart in the same way.
  const dayFirst = slashed.some((p) => p.a > 12), monthFirst = slashed.some((p) => p.b > 12);
  if (slashed.length && !dayFirst) notes.add(monthFirst ? "month_first" : "day_first");

  const rows = body.map(({ r, line }, i): Row => {
    const text = (k: string) => (at[k] >= 0 ? (r[at[k]] ?? "") : "").trim().replace(/^'(?=[=+\-@])/, ""); // our own download adds the '
    const row: Row = { line, date: "", category: "other", cycle: null, description: text("description").slice(0, 200), supplier: text("supplier").slice(0, 120), amount_npr: "", paid_npr: null };
    const cat = text("category");
    const found = CATEGORIES.find((c) => same(cat, c.label) || same(cat, c.value));
    if (found) row.category = found.value;
    else if (cat) {
      notes.add("new_category");
      row.description = [row.description, cat].filter(Boolean).join(", ").slice(0, 200); // the word is not lost
    }

    const p = dates[i];
    if (!text("date")) return { ...row, problem: "no_date" };
    const monthInFront = p && !p.yearFirst && monthFirst && !dayFirst;
    const mixed = p && !p.yearFirst && monthFirst && dayFirst; // two ways in one file: only the clear ones count
    const date = p && !(mixed && p.a <= 12 && p.b <= 12) ? (p.yearFirst ? iso(p.y, p.a, p.b) : monthInFront || (mixed && p.b > 12) ? iso(p.y, p.a, p.b) : iso(p.y, p.b, p.a)) : null;
    if (!date) return { ...row, problem: "bad_date" };
    row.date = date;
    if (p!.y >= BS_FIRST_YEAR) notes.add("bs_dates");
    if (date > today) return { ...row, problem: "future" };

    const crop = text("crop");
    if (crop && !same(crop, "Whole farm")) {
      const cycles = crops.filter((c) => same(crop, c.crop_name)).sort((a, b) => b.start_date.localeCompare(a.start_date));
      const c = cycles.length === 1 ? cycles[0] : cycles.find((x) => x.start_date <= date);
      if (c) row.cycle = c.id;
      else notes.add("new_crop");
    }

    if (!text("amount")) return { ...row, problem: "no_amount" };
    const n = amount(text("amount"));
    if (!(n >= 0.01 && n < 1e10)) return { ...row, problem: "bad_amount" };
    row.amount_npr = n.toFixed(2);
    if (text("paid")) {
      const paid = amount(text("paid"));
      if (!(paid <= n + 0.005)) return { ...row, problem: "bad_paid" };
      if (paid < n - 0.005) row.paid_npr = paid.toFixed(2);
    }
    return row;
  });
  return { rows, notes: [...notes] };
}
