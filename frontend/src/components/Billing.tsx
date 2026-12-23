"use client";
// Price cards and the "you have reached your plan's limit" note, shared by the public
// home page, the plan page and every form that can hit a limit.
import Link from "next/link";
import type { ReactNode } from "react";

import { Icon } from "./Icon";
import { Alert, Badge, cx } from "./ui";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { limitText, LIMITS, type Tier } from "@/lib/billing";
import { npr } from "@/lib/format";
import { td, tr } from "@/lib/i18n";

/** An error message, with a way to the plans when the business has reached a limit. */
export function ErrorNote({ error }: { error: unknown }) {
  const { user } = useAuth();
  const limit = error instanceof ApiError && error.status === 402;
  return (
    <Alert tone={limit ? "amber" : "red"}>
      {(error as Error).message}{" "}
      {limit &&
        (user?.memberships?.some((m) => m.role !== "worker") ? (
          <Link href="/billing" className="font-medium underline">
            {tr("See plans")}
          </Link>
        ) : (
          tr("Tell your farm owner.")
        ))}
    </Alert>
  );
}

export function TierCards({ tiers, period, current, action }: { tiers: Tier[]; period: "month" | "year"; current?: string; action: (t: Tier) => ReactNode }) {
  return (
    <div className="grid gap-4 md:grid-cols-3">
      {tiers.map((t) => {
        const price = period === "year" ? t.price_year_npr : t.price_month_npr;
        const saves = t.price_month_npr * 12 - t.price_year_npr;
        const here = current === t.code;
        return (
          <section key={t.code} aria-label={td(t.name)} className={cx("flex flex-col rounded-2xl border bg-white p-6", here ? "border-brand-400 ring-4 ring-brand-50" : "border-line")}>
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-semibold">{td(t.name)}</h3>
              {here && <Badge tone="green">{tr("Your plan")}</Badge>}
            </div>
            <div className="mt-3">
              <span className="num text-[1.75rem] font-semibold tracking-tight">{npr(price)}</span>{" "}
              {price > 0 && <span className="text-sm text-stone-500">{period === "year" ? tr("per year") : tr("per month")}</span>}
            </div>
            <p className="mt-1 h-5 text-[0.8125rem] text-brand-700">{period === "year" && saves > 0 && tr("{amount} less than paying monthly", { amount: npr(saves) })}</p>
            <ul className="mb-6 mt-4 flex-1 space-y-2 text-sm">
              {LIMITS.map((l) => (
                <li key={l.key} className="flex items-center gap-2">
                  <Icon name="check" className="h-4 w-4 shrink-0 text-brand-500" />
                  <span>
                    <span className="num font-semibold">{limitText(t[l.key])}</span> {tr(t[l.key] === 1 && l.one ? l.one : l.counted)}
                    {l.monthly && t[l.key] !== null && <span className="text-stone-500"> {tr("a month")}</span>}
                  </span>
                </li>
              ))}
            </ul>
            {action(t)}
          </section>
        );
      })}
    </div>
  );
}
