"use client";
// The farms of one business side by side, for owners and managers with more than one farm.
import Link from "next/link";

import { Badge, Card, Table, Td } from "@/components/ui";
import { area, npr, num } from "@/lib/format";
import { tr } from "@/lib/i18n";

export interface FarmRow {
  id: number;
  name: string;
  organization_id: number;
  role: string;
  area_ha: number;
  open_tasks: number;
  overdue_tasks: number;
  active_cycles: number;
  low_stock: unknown[];
  spent?: number;
  revenue?: number;
  profit?: number;
  owed_to_you?: number;
  you_owe?: number;
  loans_owed?: number;
}

export function AllFarms({ rows, unit }: { rows: FarmRow[]; unit: string }) {
  if (rows.length < 2 || rows.some((r) => r.profit == null)) return null;
  const sum = (k: "profit" | "revenue" | "owed_to_you" | "you_owe" | "loans_owed") => rows.reduce((s, r) => s + (r[k] ?? 0), 0);
  const tone = (v: number) => (v < 0 ? "text-red-700" : "");
  return (
    <Card title={tr("All farms together")} icon="analytics" className="mb-4">
      <Table head={[tr("Farm"), tr("Size"), tr("Growing"), tr("Tasks"), tr("Sales"), tr("Profit"), tr("Profit per {unit}", { unit: tr("hectare") }), tr("Buyers owe you"), tr("You owe")]}>
        {rows.map((r) => (
          <tr key={r.id}>
            <Td>
              <Link href={`/farms/${r.id}`} className="inline-block py-1 font-medium text-brand-700 hover:underline">
                {r.name}
              </Link>
            </Td>
            <Td className="num whitespace-nowrap">{area(r.area_ha, unit)}</Td>
            <Td className="num">{num(r.active_cycles)}</Td>
            <Td className="num whitespace-nowrap">
              {num(r.open_tasks)} {r.overdue_tasks > 0 && <Badge tone="red">{tr("{n} late", { n: r.overdue_tasks })}</Badge>}
            </Td>
            <Td className="num text-right">{npr(r.revenue)}</Td>
            <Td className={`num text-right font-medium ${tone(r.profit!)}`}>{npr(r.profit)}</Td>
            <Td className={`num text-right ${tone(r.profit!)}`}>{r.area_ha > 0 ? npr(r.profit! / r.area_ha) : "–"}</Td>
            <Td className="num text-right">{npr(r.owed_to_you)}</Td>
            <Td className="num text-right">{npr((r.you_owe ?? 0) + (r.loans_owed ?? 0))}</Td>
          </tr>
        ))}
        <tr className="font-semibold">
          <Td>{tr("Together")}</Td>
          <Td className="num whitespace-nowrap">{area(rows.reduce((s, r) => s + r.area_ha, 0), unit)}</Td>
          <Td className="num">{num(rows.reduce((s, r) => s + r.active_cycles, 0))}</Td>
          <Td className="num">{num(rows.reduce((s, r) => s + r.open_tasks, 0))}</Td>
          <Td className="num text-right">{npr(sum("revenue"))}</Td>
          <Td className={`num text-right ${tone(sum("profit"))}`}>{npr(sum("profit"))}</Td>
          <Td className="num text-right">–</Td>
          <Td className="num text-right">{npr(sum("owed_to_you"))}</Td>
          <Td className="num text-right">{npr(sum("you_owe") + sum("loans_owed"))}</Td>
        </tr>
      </Table>
      <p className="mt-2 text-xs text-stone-500">{tr("Everything recorded since the start. “You owe” is shops, workers and loans together.")}</p>
    </Card>
  );
}
