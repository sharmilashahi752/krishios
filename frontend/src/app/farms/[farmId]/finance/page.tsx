"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { axis, C, grid, moneyAxis, tooltip } from "@/components/charts";
import { PriceSwings, type Swings } from "@/components/PriceSwings";
import { Alert, Badge, Button, Card, cx, Loading, PageHeader, Segmented, Select, Stat, Table, Td, TextLink } from "@/components/ui";
import { post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { npr, nprShort, pct, planName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Plan } from "@/lib/types";
import { td, tr } from "@/lib/i18n";

interface Scenario {
  revenue: number;
  expenses: number;
  profit: number;
  roi: number | null;
  crops: { crop_id: number; crop: string; revenue: number; cost: number; profit: number }[];
}

interface MonteCarlo {
  runs: number;
  mean: number;
  p10: number;
  p50: number;
  p90: number;
  value_at_risk_5: number;
  expected_shortfall_5: number;
  prob_loss: number;
  histogram: { from: number; to: number; count: number }[];
  assumptions: { price_swings: Swings };
}

interface Finance {
  plan: number;
  plan_name: string;
  status: string;
  investment: number;
  budget: number;
  unused_budget: number;
  base: Scenario;
  break_even: { price_drop: number | null; yield_drop: number | null; cost_rise: number | null };
  sensitivity: { base_profit: number; step: number; rows: { crop: string; driver: string; low: number; high: number }[] };
  budget_tracking: null | {
    budget: number;
    planned_cost: number;
    spent_on_crops: number;
    spent_farm_wide: number;
    remaining_budget: number;
    cycles: { cycle: number; crop: string; status: string; planned_cost: number; spent: number; remaining: number; used_share: number | null }[];
  };
  note: string;
}

const RISK = {
  low: { price_volatility: 0.1, yield_volatility: 0.08, cost_volatility: 0.04 },
  normal: { price_volatility: 0.2, yield_volatility: 0.15, cost_volatility: 0.08 },
  high: { price_volatility: 0.35, yield_volatility: 0.25, cost_volatility: 0.12 },
};

function Slider({ label, value, onChange, min, max, invert }: { label: string; value: number; onChange: (v: number) => void; min: number; max: number; invert?: boolean }) {
  const good = invert ? value < 0 : value > 0;
  const bad = invert ? value > 0 : value < 0;
  return (
    <label className="block">
      <div className="mb-1.5 flex items-center justify-between text-sm">
        <span className="font-medium text-stone-700">{label}</span>
        <span className={cx("num rounded-md px-2 py-0.5 text-[0.8125rem] font-semibold", good && "bg-brand-50 text-brand-700", bad && "bg-red-50 text-red-700", !good && !bad && "bg-stone-100 text-stone-600")}>
          {value > 0 ? "+" : ""}
          {value}%
        </span>
      </div>
      <input type="range" min={min} max={max} step={1} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-[#1fa65c]" />
      <div className="flex justify-between text-[0.6875rem] text-stone-500">
        <span>{min}%</span>
        <span>0</span>
        <span>+{max}%</span>
      </div>
    </label>
  );
}

function FinanceInner() {
  const { farm } = useFarm();
  const router = useRouter();
  const params = useSearchParams();
  const { data: plans } = useFetch<Plan[]>(`/plans/?farm=${farm.id}`);
  const usable = useMemo(() => plans?.filter((p) => p.status !== "archived") ?? [], [plans]);
  const planId = params.get("plan") ?? String(usable.find((p) => p.status === "approved")?.id ?? usable[0]?.id ?? "");
  const { data: f } = useFetch<Finance>(planId ? `/plans/${planId}/finance/` : null);

  const [price, setPrice] = useState(0);
  const [yld, setYld] = useState(0);
  const [cost, setCost] = useState(0);
  const [risk, setRisk] = useState<keyof typeof RISK>("normal");
  const [sim, setSim] = useState<{ scenario: Scenario; monte_carlo: MonteCarlo | null } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!planId) return;
    setBusy(true);
    const t = setTimeout(async () => {
      try {
        setSim(await post(`/plans/${planId}/simulate/`, { price_change: price / 100, yield_change: yld / 100, cost_change: cost / 100, runs: 5000, ...RISK[risk] }));
      } finally {
        setBusy(false);
      }
    }, 250);
    return () => clearTimeout(t);
  }, [planId, price, yld, cost, risk]);

  const preset = (p: number, y: number, c: number) => {
    setPrice(p);
    setYld(y);
    setCost(c);
  };

  if (plans && usable.length === 0)
    return (
      <>
        <PageHeader title={tr("Investment & risk")} />
        <Alert tone="blue">
          {tr("Make a crop plan first. Krishi Finance analyses the plan's investment and risk.")} <TextLink href={`/farms/${farm.id}/planner`}>{tr("Open the crop planner")}</TextLink>
        </Alert>
      </>
    );

  const sc = sim?.scenario;
  const mc = sim?.monte_carlo;
  const histogram = mc?.histogram.map((b) => ({ label: nprShort((b.from + b.to) / 2), mid: (b.from + b.to) / 2, count: b.count })) ?? [];
  const tornado = f?.sensitivity.rows.map((r) => ({ name: `${td(r.crop)} ${td(r.driver)}`, low: Math.round(r.low), high: Math.round(r.high) })) ?? [];

  return (
    <>
      <PageHeader
        title={tr("Investment & risk")}
        subtitle={tr("See how much you invest, how much you could earn, and what happens if prices fall, yields drop or costs rise, before you spend money.")}
        actions={
          <Select aria-label={tr("Plan")} value={planId} onChange={(e) => router.replace(`/farms/${farm.id}/finance?plan=${e.target.value}`)} className="w-auto">
            {usable.map((p) => (
              <option key={p.id} value={p.id}>
                {planName(p.name)} ({td(p.status)})
              </option>
            ))}
          </Select>
        }
      />
      {!f ? (
        <Loading />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Stat icon="wallet" label={tr("Investment")} value={npr(f.investment)} sub={tr("Budget {amount}", { amount: npr(f.budget) })} />
            <Stat icon="harvest" label={tr("Expected revenue")} value={npr(f.base.revenue)} />
            <Stat icon="report" label={tr("Expected profit")} value={npr(f.base.profit)} tone={f.base.profit >= 0 ? "good" : "bad"} />
            <Stat icon="analytics" label={tr("Expected ROI")} value={pct(f.base.roi)} sub={tr("Profit ÷ investment")} />
            <Stat icon="finance" label={tr("Unused budget")} value={npr(f.unused_budget)} sub={tr("Reserve for surprises")} />
          </div>

          <div className="grid gap-6 lg:grid-cols-5">
            <Card title={tr("Risk simulator")} icon="finance" className="lg:col-span-2">
              <p className="-mt-2 mb-4 text-sm text-stone-500">{tr("Change the assumptions to see how profit changes.")}</p>
              <div className="space-y-5">
                <Slider label={tr("Market price change")} value={price} onChange={setPrice} min={-50} max={50} />
                <Slider label={tr("Harvest yield change")} value={yld} onChange={setYld} min={-50} max={50} />
                <Slider label={tr("Production cost change")} value={cost} onChange={setCost} min={-30} max={50} invert />
              </div>
              <div className="mt-5 flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" onClick={() => preset(-20, -15, 10)}>
                  {tr("Adverse scenario")}
                </Button>
                <Button size="sm" variant="secondary" onClick={() => preset(10, 10, -5)}>
                  {tr("Favourable scenario")}
                </Button>
                <Button size="sm" variant="ghost" icon="refresh" onClick={() => preset(0, 0, 0)}>
                  {tr("Reset")}
                </Button>
              </div>
              {sc && (
                <div className={cx("mt-5 space-y-2 rounded-xl border border-line bg-stone-50/60 p-4 transition", busy && "opacity-60")}>
                  <div className="flex justify-between text-sm">
                    <span className="text-stone-600">{tr("Estimated revenue")}</span>
                    <span className="num font-medium">{npr(sc.revenue)}</span>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-stone-600">{tr("Estimated expenses")}</span>
                    <span className="num font-medium">{npr(sc.expenses)}</span>
                  </div>
                  <div className="flex items-end justify-between border-t border-line pt-2">
                    <span className="text-sm font-semibold">{tr("Estimated net return")}</span>
                    <span className={cx("num text-[1.375rem] font-semibold", sc.profit >= 0 ? "text-brand-600" : "text-red-700")}>{npr(sc.profit)}</span>
                  </div>
                  <p className="text-xs text-stone-500">{tr("Scenario analysis, not a prediction of future market prices.")}</p>
                </div>
              )}
            </Card>

            <Card
              title={tr("What could happen: 5,000 simulated seasons")}
              icon="analytics"
              className="lg:col-span-3"
              actions={
                <Segmented
                  value={risk}
                  onChange={setRisk}
                  options={[
                    { value: "low", label: tr("Calm market") },
                    { value: "normal", label: tr("Normal") },
                    { value: "high", label: tr("Volatile") },
                  ]}
                />
              }
            >
              {!mc ? (
                <Loading />
              ) : (
                <>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-xl border border-line p-3">
                      <div className="text-xs text-stone-500">{tr("Chance of a loss")}</div>
                      <div className={cx("num mt-1 text-xl font-semibold", mc.prob_loss > 0.2 ? "text-red-700" : mc.prob_loss > 0.05 ? "text-amber-700" : "text-brand-600")}>{pct(mc.prob_loss, 1)}</div>
                    </div>
                    <div className="rounded-xl border border-line p-3">
                      <div className="text-xs text-stone-500">{tr("Typical profit (median)")}</div>
                      <div className="num mt-1 text-xl font-semibold">{npr(mc.p50)}</div>
                    </div>
                    <div className="rounded-xl border border-line p-3">
                      <div className="text-xs text-stone-500">{tr("Bad season (1 in 10)")}</div>
                      <div className="num mt-1 text-xl font-semibold">{npr(mc.p10)}</div>
                    </div>
                    <div className="rounded-xl border border-line p-3">
                      <div className="text-xs text-stone-500">{tr("Good season (1 in 10)")}</div>
                      <div className="num mt-1 text-xl font-semibold">{npr(mc.p90)}</div>
                    </div>
                  </div>
                  <div className="mt-4 h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={histogram} barCategoryGap={1}>
                        <CartesianGrid {...grid} />
                        <XAxis dataKey="label" {...axis} interval={4} />
                        <YAxis {...axis} width={40} />
                        <Tooltip cursor={tooltip.cursor} contentStyle={tooltip.contentStyle} formatter={(v) => [tr("{n} seasons", { n: Number(v) }), tr("Count")]} labelFormatter={(l) => tr("Profit ≈ Rs {amount}", { amount: String(l) })} />
                        <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                          {histogram.map((b, i) => (
                            <Cell key={i} fill={b.mid < 0 ? C.red : C.brand} fillOpacity={b.mid < 0 ? 0.75 : 0.85} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <p className="mt-2 text-xs text-stone-500">
                    {tr("Each run draws random changes in market price (shared and per crop), yield and cost around your scenario. In the worst 5% of seasons the average result is {amount}.", { amount: npr(mc.expected_shortfall_5) })}{" "}
                    <PriceSwings swings={mc.assumptions.price_swings} />
                  </p>
                </>
              )}
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card title={tr("How much room for error?")} icon="alert">
              <ul className="space-y-4">
                {[
                  { label: tr("Prices can fall"), v: f.break_even.price_drop, text: tr("before you stop making a profit") },
                  { label: tr("Yields can drop"), v: f.break_even.yield_drop, text: tr("before you stop making a profit") },
                  { label: tr("Costs can rise"), v: f.break_even.cost_rise, text: tr("before you stop making a profit") },
                ].map((r) => (
                  <li key={r.label}>
                    <div className="flex items-baseline justify-between text-sm">
                      <span>
                        {r.label} <span className="text-stone-500">{r.text}</span>
                      </span>
                      <span className={cx("num text-lg font-semibold", (r.v ?? 0) < 0.2 ? "text-red-700" : (r.v ?? 0) < 0.35 ? "text-amber-700" : "text-brand-600")}>{pct(r.v)}</span>
                    </div>
                    <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-stone-100">
                      <div className={cx("h-full rounded-full", (r.v ?? 0) < 0.2 ? "bg-red-400" : (r.v ?? 0) < 0.35 ? "bg-amber-400" : "bg-brand-500")} style={{ width: `${Math.min(100, (r.v ?? 0) * 100)}%` }} />
                    </div>
                  </li>
                ))}
              </ul>
              <p className="mt-4 text-xs text-stone-500">{tr("Less than 20% room means a normal bad season could wipe out the profit. Consider a safer crop mix or a smaller area.")}</p>
            </Card>

            <Card title={tr("What moves your profit most")} icon="report">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={tornado} layout="vertical" stackOffset="sign" margin={{ left: 10 }}>
                    <CartesianGrid stroke={C.grid} strokeDasharray="4 4" horizontal={false} />
                    <XAxis type="number" {...moneyAxis} />
                    <YAxis type="category" dataKey="name" {...axis} width={130} />
                    <ReferenceLine x={0} stroke="#d6d3d1" />
                    <Tooltip {...tooltip} />
                    <Bar dataKey="low" name={tr("Worse by {n}%", { n: f.sensitivity.step * 100 })} fill={C.red} fillOpacity={0.7} radius={[4, 0, 0, 4]} stackId="s" />
                    <Bar dataKey="high" name={tr("Better by {n}%", { n: f.sensitivity.step * 100 })} fill={C.brand} radius={[0, 4, 4, 0]} stackId="s" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className="mt-2 text-xs text-stone-500">{tr("Profit change when one crop's price, yield or cost moves 20%. Watch the top rows most closely.")}</p>
            </Card>
          </div>

          {sc && (
            <Card title={tr("Profit by crop in this scenario")} icon="sprout">
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={sc.crops.map((c) => ({ crop: td(c.crop), Revenue: Math.round(c.revenue), Cost: Math.round(c.cost), Profit: Math.round(c.profit) }))}>
                    <CartesianGrid {...grid} />
                    <XAxis dataKey="crop" {...axis} />
                    <YAxis {...moneyAxis} />
                    <Tooltip {...tooltip} />
                    <Bar dataKey="Revenue" name={tr("Revenue")} fill={C.brandSoft} radius={[6, 6, 0, 0]} />
                    <Bar dataKey="Cost" name={tr("Cost")} fill={C.amber} radius={[6, 6, 0, 0]} />
                    <Bar dataKey="Profit" name={tr("Profit")} fill={C.brand} radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          {f.budget_tracking && (
            <Card title={tr("Budget vs spent")} icon="expenses" actions={<TextLink href={`/farms/${farm.id}/expenses`}>{tr("Expenses")}</TextLink>}>
              <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                <Stat label={tr("Season budget")} value={npr(f.budget_tracking.budget)} />
                <Stat label={tr("Spent on crops")} value={npr(f.budget_tracking.spent_on_crops)} />
                <Stat label={tr("Whole-farm costs")} value={npr(f.budget_tracking.spent_farm_wide)} />
                <Stat label={tr("Remaining")} value={npr(f.budget_tracking.remaining_budget)} tone={f.budget_tracking.remaining_budget >= 0 ? "good" : "bad"} />
              </div>
              <Table head={[tr("Crop"), tr("Status"), tr("Planned cost"), tr("Spent"), tr("Used"), tr("Remaining")]}>
                {f.budget_tracking.cycles.map((c) => (
                  <tr key={c.cycle}>
                    <Td className="font-medium">{td(c.crop)}</Td>
                    <Td>
                      <Badge>{td(c.status)}</Badge>
                    </Td>
                    <Td className="num">{npr(c.planned_cost)}</Td>
                    <Td className="num">{npr(c.spent)}</Td>
                    <Td className="w-48">
                      <div className="flex items-center gap-2">
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-stone-100">
                          <div className={cx("h-full rounded-full", (c.used_share ?? 0) > 1 ? "bg-red-500" : (c.used_share ?? 0) > 0.85 ? "bg-amber-400" : "bg-brand-500")} style={{ width: `${Math.min(100, (c.used_share ?? 0) * 100)}%` }} />
                        </div>
                        <span className="num w-10 text-right text-xs text-stone-500">{pct(c.used_share)}</span>
                      </div>
                    </Td>
                    <Td className={cx("num", c.remaining < 0 && "text-red-700")}>{npr(c.remaining)}</Td>
                  </tr>
                ))}
              </Table>
            </Card>
          )}
          <p className="text-xs text-stone-500">{td(f.note)}</p>
        </div>
      )}
    </>
  );
}

export default function FinancePage() {
  return (
    <Suspense fallback={<Loading />}>
      <FinanceInner />
    </Suspense>
  );
}
