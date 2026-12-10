"use client";
import { useState } from "react";

import { RecordsSection } from "@/components/RecordsPage";
import { Badge, PageHeader } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { npr, num, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { useCycleOptions } from "@/lib/useCycles";

interface Item {
  id: number;
  name: string;
  category: string;
  unit: string;
  low_stock_level: number;
  quantity: number;
  low_stock: boolean;
}

interface Movement {
  id: number;
  item: number;
  item_name: string;
  unit: string;
  date: string;
  kind: "in" | "out" | "adjust";
  quantity: number;
  unit_cost_npr: string | null;
  cycle: number | null;
  expense: number | null;
  note: string;
}

const CATS = ["seed", "fertilizer", "pesticide", "tool", "produce", "other"].map((c) => ({ value: c, label: c[0].toUpperCase() + c.slice(1) }));
const KINDS = [
  { value: "in", label: "Stock in (bought or produced)" },
  { value: "out", label: "Stock out (used or sold)" },
  { value: "adjust", label: "Count correction (+/−)" },
];

export default function InventoryPage() {
  const { farm, canEdit } = useFarm();
  const { options } = useCycleOptions(farm.id);
  const [version, setVersion] = useState(0);
  const { data: items } = useFetch<Item[]>(`/inventory/?farm=${farm.id}&v=${version}`);
  const bump = () => setVersion((v) => v + 1);

  return (
    <>
      <PageHeader title="Inventory" subtitle="Seeds, fertilizer, pesticide and tools in store. Stock goes up when you buy and down when you use it on a crop." />
      <div className="space-y-6">
        <RecordsSection<Item>
          key={`items${version}`}
          title="Items in store"
          listPath={`/inventory/?farm=${farm.id}`}
          apiPath="/inventory/"
          canAdd={canEdit}
          addLabel="Add item"
          columns={[
            { head: "Item", cell: (i) => <span className="font-medium">{i.name}</span> },
            { head: "Category", cell: (i) => i.category },
            { head: "In stock", cell: (i) => `${num(i.quantity, 2)} ${i.unit}`, className: "num" },
            { head: "", cell: (i) => i.low_stock && <Badge tone="amber">Low stock</Badge> },
          ]}
          fields={[
            { name: "name", label: "Name", required: true },
            { name: "category", label: "Category", type: "select", required: true, options: CATS },
            { name: "unit", label: "Unit", required: true, placeholder: "kg, litre, packet…" },
            { name: "low_stock_level", label: "Warn me when stock falls to", type: "number" },
          ]}
          newValues={() => ({ category: "fertilizer", unit: "kg" })}
          fromForm={(v) => ({ ...v, farm: farm.id, low_stock_level: v.low_stock_level ?? 0 })}
          onChange={bump}
        />
        <RecordsSection<Movement>
          key={`mov${version}`}
          title="Stock movements"
          listPath={`/stock-movements/?item__farm=${farm.id}`}
          apiPath="/stock-movements/"
          canAdd={canEdit && (items?.length ?? 0) > 0}
          addLabel="Record stock in/out"
          columns={[
            { head: "Date", cell: (m) => m.date, className: "num" },
            { head: "Item", cell: (m) => m.item_name },
            { head: "Movement", cell: (m) => (m.kind === "in" ? <Badge tone="green">In</Badge> : m.kind === "out" ? <Badge tone="amber">Out</Badge> : <Badge>Adjust</Badge>) },
            { head: "Quantity", cell: (m) => `${num(m.quantity, 2)} ${m.unit}`, className: "num" },
            { head: "Unit cost", cell: (m) => (m.unit_cost_npr ? npr(m.unit_cost_npr, 2) : "–"), className: "num" },
            { head: "Note", cell: (m) => m.note || (m.expense ? "Added to expenses" : "") },
          ]}
          fields={[
            { name: "item", label: "Item", type: "select", required: true, options: (items ?? []).map((i) => ({ value: i.id, label: `${i.name} (${num(i.quantity, 2)} ${i.unit})` })) },
            { name: "kind", label: "Movement", type: "select", required: true, options: KINDS },
            { name: "date", label: "Date", type: "date", required: true },
            { name: "quantity", label: "Quantity", type: "number", required: true },
            { name: "unit_cost_npr", label: "Unit cost (Rs)", type: "number", hint: "For purchases." },
            { name: "record_expense", label: "Also add this purchase to expenses", type: "checkbox" },
            { name: "cycle", label: "Used on crop cycle", type: "select", options },
            { name: "note", label: "Note" },
          ]}
          newValues={() => ({ date: today(), kind: "in", item: items?.[0]?.id })}
          onChange={bump}
        />
      </div>
    </>
  );
}
