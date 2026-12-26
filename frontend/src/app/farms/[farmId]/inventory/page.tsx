"use client";
import { useState } from "react";

import { NextStep } from "@/components/NextStep";
import { RecordsSection } from "@/components/RecordsPage";
import { Badge, PageHeader } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { day, npr, num, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { useCycleOptions } from "@/lib/useCycles";
import { td, tr, type Key } from "@/lib/i18n";

interface Item {
  id: number;
  name: string;
  category: string;
  unit: string;
  low_stock_level: number;
  waiting_days: number | null;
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

const CATS: { value: string; label: Key }[] = [
  { value: "seed", label: "Seed" },
  { value: "fertilizer", label: "Fertilizer" },
  { value: "pesticide", label: "Pesticide" },
  { value: "tool", label: "Tool" },
  { value: "produce", label: "Produce" },
  { value: "other", label: "Other" },
];
const KINDS: { value: string; label: Key }[] = [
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
      <PageHeader title={tr("Inventory")} subtitle={tr("Seeds, fertilizer, pesticide and tools in store. Stock goes up when you buy and down when you use it on a crop.")} />
      <div className="space-y-6">
        <RecordsSection<Item>
          key={`items${version}`}
          title={tr("Items in store")}
          listPath={`/inventory/?farm=${farm.id}`}
          apiPath="/inventory/"
          canAdd={canEdit}
          addLabel={tr("Add item")}
          columns={[
            { head: tr("Item"), cell: (i) => <span className="font-medium">{i.name}</span> },
            { head: tr("Category"), cell: (i) => td(i.category) },
            { head: tr("In stock"), cell: (i) => `${num(i.quantity, 2)} ${td(i.unit)}`, className: "num" },
            { head: "", cell: (i) => i.low_stock && <Badge tone="amber">{tr("Low stock")}</Badge> },
          ]}
          fields={[
            { name: "name", label: tr("Name"), required: true },
            { name: "category", label: tr("Category"), type: "select", required: true, options: CATS.map((c) => ({ ...c, label: tr(c.label) })) },
            { name: "unit", label: tr("Unit"), required: true, placeholder: tr("kg, litre, packet…") },
            { name: "low_stock_level", label: tr("Warn me when stock falls to"), type: "number" },
            { name: "waiting_days", label: tr("Waiting days before harvest"), type: "number", hint: tr("Only for pesticides. The number is on the label.") },
          ]}
          newValues={() => ({ category: "fertilizer", unit: "kg" })}
          fromForm={(v) => ({ ...v, farm: farm.id, low_stock_level: v.low_stock_level ?? 0, waiting_days: v.waiting_days ?? null })}
          onChange={bump}
        />
        <RecordsSection<Movement>
          key={`mov${version}`}
          title={tr("Stock movements")}
          listPath={`/stock-movements/?item__farm=${farm.id}`}
          apiPath="/stock-movements/"
          canAdd={canEdit && (items?.length ?? 0) > 0}
          first={items?.length === 0 && <NextStep text={tr("Add an item to the store above first. Then write down here what comes in and what goes out.")} />}
          addLabel={tr("Record stock in/out")}
          columns={[
            { head: tr("Date"), cell: (m) => day(m.date), className: "num whitespace-nowrap" },
            { head: tr("Item"), cell: (m) => m.item_name },
            { head: tr("Movement"), cell: (m) => (m.kind === "in" ? <Badge tone="green">{tr("In")}</Badge> : m.kind === "out" ? <Badge tone="amber">{tr("Out")}</Badge> : <Badge>{tr("Adjust")}</Badge>) },
            { head: tr("Quantity"), cell: (m) => `${num(m.quantity, 2)} ${td(m.unit)}`, className: "num" },
            ...(canEdit ? [{ head: tr("Unit cost"), cell: (m: Movement) => (m.unit_cost_npr ? npr(m.unit_cost_npr, 2) : "–"), className: "num" }] : []),
            { head: tr("Note"), cell: (m) => m.note || (m.expense ? tr("Added to expenses") : "") },
          ]}
          fields={[
            { name: "item", label: tr("Item"), type: "select", required: true, options: (items ?? []).map((i) => ({ value: i.id, label: `${i.name} (${num(i.quantity, 2)} ${td(i.unit)})` })) },
            { name: "kind", label: tr("Movement"), type: "select", required: true, options: KINDS.map((k) => ({ ...k, label: tr(k.label) })) },
            { name: "date", label: tr("Date"), type: "date", required: true },
            { name: "quantity", label: tr("Quantity"), type: "number", required: true },
            { name: "unit_cost_npr", label: tr("Unit cost (Rs)"), type: "number", hint: tr("For purchases.") },
            { name: "record_expense", label: tr("Also add this purchase to expenses"), type: "checkbox" },
            { name: "cycle", label: tr("Used on crop cycle"), type: "select", options, hint: tr("Choose the crop when you use a pesticide, so that KrishiOS can count the waiting days.") },
            { name: "note", label: tr("Note") },
          ]}
          newValues={() => ({ date: today(), kind: "in", item: items?.[0]?.id })}
          onChange={bump}
        />
      </div>
    </>
  );
}
