"use client";
// Dates are always "YYYY-MM-DD" in AD outside this file. English uses the browser's
// date picker; Nepali picks day, month and year in Bikram Sambat.
import { Input, Select } from "./ui";
import { BS_MONTHS, BS_YEARS, bsMonthDays, fromBs, toBs, type BsDate } from "@/lib/bs";
import { today } from "@/lib/format";
import { getLang, tr } from "@/lib/i18n";

export function DateInput({ value, required, onChange }: { value: string; required?: boolean; onChange: (date: string) => void }) {
  const bs = value ? toBs(value) : null;
  if (getLang() !== "ne" || (value && !bs))
    return <Input type="date" value={value} required={required} onChange={(e) => onChange(e.target.value)} />;

  // Choosing one part of an empty date fills the other two from today.
  const base = bs ?? toBs(today());
  if (!base) return <Input type="date" value={value} required={required} onChange={(e) => onChange(e.target.value)} />;
  const set = (part: keyof BsDate) => (e: { target: { value: string } }) =>
    onChange(e.target.value ? fromBs({ ...base, [part]: Number(e.target.value) }) : "");
  const days = Array.from({ length: bsMonthDays(base.y, base.m) }, (_, i) => i + 1);
  const blank = (!required || !bs) && <option value="">—</option>;

  return (
    <>
      <div className="grid grid-cols-[1fr_1.5fr_1.3fr] gap-2">
        <Select aria-label={tr("Day")} className="px-2" value={bs?.d ?? ""} required={required} onChange={set("d")}>
          {blank}
          {days.map((d) => <option key={d} value={d}>{d}</option>)}
        </Select>
        <Select aria-label={tr("Month")} className="px-2" value={bs?.m ?? ""} required={required} onChange={set("m")}>
          {blank}
          {BS_MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
        </Select>
        <Select aria-label={tr("Year")} className="px-2" value={bs?.y ?? ""} required={required} onChange={set("y")}>
          {blank}
          {BS_YEARS.map((y) => <option key={y} value={y}>{y}</option>)}
        </Select>
      </div>
      {bs && <div className="mt-1 text-xs text-stone-500">{tr("{date} AD", { date: value })}</div>}
    </>
  );
}
