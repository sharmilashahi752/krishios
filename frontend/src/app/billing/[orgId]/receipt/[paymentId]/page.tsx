"use client";
// A receipt for one approved payment, to print or save as PDF from the browser.
import Link from "next/link";
import { useParams } from "next/navigation";

import { Logo } from "@/components/Logo";
import { Alert, Button, Loading } from "@/components/ui";
import { useRequireUser } from "@/lib/auth";
import { METHODS, type Subscription } from "@/lib/billing";
import { day, npr, shortDate } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

export default function ReceiptPage() {
  const user = useRequireUser();
  const { orgId, paymentId } = useParams<{ orgId: string; paymentId: string }>();
  const { data, error } = useFetch<Subscription>(user ? `/billing/${orgId}/` : null);
  const p = data?.payments?.find((x) => x.id === Number(paymentId) && x.status === "approved");
  const rows = p && [
    [tr("Received from"), p.organization_name],
    [tr("Subscription plan"), `${td(p.tier_name)}, ${p.period === "year" ? tr("1 year") : tr("1 month")}`],
    [tr("Paid with"), `${tr(METHODS[p.method])} · ${p.reference}`],
    [tr("Payment checked on"), p.reviewed_at ? shortDate(p.reviewed_at) : "–"],
    [tr("Plan runs until"), p.paid_until ? day(p.paid_until) : "–"],
  ];

  return (
    <main className="mx-auto w-full max-w-xl flex-1 p-4 sm:p-8">
      <div className="mb-4 flex items-center justify-between print:hidden">
        <Link href={`/billing/${orgId}`} className="text-sm font-medium text-brand-700 hover:underline">
          {tr("Plan and usage")}
        </Link>
        {p && <Button onClick={() => window.print()}>{tr("Print or save as PDF")}</Button>}
      </div>
      {error ? (
        <Alert>{error}</Alert>
      ) : !data ? (
        <Loading />
      ) : !p || !rows ? (
        <Alert tone="amber">{tr("There is no receipt for this payment.")}</Alert>
      ) : (
        <article className="rounded-2xl border border-line bg-white p-6 sm:p-8 print:border-0 print:p-0">
          <div className="flex items-start justify-between gap-4">
            <Logo />
            <div className="text-right">
              <h1 className="text-lg font-semibold">{tr("Receipt")}</h1>
              <div className="num text-sm text-stone-500">{p.number}</div>
            </div>
          </div>
          <dl className="mt-6 divide-y divide-line border-y border-line text-sm">
            {rows.map(([label, value]) => (
              <div key={label} className="flex justify-between gap-6 py-3">
                <dt className="text-stone-500">{label}</dt>
                <dd className="text-right font-medium">{value}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="font-medium">{tr("Amount received")}</span>
            <span className="num text-2xl font-semibold">{npr(p.amount_npr)}</span>
          </div>
          {data.pay?.support_contact && <p className="mt-6 text-sm text-stone-600">{tr("Questions? {contact}", { contact: data.pay.support_contact })}</p>}
          <p className="mt-2 text-xs text-stone-500">{tr("This is a payment receipt, not a tax or VAT invoice.")}</p>
        </article>
      )}
    </main>
  );
}
