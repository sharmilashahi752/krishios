"use client";
// Several seasons planned together, so that crops of one family do not follow each other on a field.
import { useState } from "react";

import { FirstField } from "@/components/NextStep";
import { usePriceSeasons } from "@/components/PriceSeasons";
import { Alert, Button, Card, Input, Label, PageHeader, Segmented, Stat, Table, Td, TextLink } from "@/components/ui";
import { post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { area, day, npr, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

interface RotationResult {
  seasons: { season: string; start_date: string; expected_profit: number; expected_cost: number; labour_days: number; area_ha: number }[];
  fields: {
    id: number;
    name: string;
    area_ha: number;
    irrigated: boolean;
    last_crop: string | null;
    seasons: { busy: boolean; crops: { crop: number; crop_name: string; area_ha: number; expected_profit: number }[] }[];
  }[];
  expected_profit: number;
  profit_without_rotation: number | null;
  proven_best: boolean;
  cycles_without_field: number;
  plans: number[];
}

export default function RotationPage() {
  const { farm, unit } = useFarm();
  const { data: own } = useFetch<{ crop: number }[]>(`/farms/${farm.id}/own-figures/`);
  const [form, setForm] = useState({ seasons_ahead: "3", rest: "2", budget: "200000", labour: "", max_share: "100", figures: "default", prices: "same" });
  const moving = usePriceSeasons()?.filter((s) => s.helps) ?? [];
  const [result, setResult] = useState<RotationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // The table belongs to the choices it was worked out from, so changing one removes it.
  const change = (part: Partial<typeof form>) => {
    setForm({ ...form, ...part });
    setResult(null);
  };

  async function run(save: boolean) {
    setBusy(true);
    setError(null);
    try {
      setResult(
        await post<RotationResult>("/plans/rotation/", {
          farm: farm.id,
          seasons_ahead: Number(form.seasons_ahead),
          rest: Number(form.rest),
          budget_npr: Number(form.budget),
          labour_days: form.labour ? Number(form.labour) : null,
          max_share: Number(form.max_share) / 100,
          use_months: form.prices === "months",
          use_own: form.figures === "own",
          save,
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const lost = result?.profit_without_rotation != null ? result.profit_without_rotation - result.expected_profit : 0;
  return (
    <>
      <PageHeader
        title={tr("Crop rotation")}
        subtitle={tr("Plan the coming seasons together, field by field. Crops of one family share diseases that stay in the soil, so KrishiOS keeps them apart and finds the most profitable order.")}
      />
      <div className="space-y-6">
        {farm.fields.length === 0 ? (
          <Card>
            <FirstField text={tr("Add your fields first. Rotation is planned field by field.")} />
          </Card>
        ) : (
          <Card title={tr("What to plan")}>
            <div className="grid gap-4 md:grid-cols-2">
              <Label label={tr("How far ahead")}>
                <Segmented
                  value={form.seasons_ahead}
                  onChange={(v) => change({ seasons_ahead: v })}
                  options={[{ value: "3", label: tr("1 year") }, { value: "6", label: tr("2 years") }]}
                />
              </Label>
              <Label label={tr("Keep a crop family off a field for")} hint={tr("The guides advise 2–3 years where a soil disease was seen.")}>
                <Segmented
                  value={form.rest}
                  onChange={(v) => change({ rest: v })}
                  options={[{ value: "1", label: tr("1 season") }, { value: "2", label: tr("2 seasons (safer)") }]}
                />
              </Label>
              {!!own?.length && (
                <Label label={tr("Your farm's own results")}>
                  <Segmented
                    value={form.figures}
                    onChange={(v) => change({ figures: v })}
                    options={[{ value: "default", label: tr("KrishiOS figures only") }, { value: "own", label: tr("Mixed with your past seasons") }]}
                  />
                </Label>
              )}
              {moving.length > 0 && (
                <Label
                  label={tr("Prices")}
                  hint={tr("By month takes your price as the average of the year and moves it by how dear the selling month usually was at Kalimati, for {crops}. Do not use it if your price is already that of the season.", { crops: moving.map((s) => td(s.name)).join(", ") })}
                >
                  <Segmented
                    value={form.prices}
                    onChange={(v) => change({ prices: v })}
                    options={[{ value: "same", label: tr("Same in every season") }, { value: "months", label: tr("By selling month") }]}
                  />
                </Label>
              )}
              <Label label={tr("Budget for each season (Rs)")}>
                <Input type="number" min="0" value={form.budget} onChange={(e) => change({ budget: e.target.value })} />
              </Label>
              <Label label={tr("Labour available (person-days, optional)")} hint={tr("Family and hired labour for the whole season.")}>
                <Input type="number" min="0" value={form.labour} onChange={(e) => change({ labour: e.target.value })} />
              </Label>
              <Label label={tr("Largest share for one crop: {n}%", { n: form.max_share })} hint={tr("Lower this to spread risk across several crops.")}>
                <input type="range" min="20" max="100" step="5" value={form.max_share} onChange={(e) => change({ max_share: e.target.value })} className="w-full accent-brand-600" />
              </Label>
            </div>
            <div className="mt-5 flex justify-end">
              <Button onClick={() => run(false)} disabled={busy || form.budget === ""}>
                {busy ? tr("Working…") : tr("Plan the rotation")}
              </Button>
            </div>
          </Card>
        )}
        {error && <Alert>{error}</Alert>}
        {result && (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <Stat label={tr("Expected profit, all seasons")} value={npr(result.expected_profit)} sub={tr("If prices, yields and costs are as assumed")} tone={result.expected_profit >= 0 ? "good" : "bad"} />
              <Stat
                label={tr("What rotation costs")}
                value={npr(Math.max(lost, 0))}
                sub={lost > 1 ? tr("Less than planting without rotation, before counting harvest lost to soil disease") : tr("Nothing: this order earns as much as planting without rotation")}
              />
            </div>
            <Card title={tr("What to plant where")}>
              <Table head={[tr("Field"), ...result.seasons.map((s) => `${td(s.season)[0].toUpperCase()}${td(s.season).slice(1)}, ${day(s.start_date)}`)]}>
                {result.fields.map((f) => {
                  const dry = !f.irrigated && f.seasons.every((s) => !s.crops.length && !s.busy);
                  return (
                    <tr key={f.id}>
                      <Td>
                        <span>
                          <span className="font-medium">{f.name}</span>
                          <span className="block text-xs text-stone-500">
                            {area(f.area_ha, unit)}
                            {f.last_crop && ` · ${tr("last: {crop}", { crop: td(f.last_crop) })}`}
                          </span>
                          {dry && <span className="block text-xs text-amber-700">{tr("Not irrigated, and these crops need water")}</span>}
                        </span>
                      </Td>
                      {f.seasons.map((s, i) => (
                        <Td key={i}>
                          <span>
                            {s.busy && <span className="text-stone-500">{tr("Already planted")}</span>}
                            {!s.busy && !s.crops.length && <span className="text-stone-500">{tr("Rest")}</span>}
                            {s.crops.map((c) => (
                              <span key={c.crop} className="block">
                                <span className="font-medium">{td(c.crop_name)}</span>
                                <span className="block text-xs text-stone-500">
                                  {area(c.area_ha, unit)} · {npr(c.expected_profit)}
                                </span>
                              </span>
                            ))}
                          </span>
                        </Td>
                      ))}
                    </tr>
                  );
                })}
                <tr>
                  <Td className="font-medium">{tr("Total")}</Td>
                  {result.seasons.map((s) => (
                    <Td key={s.start_date}>
                      <span className="text-xs text-stone-600">
                        <span className="block">{tr("Profit {amount}", { amount: npr(s.expected_profit) })}</span>
                        <span className="block">{tr("Cost {amount}", { amount: npr(s.expected_cost) })}</span>
                        <span className="block">{tr("{n} person-days", { n: num(s.labour_days) })}</span>
                      </span>
                    </Td>
                  ))}
                </tr>
              </Table>
              <div className="mt-4 space-y-2 text-xs text-stone-500">
                {result.cycles_without_field > 0 && (
                  <p className="text-amber-700">
                    {tr("Recent crop cycles without a field: {n}. KrishiOS does not know where they grew, so it could not count them. Choose their field under Crop cycles.", { n: result.cycles_without_field })}
                  </p>
                )}
                {!result.proven_best && <p className="text-amber-700">{tr("This is a good order, but there was not enough time to prove it is the best one.")}</p>}
                <p>{tr("Rest often means the budget or the labour is used up, or no suitable crop is left for that field. Start dates are a guide, and the figures have not been reviewed by an expert.")}</p>
              </div>
              {result.plans.length > 0 ? (
                <div className="mt-4">
                  <Alert tone="green">
                    {tr("Saved as draft plans. Approve each one when its season comes.")} <TextLink href={`/farms/${farm.id}/plans`}>{tr("Plans")}</TextLink>
                  </Alert>
                </div>
              ) : (
                <div className="mt-5 flex justify-end">
                  <Button onClick={() => run(true)} disabled={busy || !result.seasons.some((s) => s.area_ha > 0)}>
                    {tr("Save each season as a draft plan")}
                  </Button>
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </>
  );
}
