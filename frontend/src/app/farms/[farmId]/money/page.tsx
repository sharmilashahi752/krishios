"use client";
import { useState } from "react";

import { Alert, Badge, Button, Card, Loading, PageHeader, Stat, Table, Td } from "@/components/ui";
import { orAlert, patch } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { day, npr } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

interface Rec {
  id: number;
  date: string;
  amount: number;
  paid: number;
  due: number;
  what: string;
}

interface Person {
  name: string;
  due: number;
  count: number;
  oldest: string;
  days: number;
  records: Rec[];
}

interface Money {
  owed_to_you: number;
  you_owe: number;
  cash_in: number;
  sales_cash_in: number;
  cash_out: number;
  cash_balance: number;
  buyers: Person[];
  suppliers: Person[];
}

function People({ people, kind, canEdit, onPaid }: { people: Person[]; kind: "sales" | "expenses"; canEdit: boolean; onPaid: () => void }) {
  const [busy, setBusy] = useState<number | null>(null);
  if (people.length === 0) return <p className="text-sm text-stone-500">{kind === "sales" ? tr("No buyer owes you money.") : tr("You do not owe any shop or worker money.")}</p>;
  return (
    <div className="space-y-4">
      {people.map((p) => (
        <div key={p.name || "-"}>
          <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
            <p className="font-medium">{p.name || tr("Name not recorded")}</p>
            <p className="text-sm">
              <span className="num font-semibold">{npr(p.due)}</span>{" "}
              {p.days > 30 ? <Badge tone="red">{tr("{n} days", { n: p.days })}</Badge> : <Badge tone="amber">{tr("{n} days", { n: p.days })}</Badge>}
            </p>
          </div>
          <Table head={[tr("Date"), tr("What"), tr("Total"), tr("Paid"), tr("Still owed"), ""]}>
            {p.records.map((r) => (
              <tr key={r.id}>
                <Td className="num whitespace-nowrap">{day(r.date)}</Td>
                <Td>{td(r.what)}</Td>
                <Td className="num text-right">{npr(r.amount)}</Td>
                <Td className="num text-right">{npr(r.paid)}</Td>
                <Td className="num text-right font-medium">{npr(r.due)}</Td>
                <Td className="text-right">
                  {canEdit && (
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy === r.id}
                      onClick={async () => {
                        setBusy(r.id);
                        await orAlert(async () => {
                          await patch(`/${kind}/${r.id}/`, { paid_npr: r.amount.toFixed(2) });
                          onPaid();
                        });
                        setBusy(null);
                      }}
                    >
                      {tr("Mark fully paid")}
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        </div>
      ))}
    </div>
  );
}

export default function MoneyPage() {
  const { farm, canEdit } = useFarm();
  const { data: m, reload } = useFetch<Money>(`/farms/${farm.id}/money/`);
  return (
    <>
      <PageHeader
        title={tr("Money owed")}
        subtitle={tr("Sales on credit and purchases on credit (udharo). Record a part payment by editing the sale or expense; mark it fully paid here when the rest comes.")}
      />
      {!m ? (
        <Loading />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat icon="wallet" label={tr("Buyers owe you")} value={npr(m.owed_to_you)} tone={m.owed_to_you > 0 ? "bad" : undefined} />
            <Stat icon="expenses" label={tr("You owe shops and workers")} value={npr(m.you_owe)} />
            <Stat icon="report" label={tr("Cash received from sales")} value={npr(m.sales_cash_in)} />
            <Stat icon="finance" label={tr("Cash in hand from farming")} value={npr(m.cash_balance)} tone={m.cash_balance >= 0 ? "good" : "bad"} sub={tr("Cash received (sales, subsidies, loans) minus cash paid (expenses, repayments)")} />
          </div>
          {m.owed_to_you > 0 && (
            <div className="mt-4">
              <Alert tone="amber">
                {tr("Profit counts credit sales as earned, but {amount} has not reached you yet.", { amount: npr(m.owed_to_you) })}
              </Alert>
            </div>
          )}
          <div className="mt-6 grid gap-6 xl:grid-cols-2">
            <Card title={tr("Buyers who owe you")} icon="wallet">
              <People people={m.buyers} kind="sales" canEdit={canEdit} onPaid={reload} />
            </Card>
            <Card title={tr("Shops and workers you owe")} icon="expenses">
              <People people={m.suppliers} kind="expenses" canEdit={canEdit} onPaid={reload} />
            </Card>
          </div>
        </>
      )}
    </>
  );
}
