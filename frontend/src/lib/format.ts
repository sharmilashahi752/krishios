// Land units used in Nepal, in hectares.
export const LAND_UNITS: Record<string, { label: string; ha: number }> = {
  ha: { label: "hectare", ha: 1 },
  ropani: { label: "ropani", ha: 0.050872 },
  aana: { label: "aana", ha: 0.0031795 },
  bigha: { label: "bigha", ha: 0.677263 },
  kattha: { label: "kattha", ha: 0.0338632 },
};

export const toHa = (value: number, unit: string) => value * (LAND_UNITS[unit]?.ha ?? 1);
export const fromHa = (ha: number, unit: string) => ha / (LAND_UNITS[unit]?.ha ?? 1);

export function area(ha: number | null | undefined, unit = "ha") {
  if (ha == null) return "–";
  const v = fromHa(ha, unit);
  return `${v.toLocaleString("en-IN", { maximumFractionDigits: v < 10 ? 2 : 1 })} ${LAND_UNITS[unit]?.label ?? unit}`;
}

// NPR with Nepali/Indian digit grouping (1,00,000).
export function npr(v: number | string | null | undefined, digits = 0) {
  if (v == null || v === "") return "–";
  const n = typeof v === "string" ? parseFloat(v) : v;
  return `Rs ${n.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits })}`;
}

export function num(v: number | null | undefined, digits = 0) {
  if (v == null) return "–";
  return v.toLocaleString("en-IN", { maximumFractionDigits: digits });
}

export function today() {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export const SEASONS = [
  { value: "winter", label: "Winter (Oct–Feb)" },
  { value: "spring", label: "Spring (Feb–May)" },
  { value: "summer", label: "Summer / monsoon (Jun–Sep)" },
];
