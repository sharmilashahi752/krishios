"use client";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { DateInput } from "@/components/DateInput";
import type { FarmMarket } from "@/components/Market";
import { monthName, seasonFactor, sellMonth, usePriceSeasons } from "@/components/PriceSeasons";
import { GOAL_LABEL, PlanOptions } from "@/components/planner/PlanOptions";
import { PlanResultView } from "@/components/planner/PlanResultView";
import { Alert, Button, Card, Input, Label, PageHeader, Segmented, Select, Table, Td } from "@/components/ui";
import { post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { dayMonth, fromHa, npr, num, SEASONS, today, toHa, unitName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Crop, Plan, PlanResult, RiskGoal } from "@/lib/types";
import { getLang, td, tr } from "@/lib/i18n";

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

type PriceSource = "default" | "market" | "season";

/** What the farm itself got from a crop in finished seasons (backend/analytics/services.py, own_figures). */
type Figure = "price" | "yield" | "cost";
type Own = { crop: number } & Partial<Record<Figure, { own: number; seasons: number; use: number; far_off: boolean }>>;

const reference = (c: Crop): Record<Figure, number> => ({ price: c.expected_price_npr_per_kg, yield: c.expected_yield_kg_per_ha, cost: c.cost_npr_per_ha });

// Farmers get less than the Kalimati price: traders say it roughly doubles on the
// way there (Kathmandu Post, 8 Apr 2022). A starting point, the farmer sets their own.
const DEFAULT_SHARE = "50";

/** What the farm would get for a crop at today's Kalimati price. */
const farmPrice = (kalimati: number, share: string) => String(Number(((kalimati * Number(share)) / 100).toFixed(2)));

function guessSeason() {
  const m = new Date().getMonth() + 1;
  return m >= 10 || m <= 1 ? "winter" : m <= 5 ? "spring" : "summer";
}

function OwnFigure({ value: v }: { value: Own[Figure] }) {
  if (!v) return null;
  const value = num(v.own, v.own < 1000 ? 1 : 0);
  return (
    <div className="mt-1 text-xs text-stone-500">
      <span className="whitespace-nowrap">{v.seasons === 1 ? tr("Your farm: {value} (1 season)", { value }) : tr("Your farm: {value} ({n} seasons)", { value, n: v.seasons })}</span>
      {v.far_off && <span className="block text-amber-700">{tr("Very different. Check your records.")}</span>}
    </div>
  );
}

export default function PlannerPage() {
  const { farm, unit } = useFarm();
  const router = useRouter();
  const { data: crops } = useFetch<Crop[]>("/crops/?active=true");
  const { data: market } = useFetch<FarmMarket>(`/farms/${farm.id}/market/`);
  const seasons = usePriceSeasons();
  const unitLabel = unitName(unit);
  const figureName = {
    price: tr("Price (Rs/kg)"),
    yield: tr("Yield (kg/ha)"),
    cost: tr("Cost (Rs/ha)"),
    min: tr("Min ({unit})", { unit: unitLabel }),
    max: tr("Max ({unit})", { unit: unitLabel }),
  };
  const kalimati = useMemo(() => new Map(market?.crops.flatMap((c) => (c.price ? [[c.crop, c.price] as const] : []))), [market]);
  const { data: ownRows } = useFetch<Own[]>(`/farms/${farm.id}/own-figures/`);
  const own = useMemo(() => new Map(ownRows?.map((o) => [o.crop, o] as const)), [ownRows]);
  const [learn, setLearn] = useState(false);
  const [source, setSource] = useState<PriceSource>("default");
  const [share, setShare] = useState(DEFAULT_SHARE);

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
  const [options, setOptions] = useState<Record<RiskGoal, PlanResult> | null>(null);
  const [goal, setGoal] = useState<RiskGoal>("balanced");
  const result = options?.[goal] ?? null;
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

  const canMove = seasons?.some((s) => s.helps && kalimati.has(s.crop));
  const unreviewed = useMemo(() => crops?.filter((c) => !c.reviewed) ?? [], [crops]);
  // The plans on screen belong to the figures they were worked out from, so changing
  // a figure removes them. Otherwise "Save" would store a different plan than the one shown.
  const change = (part: Partial<typeof form>) => {
    setForm({ ...form, ...part });
    if (!("name" in part)) setOptions(null);
    // Another planting date means selling in another month.
    if (part.start_date !== undefined && source === "season") fillPrices("season", share, part.start_date);
  };
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => change({ [k]: e.target.value });
  const setRow = (i: number, patch: Partial<CropRow>) => {
    setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
    setOptions(null);
  };

  /** The figure to start from: the KrishiOS one, or that mixed with the farm's own seasons. */
  const figure = (c: Crop, k: Figure, mixed = learn) => String((mixed && own.get(c.id)?.[k]?.use) || reference(c)[k]);

  /** Refill yield, cost and price (a chosen Kalimati price stays). */
  function fillOwn(mixed: boolean) {
    setLearn(mixed);
    setOptions(null);
    setRows(rows.map((r) => ({
      ...r,
      yield: figure(r.crop, "yield", mixed),
      cost: figure(r.crop, "cost", mixed),
      price: source !== "default" && kalimati.has(r.crop.id) ? r.price : figure(r.crop, "price", mixed),
    })));
  }

  /** The Kalimati price of a crop, for "season" moved to the month it is sold in. */
  function kalimatiPrice(c: Crop, from: PriceSource, start: string) {
    const k = kalimati.get(c.id);
    if (!k) return null;
    const month = sellMonth(start, c.duration_days);
    const factor = from === "season" ? seasonFactor(seasons?.find((s) => s.crop === c.id), Number(k.date.slice(5, 7)), month) : 1;
    return { month, avg: k.avg * factor };
  }

  /** Refill the price column. Crops without a Kalimati price keep the starting figure. */
  function fillPrices(from: PriceSource, part: string, start = form.start_date) {
    setSource(from);
    setShare(part);
    setOptions(null); // they were worked out from the old prices
    setRows(rows.map((r) => {
      const k = from !== "default" ? kalimatiPrice(r.crop, from, start) : null;
      return { ...r, price: k ? farmPrice(k.avg, part) : figure(r.crop, "price") };
    }));
  }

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
      risk_goal: goal,
      crops: rows.map((r) => ({
        crop: r.crop.id,
        include: r.include,
        // An empty box means "use the KrishiOS figure"; a typed 0 is 0.
        price_npr_per_kg: (r.price === "" ? r.crop.expected_price_npr_per_kg : Number(r.price)) * factor,
        yield_kg_per_ha: r.yield === "" ? null : Number(r.yield),
        cost_npr_per_ha: r.cost === "" ? null : Number(r.cost),
        min_area_ha: r.min ? toHa(Number(r.min), unit) : 0,
        max_area_ha: r.max ? toHa(Number(r.max), unit) : null,
      })),
    };
  }

  async function run() {
    if (!(Number(form.land) > 0)) {
      setOptions(null);
      return setError(tr("Enter how much land you want to plant. You can also add your fields on the dashboard first."));
    }
    setBusy(true);
    setError(null);
    try {
      setOptions(await post<Record<RiskGoal, PlanResult>>("/plans/options/", payload()));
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
    const label = [
      tr("Budget {budget}, land {land} {unit}", { budget: npr(Number(form.budget)), land: form.land, unit: unitLabel }),
      pc ? tr(", prices {change}%", { change: `${pc > 0 ? "+" : ""}${pc}` }) : "",
      source === "market" ? tr(", {n}% of Kalimati prices", { n: share }) : source === "season" ? tr(", {n}% of Kalimati prices moved to the selling month", { n: share }) : "",
      form.max_share !== "100" ? tr(", max {n}% per crop", { n: form.max_share }) : "",
      `, ${tr(GOAL_LABEL[goal])}`,
    ].join("");
    setScenarios([...scenarios, { label, result }]);
  }

  return (
    <>
      <PageHeader
        title={tr("Crop planner")}
        subtitle={tr("Enter what you have. KrishiOS uses linear programming to find crop mixes that stay within your land, budget, irrigation, water and labour, and shows three choices: the highest profit, a balanced mix and a safer mix for a bad season.")}
      />

      {unreviewed.length > 0 && (
        <div className="mb-4">
          <Alert tone="amber">
            {tr("Crop figures for {crops} have not been reviewed by an expert yet. Check the price, yield and cost below against your own experience before trusting the result.", {
              crops: unreviewed.map((c) => td(c.name)).join(", "),
            })}
          </Alert>
        </div>
      )}

      <div className="space-y-6">
        <Card title={tr("Your farm this season")}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Label label={tr("Plan name (optional)")}>
              <Input value={form.name} onChange={set("name")} placeholder={tr("e.g. Winter 2026")} />
            </Label>
            <Label label={tr("Season")}>
                <Select value={form.season} onChange={set("season")}>
                  {SEASONS.map((s) => (
                    <option key={s.value} value={s.value}>
                      {tr(s.label)}
                    </option>
                  ))}
                </Select>
            </Label>
            <Label label={tr("Start date")}>
              <DateInput value={form.start_date} required onChange={(d) => change({ start_date: d })} />
            </Label>
            <Label label={tr("Land to plant ({unit})", { unit: unitLabel })} hint={tr("Your fields total {total} {unit}, {irrigated} irrigated.", { total: fromHa(farm.total_area_ha, unit).toFixed(2), unit: unitLabel, irrigated: fromHa(farm.irrigated_area_ha, unit).toFixed(2) })}>
              <Input type="number" step="any" min="0" value={form.land} onChange={set("land")} />
            </Label>
            <Label label={tr("Budget for this season (Rs)")}>
              <Input type="number" step="any" min="0" value={form.budget} onChange={set("budget")} />
            </Label>
            <Label label={tr("Water available (m³, optional)")} hint={tr("Leave empty if water is not a limit.")}>
              <Input type="number" step="any" min="0" value={form.water} onChange={set("water")} />
            </Label>
            <Label label={tr("Labour available (person-days, optional)")} hint={tr("Family and hired labour for the whole season.")}>
              <Input type="number" step="any" min="0" value={form.labour} onChange={set("labour")} />
            </Label>
            <Label label={tr("Largest share for one crop: {n}%", { n: form.max_share })} hint={tr("Lower this to spread risk across several crops.")}>
              <input type="range" min="20" max="100" step="5" value={form.max_share} onChange={set("max_share")} className="w-full accent-brand-600" />
            </Label>
            <Label label={tr("What if all prices change by {n}%?", { n: form.price_change })} hint={tr("Test a bad or good market without editing each price.")}>
              <input type="range" min="-50" max="30" step="5" value={form.price_change} onChange={set("price_change")} className="w-full accent-brand-600" />
            </Label>
          </div>
        </Card>

        <div className="space-y-6 min-w-0">
          <Card title={tr("Crops and assumptions")} actions={<span className="text-xs text-stone-500">{tr("Per hectare, edit to match your farm")}</span>}>
            {own.size > 0 && (
              <div className="mb-4 space-y-2 rounded-xl border border-line p-4">
                <div className="text-sm font-medium text-stone-700">{tr("Your farm's own results")}</div>
                <p className="text-sm text-stone-600">
                  {tr("You have finished seasons of {crops}. KrishiOS can mix what you really got with its general figures. One season counts half, two count two thirds, because one good or bad season can be luck.", {
                    crops: rows.filter((r) => own.has(r.crop.id)).map((r) => td(r.crop.name)).join(", "),
                  })}
                </p>
                <Segmented
                  value={learn ? "own" : "default"}
                  onChange={(v) => fillOwn(v === "own")}
                  options={[{ value: "default", label: tr("KrishiOS figures only") }, { value: "own", label: tr("Mixed with your past seasons") }]}
                />
                <p className="text-xs text-stone-500">{tr("Costs you did not link to a crop, and family work you did not record, are not in your own cost.")}</p>
              </div>
            )}
            {kalimati.size > 0 && rows.length > 0 && (
              <div className="mb-4 grid grid-cols-1 gap-4 rounded-xl border border-line p-4 lg:grid-cols-2">
                <div className="min-w-0">
                  <div className="mb-1.5 text-sm font-medium text-stone-700">{tr("Fill the prices from")}</div>
                  <Segmented
                    value={source}
                    onChange={(v) => fillPrices(v, share)}
                    options={[{ value: "default", label: tr("KrishiOS figures") }, { value: "market", label: tr("Today's Kalimati prices") }, ...(canMove ? [{ value: "season" as const, label: tr("In the selling month") }] : [])]}
                  />
                </div>
                {source !== "default" && (
                  <>
                    <Label label={tr("You receive {n}% of the Kalimati price", { n: share })} hint={tr("Transport, commission and traders take the rest. 50% is a rough start, set it from your own sales.")}>
                      <input type="range" min="20" max="100" step="5" value={share} onChange={(e) => fillPrices(source, e.target.value)} className="w-full accent-brand-600" />
                    </Label>
                    <p className="text-xs text-stone-500 lg:col-span-2">
                      {source === "market"
                        ? tr("These are today's prices. You will sell months later, so also test a lower price with the slider above.")
                        : tr("Today's prices, moved by how much dearer or cheaper the selling month usually is. Only for crops where this came nearer to the real price in past years. Prices still differ a lot from year to year, so also test a lower price with the slider above.")}
                    </p>
                  </>
                )}
              </div>
            )}
            <Table head={[tr("Use"), tr("Crop"), ...Object.values(figureName)]}>
              {rows.map((r, i) => (
                <tr key={r.crop.id}>
                  <Td>
                    <input type="checkbox" aria-label={tr("Use {crop}", { crop: td(r.crop.name) })} checked={r.include} onChange={(e) => setRow(i, { include: e.target.checked })} />
                  </Td>
                  <Td className="whitespace-nowrap font-medium">
                    {td(r.crop.name)} <span className="font-normal text-stone-500">{getLang() === "ne" ? r.crop.name : r.crop.name_ne}</span>
                    <div className="text-xs font-normal text-stone-500">{tr("Seasons: {list}", { list: r.crop.seasons.map((s) => td(s)).join(", ") })}</div>
                  </Td>
                  {(["price", "yield", "cost", "min", "max"] as const).map((k) => (
                    <Td key={k}>
                      <div>
                        <Input type="number" step="any" min="0" aria-label={`${td(r.crop.name)}: ${figureName[k]}`} className="min-w-24 px-2 py-1" value={r[k]} onChange={(e) => setRow(i, { [k]: e.target.value })} />
                        {(k === "price" || k === "yield" || k === "cost") && <OwnFigure value={own.get(r.crop.id)?.[k]} />}
                        {k === "price" && kalimati.has(r.crop.id) && (
                          <div className="mt-1 whitespace-nowrap text-xs text-stone-500">{tr("Kalimati {price}, {date}", { price: npr(kalimati.get(r.crop.id)!.avg, 1), date: dayMonth(kalimati.get(r.crop.id)!.date) })}</div>
                        )}
                        {k === "price" && source === "season" && form.start_date && kalimati.has(r.crop.id) && (
                          <div className="mt-0.5 whitespace-nowrap text-xs text-stone-500">
                            {seasons?.find((s) => s.crop === r.crop.id)?.helps
                              ? tr("in {month} about {price}", { month: monthName(sellMonth(form.start_date, r.crop.duration_days)), price: npr(kalimatiPrice(r.crop, "season", form.start_date)!.avg, 1) })
                              : tr("not moved")}
                          </div>
                        )}
                      </div>
                    </Td>
                  ))}
                </tr>
              ))}
            </Table>
            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <Button onClick={run} disabled={busy || rows.length === 0}>
                {busy ? tr("Working…") : tr("Find the best plans")}
              </Button>
            </div>
          </Card>

          {error && <Alert>{error}</Alert>}

          {options && result && (
            <>
              <PlanOptions options={options} goal={goal} unit={unit} onPick={setGoal} />
              <PlanResultView result={result} unit={unit} />
              {result.solver_status === "optimal" && (
                <div className="flex flex-wrap justify-end gap-2">
                  <Button variant="secondary" onClick={keepScenario}>
                    {tr("Keep for comparison")}
                  </Button>
                  <Button onClick={save} disabled={busy || !result.items.some((x) => x.area_ha > 1e-6)}>
                    {tr("Save as draft plan")}
                  </Button>
                </div>
              )}
            </>
          )}

          {scenarios.length > 0 && (
            <Card title={tr("Compare scenarios")} actions={<Button size="sm" variant="ghost" onClick={() => setScenarios([])}>{tr("Clear")}</Button>}>
              <Table head={[tr("Scenario"), tr("Crops"), tr("Revenue"), tr("Cost"), tr("Profit")]}>
                {scenarios.map((s, i) => (
                  <tr key={i}>
                    <Td>{s.label}</Td>
                    <Td>
                      {s.result.items
                        .filter((x) => x.area_ha > 1e-6)
                        .map((x) => `${td(x.crop_name)} ${fromHa(x.area_ha, unit).toFixed(1)}`)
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
