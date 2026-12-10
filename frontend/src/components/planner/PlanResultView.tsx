"use client";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Alert, Badge, Card, Stat, Table, Td, cx } from "@/components/ui";
import { area, LAND_UNITS, npr, num } from "@/lib/format";
import type { PlanResult, Usage } from "@/lib/types";

const RESOURCE_LABEL: Record<string, string> = {
  land: "Land",
  irrigated_land: "Irrigated land",
  budget: "Budget",
  water: "Water",
  labour: "Labour",
};

function usageText(name: string, u: Usage | number, unit: string) {
  const v = typeof u === "number" ? u : u.used;
  if (name === "land" || name === "irrigated_land") return area(v, unit);
  if (name === "budget") return npr(v);
  if (name === "water") return `${num(v)} m³`;
  return `${num(v)} person-days`;
}

function shadowText(name: string, u: Usage, unit: string) {
  if (!u.binding || !u.shadow_price) return null;
  const s = u.shadow_price;
  if (name === "land" || name === "irrigated_land") {
    const perUnit = s * (LAND_UNITS[unit]?.ha ?? 1);
    return `One more ${LAND_UNITS[unit]?.label ?? unit} would add about ${npr(perUnit)} profit.`;
  }
  if (name === "budget") return `Each extra Rs 100 of budget would add about ${npr(s * 100)} profit.`;
  if (name === "water") return `Each extra 100 m³ of water would add about ${npr(s * 100)} profit.`;
  return `Each extra person-day of labour would add about ${npr(s)} profit.`;
}

export function PlanResultView({ result, unit }: { result: PlanResult; unit: string }) {
  if (result.solver_status !== "optimal") return <Alert>{result.solver_message}</Alert>;
  const planted = result.items.filter((i) => i.area_ha > 1e-6);
  const unsuitable = result.items.filter((i) => !i.suitable);
  const notChosen = result.items.filter((i) => i.suitable && i.area_ha <= 1e-6);

  const totalArea = planted.reduce((s, i) => s + i.area_ha, 0);
  const landLimit = result.usage.land?.limit ?? totalArea;
  const chart = planted.map((i) => ({ crop: i.crop_name, Revenue: Math.round(i.expected_revenue), Cost: Math.round(i.expected_cost), Profit: Math.round(i.expected_profit) }));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Expected profit" value={npr(result.expected_profit)} tone={result.expected_profit > 0 ? "good" : "bad"} />
        <Stat label="Expected revenue" value={npr(result.expected_revenue)} />
        <Stat label="Production cost" value={npr(result.expected_cost)} />
        <Stat label="Land planted" value={area(totalArea, unit)} sub={`of ${usageText("land", result.usage.land?.limit ?? 0, unit)}`} />
      </div>
      <Alert tone="blue">{result.solver_message} These are estimates from the price, yield and cost you entered, not a promise of profit. You decide whether to use this plan.</Alert>

      <Card title="Recommended crop mix">
        <Table head={["Crop", "Area", "Share of land", "Expected yield", "Revenue", "Cost", "Profit", "Break-even price"]} empty={planted.length === 0}>
          {planted.map((i) => (
            <tr key={i.crop}>
              <Td className="font-medium">{i.crop_name}</Td>
              <Td className="num">{area(i.area_ha, unit)}</Td>
              <Td className="num">{num((i.area_ha / (landLimit || 1)) * 100)}%</Td>
              <Td className="num">{num(i.area_ha * i.yield_kg_per_ha)} kg</Td>
              <Td className="num">{npr(i.expected_revenue)}</Td>
              <Td className="num">{npr(i.expected_cost)}</Td>
              <Td className="num font-medium">{npr(i.expected_profit)}</Td>
              <Td className="num" >{i.break_even_price ? `${npr(i.break_even_price, 1)}/kg` : "–"}</Td>
            </tr>
          ))}
        </Table>
        {chart.length > 0 && (
          <div className="mt-6 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chart} margin={{ left: 20 }}>
                <CartesianGrid stroke="#ebebea" strokeDasharray="4 4" vertical={false} />
                <XAxis dataKey="crop" fontSize={12} axisLine={false} tickLine={false} tick={{ fill: "#78716c" }} />
                <YAxis fontSize={12} axisLine={false} tickLine={false} tick={{ fill: "#78716c" }} tickFormatter={(v) => `${Math.round(v / 1000)}k`} />
                <Tooltip formatter={(v) => npr(Number(v))} cursor={{ fill: "#f6f6f5" }} contentStyle={{ borderRadius: 12, border: "1px solid #ebebea", boxShadow: "0 8px 24px -12px rgba(0,0,0,.2)" }} />
                <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 13 }} formatter={(v) => <span style={{ color: "#57534e" }}>{v}</span>} />
                <Bar dataKey="Revenue" fill="#78d8a2" radius={[6, 6, 0, 0]} />
                <Bar dataKey="Cost" fill="#f5b544" radius={[6, 6, 0, 0]} />
                <Bar dataKey="Profit" fill="#1fa65c" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card title="How much of each limit the plan uses">
        <div className="space-y-4">
          {Object.entries(result.usage).map(([name, u]) => {
            const pct = u.limit > 0 ? Math.min(100, (u.used / u.limit) * 100) : 0;
            return (
              <div key={name}>
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span className="font-medium">
                    {RESOURCE_LABEL[name] ?? name} {u.binding && <Badge tone="amber">limiting</Badge>}
                  </span>
                  <span className="num text-stone-600">
                    {usageText(name, u.used, unit)} of {usageText(name, u.limit, unit)}
                  </span>
                </div>
                <div className="mt-1 h-2 rounded-full bg-stone-100">
                  <div className={cx("h-2 rounded-full", u.binding ? "bg-amber-500" : "bg-brand-500")} style={{ width: `${pct}%` }} />
                </div>
                {shadowText(name, u, unit) && <p className="mt-1 text-xs text-stone-500">{shadowText(name, u, unit)}</p>}
              </div>
            );
          })}
        </div>
        <p className="mt-4 text-xs text-stone-500">
          The plan was checked against every limit before it was shown{result.checks_passed === false ? " and failed" : ""}. “Limiting” means this resource is fully used and is what stops more profit.
        </p>
      </Card>

      {(unsuitable.length > 0 || notChosen.length > 0) && (
        <Card title="Crops left out">
          <ul className="space-y-1 text-sm">
            {notChosen.map((i) => (
              <li key={i.crop}>
                <span className="font-medium">{i.crop_name}:</span>{" "}
                {i.net_return_per_ha <= 0
                  ? "expected to lose money with these figures."
                  : `suitable, but other crops earn more from the limited ${Object.entries(result.usage).filter(([, u]) => u.binding).map(([n]) => (RESOURCE_LABEL[n] ?? n).toLowerCase()).join(" and ") || "resources"}.`}
              </li>
            ))}
            {unsuitable.map((i) => (
              <li key={i.crop}>
                <span className="font-medium">{i.crop_name}:</span> {i.suitability_note}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
