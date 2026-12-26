"use client";
import { useState } from "react";

import { NextStep } from "@/components/NextStep";
import { RecordsSection } from "@/components/RecordsPage";
import { Badge, PageHeader, Stat } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { day, npr, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr, type Key } from "@/lib/i18n";

interface LoanStatus {
  principal_left: number;
  interest_unpaid: number;
  owed_now: number;
  repaid: number;
  interest_so_far: number;
  closed: boolean;
  overdue: boolean;
  days_to_due: number | null;
}

interface Loan {
  id: number;
  lender: string;
  source: string;
  source_label: string;
  amount_npr: string;
  interest_rate_pct: number;
  date: string;
  due_date: string | null;
  purpose: string;
  status: LoanStatus;
}

interface Repayment {
  id: number;
  loan: number;
  lender: string;
  date: string;
  amount_npr: string;
  note: string;
}

interface Income {
  id: number;
  date: string;
  kind: string;
  kind_label: string;
  source: string;
  description: string;
  amount_npr: string;
}

const SOURCES: { value: string; label: Key }[] = [
  { value: "bank", label: "Bank" },
  { value: "cooperative", label: "Cooperative (sahakari)" },
  { value: "microfinance", label: "Microfinance" },
  { value: "person", label: "Relative or moneylender" },
  { value: "other", label: "Other" },
];

const KINDS: { value: string; label: Key }[] = [
  { value: "subsidy", label: "Government subsidy" },
  { value: "grant", label: "Grant or project support" },
  { value: "insurance", label: "Crop insurance claim" },
  { value: "other", label: "Other income" },
];

function LoanState({ s, due }: { s: LoanStatus; due: string | null }) {
  if (s.closed) return <Badge tone="green">{tr("Repaid")}</Badge>;
  if (s.overdue) return <Badge tone="red">{tr("Overdue since {date}", { date: day(due!) })}</Badge>;
  if (s.days_to_due !== null && s.days_to_due <= 60) return <Badge tone="amber">{tr("Due in {n} days", { n: s.days_to_due })}</Badge>;
  return <span className="text-stone-500">{due ? tr("Due {date}", { date: day(due) }) : "–"}</span>;
}

export default function LoansPage() {
  const { farm, canEdit } = useFarm();
  const [v, setV] = useState(0);
  const { data: loans } = useFetch<Loan[]>(`/loans/?farm=${farm.id}&v=${v}`);
  const { data: income } = useFetch<Income[]>(`/other-income/?farm=${farm.id}&v=${v}`);
  const bump = () => setV((x) => x + 1);
  const open = loans?.filter((l) => !l.status.closed) ?? [];
  const owed = open.reduce((s, l) => s + l.status.owed_now, 0);
  const interest = loans?.reduce((s, l) => s + l.status.interest_so_far, 0) ?? 0;
  const other = income?.reduce((s, i) => s + parseFloat(i.amount_npr), 0) ?? 0;
  const loanOptions = (loans ?? []).map((l) => ({ value: l.id, label: `${l.lender} – ${npr(l.amount_npr)} (${day(l.date)})` }));

  return (
    <>
      <PageHeader
        title={tr("Loans and subsidies")}
        subtitle={tr("Borrowed money is not income, so it never counts as profit. Its interest is a farm cost, and subsidies count as income. Interest is worked out day by day; each repayment pays the interest first, then the loan.")}
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon="finance" label={tr("Owed on loans now")} value={loans ? npr(owed) : "–"} sub={tr("Open loans: {n}", { n: open.length })} tone={open.some((l) => l.status.overdue) ? "bad" : undefined} />
        <Stat icon="expenses" label={tr("Interest so far")} value={loans ? npr(interest) : "–"} sub={tr("Counted as a farm cost")} />
        <Stat icon="wallet" label={tr("Subsidies and other income")} value={income ? npr(other) : "–"} sub={tr("Counted in farm profit, not crop profit")} />
        <Stat icon="report" label={tr("Repaid so far")} value={loans ? npr(loans.reduce((s, l) => s + l.status.repaid, 0)) : "–"} />
      </div>

      <div className="mt-6 space-y-6">
        <RecordsSection<Loan>
          title={tr("Loans")}
          listPath={`/loans/?farm=${farm.id}&v=${v}`}
          apiPath="/loans/"
          canAdd={canEdit}
          addLabel={tr("Add loan")}
          onChange={bump}
          columns={[
            { head: tr("Date"), cell: (l) => day(l.date), className: "num whitespace-nowrap" },
            { head: tr("Lender"), cell: (l) => <><span className="font-medium">{l.lender}</span><span className="block text-xs text-stone-500">{td(l.source_label)}</span></> },
            { head: tr("Borrowed"), cell: (l) => npr(l.amount_npr), className: "num text-right" },
            { head: tr("Interest"), cell: (l) => tr("{pct}% a year", { pct: l.interest_rate_pct }), className: "num" },
            { head: tr("Interest so far"), cell: (l) => npr(l.status.interest_so_far), className: "num text-right" },
            { head: tr("Repaid"), cell: (l) => npr(l.status.repaid), className: "num text-right" },
            { head: tr("Owed now"), cell: (l) => <span className="font-semibold">{npr(l.status.owed_now)}</span>, className: "num text-right" },
            { head: tr("Status"), cell: (l) => <LoanState s={l.status} due={l.due_date} />, className: "whitespace-nowrap" },
          ]}
          fields={[
            { name: "lender", label: tr("Lender"), required: true, placeholder: tr("e.g. Kohalpur Krishi Sahakari") },
            { name: "source", label: tr("Type"), type: "select", required: true, options: SOURCES.map((s) => ({ ...s, label: tr(s.label) })) },
            { name: "amount_npr", label: tr("Amount borrowed (Rs)"), type: "number", required: true },
            { name: "interest_rate_pct", label: tr("Interest (% a year)"), type: "number", step: "0.01", required: true, hint: tr("Simple yearly interest, as written on the loan paper.") },
            { name: "date", label: tr("Date received"), type: "date", required: true },
            { name: "due_date", label: tr("Due date"), type: "date" },
            { name: "purpose", label: tr("Used for") },
          ]}
          newValues={() => ({ date: today(), source: "bank" })}
          fromForm={(x) => ({ ...x, farm: farm.id })}
        />

        <RecordsSection<Repayment>
          title={tr("Loan repayments")}
          listPath={`/loan-repayments/?loan__farm=${farm.id}&v=${v}`}
          apiPath="/loan-repayments/"
          canAdd={canEdit && loanOptions.length > 0}
          first={loans?.length === 0 && <NextStep text={tr("Add a loan above first. Then write down each repayment here.")} />}
          addLabel={tr("Record repayment")}
          onChange={bump}
          columns={[
            { head: tr("Date"), cell: (r) => day(r.date), className: "num whitespace-nowrap" },
            { head: tr("Lender"), cell: (r) => r.lender },
            { head: tr("Note"), cell: (r) => td(r.note) || "–" },
            { head: tr("Amount"), cell: (r) => npr(r.amount_npr), className: "num text-right" },
          ]}
          fields={[
            { name: "loan", label: tr("Loan"), type: "select", required: true, options: loanOptions },
            { name: "date", label: tr("Date"), type: "date", required: true },
            { name: "amount_npr", label: tr("Amount paid (Rs)"), type: "number", required: true, hint: tr("Interest is paid first, then the loan.") },
            { name: "note", label: tr("Note") },
          ]}
          newValues={() => ({ date: today(), loan: open[0]?.id ?? loanOptions[0]?.value })}
        />

        <RecordsSection<Income>
          title={tr("Subsidies and other income")}
          listPath={`/other-income/?farm=${farm.id}&v=${v}`}
          apiPath="/other-income/"
          canAdd={canEdit}
          addLabel={tr("Add income")}
          onChange={bump}
          columns={[
            { head: tr("Date"), cell: (i) => day(i.date), className: "num whitespace-nowrap" },
            { head: tr("Type"), cell: (i) => td(i.kind_label) },
            { head: tr("From"), cell: (i) => i.source || "–" },
            { head: tr("Description"), cell: (i) => td(i.description) || "–" },
            { head: tr("Amount"), cell: (i) => npr(i.amount_npr), className: "num text-right" },
          ]}
          fields={[
            { name: "kind", label: tr("Type"), type: "select", required: true, options: KINDS.map((k) => ({ ...k, label: tr(k.label) })) },
            { name: "date", label: tr("Date"), type: "date", required: true },
            { name: "source", label: tr("From"), placeholder: tr("e.g. Municipality agriculture office") },
            { name: "description", label: tr("Description") },
            { name: "amount_npr", label: tr("Amount (Rs)"), type: "number", required: true },
          ]}
          newValues={() => ({ date: today(), kind: "subsidy" })}
          fromForm={(x) => ({ ...x, farm: farm.id })}
        />
      </div>
    </>
  );
}
