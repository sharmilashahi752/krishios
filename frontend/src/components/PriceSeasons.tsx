"use client";
// In which months a crop usually sells for more, from years of Kalimati prices (backend/crops/seasons.py).
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { axis, C, grid, tooltip } from "./charts";
import { Card, Segmented, Table, Td } from "./ui";
import { BS_MONTHS } from "@/lib/bs";
import { useFetch } from "@/lib/hooks";
import { dayMonth } from "@/lib/format";
import { getLang, td, tr } from "@/lib/i18n";
import type { Crop } from "@/lib/types";

export interface PriceSeason {
  crop: number;
  name: string;
  from: number;
  to: number;
  months: { month: number; level: number; years: number; above: number }[];
  helps: boolean; // moving a price by the pattern would have been nearer the truth in past years
  check: { plain: number; moved: number; years: number } | null;
  sources: string[];
}

export const usePriceSeasons = () => useFetch<PriceSeason[]>("/price-seasons/").data;

/** Prices are grouped by AD month. In Nepali each is shown as the two B.S. months it falls in. */
export function monthName(month: number, long = false) {
  if (getLang() === "ne") return `${BS_MONTHS[(month + 7) % 12]}–${BS_MONTHS[(month + 8) % 12]}`;
  return new Date(2000, month - 1, 1).toLocaleDateString("en-GB", { month: long ? "long" : "short" });
}

/** What a price of one month becomes in another. 1 where the pattern has not proved itself. */
export function seasonFactor(s: PriceSeason | undefined, from: number, to: number) {
  if (!s?.helps) return 1;
  const level = (m: number) => s.months.find((x) => x.month === m)?.level ?? 1;
  return to ? level(to) / level(from) : 1; // no selling month while the start date is empty
}

/** The month in which the last harvest is sold, 1 to 12. */
export function sellMonth(start: string, days: number) {
  const d = new Date(`${start}T12:00:00`);
  d.setDate(d.getDate() + days);
  return d.getMonth() + 1;
}

// The same start dates as the rotation planner (backend/planner/rotation.py, STARTS).
const STARTS = { spring: "02-15", summer: "06-01", winter: "10-01" } as const;

const percent = (level: number) => Math.round((level - 1) * 100);
const signed = (n: number) => `${n > 0 ? "+" : ""}${n}%`;

export function PriceSeasonsCard() {
  const seasons = usePriceSeasons();
  const { data: crops } = useFetch<Crop[]>("/crops/?active=true");
  const [picked, setPicked] = useState<string | null>(null);
  if (!seasons?.length) return null;
  const s = seasons.find((x) => String(x.crop) === picked) ?? seasons[0];
  const crop = crops?.find((c) => c.id === s.crop);
  const plantings = (["spring", "summer", "winter"] as const)
    .filter((k) => s.helps && crop?.seasons.includes(k))
    .map((k) => {
      const start = `${new Date().getFullYear()}-${STARTS[k]}`;
      const sold = sellMonth(start, crop!.duration_days);
      return { season: k, start, sold, change: percent(s.months.find((m) => m.month === sold)!.level) };
    })
    .sort((a, b) => b.change - a.change);
  const sorted = [...s.months].sort((a, b) => b.level - a.level);
  const best = sorted[0], worst = sorted[11];
  const data = s.months.map((m) => ({ ...m, name: monthName(m.month), change: percent(m.level) }));
  return (
    <Card title={tr("Best months to sell")} icon="analytics">
      <div className="mb-4 overflow-x-auto">
        <Segmented value={String(s.crop)} onChange={setPicked} options={seasons.map((x) => ({ value: String(x.crop), label: td(x.name) }))} />
      </div>
      <p className="mb-4 text-sm">
        {tr("{crop} usually sells for most in {best}: {up} against the average of the year, above it in {n} of {years} years. It is cheapest in {worst}: {down}.", {
          crop: td(s.name),
          best: monthName(best.month, true),
          up: signed(percent(best.level)),
          n: best.above,
          years: best.years,
          worst: monthName(worst.month, true),
          down: signed(percent(worst.level)),
        })}
      </p>
      <div className="h-64 min-w-0">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid {...grid} />
            <XAxis dataKey="name" {...axis} fontSize={11} minTickGap={4} />
            <YAxis {...axis} width={48} tickFormatter={signed} />
            <ReferenceLine y={0} stroke={C.stone} />
            <Tooltip {...tooltip} formatter={(v: unknown, _n, p) => [tr("{change}, above average in {n} of {years} years", { change: signed(Number(v)), n: p.payload.above, years: p.payload.years }), td(s.name)]} />
            <Bar dataKey="change" radius={4} maxBarSize={36}>
              {data.map((m) => (
                <Cell key={m.month} fill={m.change >= 0 ? C.brand : C.stone} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      {plantings.length > 0 && (
        <div className="mt-4">
          <h3 className="mb-2 text-sm font-medium">{tr("What this means for planting")}</h3>
          <Table head={[tr("If you plant in"), tr("Last harvest sold in"), tr("Usual price then")]}>
            {plantings.map((p) => (
              <tr key={p.season}>
                <Td className="font-medium">
                  <span>
                    {td(p.season)} <span className="font-normal text-stone-500">({tr("about {date}", { date: dayMonth(p.start) })})</span>
                  </span>
                </Td>
                <Td>{monthName(p.sold, true)}</Td>
                <Td className={p.change >= 0 ? "num font-medium text-brand-700" : "num font-medium text-stone-600"}>{tr("{change} against the year", { change: signed(p.change) })}</Td>
              </tr>
            ))}
          </Table>
          <p className="mt-2 text-xs text-stone-500">{tr("Counted with {n} days from start to last harvest. Yield and cost also differ by season, so compare whole plans in the crop planner.", { n: crop!.duration_days })}</p>
        </div>
      )}
      {s.check && !s.helps && <p className="mt-3 text-sm text-stone-600">{tr("For this crop the months differ too much from year to year to count on.")}</p>}
      <p className="mt-3 text-xs text-stone-500">
        {tr("What was usual at Kalimati from {from} to {to}, not a forecast. A month is often dear because little grows then, so check that your crop can grow at that time.", { from: s.from, to: s.to })}
        {s.sources.length > 0 && <> {tr("Older prices collected by {names} (CC BY 4.0), with only our crops kept.", { names: s.sources.join(", ") })}</>}
      </p>
    </Card>
  );
}
