"use client";
// How much to water each growing crop. The API sends what the roots need; the water
// to give is more, because every irrigation method loses some on the way.
import { useState } from "react";

import { Card, Input, Label, Select, Table, Td } from "./ui";
import type { WaterNeed } from "./Weather";
import { useFarm } from "@/lib/farm";
import { area, num } from "@/lib/format";
import { td, tr, type Key } from "@/lib/i18n";

// Field application efficiency: FAO, Irrigation Scheduling (Training Manual 4), Annex I, Table 8.
const METHODS: Record<string, { label: Key; efficiency: number }> = {
  surface: { label: "Furrow, basin or flood", efficiency: 0.6 },
  sprinkler: { label: "Sprinkler", efficiency: 0.75 },
  drip: { label: "Drip", efficiency: 0.9 },
};

const STAGE: Record<"initial" | "development" | "mid" | "late", Key> = {
  initial: "Just planted",
  development: "Growing leaves",
  mid: "Full growth",
  late: "Near harvest",
};

export function WateringCard({ rows }: { rows: WaterNeed[] }) {
  const { unit } = useFarm();
  const [method, setMethod] = useState("surface");
  const [flow, setFlow] = useState("");
  const lps = Number(flow);

  return (
    <Card title={tr("Watering this week")} icon="sprout">
      <div className="mb-4 grid gap-4 sm:grid-cols-2">
        <Label label={tr("How you water")}>
          <Select value={method} onChange={(e) => setMethod(e.target.value)}>
            {Object.entries(METHODS).map(([k, m]) => (
              <option key={k} value={k}>{tr(m.label)}</option>
            ))}
          </Select>
        </Label>
        <Label label={tr("Pump flow in litres per second (optional)")} hint={tr("Time how long the pump takes to fill a drum of known size.")}>
          <Input type="number" min="0" step="any" value={flow} onChange={(e) => setFlow(e.target.value)} />
        </Label>
      </div>
      <Table head={[tr("Crop"), tr("Water to give"), ...(lps > 0 ? [tr("Pump time")] : []), tr("Growth stage"), tr("Crop needs"), tr("Useful rain")]}>
        {rows.map((r) => {
          const crop = (
            <Td className="whitespace-nowrap font-medium">
              {td(r.crop)}
              <div className="text-xs font-normal text-stone-500">{r.field ? `${r.field} · ` : ""}{area(r.area_ha, unit)}</div>
              {r.soil && (
                <div className={r.soil.state === "dry" ? "text-xs font-medium text-amber-700" : "text-xs font-medium text-brand-700"}>
                  {r.soil.state === "dry" ? tr("Sensor: {pct}%, too dry. Water now.", { pct: num(r.soil.pct) }) : tr("Sensor: {pct}%, still moist. Wait.", { pct: num(r.soil.pct) })}
                </div>
              )}
            </Td>
          );
          if (r.stage === null || r.stage === "nursery")
            return (
              <tr key={r.cycle}>
                {crop}
                <td colSpan={lps > 0 ? 5 : 4} className="px-4 py-3 text-sm text-stone-600">
                  {r.stage === null ? tr("No water figures for this crop yet.") : tr("Still in the nursery. Keep the seedbed moist.")}
                </td>
              </tr>
            );
          const m3 = (r.net_m3 ?? 0) / METHODS[method].efficiency;
          return (
            <tr key={r.cycle}>
              {crop}
              {m3 > 0 ? (
                <Td className="num whitespace-nowrap font-medium">
                  {tr("{n} m³", { n: num(m3, m3 < 10 ? 1 : 0) })}
                  <div className="text-xs font-normal text-stone-500">{tr("{n} litres", { n: num(Math.round(m3 * 10) * 100) })}</div>
                </Td>
              ) : (
                <Td>{tr("No watering needed, the rain is enough")}</Td>
              )}
              {lps > 0 && <Td className="num whitespace-nowrap">{m3 > 0 ? tr("{n} hours", { n: num(m3 / (lps * 3.6), 1) }) : "–"}</Td>}
              <Td className="whitespace-nowrap">{tr(STAGE[r.stage])}</Td>
              <Td className="num whitespace-nowrap">{tr("{n} mm", { n: num(r.use_mm, 1) })}</Td>
              <Td className="num whitespace-nowrap">{tr("{n} mm", { n: num(r.rain_mm, 1) })}</Td>
            </tr>
          );
        })}
      </Table>
      <p className="mt-4 text-sm text-stone-600">
        {tr("Total for the next {n} days. Split it over two or three waterings and check the soil first: if it is still moist a finger deep, wait.", { n: rows[0].days })}
      </p>
      <p className="mt-2 text-xs text-stone-500">
        {tr("Estimate by the FAO-56 method from the forecast. It does not know how wet your soil is now. Crop figures are from dry regions abroad and have not been checked in Nepal.")}
      </p>
    </Card>
  );
}
