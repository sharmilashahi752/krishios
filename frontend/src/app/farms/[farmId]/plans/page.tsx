"use client";
import Link from "next/link";

import { Status, Button, Card, Loading, PageHeader, Table, Td } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, day, npr, planName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Plan } from "@/lib/types";
import { td, tr } from "@/lib/i18n";

const statusTone = { draft: "stone", approved: "green", archived: "amber" } as const;

export default function PlansPage() {
  const { farm, unit } = useFarm();
  const { data: plans } = useFetch<Plan[]>(`/plans/?farm=${farm.id}`);
  return (
    <>
      <PageHeader
        title={tr("Plans")}
        subtitle={tr("Saved crop plans. Approving a plan creates crop cycles and a task list for the season.")}
        actions={
          <Link href={`/farms/${farm.id}/planner`}>
            <Button>{tr("New plan")}</Button>
          </Link>
        }
      />
      <Card>
        {!plans ? (
          <Loading />
        ) : (
          <Table head={[tr("Plan"), tr("Season"), tr("Start"), tr("Land"), tr("Expected profit"), tr("Status"), ""]} empty={plans.length === 0}>
            {plans.map((p) => (
              <tr key={p.id}>
                <Td className="font-medium">{planName(p.name)}</Td>
                <Td className="capitalize">{td(p.season)}</Td>
                <Td className="num whitespace-nowrap">{day(p.start_date)}</Td>
                <Td className="num">{area(p.land_ha, unit)}</Td>
                <Td className="num">{npr(p.expected_profit)}</Td>
                <Td>
                  <Status tone={statusTone[p.status]}>{td(p.status)}</Status>
                </Td>
                <Td className="text-right">
                  <Link href={`/farms/${farm.id}/plans/${p.id}`} className="inline-block py-1 font-medium text-ink hover:text-brand-600">
                    {tr("Open")}
                  </Link>
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </>
  );
}
