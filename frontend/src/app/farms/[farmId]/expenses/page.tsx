"use client";
import { RecordsSection } from "@/components/RecordsPage";
import { PageHeader } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { npr, today } from "@/lib/format";
import { useCycleOptions } from "@/lib/useCycles";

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

const CATEGORIES = [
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
      <PageHeader title="Expenses" subtitle="Link each cost to a crop cycle when you can, so KrishiOS can work out each crop's real profit." />
      <RecordsSection<Expense>
        listPath={`/expenses/?farm=${farm.id}`}
        apiPath="/expenses/"
        canAdd={canEdit}
        addLabel="Add expense"
        columns={[
          { head: "Date", cell: (e) => e.date, className: "num whitespace-nowrap" },
          { head: "Category", cell: (e) => e.category_label },
          { head: "Crop", cell: (e) => e.crop_name ?? <span className="text-stone-400">Whole farm</span> },
          { head: "Description", cell: (e) => e.description || "–" },
          { head: "Amount", cell: (e) => npr(e.amount_npr), className: "num text-right" },
        ]}
        footer={(rows) => (
          <p className="mt-3 text-right text-sm font-medium">Total {npr(rows.reduce((s, r) => s + parseFloat(r.amount_npr), 0))}</p>
        )}
        fields={[
          { name: "date", label: "Date", type: "date", required: true },
          { name: "category", label: "Category", type: "select", required: true, options: CATEGORIES },
          { name: "cycle", label: "Crop cycle", type: "select", options, hint: "Leave empty for whole-farm costs such as tools." },
          { name: "description", label: "Description" },
          { name: "amount_npr", label: "Amount (Rs)", type: "number", required: true },
        ]}
        newValues={() => ({ date: today(), category: "seed" })}
        fromForm={(v) => ({ ...v, farm: farm.id })}
      />
    </>
  );
}
