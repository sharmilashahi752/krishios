"use client";
// A record Copilot filled in. Every value is shown, so the farmer can check it before pressing Confirm.
import { Icon, type IconName } from "@/components/Icon";
import { Badge, Button } from "@/components/ui";
import { day, npr, num } from "@/lib/format";
import { td, tr, type Key } from "@/lib/i18n";
import type { ProposedAction } from "@/lib/types";

type Data = Record<string, string | number | boolean | null | undefined>;

const CATEGORIES: Record<string, Key> = {
  seed: "Seeds and seedlings",
  fertilizer: "Fertilizer and compost",
  pesticide: "Pesticide",
  labour: "Labour",
  irrigation: "Irrigation",
  equipment: "Equipment and tools",
  transport: "Transport",
  other: "Other",
};

const KINDS: Record<ProposedAction["type"], { icon: IconName; title: (d: Data) => string }> = {
  task: { icon: "tasks", title: () => tr("New task") },
  expense: { icon: "expenses", title: () => tr("Expense") },
  harvest: { icon: "harvest", title: () => tr("Harvest") },
  sale: { icon: "harvest", title: () => tr("Sale") },
  activity: { icon: "diary", title: () => tr("Daily work") },
  price_alert: { icon: "bell", title: () => tr("Price alert") },
  stock: { icon: "inventory", title: (d) => (d.kind === "in" ? tr("Stock in (bought or produced)") : tr("Stock out (used or sold)")) },
};

function rows(a: ProposedAction): [string, string][] {
  const d = a.data as Data;
  const total = Number(d.quantity_kg ?? d.quantity) * Number(d.price_npr_per_kg ?? d.unit_cost_npr);
  const out: [Key, string | false | null | undefined][] = [
    ["Task", a.type === "task" && String(d.title)],
    ["Item", d.item_name as string],
    ["Category", a.type === "expense" && tr(CATEGORIES[String(d.category)] ?? "Other")],
    ["Description", d.description as string],
    ["Crop", d.crop ? td(String(d.crop)) : null],
    ["Quantity", d.quantity_kg != null ? tr("{n} kg", { n: num(Number(d.quantity_kg), 1) }) : d.quantity != null && `${num(Number(d.quantity), 1)} ${td(String(d.unit ?? ""))}`],
    ["Grade", d.grade as string],
    ["Labour hours", d.labour_hours ? num(Number(d.labour_hours), 1) : null],
    ["Tell me when", a.type === "price_alert" && (d.below ? tr("the price falls to") : tr("the price rises to"))],
    ["Price per kg", d.price_npr_per_kg != null && npr(d.price_npr_per_kg as string, 2)],
    ["Price per unit", d.unit_cost_npr != null && npr(d.unit_cost_npr as string, 2)],
    ["Total", total > 0 && npr(total, 2)],
    ["Amount", d.amount_npr != null && npr(d.amount_npr as string, 2)],
    ["Paid so far", d.paid_npr != null && npr(d.paid_npr as string, 2)],
    ["Buyer", d.buyer as string],
    ["Supplier", d.supplier as string],
    ["Date", d.date ? dateText(String(d.date)) : null],
    ["Due date", d.due_date ? dateText(String(d.due_date)) : null],
    ["Notes", d.notes as string],
  ];
  return out.filter((r): r is [Key, string] => Boolean(r[1])).map(([k, v]) => [tr(k), v]);
}

const dateText = (v: string) => (/^\d{4}-\d\d-\d\d$/.test(v) ? day(v) : v);

export function ProposedRecord({ a, onDecide }: { a: ProposedAction; onDecide: (decision: "confirm" | "reject") => void }) {
  const kind = KINDS[a.type];
  return (
    <div role="group" aria-label={kind.title(a.data as Data)} className="max-w-md rounded-2xl border border-amber-200/70 bg-amber-50/70 px-4 py-3 text-sm">
      <div className="flex items-center gap-2 font-semibold text-amber-900">
        <Icon name={kind.icon} className="h-4 w-4 text-amber-700" />
        <span className="flex-1">{kind.title(a.data as Data)}</span>
        {a.status !== "pending" && <Badge tone={a.status === "confirmed" ? "green" : "stone"}>{a.status === "confirmed" ? tr("Saved") : tr("Dismissed")}</Badge>}
      </div>
      <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        {rows(a).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-stone-500">{k}</dt>
            <dd className="break-words font-medium text-ink">{v}</dd>
          </div>
        ))}
      </dl>
      {a.type === "stock" && Boolean((a.data as Data).record_expense) && <p className="mt-2 text-[0.8125rem] text-stone-600">{tr("This purchase is also added to Expenses.")}</p>}
      {a.status === "pending" && (
        <div className="mt-3 flex gap-2">
          <Button size="sm" icon="check" onClick={() => onDecide("confirm")}>
            {tr("Confirm")}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => onDecide("reject")}>
            {tr("Dismiss")}
          </Button>
        </div>
      )}
    </div>
  );
}
