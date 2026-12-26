"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { FirstCycle } from "@/components/NextStep";
import { Suspense } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Card, cx, Loading, PageHeader, Select, Stat, Table, Td } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, byMonth, day, kg, monthLabel, npr, nprShort, num, planName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Plan } from "@/lib/types";
import { td, tr } from "@/lib/i18n";

interface Side {
  yield_kg?: number;
  harvested_kg?: number;
  sold_kg?: number;
  revenue: number;
  cost: number;
  profit: number;
  price_per_kg: number | null;
  yield_per_ha: number | null;
}

interface Report {
  cycles: { cycle: number; crop: string; status: string; area_ha: number; start_date: string; planned: Side; actual: Side; variance: Record<string, number> }[];
  totals: { planned: { revenue: number; cost: number; profit: number; yield_kg: number }; actual: { revenue: number; cost: number; profit: number; harvested_kg: number }; profit_variance: number };
  expenses_by_category: { category: string; label: string; amount: number }[];
  unallocated_expenses: number | null;
  monthly: { month: string; revenue: number; expenses: number }[];
  monthly_bs: { month: string; revenue: number; expenses: number }[];
  note: string;
}

function Diff({ v, invert = false }: { v: number; invert?: boolean }) {
  const good = invert ? v <= 0 : v >= 0;
  return <span className={cx("num", good ? "text-brand-700" : "text-red-700")}>{v >= 0 ? "+" : "−"}{npr(Math.abs(v))}</span>;
}

function ReportInner() {
  const { farm, unit } = useFarm();
  const router = useRouter();
  const plan = useSearchParams().get("plan") ?? "";
  const { data: plans } = useFetch<Plan[]>(`/plans/?farm=${farm.id}&status=approved`);
  const { data: r } = useFetch<Report>(`/farms/${farm.id}/report/${plan ? `?plan=${plan}` : ""}`);

  const chart = r?.cycles.map((c) => ({ crop: td(c.crop), "Planned profit": Math.round(c.planned.profit), "Actual profit": Math.round(c.actual.profit) })) ?? [];

  return (
    <>
      <PageHeader
        title={tr("Plan vs actual")}
        subtitle={tr("How the season really went compared with the plan. Use what you learn here to adjust prices, yields and costs in your next plan.")}
        actions={
          <Select aria-label={tr("Plan")} value={plan} onChange={(e) => router.replace(`/farms/${farm.id}/report${e.target.value ? `?plan=${e.target.value}` : ""}`)} className="w-auto">
            <option value="">{tr("All crop cycles")}</option>
            {plans?.map((p) => (
              <option key={p.id} value={p.id}>
                {planName(p.name)}
              </option>
            ))}
          </Select>
        }
      />
      {!r ? (
        <Loading />
      ) : r.cycles.length === 0 ? (
        <Card>
          <FirstCycle />
        </Card>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label={tr("Planned profit")} value={npr(r.totals.planned.profit)} />
            <Stat label={tr("Actual profit so far")} value={npr(r.totals.actual.profit)} tone={r.totals.actual.profit >= 0 ? "good" : "bad"} />
            <Stat label={tr("Difference")} value={<Diff v={r.totals.profit_variance} />} />
            <Stat label={tr("Harvested")} value={kg(r.totals.actual.harvested_kg)} sub={tr("planned {n} kg", { n: num(r.totals.planned.yield_kg) })} />
          </div>

          <Card title={tr("Profit by crop")}>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chart} margin={{ left: 20 }}>
                  <CartesianGrid stroke="#ebebea" strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="crop" fontSize={12} axisLine={false} tickLine={false} tick={{ fill: "#78716c" }} />
                  <YAxis fontSize={12} axisLine={false} tickLine={false} tick={{ fill: "#78716c" }} tickFormatter={(v) => nprShort(v)} />
                  <Tooltip formatter={(v) => npr(Number(v))} cursor={{ fill: "#f6f6f5" }} contentStyle={{ borderRadius: 12, border: "1px solid #ebebea", boxShadow: "0 8px 24px -12px rgba(0,0,0,.2)" }} />
                  <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 13 }} formatter={(v) => <span style={{ color: "#57534e" }}>{v}</span>} />
                  <Bar dataKey="Planned profit" name={tr("Planned profit")} fill="#aeeac6" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="Actual profit" name={tr("Actual profit")} fill="#1fa65c" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card title={tr("Crop by crop")}>
            <Table head={[tr("Crop"), tr("Area"), "", tr("Yield"), tr("Price / kg"), tr("Revenue"), tr("Cost"), tr("Profit")]}>
              {r.cycles.map((c) => (
                <tr key={c.cycle}>
                  <Td className="font-medium">
                    {td(c.crop)}
                    <div className="text-xs font-normal text-stone-500">
                      {day(c.start_date)} · {td(c.status)}
                    </div>
                  </Td>
                  <Td className="num whitespace-nowrap">{area(c.area_ha, unit)}</Td>
                  <Td className="text-xs leading-6 text-stone-500">
                    {tr("Plan")}
                    <br />
                    {tr("Actual")}
                    <br />
                    {tr("Difference")}
                  </Td>
                  <Td className="num whitespace-nowrap leading-6">
                    {kg(c.planned.yield_kg)}
                    <br />
                    {kg(c.actual.harvested_kg)}
                    <br />
                    <span className="text-stone-500">{kg(c.variance.yield_kg)}</span>
                  </Td>
                  <Td className="num whitespace-nowrap leading-6">
                    {c.planned.price_per_kg != null ? npr(c.planned.price_per_kg, 1) : "–"}
                    <br />
                    {c.actual.price_per_kg != null ? npr(c.actual.price_per_kg, 1) : "–"}
                  </Td>
                  <Td className="num whitespace-nowrap leading-6">
                    {npr(c.planned.revenue)}
                    <br />
                    {npr(c.actual.revenue)}
                    <br />
                    <Diff v={c.variance.revenue} />
                  </Td>
                  <Td className="num whitespace-nowrap leading-6">
                    {npr(c.planned.cost)}
                    <br />
                    {npr(c.actual.cost)}
                    <br />
                    <Diff v={c.variance.cost} invert />
                  </Td>
                  <Td className="num whitespace-nowrap font-medium leading-6">
                    {npr(c.planned.profit)}
                    <br />
                    {npr(c.actual.profit)}
                    <br />
                    <Diff v={c.variance.profit} />
                  </Td>
                </tr>
              ))}
            </Table>
            <p className="mt-3 text-xs text-stone-500">{td(r.note)}</p>
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card title={tr("Where the money went")}>
              <Table head={[tr("Category"), tr("Amount")]}>
                {r.expenses_by_category.map((e) => (
                  <tr key={e.category}>
                    <Td>{td(e.label)}</Td>
                    <Td className="num text-right">{npr(e.amount)}</Td>
                  </tr>
                ))}
              </Table>
              {r.unallocated_expenses != null && r.unallocated_expenses > 0 && (
                <p className="mt-3 text-sm text-stone-600">{tr("Whole-farm costs not linked to a crop: {amount}", { amount: npr(r.unallocated_expenses) })}</p>
              )}
            </Card>
            <Card title={tr("Money in and out by month")}>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={byMonth(r)} margin={{ left: 20 }}>
                    <CartesianGrid stroke="#ebebea" strokeDasharray="4 4" vertical={false} />
                    <XAxis dataKey="month" tickFormatter={monthLabel} fontSize={12} axisLine={false} tickLine={false} tick={{ fill: "#78716c" }} />
                    <YAxis fontSize={12} axisLine={false} tickLine={false} tick={{ fill: "#78716c" }} tickFormatter={(v) => nprShort(v)} />
                    <Tooltip labelFormatter={(m) => monthLabel(String(m))} formatter={(v) => npr(Number(v))} cursor={{ fill: "#f6f6f5" }} contentStyle={{ borderRadius: 12, border: "1px solid #ebebea", boxShadow: "0 8px 24px -12px rgba(0,0,0,.2)" }} />
                    <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 13 }} formatter={(v) => <span style={{ color: "#57534e" }}>{v}</span>} />
                    <Bar dataKey="revenue" name={tr("Sales")} fill="#1fa65c" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="expenses" name={tr("Expenses")} fill="#f5b544" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}

export default function ReportPage() {
  return (
    <Suspense fallback={<Loading />}>
      <ReportInner />
    </Suspense>
  );
}
