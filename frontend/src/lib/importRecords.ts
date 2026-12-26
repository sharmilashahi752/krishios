// Reads the expenses, harvests or sales of a CSV file (Excel: Save as, CSV). Nothing is guessed silently: a row that is not
// clear is given back with its problem and is not saved.
import { BS_FIRST_YEAR, BS_YEARS, bsMonthDays, fromBs } from "./bs";
import { ne } from "./i18n/ne";
import { neServer } from "./i18n/ne-server";
import { CATEGORIES } from "./expenses";

export const MAX_ROWS = 500; // as in backend/diary/serializers.py

export type Kind = "expenses" | "harvests" | "sales";
export type Problem = "no_date" | "bad_date" | "future" | "no_amount" | "bad_amount" | "bad_paid" | "no_crop" | "no_cycle" | "no_kg" | "bad_kg" | "bad_unit" | "bad_price" | "bad_total";
export type Note = "day_first" | "month_first" | "bs_dates" | "new_category" | "new_crop" | "price_from_total" | "other_unit";

export interface Row {
  line: number; // in the file, as Excel counts
  date: string;
  cycle: number | null;
  /** What is saved, besides the date and the crop cycle. */
  values: Record<string, string | null>;
  amount: number | null; // in Rs, for the preview
  due: number;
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
  paid: ["paid", "paid amount", "amount paid", "paid so far", "received", "तिरेको", "पाएको रकम", "तिरेको रकम"],
  description: ["description", "item", "details", "particulars", "what", "remarks", "विवरण", "सामान"],
  supplier: ["shop or person", "shop", "supplier", "vendor", "paid to", "shop or supplier", "पसल", "पसल वा व्यक्ति"],
  category: ["category", "type", "kind", "किसिम", "वर्ग"],
  crop: ["crop", "बाली"],
  buyer: ["buyer", "customer", "sold to", "खरिदकर्ता", "ग्राहक"],
  kg: ["quantity", "qty", "kg", "weight", "quantity kg", "परिमाण", "तौल", "केजी"],
  price: ["price", "rate", "price per kg", "price you received", "दर", "मूल्य", "भाउ"],
  grade: ["grade", "ग्रेड"],
  notes: ["notes", "note", "remarks", "टिपोट", "कैफियत"],
};
/** The columns a file must have; "a|b" means one of them. */
const NEEDS: Record<Kind, string[]> = { expenses: ["date", "amount"], harvests: ["date", "crop", "kg"], sales: ["date", "crop", "kg", "price|amount"] };
/** What one unit of a "Quantity (quintal)" column is in kg. */
const UNITS: [RegExp, number][] = [[/kg|kilo|केजी|के\.?\s?जी/i, 1], [/quintal|qtl|क्विन्टल/i, 100], [/\bton(ne)?s?\b|\bmt\b|टन/i, 1000]];
/** "Amount (Rs)" -> "amount" */
const plain = (s: string) => s.toLowerCase().replace(/\(.*?\)|\/\s*kg/g, "").replace(/\b(rs|npr)\b\.?|रु\.?/g, "").replace(/[_\s.:]+/g, " ").trim();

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

/** The newest cycle of this crop that had started by the date; for a cost also the only cycle, because seed is bought before planting. */
export function cycleOn(crops: Crop[], crop: string, date: string, cost: boolean) {
  const cycles = crops.filter((c) => same(crop, c.crop_name)).sort((a, b) => b.start_date.localeCompare(a.start_date));
  return cycles.find((x) => x.start_date <= date) ?? (cost && cycles.length === 1 ? cycles[0] : undefined);
}

/** Null when the file lacks a column that this kind of record needs. */
export function readRecords(kind: Kind, text: string, crops: Crop[], today: string): { rows: Row[]; notes: Note[] } | null {
  const table = cells(text);
  const at: Record<string, number> = {};
  // The heads may stand under a title.
  const top = table.findIndex((r) => {
    const heads = r.map(plain);
    for (const [k, names] of Object.entries(HEADS)) at[k] = names.map((n) => heads.indexOf(n)).find((i) => i >= 0) ?? -1;
    if (kind !== "expenses" && at.price === at.amount) at.amount = -1; // "price" alone is per kg here
    return NEEDS[kind].every((k) => k.split("|").some((x) => at[x] >= 0));
  });
  if (top < 0) return null;

  const notes = new Set<Note>();
  const inBrackets = (k: string) => (at[k] >= 0 ? table[top][at[k]].match(/\((.+?)\)/)?.[1] : undefined);
  const kgOf = (unit: string) => UNITS.find(([name]) => name.test(unit))?.[1];
  const factor = kgOf(inBrackets("kg") ?? "kg"), perKg = kgOf(inBrackets("price") ?? "") ?? 1; // "Price (Rs/quintal)"
  if ((factor ?? 1) !== 1 || perKg !== 1) notes.add("other_unit");
  const body = table.map((r, i) => ({ r, line: i + 1 })).slice(top + 1).filter(({ r }) => r.some((c) => c.trim()));
  // 25/12/2026 tells how the whole file writes its dates; 03/04/2026 alone does not.
  const dates = body.map(({ r }) => parts(r[at.date] ?? ""));
  const slashed = dates.filter((p): p is Parts => !!p && !p.yearFirst);
  // Nepali months have up to 32 days, so both numbers can be told apart in the same way.
  const dayFirst = slashed.some((p) => p.a > 12), monthFirst = slashed.some((p) => p.b > 12);
  if (slashed.length && !dayFirst) notes.add(monthFirst ? "month_first" : "day_first");

  const rows = body.map(({ r, line }, i): Row => {
    const text = (k: string) => (at[k] >= 0 ? (r[at[k]] ?? "") : "").trim().replace(/^'(?=[=+\-@])/, ""); // our own download adds the '
    const row: Row = { line, date: "", cycle: null, values: {}, amount: null, due: 0 };
    if (kind === "expenses") {
      const cat = text("category");
      const found = CATEGORIES.find((c) => same(cat, c.label) || same(cat, c.value));
      if (cat && !found) notes.add("new_category");
      // A category we do not know stays readable in the description.
      const what = [text("description"), found ? "" : cat].filter(Boolean).join(", ");
      row.values = { category: found?.value ?? "other", description: what.slice(0, 200), supplier: text("supplier").slice(0, 120) };
    } else if (kind === "harvests") row.values = { grade: text("grade").slice(0, 20), notes: text("notes").slice(0, 200) };
    else row.values = { buyer: text("buyer").slice(0, 120) };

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
      const c = cycleOn(crops, crop, date, kind === "expenses");
      if (c) row.cycle = c.id;
      else if (kind === "expenses") notes.add("new_crop");
      else return { ...row, problem: "no_cycle" };
    } else if (kind !== "expenses") return { ...row, problem: "no_crop" };

    let total = 0;
    if (kind !== "expenses") {
      if (!text("kg")) return { ...row, problem: "no_kg" };
      if (!factor) return { ...row, problem: "bad_unit" };
      const kg = amount(text("kg").replace(/\s*(kg|केजी)\.?$/i, "")) * factor;
      if (!(kg > 0 && kg < 1e7)) return { ...row, problem: "bad_kg" };
      row.values.quantity_kg = String(Number(kg.toFixed(3)));
      if (kind === "harvests") return row;
      let price = text("price") ? amount(text("price")) / perKg : NaN;
      if (!text("price") && text("amount")) {
        price = Number((amount(text("amount")) / kg).toFixed(2));
        notes.add("price_from_total");
      }
      if (!(price >= 0.01 && price < 1e6)) return { ...row, problem: "bad_price" };
      row.values.price_npr_per_kg = price.toFixed(2);
      total = Number((price * kg).toFixed(2));
      // The file's own total shows a price that is not per kg, or a slip of the pen.
      if (text("amount") && !(Math.abs(amount(text("amount")) - total) <= 1 + 0.01 * total)) return { ...row, problem: "bad_total" };
    } else {
      if (!text("amount")) return { ...row, problem: "no_amount" };
      total = amount(text("amount"));
      if (!(total >= 0.01 && total < 1e10)) return { ...row, problem: "bad_amount" };
      row.values.amount_npr = total.toFixed(2);
    }
    row.amount = total;
    row.values.paid_npr = null;
    if (text("paid")) {
      const paid = amount(text("paid"));
      // A price worked out from a total can be a few paisa off.
      if (!(paid <= total + Math.max(0.005, notes.has("price_from_total") ? total * 0.001 + 1 : 0))) return { ...row, problem: "bad_paid" };
      if (paid < total - (notes.has("price_from_total") ? 1 : 0.005)) {
        row.values.paid_npr = paid.toFixed(2);
        row.due = total - paid;
      }
    }
    return row;
  });
  return { rows, notes: [...notes] };
}
