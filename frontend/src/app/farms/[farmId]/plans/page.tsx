"use client";
import Link from "next/link";

import { Status, Button, Card, Loading, PageHeader, Table, Td } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, npr } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Plan } from "@/lib/types";

const statusTone = { draft: "stone", approved: "green", archived: "amber" } as const;

export default function PlansPage() {
  const { farm, unit } = useFarm();
  const { data: plans } = useFetch<Plan[]>(`/plans/?farm=${farm.id}`);
  return (
    <>
      <PageHeader
        title="Plans"
        subtitle="Saved crop plans. Approving a plan creates crop cycles and a task list for the season."
        actions={
          <Link href={`/farms/${farm.id}/planner`}>
            <Button>New plan</Button>
          </Link>
        }
      />
      <Card>
        {!plans ? (
          <Loading />
        ) : (
          <Table head={["Plan", "Season", "Start", "Land", "Expected profit", "Status", ""]} empty={plans.length === 0}>
            {plans.map((p) => (
              <tr key={p.id}>
                <Td className="font-medium">{p.name}</Td>
                <Td className="capitalize">{p.season}</Td>
                <Td className="num">{p.start_date}</Td>
                <Td className="num">{area(p.land_ha, unit)}</Td>
                <Td className="num">{npr(p.expected_profit)}</Td>
                <Td>
                  <Status tone={statusTone[p.status]}>{p.status}</Status>
                </Td>
                <Td className="text-right">
                  <Link href={`/farms/${farm.id}/plans/${p.id}`} className="font-medium text-ink hover:text-brand-600">
                    Open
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
