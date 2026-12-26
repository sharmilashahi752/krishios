"use client";
// Income and costs between two dates, to print for a bank or cooperative.
import { useState } from "react";

import { DateInput } from "@/components/DateInput";
import { Logo } from "@/components/Logo";
import { Alert, Button, Label, Loading, PageHeader, Select } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, day, npr, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

interface Amount {
  label: string;
  amount: number;
}

interface Statement {
  from: string;
  to: string;
  today: string;
  business: string;
  farm: string;
  place: string;
  area_ha: number;
  fields: number;
  crops: { crop: string; harvested_kg: number; sold_kg: number; amount: number }[];
  other_income: Amount[];
  costs: Amount[];
  sales: number;
  income: number;
  spent: number;
  interest: number;
  profit: number;
  owed_to_farm: number;
  farm_owes: number;
  loans: { lender: string; amount: number; rate: number; date: string; due_date: string | null; repaid: number; owed_now: number; overdue: boolean }[];
  fiscal_years: { name: string; from: string; to: string }[];
}

function Row({ label, value, strong, sub }: { label: string; value: string; strong?: boolean; sub?: string }) {
  return (
    <div className={`flex justify-between gap-4 py-2 text-sm ${strong ? "border-t border-stone-400 font-semibold" : ""}`}>
      <dt>
        {label}
        {sub && <span className="block text-xs text-stone-500">{sub}</span>}
      </dt>
      <dd className="num text-right">{value}</dd>
    </div>
  );
}

export default function StatementPage() {
  const { farm, unit } = useFarm();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [own, setOwn] = useState(false);
  const ready = from && to && from <= to;
  const { data: s, error } = useFetch<Statement>(`/farms/${farm.id}/statement/${ready ? `?from=${from}&to=${to}` : ""}`);
  const year = s?.fiscal_years.find((y) => y.from === (from || s.from) && y.to === (to || s.to));

  return (
    <>
      <div className="print:hidden">
        <PageHeader
          title={tr("Farm statement")}
          subtitle={tr("Income, costs and loans for a period, on one page to print. Useful when a bank, cooperative or subsidy office asks for your figures.")}
          actions={s && <Button onClick={() => window.print()}>{tr("Print or save as PDF")}</Button>}
        />
        {s && (
          <div className="mb-6 grid gap-3 sm:grid-cols-3">
            <Label label={tr("Period")}>
              <Select
                value={own || !year ? "own" : year.name}
                onChange={(e) => {
                  const y = s.fiscal_years.find((x) => x.name === e.target.value);
                  setOwn(!y);
                  setFrom(y?.from ?? s.from);
                  setTo(y?.to ?? s.to);
                }}
              >
                {s.fiscal_years.map((y) => (
                  <option key={y.name} value={y.name}>
                    {tr("Fiscal year {year}", { year: y.name })}
                  </option>
                ))}
                <option value="own">{tr("Choose dates")}</option>
              </Select>
            </Label>
            {(own || !year) && (
              <>
                <Label label={tr("From")}>
                  <DateInput value={from || s.from} required onChange={setFrom} />
                </Label>
                <Label label={tr("To")}>
                  <DateInput value={to || s.to} required onChange={setTo} />
                </Label>
                {from > to && <Alert tone="amber">{tr("The end date cannot be before the start date.")}</Alert>}
              </>
            )}
          </div>
        )}
      </div>
      {error ? (
        <Alert>{error}</Alert>
      ) : !s ? (
        <Loading />
      ) : (
        <article className="mx-auto max-w-3xl rounded-2xl border border-line bg-white p-5 sm:p-8 print:max-w-none print:border-0 print:p-0">
          <header className="flex items-start justify-between gap-4 border-b border-line pb-4">
            <div>
              <h2 className="text-lg font-semibold">{s.business}</h2>
              <p className="text-sm text-stone-600">
                {[s.farm, s.place].filter(Boolean).join(", ")}
                <br />
                {tr("{n} fields, {area}", { n: s.fields, area: area(s.area_ha, unit) })}
              </p>
            </div>
            <Logo />
          </header>
          <h3 className="mt-5 text-center text-base font-semibold">{tr("Statement of farm income and costs")}</h3>
          <p className="text-center text-sm text-stone-600">
            {day(s.from)} – {day(s.to > s.today ? s.today : s.to)}
            {year && ` (${tr("Fiscal year {year}", { year: year.name })})`}
          </p>

          <h4 className="mt-6 font-semibold">{tr("Income")}</h4>
          <dl>
            {s.crops.map((c) => (
              <Row key={c.crop} label={td(c.crop)} value={npr(c.amount)} sub={tr("{harvested} kg harvested, {sold} kg sold", { harvested: num(c.harvested_kg), sold: num(c.sold_kg) })} />
            ))}
            {s.other_income.map((o) => (
              <Row key={o.label} label={td(o.label)} value={npr(o.amount)} />
            ))}
            <Row strong label={tr("Total income")} value={npr(s.income)} />
          </dl>

          <h4 className="mt-6 font-semibold">{tr("Costs")}</h4>
          <dl>
            {s.costs.map((c) => (
              <Row key={c.label} label={td(c.label)} value={npr(c.amount)} />
            ))}
            {s.interest > 0 && <Row label={tr("Interest on loans")} value={npr(s.interest)} />}
            <Row strong label={tr("Total costs")} value={npr(s.spent + s.interest)} />
          </dl>
          <div className={`mt-4 flex justify-between rounded-xl px-4 py-3 font-semibold print:border print:border-stone-400 ${s.profit >= 0 ? "bg-brand-50 text-brand-800" : "bg-red-50 text-red-700"}`}>
            <span>{s.profit >= 0 ? tr("Profit in this period") : tr("Loss in this period")}</span>
            <span className="num">{npr(Math.abs(s.profit))}</span>
          </div>

          <h4 className="mt-6 font-semibold">{tr("Owed today, {date}", { date: day(s.today) })}</h4>
          <dl>
            <Row label={tr("Buyers owe the farm")} value={npr(s.owed_to_farm)} />
            <Row label={tr("The farm owes shops and workers")} value={npr(s.farm_owes)} />
            {s.loans.map((l, i) => (
              <Row
                key={i}
                label={tr("Loan from {lender}", { lender: l.lender })}
                value={npr(l.owed_now)}
                sub={[tr("{amount} at {rate}% a year since {date}", { amount: npr(l.amount), rate: num(l.rate, l.rate % 1 ? 1 : 0), date: day(l.date) }), l.due_date && tr("due {date}", { date: day(l.due_date) }), l.overdue && tr("overdue")]
                  .filter(Boolean)
                  .join(", ")}
              />
            ))}
            {s.loans.length === 0 && <Row label={tr("Loans")} value={npr(0)} />}
          </dl>

          <p className="mt-6 text-xs text-stone-500">
            {tr("Made with KrishiOS from the records this business entered itself. It has not been audited. Sales and purchases count on their own day, also on credit. Borrowed money is not income. Tools are a full cost in the period they were bought.")}
          </p>
          <div className="mt-12 hidden justify-between text-sm print:flex">
            <span className="w-48 border-t border-stone-500 pt-1 text-center">{tr("Date")}</span>
            <span className="w-48 border-t border-stone-500 pt-1 text-center">{tr("Signature")}</span>
          </div>
        </article>
      )}
    </>
  );
}
