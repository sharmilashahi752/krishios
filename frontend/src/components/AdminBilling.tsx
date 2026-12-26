"use client";
// Platform admin: payments to check, every business's plan and use, prices and payment details.
import { useState } from "react";

import { RecordForm } from "./RecordForm";
import { Alert, Badge, Button, Card, Input, Loading, Modal, Select, Stat, Status, Table, Td } from "./ui";
import { orAlert, patch, post } from "@/lib/api";
import { limitText, LIMITS, METHODS, type Payment, type Subscription, type Tier } from "@/lib/billing";
import { day, npr, num, shortDate } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr, type Key } from "@/lib/i18n";

type BusinessRow = Subscription & { id: number; name: string; created_at: string };
interface AdminBillingData {
  paying: number;
  on_trial: number;
  monthly_npr: number;
  received_30_days_npr: number;
  businesses: BusinessRow[];
  found: number;
  payments: Payment[];
  tiers: Tier[];
  settings: { payment_instructions: string; support_contact: string };
}

const SHOW: { value: string; label: Key }[] = [
  { value: "", label: "All" },
  { value: "ending", label: "Ends within 2 weeks" },
  { value: "ended", label: "Ended lately" },
  { value: "paid", label: "Paid" },
  { value: "trial", label: "On free trial" },
];

export function AdminBilling() {
  const [q, setQ] = useState("");
  const [show, setShow] = useState("");
  const { data: d, error, reload } = useFetch<AdminBillingData>(`/admin/billing/?q=${encodeURIComponent(q)}&show=${show}`);
  const [rejecting, setRejecting] = useState<Payment | null>(null);
  const [giving, setGiving] = useState<BusinessRow | null>(null);
  const [tier, setTier] = useState<Tier | null>(null);
  const [settings, setSettings] = useState(false);

  if (error) return <Alert>{error}</Alert>;
  if (!d) return <Loading />;
  const pending = d.payments.filter((p) => p.status === "pending");
  const checked = d.payments.filter((p) => p.status !== "pending");
  const done = () => {
    setRejecting(null);
    setGiving(null);
    setTier(null);
    setSettings(false);
    void reload();
  };

  async function approve(p: Payment) {
    if (!confirm(tr("Did you receive {amount} with the code {code}? The {tier} plan of {org} starts now.", { amount: npr(p.amount_npr), code: p.reference, tier: td(p.tier_name), org: p.organization_name }))) return;
    await orAlert(() => post(`/admin/billing/payments/${p.id}/`, { decision: "approve" }));
    await reload();
  }

  const about = (p: Payment) => (
    <>
      <Td className="num">{p.number}</Td>
      <Td className="font-medium">{p.organization_name}</Td>
      <Td>
        {td(p.tier_name)}, {p.period === "year" ? tr("1 year") : tr("1 month")}
      </Td>
      <Td className="num">{npr(p.amount_npr)}</Td>
      <Td>
        {tr(METHODS[p.method])} · {p.reference}
      </Td>
      <Td>{shortDate(p.created_at)}</Td>
    </>
  );
  const paymentHead = [tr("Number"), tr("Farm business"), tr("Subscription plan"), tr("Amount"), tr("Paid with"), tr("Date")];

  return (
    <>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon="wallet" label={tr("Paying businesses")} value={num(d.paying)} />
        <Stat icon="clock" label={tr("On free trial")} value={num(d.on_trial)} />
        <Stat icon="analytics" label={tr("Income per month")} value={npr(d.monthly_npr)} sub={tr("From running paid plans")} />
        <Stat icon="finance" label={tr("Received in 30 days")} value={npr(d.received_30_days_npr)} />
      </div>

      <Card title={tr("Payments to check")} icon="wallet" actions={<Button size="sm" variant="secondary" icon="edit" onClick={() => setSettings(true)}>{tr("Payment details")}</Button>}>
        {!d.settings.payment_instructions && (
          <div className="mb-4">
            <Alert tone="amber">{tr("Farm owners cannot see where to pay yet. Add your payment details first.")}</Alert>
          </div>
        )}
        {pending.length === 0 ? (
          <p className="text-sm text-stone-600">{tr("No payments are waiting.")}</p>
        ) : (
          <Table head={[...paymentHead, ""]}>
            {pending.map((p) => (
              <tr key={p.id}>
                {about(p)}
                <Td className="whitespace-nowrap text-right">
                  <Button size="sm" icon="check" onClick={() => approve(p)}>
                    {tr("Money received")}
                  </Button>{" "}
                  <Button size="sm" variant="ghost" onClick={() => setRejecting(p)}>
                    {tr("Not accepted")}
                  </Button>
                </Td>
              </tr>
            ))}
          </Table>
        )}
        {checked.length > 0 && (
          <details className="mt-4">
            <summary className="cursor-pointer text-sm font-medium text-stone-600">{tr("Checked payments ({n})", { n: checked.length })}</summary>
            <div className="mt-3">
              <Table head={[...paymentHead, tr("Status")]}>
                {checked.map((p) => (
                  <tr key={p.id}>
                    {about(p)}
                    <Td>
                      <Status tone={p.status === "approved" ? "green" : "red"}>{p.status === "approved" ? tr("until {date}", { date: p.paid_until ? day(p.paid_until) : "" }) : tr("Not accepted")}</Status>
                      {p.reason && <span className="block text-xs text-stone-500">{p.reason}</span>}
                    </Td>
                  </tr>
                ))}
              </Table>
            </div>
          </details>
        )}
      </Card>

      <Card title={tr("Tenants")} icon="people">
        <form
          className="mb-4 flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setQ(String(new FormData(e.currentTarget).get("q") ?? "").trim());
          }}
        >
          <Input name="q" type="search" aria-label={tr("Farm business")} placeholder={tr("Farm business")} className="max-w-56" />
          <Button type="submit" variant="secondary">
            {tr("Search")}
          </Button>
          <Select aria-label={tr("Subscription plan")} value={show} onChange={(e) => setShow(e.target.value)} className="max-w-56">
            {SHOW.map((s) => (
              <option key={s.value} value={s.value}>
                {tr(s.label)}
              </option>
            ))}
          </Select>
        </form>
        <Table head={[tr("Farm business"), tr("Subscription plan"), ...LIMITS.map((l) => tr(l.label)), tr("Joined"), ""]} empty={d.businesses.length === 0}>
          {d.businesses.map((b) => (
            <tr key={b.id}>
              <Td className="font-medium">{b.name}</Td>
              <Td>
                <Badge tone={b.source === "paid" ? "green" : b.source === "trial" ? "blue" : "stone"}>
                  {td(b.tier_name)}
                  {b.source === "trial" && ` · ${tr("trial")}`}
                  {b.source === "gift" && ` · ${tr("given")}`}
                </Badge>
                {b.ends_on && <span className="block text-xs text-stone-500">{tr("until {date}", { date: day(b.ends_on) })}</span>}
              </Td>
              {LIMITS.map((l) => (
                <Td key={l.key} className="num whitespace-nowrap">
                  <span>
                    {num(b.usage[l.key].used)} <span className="text-stone-500">/ {b.usage[l.key].limit === null ? "∞" : num(b.usage[l.key].limit)}</span>
                  </span>
                </Td>
              ))}
              <Td className="text-stone-500">{shortDate(b.created_at)}</Td>
              <Td className="text-right">
                <Button size="sm" variant="ghost" onClick={() => setGiving(b)}>
                  {tr("Change plan")}
                </Button>
              </Td>
            </tr>
          ))}
        </Table>
        {d.found > d.businesses.length && <p className="mt-3 text-sm text-stone-600">{tr("Showing {n} of {total}. Search by name to find another.", { n: num(d.businesses.length), total: num(d.found) })}</p>}
        <p className="mt-3 text-xs text-stone-500">{tr("AI questions and photo checks are counted for this month. Private farm records are not shown.")}</p>
      </Card>

      <Card title={tr("Plans and prices")} icon="plans">
        <Table head={[tr("Subscription plan"), tr("per month"), tr("per year"), ...LIMITS.map((l) => tr(l.label)), ""]}>
          {d.tiers.map((t) => (
            <tr key={t.id}>
              <Td className="font-medium">{td(t.name)}</Td>
              <Td className="num">{npr(t.price_month_npr)}</Td>
              <Td className="num">{npr(t.price_year_npr)}</Td>
              {LIMITS.map((l) => (
                <Td key={l.key} className="num">
                  {limitText(t[l.key])}
                </Td>
              ))}
              <Td className="text-right">
                <Button size="sm" variant="ghost" onClick={() => setTier(t)}>
                  {tr("Edit")}
                </Button>
              </Td>
            </tr>
          ))}
        </Table>
      </Card>

      <Modal open={rejecting !== null} onClose={() => setRejecting(null)} title={tr("Payment not accepted")}>
        <RecordForm
          fields={[{ name: "reason", label: tr("Reason"), required: true, hint: tr("The farm owner sees this, for example: no payment with this code.") }]}
          initial={{}}
          submitLabel={tr("Send")}
          onSubmit={(v) => post(`/admin/billing/payments/${rejecting?.id}/`, { decision: "reject", ...v })}
          onDone={done}
        />
      </Modal>
      <Modal open={giving !== null} onClose={() => setGiving(null)} title={tr("Change the plan of {org}", { org: giving?.name ?? "" })}>
        <p className="mb-4 text-sm text-stone-600">{tr("Use this for a pilot farm or to correct a mistake. It replaces the plan they have now.")}</p>
        <RecordForm
          fields={[
            { name: "tier", label: tr("Subscription plan"), type: "select", required: true, options: d.tiers.map((t) => ({ value: t.code, label: td(t.name) })) },
            { name: "days", label: tr("Days"), type: "number", required: true, step: "1", hint: tr("Not used for the Free plan, which never ends.") },
          ]}
          initial={{ tier: giving?.tier, days: 90 }}
          onSubmit={(v) => post(`/admin/billing/organizations/${giving?.id}/`, v)}
          onDone={done}
        />
      </Modal>
      <Modal open={tier !== null} onClose={() => setTier(null)} title={tier ? td(tier.name) : ""}>
        {tier && (
          <RecordForm
            fields={[
              ...(tier.code === "free"
                ? []
                : [
                    { name: "price_month_npr", label: tr("Price per month (Rs)"), type: "number" as const, required: true, step: "1" },
                    { name: "price_year_npr", label: tr("Price per year (Rs)"), type: "number" as const, required: true, step: "1" },
                  ]),
              ...LIMITS.map((l) => ({ name: l.key, label: l.monthly ? `${tr(l.label)}, ${tr("a month")}` : tr(l.label), type: "number" as const, step: "1", hint: tr("Leave empty for unlimited.") })),
            ]}
            initial={{ ...tier }}
            onSubmit={(v) => patch(`/admin/billing/tiers/${tier.id}/`, v)}
            onDone={done}
          />
        )}
      </Modal>
      <Modal open={settings} onClose={() => setSettings(false)} title={tr("Payment details")}>
        <RecordForm
          fields={[
            { name: "payment_instructions", label: tr("How to pay"), type: "textarea", hint: tr("Farm owners see this before they pay: your eSewa or Khalti ID, or bank account.") },
            { name: "support_contact", label: tr("Phone or email for questions") },
          ]}
          initial={{ ...d.settings }}
          onSubmit={(v) => patch("/admin/billing/settings/", v)}
          onDone={done}
        />
      </Modal>
    </>
  );
}
