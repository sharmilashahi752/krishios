"use client";
// Kalimati prices, shared by the dashboard and the Market prices page.
import { Card, cx, TextLink } from "./ui";
import { useFarm } from "@/lib/farm";
import { dayMonth, npr, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

export interface CropPrice {
  date: string;
  avg: number;
  previous: { date: string; avg: number } | null;
  change: number | null;
  varieties: { name: string; imported: boolean; min: number; max: number; avg: number }[];
  history: { date: string; avg: number }[];
}

export interface MarketRow {
  crop: number;
  name: string;
  growing: boolean;
  price: CropPrice | null;
  break_even?: number | null; // owners and managers only
  last_sale?: { date: string; price: number } | null;
}

export interface FarmMarket {
  market: string;
  reachable: boolean;
  today: string;
  crops: MarketRow[];
}

export function Change({ price }: { price: CropPrice }) {
  if (price.change === null || !price.previous) return <span className="text-stone-400">–</span>;
  const up = price.change > 0;
  return (
    <span className={cx("num whitespace-nowrap", price.change === 0 ? "text-stone-500" : up ? "text-brand-700" : "text-red-600")}>
      {price.change === 0 ? tr("no change") : `${up ? "▲" : "▼"} ${num(Math.abs(price.change), 1)}`}{" "}
      <span className="text-xs text-stone-500">{tr("since {date}", { date: dayMonth(price.previous.date) })}</span>
    </span>
  );
}

/** Dashboard card: the crops this farm is growing. Hidden while there is nothing to show. */
export function MarketCard() {
  const { farm } = useFarm();
  const { data } = useFetch<FarmMarket>(`/farms/${farm.id}/market/`);
  const rows = data?.crops.filter((r) => r.growing && r.price) ?? [];
  if (rows.length === 0) return null;
  return (
    <Card title={tr("Kalimati prices for your crops")} icon="wallet" className="mt-4" actions={<TextLink href={`/farms/${farm.id}/market`}>{tr("All prices")}</TextLink>}>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {rows.map((r) => (
          <li key={r.crop} className="rounded-xl border border-line px-4 py-3 text-sm">
            <div className="text-stone-600">{td(r.name)} · {dayMonth(r.price!.date)}</div>
            <div className="mt-1 flex flex-wrap items-baseline gap-x-3">
              <span className="num text-lg font-semibold">{tr("{price} per kg", { price: npr(r.price!.avg, 1) })}</span>
              {r.price!.change !== null && <Change price={r.price!} />}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
