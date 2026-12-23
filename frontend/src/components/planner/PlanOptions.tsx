"use client";
import { PriceSwings } from "@/components/PriceSwings";
import { Badge, cx } from "@/components/ui";
import { fromHa, npr, unitName } from "@/lib/format";
import type { PlanResult, RiskGoal } from "@/lib/types";
import { td, tr, type Key } from "@/lib/i18n";

export const GOALS: RiskGoal[] = ["profit", "balanced", "safe"];

export const GOAL_LABEL: Record<RiskGoal, Key> = {
  profit: "Highest profit",
  balanced: "Balanced",
  safe: "Safer",
};

const GOAL_HINT: Record<RiskGoal, Key> = {
  profit: "Most money in a normal season. Can be hit hard if prices fall.",
  balanced: "Gives up a little profit to do better in a bad season.",
  safe: "Best result in a bad season. Usually spreads land over more crops.",
};

const mix = (r: PlanResult) =>
  r.items.filter((i) => i.area_ha > 1e-6).map((i) => `${i.crop}:${i.area_ha.toFixed(4)}`).join("|");

/** The three plans side by side; the farmer picks one. */
export function PlanOptions({ options, goal, unit, onPick }: {
  options: Record<RiskGoal, PlanResult>;
  goal: RiskGoal;
  unit: string;
  onPick: (g: RiskGoal) => void;
}) {
  return (
    <div>
      <div className="mb-2 text-sm font-medium text-stone-700">{tr("Choose a plan")}</div>
      <div className="grid gap-3 md:grid-cols-3" role="radiogroup" aria-label={tr("Choose a plan")}>
        {GOALS.map((g) => {
          const r = options[g];
          const ok = r.solver_status === "optimal";
          const same = GOALS.slice(0, GOALS.indexOf(g)).find((h) => ok && options[h].solver_status === "optimal" && mix(options[h]) === mix(r));
          const planted = r.items.filter((i) => i.area_ha > 1e-6);
          return (
            <button
              key={g}
              type="button"
              role="radio"
              aria-checked={goal === g}
              onClick={() => onPick(g)}
              className={cx(
                "rounded-2xl border bg-white p-4 text-left transition",
                goal === g ? "border-brand-500 ring-2 ring-brand-500/30" : "border-line hover:border-brand-300",
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{tr(GOAL_LABEL[g])}</span>
                {g === "balanced" && <Badge tone="green">{tr("Recommended")}</Badge>}
              </div>
              <p className="mt-1 text-xs text-stone-500">{tr(GOAL_HINT[g])}</p>
              {!ok ? (
                <p className="mt-3 text-sm text-red-700">{td(r.solver_message)}</p>
              ) : (
                <>
                  <p className="mt-3 text-sm text-stone-700">
                    {planted.length
                      ? planted.map((i) => `${td(i.crop_name)} ${fromHa(i.area_ha, unit).toFixed(1)} ${unitName(unit)}`).join(", ")
                      : tr("Plant nothing")}
                  </p>
                  {same && <p className="mt-1 text-xs text-stone-500">{tr("Same crops as {plan}", { plan: tr(GOAL_LABEL[same]) })}</p>}
                  <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
                    <div className="col-span-2">
                      <dt className="text-stone-500">{tr("Expected profit")}</dt>
                      <dd className="num mt-0.5 text-base font-semibold">{npr(r.expected_profit)}</dd>
                    </div>
                    <div>
                      <dt className="text-stone-500">{tr("Bad season")}</dt>
                      <dd className={cx("num mt-0.5 text-sm font-semibold", (r.risk?.bad_season_profit ?? 0) < 0 && "text-red-700")}>
                        {r.risk ? npr(r.risk.bad_season_profit) : "–"}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-stone-500">{tr("Chance of loss")}</dt>
                      <dd className="num mt-0.5 text-sm font-semibold">{r.risk ? `${Math.round(r.risk.chance_of_loss * 100)}%` : "–"}</dd>
                    </div>
                  </dl>
                </>
              )}
            </button>
          );
        })}
      </div>
      <p className="mt-2 text-xs text-stone-500">
        {tr("“Bad season” is the average profit in the worst 1 of 10 simulated seasons, with prices moving about 20%, yields 15% and costs 8%. These sizes are assumptions, not a forecast.")}{" "}
        <PriceSwings swings={Object.values(options).find((r) => r?.risk)?.risk?.price_swings} />
      </p>
    </div>
  );
}
