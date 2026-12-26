"use client";
import { useState } from "react";

import { BillPhoto } from "@/components/BillPhoto";
import { ImportRecords } from "@/components/ImportRecords";
import { NotebookPhoto } from "@/components/NotebookPhoto";
import { RecordsSection } from "@/components/RecordsPage";
import { Owed } from "@/components/Owed";
import { Button, PageHeader } from "@/components/ui";
import { downloadCsv } from "@/lib/csv";
import { CATEGORIES } from "@/lib/expenses";
import { useFarm } from "@/lib/farm";
import { day, npr, today } from "@/lib/format";
import { useCycleOptions } from "@/lib/useCycles";
import { td, tr } from "@/lib/i18n";

interface Expense {
  id: number;
  cycle: number | null;
  crop_name: string | null;
  date: string;
  category: string;
  category_label: string;
  description: string;
  supplier: string;
  amount_npr: string;
  paid_npr: string | null;
  due_npr: number;
}

export default function ExpensesPage() {
  const { farm, canEdit } = useFarm();
  const { options, cycles, ready } = useCycleOptions(farm.id);
  const [saved, setSaved] = useState(0);
  return (
    <>
      <PageHeader title={tr("Expenses")} subtitle={tr("Link each cost to a crop cycle when you can, so KrishiOS can work out each crop's real profit.")} />
      <RecordsSection<Expense>
        key={saved}
        actions={
          canEdit && (
            <>
              <BillPhoto farm={farm.id} cycles={options} onSaved={() => setSaved(saved + 1)} />
              {ready && <NotebookPhoto farm={farm.id} cycles={cycles} options={options} onSaved={() => setSaved(saved + 1)} />}
              {ready && <ImportRecords kind="expenses" farm={farm.id} cycles={cycles} onSaved={() => setSaved(saved + 1)} />}
            </>
          )
        }
        listPath={`/expenses/?farm=${farm.id}`}
        apiPath="/expenses/"
        canAdd={canEdit}
        addLabel={tr("Add expense")}
        columns={[
          { head: tr("Date"), cell: (e) => day(e.date), className: "num whitespace-nowrap" },
          { head: tr("Category"), cell: (e) => td(e.category_label) },
          { head: tr("Crop"), cell: (e) => td(e.crop_name) ?? <span className="text-stone-500">{tr("Whole farm")}</span> },
          { head: tr("Description"), cell: (e) => td(e.description) || "–" },
          { head: tr("Shop or person"), cell: (e) => e.supplier || "–" },
          { head: tr("Amount"), cell: (e) => npr(e.amount_npr), className: "num text-right" },
          { head: tr("Payment"), cell: (e) => <Owed due={e.due_npr} />, className: "whitespace-nowrap" },
        ]}
        footer={(rows) => {
          const due = rows.reduce((s, r) => s + r.due_npr, 0);
          return (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm">
              <Button
                size="sm"
                variant="ghost"
                icon="report"
                onClick={() =>
                  downloadCsv(`${farm.name}-expenses.csv`, ["Date", "Category", "Crop", "Description", "Shop or person", "Amount (Rs)", "Paid (Rs)", "Still owed (Rs)"],
                    rows.map((r) => [r.date, r.category_label, r.crop_name ?? "Whole farm", r.description, r.supplier, r.amount_npr, r.paid_npr ?? r.amount_npr, r.due_npr.toFixed(2)]))
                }
              >
                {tr("Download CSV")}
              </Button>
              <p className="font-medium">
                {tr("Total {amount}", { amount: npr(rows.reduce((s, r) => s + parseFloat(r.amount_npr), 0)) })}
                {due > 0.005 && <span className="ml-2 text-amber-700">{tr("{amount} still to pay", { amount: npr(due) })}</span>}
              </p>
            </div>
          );
        }}
        fields={[
          { name: "date", label: tr("Date"), type: "date", required: true },
          { name: "category", label: tr("Category"), type: "select", required: true, options: CATEGORIES.map((c) => ({ ...c, label: tr(c.label) })) },
          { name: "cycle", label: tr("Crop cycle"), type: "select", options, hint: tr("Leave empty for whole-farm costs such as tools.") },
          { name: "description", label: tr("Description") },
          { name: "supplier", label: tr("Shop or person"), placeholder: tr("e.g. Kohalpur Agrovet") },
          { name: "amount_npr", label: tr("Amount (Rs)"), type: "number", required: true },
          { name: "paid_npr", label: tr("Paid so far (Rs)"), type: "number", hint: tr("Only if bought on credit (udharo). Leave empty if paid in full.") },
        ]}
        waitLabel={(v) => [`${tr("Expenses")}, ${day(String(v.date))}`, v.description || v.supplier, npr(Number(v.amount_npr))].filter(Boolean).join(", ")}
        newValues={() => ({ date: today(), category: "seed" })}
        fromForm={(v) => ({ ...v, farm: farm.id })}
      />
    </>
  );
}
