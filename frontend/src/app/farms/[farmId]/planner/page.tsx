"use client";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { PlanResultView } from "@/components/planner/PlanResultView";
import { Alert, Button, Card, Input, Label, PageHeader, Select, Table, Td } from "@/components/ui";
import { post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { fromHa, LAND_UNITS, npr, SEASONS, toHa, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Crop, Plan, PlanResult } from "@/lib/types";

interface CropRow {
  crop: Crop;
  include: boolean;
  price: string;
  yield: string;
  cost: string;
  min: string;
  max: string;
}

interface Scenario {
  label: string;
  result: PlanResult;
}

function guessSeason() {
  const m = new Date().getMonth() + 1;
  return m >= 10 || m <= 1 ? "winter" : m <= 5 ? "spring" : "summer";
}

export default function PlannerPage() {
  const { farm, unit } = useFarm();
  const router = useRouter();
  const { data: crops } = useFetch<Crop[]>("/crops/?active=true");
  const unitLabel = LAND_UNITS[unit]?.label ?? unit;

  const [form, setForm] = useState({
    name: "",
    season: guessSeason(),
    start_date: today(),
    land: fromHa(farm.total_area_ha, unit).toFixed(2),
    budget: "200000",
    water: "",
    labour: "",
    max_share: "60",
    price_change: "0",
  });
  const [rows, setRows] = useState<CropRow[]>([]);
  const [result, setResult] = useState<PlanResult | null>(null);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (crops)
      setRows(
        crops.map((c) => ({
          crop: c,
          include: true,
          price: String(c.expected_price_npr_per_kg),
          yield: String(c.expected_yield_kg_per_ha),
          cost: String(c.cost_npr_per_ha),
          min: "",
          max: "",
        })),
      );
  }, [crops]);

  const unreviewed = useMemo(() => crops?.filter((c) => !c.reviewed) ?? [], [crops]);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  const setRow = (i: number, patch: Partial<CropRow>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  function payload() {
    const factor = 1 + Number(form.price_change || 0) / 100;
    return {
      farm: farm.id,
      name: form.name,
      season: form.season,
      start_date: form.start_date,
      land_ha: toHa(Number(form.land), unit),
      budget_npr: Number(form.budget),
      water_m3: form.water ? Number(form.water) : null,
      labour_days: form.labour ? Number(form.labour) : null,
      max_share: Number(form.max_share) / 100,
      crops: rows.map((r) => ({
        crop: r.crop.id,
        include: r.include,
        price_npr_per_kg: Number(r.price) * factor,
        yield_kg_per_ha: Number(r.yield),
        cost_npr_per_ha: Number(r.cost),
        min_area_ha: r.min ? toHa(Number(r.min), unit) : 0,
        max_area_ha: r.max ? toHa(Number(r.max), unit) : null,
      })),
    };
  }

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setResult(await post<PlanResult>("/plans/preview/", payload()));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const plan = await post<Plan>("/plans/", payload());
      router.push(`/farms/${farm.id}/plans/${plan.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  function keepScenario() {
    if (!result) return;
    const pc = Number(form.price_change);
    const label = `Budget ${npr(Number(form.budget))}, land ${form.land} ${unitLabel}${pc ? `, prices ${pc > 0 ? "+" : ""}${pc}%` : ""}${form.max_share !== "100" ? `, max ${form.max_share}% per crop` : ""}`;
    setScenarios([...scenarios, { label, result }]);
  }

  return (
    <>
      <PageHeader
        title="Crop planner"
        subtitle="Enter what you have. KrishiOS uses linear programming to find the crop mix with the highest expected profit that stays within your land, budget, water and labour."
      />

      {unreviewed.length > 0 && (
        <div className="mb-4">
          <Alert tone="amber">
            Crop figures for {unreviewed.map((c) => c.name).join(", ")} have not been reviewed by an expert yet. Check the price, yield and cost below against your own experience before trusting the result.
          </Alert>
        </div>
      )}

      <div className="space-y-6">
        <Card title="Your farm this season">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Label label="Plan name (optional)">
              <Input value={form.name} onChange={set("name")} placeholder="e.g. Winter 2026" />
            </Label>
            <Label label="Season">
                <Select value={form.season} onChange={set("season")}>
                  {SEASONS.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </Select>
            </Label>
            <Label label="Start date">
              <Input type="date" value={form.start_date} onChange={set("start_date")} />
            </Label>
            <Label label={`Land to plant (${unitLabel})`} hint={`Your fields total ${fromHa(farm.total_area_ha, unit).toFixed(2)} ${unitLabel}, ${fromHa(farm.irrigated_area_ha, unit).toFixed(2)} irrigated.`}>
              <Input type="number" step="any" min="0" value={form.land} onChange={set("land")} />
            </Label>
            <Label label="Budget for this season (Rs)">
              <Input type="number" step="any" min="0" value={form.budget} onChange={set("budget")} />
            </Label>
            <Label label="Water available (m³, optional)" hint="Leave empty if water is not a limit.">
              <Input type="number" step="any" min="0" value={form.water} onChange={set("water")} />
            </Label>
            <Label label="Labour available (person-days, optional)" hint="Family and hired labour for the whole season.">
              <Input type="number" step="any" min="0" value={form.labour} onChange={set("labour")} />
            </Label>
            <Label label={`Largest share for one crop: ${form.max_share}%`} hint="Lower this to spread risk across several crops.">
              <input type="range" min="20" max="100" step="5" value={form.max_share} onChange={set("max_share")} className="w-full accent-brand-600" />
            </Label>
            <Label label={`What if all prices change by ${form.price_change}%?`} hint="Test a bad or good market without editing each price.">
              <input type="range" min="-50" max="30" step="5" value={form.price_change} onChange={set("price_change")} className="w-full accent-brand-600" />
            </Label>
          </div>
        </Card>

        <div className="space-y-6 min-w-0">
          <Card title="Crops and assumptions" actions={<span className="text-xs text-stone-500">Per hectare, edit to match your farm</span>}>
            <Table head={["Use", "Crop", "Price (Rs/kg)", "Yield (kg/ha)", "Cost (Rs/ha)", `Min (${unitLabel})`, `Max (${unitLabel})`]}>
              {rows.map((r, i) => (
                <tr key={r.crop.id}>
                  <Td>
                    <input type="checkbox" checked={r.include} onChange={(e) => setRow(i, { include: e.target.checked })} />
                  </Td>
                  <Td className="whitespace-nowrap font-medium">
                    {r.crop.name} <span className="font-normal text-stone-500">{r.crop.name_ne}</span>
                    <div className="text-xs font-normal text-stone-500">Seasons: {r.crop.seasons.join(", ")}</div>
                  </Td>
                  {(["price", "yield", "cost", "min", "max"] as const).map((k) => (
                    <Td key={k}>
                      <Input type="number" step="any" min="0" className="min-w-24 px-2 py-1" value={r[k]} onChange={(e) => setRow(i, { [k]: e.target.value })} />
                    </Td>
                  ))}
                </tr>
              ))}
            </Table>
            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <Button onClick={run} disabled={busy || rows.length === 0}>
                {busy ? "Working…" : "Find the best plan"}
              </Button>
            </div>
          </Card>

          {error && <Alert>{error}</Alert>}

          {result && (
            <>
              <PlanResultView result={result} unit={unit} />
              {result.solver_status === "optimal" && (
                <div className="flex flex-wrap justify-end gap-2">
                  <Button variant="secondary" onClick={keepScenario}>
                    Keep for comparison
                  </Button>
                  <Button onClick={save} disabled={busy}>
                    Save as draft plan
                  </Button>
                </div>
              )}
            </>
          )}

          {scenarios.length > 0 && (
            <Card title="Compare scenarios" actions={<Button size="sm" variant="ghost" onClick={() => setScenarios([])}>Clear</Button>}>
              <Table head={["Scenario", "Crops", "Revenue", "Cost", "Profit"]}>
                {scenarios.map((s, i) => (
                  <tr key={i}>
                    <Td>{s.label}</Td>
                    <Td>
                      {s.result.items
                        .filter((x) => x.area_ha > 1e-6)
                        .map((x) => `${x.crop_name} ${fromHa(x.area_ha, unit).toFixed(1)}`)
                        .join(", ")}
                    </Td>
                    <Td className="num">{npr(s.result.expected_revenue)}</Td>
                    <Td className="num">{npr(s.result.expected_cost)}</Td>
                    <Td className="num font-medium">{npr(s.result.expected_profit)}</Td>
                  </tr>
                ))}
              </Table>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
