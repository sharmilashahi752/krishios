"use client";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { PlanResultView } from "@/components/planner/PlanResultView";
import { Alert, Badge, Button, Card, Label, Loading, Modal, PageHeader, Select, TextLink } from "@/components/ui";
import { del, post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { area, npr, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Plan } from "@/lib/types";

export default function PlanDetail() {
  const { planId } = useParams<{ planId: string }>();
  const { farm, unit } = useFarm();
  const router = useRouter();
  const { data: plan, reload } = useFetch<Plan>(`/plans/${planId}/`);
  const [approving, setApproving] = useState(false);
  const [fields, setFields] = useState<Record<number, string>>({});
  const [error, setError] = useState<string | null>(null);

  if (!plan) return <Loading />;
  const planted = plan.items.filter((i) => i.area_ha > 1e-6);

  async function approve() {
    setError(null);
    try {
      const map = Object.fromEntries(Object.entries(fields).filter(([, v]) => v).map(([k, v]) => [k, Number(v)]));
      await post(`/plans/${plan!.id}/approve/`, { fields: map });
      setApproving(false);
      reload();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <>
      <PageHeader
        title={plan.name}
        subtitle={
          <>
            <Badge tone={plan.status === "approved" ? "green" : plan.status === "archived" ? "amber" : "stone"}>{plan.status}</Badge>{" "}
            <span className="capitalize">{plan.season}</span> season from {plan.start_date}. Limits: {area(plan.land_ha, unit)}, budget {npr(plan.budget_npr)}
            {plan.water_m3 != null && `, water ${num(plan.water_m3)} m³`}
            {plan.labour_days != null && `, labour ${num(plan.labour_days)} person-days`}
            {plan.max_share < 1 && `, max ${Math.round(plan.max_share * 100)}% per crop`}. Made by {plan.created_by_name}
            {plan.approved_by_name && `, approved by ${plan.approved_by_name}`}.
          </>
        }
        actions={
          <>
            <Button variant="secondary" icon="finance" onClick={() => router.push(`/farms/${farm.id}/finance?plan=${plan.id}`)}>
              Risk analysis
            </Button>
            {plan.status === "draft" && (
              <>
                <Button
                  variant="danger"
                  onClick={async () => {
                    if (!confirm("Delete this draft plan?")) return;
                    await del(`/plans/${plan.id}/`);
                    router.push(`/farms/${farm.id}/plans`);
                  }}
                >
                  Delete
                </Button>
                <Button onClick={() => setApproving(true)} disabled={planted.length === 0}>
                  Approve plan
                </Button>
              </>
            )}
            {plan.status === "approved" && (
              <Button
                variant="secondary"
                onClick={async () => {
                  await post(`/plans/${plan.id}/archive/`, {});
                  reload();
                }}
              >
                Archive
              </Button>
            )}
          </>
        }
      />
      {plan.status === "approved" && (
        <div className="mb-6">
          <Alert tone="green">
            This plan is approved. Its crop cycles and tasks are in <TextLink href={`/farms/${farm.id}/cycles`}>Crop cycles</TextLink>. Compare it with what really happened in{" "}
            <TextLink href={`/farms/${farm.id}/report?plan=${plan.id}`}>Plan vs actual</TextLink>.
          </Alert>
        </div>
      )}
      <PlanResultView result={plan} unit={unit} />

      <Modal open={approving} onClose={() => setApproving(false)} title="Approve this plan">
        <p className="mb-4 text-sm text-stone-600">
          Approving creates a crop cycle for each crop below, with a standard task list starting {plan.start_date}. You can choose a field for each crop now or later.
        </p>
        <div className="space-y-3">
          {planted.map((i) => (
            <Label key={i.crop} label={`${i.crop_name} – ${area(i.area_ha, unit)}`}>
              <Select value={fields[i.crop] ?? ""} onChange={(e) => setFields({ ...fields, [i.crop]: e.target.value })}>
                <option value="">Choose field later</option>
                {farm.fields.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} ({area(f.area_ha, unit)}
                    {f.irrigated ? ", irrigated" : ""})
                  </option>
                ))}
              </Select>
            </Label>
          ))}
        </div>
        {error && <div className="mt-3"><Alert>{error}</Alert></div>}
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setApproving(false)}>
            Cancel
          </Button>
          <Button onClick={approve}>Approve and create cycles</Button>
        </div>
      </Modal>
    </>
  );
}
