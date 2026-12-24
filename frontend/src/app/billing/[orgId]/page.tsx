"use client";
// A farm business's plan: what it includes, what is used, and paying for it.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { AppShell } from "@/components/AppShell";
import { TierCards } from "@/components/Billing";
import { RecordForm } from "@/components/RecordForm";
import { Alert, Button, Card, cx, Loading, Modal, PageHeader, Segmented, Status, Table, Td } from "@/components/ui";
import { del, orAlert, post } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { limitText, LIMITS, METHODS, type Subscription, type Tier } from "@/lib/billing";
import { day, npr, num, shortDate } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

const TONE = { pending: "amber", approved: "green", rejected: "red" } as const;

export default function BillingPage() {
  const user = useRequireUser();
  const { orgId } = useParams<{ orgId: string }>();
  const url = `/billing/${orgId}/`;
  const { data: s, error, reload } = useFetch<Subscription>(user ? url : null);
  const { data: list } = useFetch<{ tiers: Tier[] }>("/billing/tiers/");
  const [period, setPeriod] = useState<"month" | "year">("year");
  const [chosen, setChosen] = useState<Tier | null>(null);
  const org = user?.memberships?.find((m) => m.organization === Number(orgId));
  const owner = org?.role === "owner";
  const waiting = s?.payments?.find((p) => p.status === "pending");

  // Farms, people and documents above the limit of the plan they are about to pay for.
  const tooMuch = s && chosen ? LIMITS.filter((l) => !l.monthly && chosen[l.key] !== null && s.usage[l.key].used > chosen[l.key]!) : [];

  function standing(x: Subscription) {
    const date = x.ends_on ? day(x.ends_on) : "";
    if (x.source === "trial") return tr("Free trial of the {tier} plan until {date}. No payment needed.", { tier: td(x.tier_name), date });
    if (x.source === "paid") return tr("{tier} plan, paid until {date}.", { tier: td(x.tier_name), date });
    if (x.source === "gift") return tr("{tier} plan, given by KrishiOS until {date}.", { tier: td(x.tier_name), date });
    return tr("You are on the Free plan.");
  }

  return (
    <AppShell>
      <PageHeader title={tr("Plan and usage")} subtitle={org?.organization_name} />
      {error ? (
        <Alert>{error}</Alert>
      ) : !s || !list ? (
        <Loading />
      ) : (
        <div className="space-y-6">
          {s.ended && <Alert tone="amber">{tr("Your {tier} plan ended on {date}. Everything you recorded is still here. You can add more again after you upgrade.", { tier: td(s.ended.tier_name), date: day(s.ended.on) })}</Alert>}
          <Card title={standing(s)} icon="sparkle">
            <div className="grid gap-x-8 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
              {LIMITS.map((l) => {
                const { used, limit } = s.usage[l.key];
                const share = limit ? used / limit : 0;
                return (
                  <div key={l.key}>
                    <div className="mb-1.5 flex justify-between text-sm">
                      <span className="text-stone-600">
                        {tr(l.label)}
                        {l.monthly && <span className="text-stone-400"> · {tr("this month")}</span>}
                      </span>
                      <span className="num font-medium">
                        {num(used)} / {limitText(limit)}
                      </span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-stone-100">
                      <div className={cx("h-full rounded-full", share >= 1 ? "bg-red-500" : share >= 0.8 ? "bg-amber-400" : "bg-brand-500")} style={{ width: `${Math.min(share, 1) * 100}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
            {LIMITS.some((l) => !l.monthly && s.usage[l.key].limit !== null && s.usage[l.key].used > s.usage[l.key].limit!) && (
              <div className="mt-4">
                <Alert tone="amber">{tr("You have more than this plan includes. You keep all of it, but you cannot add more.")}</Alert>
              </div>
            )}
            <p className="mt-4 text-[0.8125rem] text-stone-500">{tr("The monthly counts start again on {date}.", { date: day(s.resets_on) })} {tr("When the AI questions are used up, Copilot still answers directly from your records and guides.")}</p>
          </Card>

          <div>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[1rem] font-semibold">{tr("Subscription plans")}</h2>
              <Segmented value={period} onChange={setPeriod} options={[{ value: "month", label: tr("Monthly") }, { value: "year", label: tr("Yearly") }]} />
            </div>
            <TierCards
              tiers={list.tiers}
              period={period}
              current={s.tier}
              action={(t) =>
                owner && t.price_month_npr > 0 ? (
                  <Button disabled={!!waiting} variant={t.code === s.tier && s.source === "paid" ? "secondary" : "primary"} onClick={() => setChosen(t)}>
                    {t.code === s.tier && s.source === "paid" ? tr("Extend") : tr("Choose {tier}", { tier: td(t.name) })}
                  </Button>
                ) : null
              }
            />
            {!owner && <p className="mt-3 text-sm text-stone-500">{tr("Only the farm owner can change the plan.")}</p>}
          </div>

          {s.history && s.history.length > 1 && (
            <Card title={tr("Use by month")} icon="report">
              <Table head={[tr("Month"), tr("AI questions"), tr("Leaf photo checks")]}>
                {s.history.map((h) => (
                  <tr key={h.month}>
                    <Td>{tr("from {date}", { date: day(h.month) })}</Td>
                    <Td className="num">{num(h.ai_questions)}</Td>
                    <Td className="num">{num(h.leaf_photos)}</Td>
                  </tr>
                ))}
              </Table>
            </Card>
          )}

          {waiting && (
            <Alert tone="amber">
              {tr("Your payment of {amount} for the {tier} plan is waiting to be checked. You will get a notification.", { amount: npr(waiting.amount_npr), tier: td(waiting.tier_name) })}{" "}
              <button
                className="font-medium underline"
                onClick={async () => {
                  if (!confirm(tr("Cancel this payment message? Do this only if you did not pay."))) return;
                  await orAlert(() => del(`${url}payments/${waiting.id}/`));
                  await reload();
                }}
              >
                {tr("Cancel it")}
              </button>
            </Alert>
          )}

          {s.payments && (
            <Card title={tr("Payments")} icon="wallet">
              <Table head={[tr("Number"), tr("Date"), tr("Subscription plan"), tr("Amount"), tr("Paid with"), tr("Status")]} empty={s.payments.length === 0}>
                {s.payments.map((p) => (
                  <tr key={p.id}>
                    <Td className="num">{p.number}</Td>
                    <Td>{shortDate(p.created_at)}</Td>
                    <Td>
                      {td(p.tier_name)}, {p.period === "year" ? tr("1 year") : tr("1 month")}
                    </Td>
                    <Td className="num">{npr(p.amount_npr)}</Td>
                    <Td>
                      {tr(METHODS[p.method])} · {p.reference}
                    </Td>
                    <Td>
                      <Status tone={TONE[p.status]}>{p.status === "pending" ? tr("waiting") : p.status === "approved" ? tr("until {date}", { date: p.paid_until ? day(p.paid_until) : "" }) : tr("not accepted")}</Status>
                      {p.status === "approved" && (
                        <Link href={`/billing/${orgId}/receipt/${p.id}`} className="block text-xs font-medium text-brand-700 hover:underline">
                          {tr("Receipt")}
                        </Link>
                      )}
                      {p.reason && <span className="block text-xs text-stone-500">{p.reason}</span>}
                    </Td>
                  </tr>
                ))}
              </Table>
            </Card>
          )}
        </div>
      )}
      <Modal open={chosen !== null} onClose={() => setChosen(null)} title={chosen ? tr("Pay for the {tier} plan", { tier: td(chosen.name) }) : ""}>
        {chosen && (
          <div className="space-y-4">
            <div className="rounded-xl bg-stone-50 p-4 text-sm">
              <div className="num text-xl font-semibold">
                {npr(period === "year" ? chosen.price_year_npr : chosen.price_month_npr)} <span className="text-sm font-normal text-stone-500">{period === "year" ? tr("for 1 year") : tr("for 1 month")}</span>
              </div>
              {s?.if_paid?.[chosen.code] && (
                <p className="mt-1 font-medium">
                  {tr("If it is checked today, the plan runs until {date}.", { date: day(s.if_paid[chosen.code][period]) })}{" "}
                  {s.tier !== "free" && s.tier === chosen.code && <span className="font-normal text-stone-500">{tr("The days you still have are added.")}</span>}
                  {s.source === "trial" && s.tier !== chosen.code && <span className="font-normal text-stone-500">{tr("The free trial ends then.")}</span>}
                  {s.source === "paid" && s.tier !== chosen.code && (
                    <span className="font-normal text-stone-500">{tr("It replaces your {tier} plan at once. The money left on that plan is counted as extra days in this date.", { tier: td(s.tier_name) })}</span>
                  )}
                  {s.source === "gift" && s.tier !== chosen.code && <span className="font-normal text-stone-500">{tr("It replaces the {tier} plan you were given at once.", { tier: td(s.tier_name) })}</span>}
                </p>
              )}
              <p className="mt-2 whitespace-pre-wrap text-stone-600">{s?.pay?.payment_instructions || tr("Payment details are not set up yet. Contact KrishiOS before you pay.")}</p>
              {s?.pay?.support_contact && <p className="mt-2 text-stone-600">{tr("Questions? {contact}", { contact: s.pay.support_contact })}</p>}
            </div>
            {tooMuch.length > 0 && (
              <Alert tone="amber">
                {tr("You already have more than this plan includes: {list}. You keep all of it, but you cannot add more.", {
                  list: tooMuch.map((l) => `${tr(l.label)} ${num(s!.usage[l.key].used)} / ${limitText(chosen[l.key])}`).join(", "),
                })}
              </Alert>
            )}
            {s?.pay?.payment_instructions && (
              <>
            <p className="text-sm text-stone-600">{tr("Pay first, then send the transaction code here. Your plan starts when KrishiOS has checked it.")}</p>
            <RecordForm
              fields={[
                { name: "method", label: tr("Paid with"), type: "select", required: true, options: Object.entries(METHODS).map(([value, k]) => ({ value, label: tr(k) })) },
                { name: "reference", label: tr("Transaction code"), required: true, hint: tr("From the receipt. For cash, the name of the person who took it.") },
              ]}
              initial={{ method: "esewa" }}
              submitLabel={tr("I have paid")}
              onSubmit={(v) => post(`${url}payments/`, { ...v, tier: chosen.code, period })}
              onDone={() => {
                setChosen(null);
                void reload();
              }}
            />
              </>
            )}
          </div>
        )}
      </Modal>
    </AppShell>
  );
}
