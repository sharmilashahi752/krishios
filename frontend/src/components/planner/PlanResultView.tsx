"use client";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Alert, Badge, Card, Stat, Table, Td, cx } from "@/components/ui";
import { area, kg, LAND_UNITS, npr, nprShort, num, unitName } from "@/lib/format";
import type { PlanResult, Usage } from "@/lib/types";
import { td, tr, type Key } from "@/lib/i18n";

const RESOURCE_LABEL: Record<string, Key> = {
  land: "Land",
  irrigated_land: "Irrigated land",
  budget: "Budget",
  water: "Water",
  labour: "Labour",
};

const resourceName = (name: string) => (RESOURCE_LABEL[name] ? tr(RESOURCE_LABEL[name]) : name);

function usageText(name: string, u: Usage | number, unit: string) {
  const v = typeof u === "number" ? u : u.used;
  if (name === "land" || name === "irrigated_land") return area(v, unit);
  if (name === "budget") return npr(v);
  if (name === "water") return tr("{n} m³", { n: num(v) });
  return tr("{n} person-days", { n: num(v) });
}

function shadowText(name: string, u: Usage, unit: string) {
  if (!u.binding || !u.shadow_price) return null;
  const s = u.shadow_price;
  if (name === "land" || name === "irrigated_land") {
    const perUnit = s * (LAND_UNITS[unit]?.ha ?? 1);
    return tr("One more {unit} would add about {amount} profit.", { unit: unitName(unit), amount: npr(perUnit) });
  }
  if (name === "budget") return tr("Each extra Rs 100 of budget would add about {amount} profit.", { amount: npr(s * 100) });
  if (name === "water") return tr("Each extra 100 m³ of water would add about {amount} profit.", { amount: npr(s * 100) });
  return tr("Each extra person-day of labour would add about {amount} profit.", { amount: npr(s) });
}

export function PlanResultView({ result, unit }: { result: PlanResult; unit: string }) {
  if (result.solver_status !== "optimal") return <Alert>{td(result.solver_message)}</Alert>;
  const planted = result.items.filter((i) => i.area_ha > 1e-6);
  const unsuitable = result.items.filter((i) => !i.suitable);
  const notChosen = result.items.filter((i) => i.suitable && i.area_ha <= 1e-6);

  const totalArea = planted.reduce((s, i) => s + i.area_ha, 0);
  const landLimit = result.usage.land?.limit ?? totalArea;
  const chart = planted.map((i) => ({ crop: td(i.crop_name), Revenue: Math.round(i.expected_revenue), Cost: Math.round(i.expected_cost), Profit: Math.round(i.expected_profit) }));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label={tr("Expected profit")} value={npr(result.expected_profit)} tone={result.expected_profit > 0 ? "good" : "bad"} />
        <Stat label={tr("Expected revenue")} value={npr(result.expected_revenue)} />
        <Stat label={tr("Production cost")} value={npr(result.expected_cost)} />
        <Stat label={tr("Land planted")} value={area(totalArea, unit)} sub={tr("of {total}", { total: usageText("land", result.usage.land?.limit ?? 0, unit) })} />
      </div>
      <Alert tone="blue">{td(result.solver_message)} {tr("These are estimates from the price, yield and cost you entered, not a promise of profit. You decide whether to use this plan.")}</Alert>

      <Card title={tr("Recommended crop mix")}>
        <Table head={[tr("Crop"), tr("Area"), tr("Share of land"), tr("Expected yield"), tr("Revenue"), tr("Cost"), tr("Profit"), tr("Break-even price")]} empty={planted.length === 0}>
          {planted.map((i) => (
            <tr key={i.crop}>
              <Td className="font-medium">{td(i.crop_name)}</Td>
              <Td className="num">{area(i.area_ha, unit)}</Td>
              <Td className="num">{num((i.area_ha / (landLimit || 1)) * 100)}%</Td>
              <Td className="num">{kg(i.area_ha * i.yield_kg_per_ha)}</Td>
              <Td className="num">{npr(i.expected_revenue)}</Td>
              <Td className="num">{npr(i.expected_cost)}</Td>
              <Td className="num font-medium">{npr(i.expected_profit)}</Td>
              <Td className="num" >{i.break_even_price ? tr("{price}/kg", { price: npr(i.break_even_price, 1) }) : "–"}</Td>
            </tr>
          ))}
        </Table>
        {chart.length > 0 && (
          <div className="mt-6 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chart} margin={{ left: 20 }}>
                <CartesianGrid stroke="#ebebea" strokeDasharray="4 4" vertical={false} />
                <XAxis dataKey="crop" fontSize={12} axisLine={false} tickLine={false} tick={{ fill: "#78716c" }} />
                <YAxis fontSize={12} axisLine={false} tickLine={false} tick={{ fill: "#78716c" }} tickFormatter={(v) => nprShort(v)} />
                <Tooltip formatter={(v) => npr(Number(v))} cursor={{ fill: "#f6f6f5" }} contentStyle={{ borderRadius: 12, border: "1px solid #ebebea", boxShadow: "0 8px 24px -12px rgba(0,0,0,.2)" }} />
                <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 13 }} formatter={(v) => <span style={{ color: "#57534e" }}>{v}</span>} />
                <Bar dataKey="Revenue" name={tr("Revenue")} fill="#78d8a2" radius={[6, 6, 0, 0]} />
                <Bar dataKey="Cost" name={tr("Cost")} fill="#f5b544" radius={[6, 6, 0, 0]} />
                <Bar dataKey="Profit" name={tr("Profit")} fill="#1fa65c" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card title={tr("How much of each limit the plan uses")}>
        <div className="space-y-4">
          {Object.entries(result.usage).map(([name, u]) => {
            const pct = u.limit > 0 ? Math.min(100, (u.used / u.limit) * 100) : 0;
            return (
              <div key={name}>
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span className="font-medium">
                    {resourceName(name)} {u.binding && <Badge tone="amber">{tr("limiting")}</Badge>}
                  </span>
                  <span className="num text-stone-600">
                    {tr("{used} of {limit}", { used: usageText(name, u.used, unit), limit: usageText(name, u.limit, unit) })}
                  </span>
                </div>
                <div className="mt-1 h-2 rounded-full bg-stone-100">
                  <div className={cx("h-2 rounded-full", u.binding ? "bg-amber-500" : "bg-brand-500")} style={{ width: `${pct}%` }} />
                </div>
                {(result.risk?.goal ?? "profit") === "profit" && shadowText(name, u, unit) && <p className="mt-1 text-xs text-stone-500">{shadowText(name, u, unit)}</p>}
              </div>
            );
          })}
        </div>
        <p className="mt-4 text-xs text-stone-500">
          {tr(result.checks_passed === false ? "The plan was checked against every limit before it was shown and failed." : "The plan was checked against every limit before it was shown.")}{" "}
          {tr("“Limiting” means this resource is fully used and is what stops more profit.")}
        </p>
      </Card>

      {(unsuitable.length > 0 || notChosen.length > 0) && (
        <Card title={tr("Crops left out")}>
          <ul className="space-y-1 text-sm">
            {notChosen.map((i) => (
              <li key={i.crop}>
                <span className="font-medium">{td(i.crop_name)}:</span>{" "}
                {i.net_return_per_ha <= 0
                  ? tr("expected to lose money with these figures.")
                  : tr("suitable, but other crops earn more from the limited {resources}.", {
                      resources: Object.entries(result.usage).filter(([, u]) => u.binding).map(([n]) => resourceName(n).toLowerCase()).join(tr(" and ")) || tr("resources"),
                    })}
              </li>
            ))}
            {unsuitable.map((i) => (
              <li key={i.crop}>
                <span className="font-medium">{td(i.crop_name)}:</span> {td(i.suitability_note)}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
