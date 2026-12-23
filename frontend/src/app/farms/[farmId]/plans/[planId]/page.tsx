"use client";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { GOAL_LABEL } from "@/components/planner/PlanOptions";
import { PlanResultView } from "@/components/planner/PlanResultView";
import { Alert, Badge, Button, Card, Label, Loading, Modal, PageHeader, Select, TextLink } from "@/components/ui";
import { del, post, orAlert } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { area, day, npr, num, planName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Plan } from "@/lib/types";
import { td, tr, trx } from "@/lib/i18n";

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

  const limits = [
    tr("{area}, budget {budget}", { area: area(plan.land_ha, unit), budget: npr(plan.budget_npr) }),
    plan.water_m3 != null && tr(", water {n}", { n: tr("{n} m³", { n: num(plan.water_m3) }) }),
    plan.labour_days != null && tr(", labour {n}", { n: tr("{n} person-days", { n: num(plan.labour_days) }) }),
    plan.max_share < 1 && tr(", max {n}% per crop", { n: Math.round(plan.max_share * 100) }),
    plan.risk_goal && plan.risk_goal !== "profit" && `, ${tr(GOAL_LABEL[plan.risk_goal])}`,
  ]
    .filter(Boolean)
    .join("");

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
        title={planName(plan.name)}
        subtitle={
          <>
            <Badge tone={plan.status === "approved" ? "green" : plan.status === "archived" ? "amber" : "stone"}>{td(plan.status)}</Badge>{" "}
            {trx(
              plan.approved_by_name
                ? "{season} season from {date}. Limits: {limits}. Made by {name}, approved by {approver}."
                : "{season} season from {date}. Limits: {limits}. Made by {name}.",
              { season: <span className="capitalize">{td(plan.season)}</span>, date: day(plan.start_date), limits, name: plan.created_by_name ?? "–", approver: plan.approved_by_name },
            )}
          </>
        }
        actions={
          <>
            <Button variant="secondary" icon="finance" onClick={() => router.push(`/farms/${farm.id}/finance?plan=${plan.id}`)}>
              {tr("Risk analysis")}
            </Button>
            {plan.status === "draft" && (
              <>
                <Button
                  variant="danger"
                  onClick={async () => {
                    if (!confirm(tr("Delete this draft plan?"))) return;
                    await orAlert(async () => {
                      await del(`/plans/${plan.id}/`);
                      router.push(`/farms/${farm.id}/plans`);
                    });
                  }}
                >
                  {tr("Delete")}
                </Button>
                <Button onClick={() => setApproving(true)} disabled={planted.length === 0}>
                  {tr("Approve plan")}
                </Button>
              </>
            )}
            {plan.status === "approved" && (
              <Button
                variant="secondary"
                onClick={async () => {
                  await orAlert(() => post(`/plans/${plan.id}/archive/`, {}));
                  reload();
                }}
              >
                {tr("Archive")}
              </Button>
            )}
          </>
        }
      />
      {plan.status === "approved" && (
        <div className="mb-6">
          <Alert tone="green">
            {trx("This plan is approved. Its crop cycles and tasks are in {cycles}. Compare it with what really happened in {report}.", {
              cycles: <TextLink href={`/farms/${farm.id}/cycles`}>{tr("Crop cycles")}</TextLink>,
              report: <TextLink href={`/farms/${farm.id}/report?plan=${plan.id}`}>{tr("Plan vs actual")}</TextLink>,
            })}
          </Alert>
        </div>
      )}
      <PlanResultView result={plan} unit={unit} />

      <Modal open={approving} onClose={() => setApproving(false)} title={tr("Approve this plan")}>
        <p className="mb-4 text-sm text-stone-600">
          {tr("Approving creates a crop cycle for each crop below, with a standard task list starting {date}. You can choose a field for each crop now or later.", { date: day(plan.start_date) })}
        </p>
        <div className="space-y-3">
          {planted.map((i) => (
            <Label key={i.crop} label={`${td(i.crop_name)} – ${area(i.area_ha, unit)}`}>
              <Select value={fields[i.crop] ?? ""} onChange={(e) => setFields({ ...fields, [i.crop]: e.target.value })}>
                <option value="">
                  {i.field_areas?.length
                    ? i.field_areas.map(([id, ha]) => `${farm.fields.find((f) => f.id === id)?.name ?? "?"} ${area(ha, unit)}`).join(", ")
                    : tr("Choose field later")}
                </option>
                {farm.fields.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} ({area(f.area_ha, unit)}
                    {f.irrigated ? tr(", irrigated") : ""})
                  </option>
                ))}
              </Select>
            </Label>
          ))}
        </div>
        {error && <div className="mt-3"><Alert>{error}</Alert></div>}
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setApproving(false)}>
            {tr("Cancel")}
          </Button>
          <Button onClick={approve}>{tr("Approve and create cycles")}</Button>
        </div>
      </Modal>
    </>
  );
}
