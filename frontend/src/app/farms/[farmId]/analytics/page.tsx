"use client";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Line, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis, ComposedChart } from "recharts";

import { axis, C, grid, legend, moneyAxis, PALETTE, tooltip } from "@/components/charts";
import { Icon } from "@/components/Icon";
import { Alert, Badge, Card, cx, Loading, PageHeader, Stat, Table, Td, TextLink } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, byMonth, kg, monthLabel, planName, npr, num, pct } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr, trx } from "@/lib/i18n";

interface Month { month: string; revenue: number; expenses: number; net: number; cumulative: number }

interface Side {
  revenue: number;
  cost: number;
  profit: number;
  roi: number | null;
}
interface Analytics {
  kpis: { revenue: number; expenses: number; other_income: number; interest: number; profit: number; roi: number | null; harvested_kg: number; loss_rate: number | null; task_completion: number | null; seasons: number };
  seasons: { plan: number; name: string; season: string; start_date: string; status: string; complete: boolean; planned: Side; actual: Side; profit_variance_pct: number | null }[];
  crops: {
    crop: string;
    cycles: number;
    area_ha: number;
    revenue: number;
    cost: number;
    profit: number;
    profit_per_ha: number | null;
    roi: number | null;
    planned_profit: number;
    yield_per_ha: number | null;
    planned_yield_per_ha: number | null;
    avg_price: number | null;
    unsold_kg: number;
  }[];
  monthly: Month[];
  monthly_bs: Month[];
  expenses_by_category: { category: string; label: string; amount: number }[];
  lessons: { crop: string; kind: string; tone: "green" | "amber" | "red"; text: string }[];
}

export default function AnalyticsPage() {
  const { farm, unit } = useFarm();
  const { data: a, error } = useFetch<Analytics>(`/farms/${farm.id}/analytics/`);

  if (error) return <Alert>{error}</Alert>;
  if (!a) return <Loading />;

  const seasonChart = a.seasons.map((s) => ({ name: planName(s.name), "Planned profit": Math.round(s.planned.profit), "Actual profit": Math.round(s.actual.profit) }));
  const yieldChart = a.crops.map((c) => ({ crop: td(c.crop), Planned: Math.round(c.planned_yield_per_ha ?? 0), Actual: Math.round(c.yield_per_ha ?? 0) }));

  return (
    <>
      <PageHeader
        title={tr("Farm performance")}
        subtitle={tr("How each season and each crop really performed, and what to change in the next plan.")}
        actions={<TextLink href={`/farms/${farm.id}/report`}>{tr("Plan vs actual detail")}</TextLink>}
      />
      <div className="space-y-6">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat icon="wallet" label={tr("Total sales")} value={npr(a.kpis.revenue)} />
          <Stat icon="expenses" label={tr("Total expenses")} value={npr(a.kpis.expenses)} />
          <Stat icon="report" label={tr("Net profit")} value={npr(a.kpis.profit)} tone={a.kpis.profit >= 0 ? "good" : "bad"} sub={
              <>
                {tr("ROI {pct}", { pct: pct(a.kpis.roi) })}
                {(a.kpis.other_income > 0 || a.kpis.interest > 0) && (
                  <span className="block">{tr("Includes {income} subsidies and {interest} loan interest", { income: npr(a.kpis.other_income), interest: npr(a.kpis.interest) })}</span>
                )}
              </>
            } />
          <Stat icon="harvest" label={tr("Harvested")} value={kg(a.kpis.harvested_kg)} sub={a.kpis.loss_rate != null ? tr("{pct} graded reject", { pct: pct(a.kpis.loss_rate, 1) }) : undefined} />
        </div>

        {a.lessons.length > 0 && (
          <Card title={tr("Lessons for your next plan")} icon="sparkle">
            <ul className="space-y-2">
              {a.lessons.map((l, i) => (
                <li key={i} className={cx("flex items-start gap-3 rounded-xl border px-4 py-3 text-sm", { green: "border-brand-100 bg-brand-50/60", amber: "border-amber-200/70 bg-amber-50/70", red: "border-red-100 bg-red-50/70" }[l.tone])}>
                  <Icon name={l.tone === "green" ? "check" : "alert"} className={cx("mt-0.5 h-4 w-4 shrink-0", { green: "text-brand-600", amber: "text-amber-600", red: "text-red-500" }[l.tone])} />
                  <span>{td(l.text)}</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-stone-500">
              {trx("Use these figures when you adjust prices and yields in the {planner}.", { planner: <TextLink href={`/farms/${farm.id}/planner`}>{tr("crop planner")}</TextLink> })}
            </p>
          </Card>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <Card title={tr("Seasons: planned vs actual profit")} icon="plans">
            {a.seasons.length === 0 ? (
              <p className="text-sm text-stone-600">{tr("No approved plans yet.")}</p>
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={seasonChart}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="name" {...axis} />
                    <YAxis {...moneyAxis} />
                    <Tooltip {...tooltip} />
                    <Legend {...legend} />
                    <Bar dataKey="Planned profit" name={tr("Planned profit")} fill={C.brandSoft} radius={[6, 6, 0, 0]} />
                    <Bar dataKey="Actual profit" name={tr("Actual profit")} fill={C.brand} radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card title={tr("Cash flow")} icon="wallet">
            {byMonth(a).length === 0 ? (
              <p className="text-sm text-stone-600">{tr("No expenses or sales recorded yet.")}</p>
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={byMonth(a)}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="month" tickFormatter={monthLabel} {...axis} />
                    <YAxis {...moneyAxis} />
                    <Tooltip {...tooltip} labelFormatter={(m) => monthLabel(String(m))} />
                    <Legend {...legend} />
                    <Bar dataKey="revenue" name={tr("Sales")} fill={C.brand} radius={[6, 6, 0, 0]} />
                    <Bar dataKey="expenses" name={tr("Expenses")} fill={C.amber} radius={[6, 6, 0, 0]} />
                    <Line dataKey="cumulative" name={tr("Running balance")} stroke="#1d1d1f" strokeWidth={2} dot={false} type="monotone" />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>
        </div>

        <Card title={tr("Crop ranking")} icon="crop">
          {a.crops.length === 0 ? (
            <p className="text-sm text-stone-600">{tr("No crop cycles yet.")}</p>
          ) : (
            <Table head={["#", tr("Crop"), tr("Cycles"), tr("Area"), tr("Sales"), tr("Cost"), tr("Profit"), tr("Profit / ha"), tr("ROI"), tr("Avg price")]}>
              {a.crops.map((c, i) => (
                <tr key={c.crop}>
                  <Td className="text-stone-500">{i + 1}</Td>
                  <Td className="font-medium">
                    {td(c.crop)} {i === 0 && c.profit > 0 && <Badge tone="green">{tr("best")}</Badge>}
                  </Td>
                  <Td className="num">{c.cycles}</Td>
                  <Td className="num whitespace-nowrap">{area(c.area_ha, unit)}</Td>
                  <Td className="num">{npr(c.revenue)}</Td>
                  <Td className="num">{npr(c.cost)}</Td>
                  <Td className={cx("num font-medium", c.profit < 0 ? "text-red-700" : "text-brand-700")}>{npr(c.profit)}</Td>
                  <Td className="num">{c.profit_per_ha != null ? npr(c.profit_per_ha) : "–"}</Td>
                  <Td className="num">{pct(c.roi)}</Td>
                  <Td className="num">{c.avg_price != null ? npr(c.avg_price, 1) : "–"}</Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card title={tr("Yield per hectare: plan vs actual")} icon="harvest">
            {a.crops.length === 0 && <p className="text-sm text-stone-600">{tr("No crop cycles yet.")}</p>}
            <div className={a.crops.length === 0 ? "hidden" : "h-64"}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={yieldChart}>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="crop" {...axis} />
                  <YAxis {...axis} tickFormatter={(v: number) => tr("{n}t", { n: Math.round(v / 1000) })} />
                  <Tooltip cursor={tooltip.cursor} contentStyle={tooltip.contentStyle} formatter={(v) => tr("{n} kg/ha", { n: num(Number(v)) })} />
                  <Legend {...legend} />
                  <Bar dataKey="Planned" name={tr("Plan")} fill={C.brandSoft} radius={[6, 6, 0, 0]} />
                  <Bar dataKey="Actual" name={tr("Actual")} fill={C.brand} radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card title={tr("Where the money went")} icon="expenses">
            {a.expenses_by_category.length === 0 ? (
              <p className="text-sm text-stone-600">{tr("No expenses yet.")}</p>
            ) : (
              <div className="flex flex-col items-center gap-4 sm:flex-row">
                <div className="h-56 w-56 shrink-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={a.expenses_by_category.map((e) => ({ ...e, label: td(e.label) }))} dataKey="amount" nameKey="label" innerRadius={55} outerRadius={90} paddingAngle={2} stroke="none">
                        {a.expenses_by_category.map((_, i) => (
                          <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
                        ))}
                      </Pie>
                      <Tooltip {...tooltip} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <ul className="w-full space-y-1.5 text-sm">
                  {a.expenses_by_category.map((e, i) => (
                    <li key={e.category} className="flex items-center gap-2">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: PALETTE[i % PALETTE.length] }} />
                      <span className="flex-1">{td(e.label)}</span>
                      <span className="num font-medium">{npr(e.amount)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </Card>
        </div>

        {byMonth(a).length > 1 && (
          <Card title={tr("Running balance")} icon="analytics">
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={byMonth(a)}>
                  <defs>
                    <linearGradient id="bal" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={C.brand} stopOpacity={0.3} />
                      <stop offset="100%" stopColor={C.brand} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid {...grid} />
                  <XAxis dataKey="month" tickFormatter={monthLabel} {...axis} />
                  <YAxis {...moneyAxis} />
                  <Tooltip {...tooltip} labelFormatter={(m) => monthLabel(String(m))} />
                  <Area dataKey="cumulative" name={tr("Balance")} stroke={C.brand} strokeWidth={2} fill="url(#bal)" type="monotone" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>
        )}
        <p className="text-xs text-stone-500">{tr("Task completion: {pct} · Seasons analysed: {n}", { pct: pct(a.kpis.task_completion), n: a.kpis.seasons })}</p>
      </div>
    </>
  );
}
