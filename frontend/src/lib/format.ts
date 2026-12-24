import { BS_FIRST_YEAR, BS_MONTHS, bsLabel } from "./bs";
import { getLang, td, tr, type Key } from "./i18n";

// Land units used in Nepal, in hectares.
export const LAND_UNITS: Record<string, { label: Key; ha: number }> = {
  ha: { label: "hectare", ha: 1 },
  ropani: { label: "ropani", ha: 0.050872 },
  aana: { label: "aana", ha: 0.0031795 },
  bigha: { label: "bigha", ha: 0.677263 },
  kattha: { label: "kattha", ha: 0.0338632 },
};

export const toHa = (value: number, unit: string) => value * (LAND_UNITS[unit]?.ha ?? 1);
export const fromHa = (ha: number, unit: string) => ha / (LAND_UNITS[unit]?.ha ?? 1);

/** The unit's name in the current language. */
export const unitName = (unit: string) => (LAND_UNITS[unit] ? tr(LAND_UNITS[unit].label) : unit);

export function area(ha: number | null | undefined, unit = "ha") {
  if (ha == null) return "–";
  const v = fromHa(ha, unit);
  return `${v.toLocaleString("en-IN", { maximumFractionDigits: v < 10 ? 2 : 1 })} ${unitName(unit)}`;
}

// NPR with Nepali/Indian digit grouping (1,00,000).
export function npr(v: number | string | null | undefined, digits = 0) {
  if (v == null || v === "") return "–";
  const n = typeof v === "string" ? parseFloat(v) : v;
  return `${getLang() === "ne" ? "रु" : "Rs"} ${n.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits })}`;
}

export function num(v: number | null | undefined, digits = 0) {
  if (v == null) return "–";
  return v.toLocaleString("en-IN", { maximumFractionDigits: digits });
}

export const kg = (v: number | null | undefined, digits = 0) => tr("{n} kg", { n: num(v, digits) });

// The Nepali version shows dates in Bikram Sambat. They are stored and sent as AD.
const isoDay = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);

/** Dates from the API (ISO timestamps), in the reader's language. */
export function shortDate(iso: string) {
  const d = new Date(iso);
  return getLang() === "ne" ? bsLabel(isoDay(d)) : d.toLocaleDateString("en-GB", { dateStyle: "medium" });
}

export function dateTime(iso: string) {
  const d = new Date(iso);
  if (getLang() === "ne") return `${bsLabel(isoDay(d))}, ${d.toLocaleTimeString("en-GB", { timeStyle: "short" })}`;
  return d.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

const NE_DAYS = ["आइतबार", "सोमबार", "मङ्गलबार", "बुधबार", "बिहीबार", "शुक्रबार", "शनिबार"];
const localDay = (date: string) => new Date(`${date}T00:00`); // without a time, JS reads the date as UTC

/** A plain "YYYY-MM-DD" date in full: "24 Dec 2026" in English, "5 पुस 2083" in Nepali. */
export const day = (date: string) => (getLang() === "ne" ? bsLabel(date) : date && localDay(date).toLocaleDateString("en-GB", { dateStyle: "medium" }));

/** Weekday of a plain "YYYY-MM-DD" date. */
export function weekday(date: string) {
  const d = localDay(date);
  return getLang() === "ne" ? NE_DAYS[d.getDay()] : d.toLocaleDateString("en-GB", { weekday: "long" });
}

/** "21 Dec" of a plain "YYYY-MM-DD" date. */
export function dayMonth(date: string) {
  return getLang() === "ne" ? bsLabel(date, false) : localDay(date).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

/** The API groups money by AD month and by B.S. month; pick the reader's calendar. */
export const byMonth = <T,>(r: { monthly: T[]; monthly_bs: T[] }) => (getLang() === "ne" ? r.monthly_bs : r.monthly);

/** Label of a "YYYY-MM" month from byMonth(). */
export function monthLabel(key: string) {
  const [y, m] = key.split("-").map(Number);
  return getLang() === "ne" && y >= BS_FIRST_YEAR ? `${BS_MONTHS[m - 1]} ${y}` : key;
}

/** Plans saved without a name are called "Winter plan 2026-12-20" by the API. */
export function planName(name: string) {
  const m = getLang() === "ne" && /^(Winter|Spring|Summer) plan (\d{4}-\d\d-\d\d)$/.exec(name);
  return m ? `${td(m[1].toLowerCase())} योजना ${bsLabel(m[2])}` : name;
}

export function today() {
  return isoDay(new Date());
}

export const SEASONS: { value: string; label: Key }[] = [
  { value: "winter", label: "Winter (Oct–Feb)" },
  { value: "spring", label: "Spring (Feb–May)" },
  { value: "summer", label: "Summer / monsoon (Jun–Sep)" },
];

export function pct(v: number | null | undefined, digits = 0) {
  if (v == null || !isFinite(v)) return "–";
  return `${(v * 100).toLocaleString("en-IN", { maximumFractionDigits: digits })}%`;
}

/** Short money for chart axes: Rs 1.2L, Rs 45K. */
export function nprShort(v: number) {
  const a = Math.abs(v);
  const sign = v < 0 ? "−" : "";
  const ne = getLang() === "ne";
  if (a >= 1e7) return `${sign}${(a / 1e7).toFixed(1)}${ne ? " करोड" : "Cr"}`;
  if (a >= 1e5) return `${sign}${(a / 1e5).toFixed(1)}${ne ? " लाख" : "L"}`;
  if (a >= 1e3) return `${sign}${Math.round(a / 1e3)}${ne ? " हजार" : "K"}`;
  return `${sign}${Math.round(a)}`;
}

export function labelize(label: string) {
  // "Tomato___Early_blight" -> "Tomato · Early blight"
  const [crop, rest] = label.split("___");
  return rest ? `${crop.replaceAll("_", " ")} · ${rest.replaceAll("_", " ")}` : label.replaceAll("_", " ");
}

/** Disease library entries carry their own Nepali name; some seeded ones leave it empty. */
export const diseaseName = (d: { name: string; name_ne: string }) => (getLang() === "ne" ? d.name_ne || td(d.name) : d.name);
