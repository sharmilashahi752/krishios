"use client";
import { RecordsSection } from "@/components/RecordsPage";
import { PageHeader } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { day, npr, today } from "@/lib/format";
import { useCycleOptions } from "@/lib/useCycles";
import { td, tr, type Key } from "@/lib/i18n";

interface Expense {
  id: number;
  cycle: number | null;
  crop_name: string | null;
  date: string;
  category: string;
  category_label: string;
  description: string;
  amount_npr: string;
}

const CATEGORIES: { value: string; label: Key }[] = [
  { value: "seed", label: "Seeds and seedlings" },
  { value: "fertilizer", label: "Fertilizer and compost" },
  { value: "pesticide", label: "Pesticide" },
  { value: "labour", label: "Labour" },
  { value: "irrigation", label: "Irrigation" },
  { value: "equipment", label: "Equipment and tools" },
  { value: "transport", label: "Transport" },
  { value: "other", label: "Other" },
];

export default function ExpensesPage() {
  const { farm, canEdit } = useFarm();
  const { options } = useCycleOptions(farm.id);
  return (
    <>
      <PageHeader title={tr("Expenses")} subtitle={tr("Link each cost to a crop cycle when you can, so KrishiOS can work out each crop's real profit.")} />
      <RecordsSection<Expense>
        listPath={`/expenses/?farm=${farm.id}`}
        apiPath="/expenses/"
        canAdd={canEdit}
        addLabel={tr("Add expense")}
        columns={[
          { head: tr("Date"), cell: (e) => day(e.date), className: "num whitespace-nowrap" },
          { head: tr("Category"), cell: (e) => td(e.category_label) },
          { head: tr("Crop"), cell: (e) => td(e.crop_name) ?? <span className="text-stone-400">{tr("Whole farm")}</span> },
          { head: tr("Description"), cell: (e) => td(e.description) || "–" },
          { head: tr("Amount"), cell: (e) => npr(e.amount_npr), className: "num text-right" },
        ]}
        footer={(rows) => (
          <p className="mt-3 text-right text-sm font-medium">{tr("Total {amount}", { amount: npr(rows.reduce((s, r) => s + parseFloat(r.amount_npr), 0)) })}</p>
        )}
        fields={[
          { name: "date", label: tr("Date"), type: "date", required: true },
          { name: "category", label: tr("Category"), type: "select", required: true, options: CATEGORIES.map((c) => ({ ...c, label: tr(c.label) })) },
          { name: "cycle", label: tr("Crop cycle"), type: "select", options, hint: tr("Leave empty for whole-farm costs such as tools.") },
          { name: "description", label: tr("Description") },
          { name: "amount_npr", label: tr("Amount (Rs)"), type: "number", required: true },
        ]}
        newValues={() => ({ date: today(), category: "seed" })}
        fromForm={(v) => ({ ...v, farm: farm.id })}
      />
    </>
  );
}
