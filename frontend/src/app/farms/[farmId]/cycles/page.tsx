"use client";
import Link from "next/link";

import { RecordsSection } from "@/components/RecordsPage";
import { Status, PageHeader } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, day, fromHa, kg, npr, num, today, toHa, unitName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Crop, Cycle } from "@/lib/types";
import { td, tr, type Key } from "@/lib/i18n";

const STATUS: { value: string; label: Key }[] = [
  { value: "planned", label: "Planned" },
  { value: "growing", label: "Growing" },
  { value: "harvesting", label: "Harvesting" },
  { value: "closed", label: "Closed" },
];
const tone = { planned: "stone", growing: "blue", harvesting: "amber", closed: "green" } as const;

export default function CyclesPage() {
  const { farm, canEdit, unit } = useFarm();
  const { data: crops } = useFetch<Crop[]>("/crops/");
  const unitLabel = unitName(unit);

  return (
    <>
      <PageHeader title={tr("Crop cycles")} subtitle={tr("Each planting of a crop, from land preparation to the last sale. Approved plans create these for you; you can also add one by hand.")} />
      <RecordsSection<Cycle>
        listPath={`/cycles/?farm=${farm.id}`}
        apiPath="/cycles/"
        canAdd={canEdit}
        addLabel={tr("Add crop cycle")}
        columns={[
          { head: tr("Crop"), cell: (c) => <span className="font-medium">{td(c.crop_name)}</span> },
          { head: tr("Field"), cell: (c) => c.field_name ?? "–" },
          { head: tr("Area"), cell: (c) => area(c.area_ha, unit), className: "num" },
          { head: tr("Start"), cell: (c) => day(c.start_date), className: "num whitespace-nowrap" },
          { head: tr("Expected end"), cell: (c) => (c.expected_end_date ? day(c.expected_end_date) : "–"), className: "num whitespace-nowrap" },
          { head: tr("Planned yield"), cell: (c) => kg(c.planned_yield_kg), className: "num" },
          ...(canEdit ? [{ head: tr("Planned profit"), cell: (c: Cycle) => npr(c.planned_revenue - c.planned_cost), className: "num" }] : []),
          { head: tr("Status"), cell: (c) => <Status tone={tone[c.status as keyof typeof tone]}>{td(c.status)}</Status> },
          { head: tr("Source"), cell: (c) => (c.from_plan ? tr("Plan") : tr("Manual")) },
          ...(canEdit
            ? [{ head: "", cell: (c: Cycle) => (c.status === "closed" || c.status === "harvesting") && <Link href={`/farms/${farm.id}/season?cycle=${c.id}`} className="inline-block whitespace-nowrap py-1 text-sm font-medium text-brand-600 hover:text-brand-700">{tr("Season review")}</Link> }]
            : []),
        ]}
        fields={[
          { name: "crop", label: tr("Crop"), type: "select", required: true, options: (crops ?? []).map((c) => ({ value: c.id, label: td(c.name) })) },
          { name: "field", label: tr("Field"), type: "select", options: farm.fields.map((f) => ({ value: f.id, label: f.name })) },
          { name: "area", label: tr("Area ({unit})", { unit: unitLabel }), type: "number", required: true },
          { name: "start_date", label: tr("Start date"), type: "date", required: true },
          { name: "expected_end_date", label: tr("Expected end"), type: "date" },
          { name: "status", label: tr("Status"), type: "select", required: true, options: STATUS.map((s) => ({ ...s, label: tr(s.label) })) },
          { name: "planned_yield_kg", label: tr("Planned yield (kg)"), type: "number" },
          { name: "planned_revenue", label: tr("Planned revenue (Rs)"), type: "number" },
          { name: "planned_cost", label: tr("Planned cost (Rs)"), type: "number" },
          { name: "notes", label: tr("Notes"), type: "textarea" },
        ]}
        newValues={() => ({ start_date: today(), status: "planned" })}
        toForm={(c) => ({ ...c, area: Number(fromHa(c.area_ha, unit).toFixed(4)) })}
        fromForm={(v) => {
          const { area: a, ...rest } = v;
          return {
            ...rest,
            farm: farm.id,
            area_ha: toHa(Number(a), unit),
            planned_yield_kg: v.planned_yield_kg ?? 0,
            planned_revenue: v.planned_revenue ?? 0,
            planned_cost: v.planned_cost ?? 0,
          };
        }}
      />
    </>
  );
}
