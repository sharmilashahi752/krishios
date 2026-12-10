"use client";
import { RecordsSection } from "@/components/RecordsPage";
import { Status, PageHeader } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, fromHa, LAND_UNITS, npr, num, toHa, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Crop, Cycle } from "@/lib/types";

const STATUS = [
  { value: "planned", label: "Planned" },
  { value: "growing", label: "Growing" },
  { value: "harvesting", label: "Harvesting" },
  { value: "closed", label: "Closed" },
];
const tone = { planned: "stone", growing: "blue", harvesting: "amber", closed: "green" } as const;

export default function CyclesPage() {
  const { farm, canEdit, unit } = useFarm();
  const { data: crops } = useFetch<Crop[]>("/crops/");
  const unitLabel = LAND_UNITS[unit]?.label ?? unit;

  return (
    <>
      <PageHeader title="Crop cycles" subtitle="Each planting of a crop, from land preparation to the last sale. Approved plans create these for you; you can also add one by hand." />
      <RecordsSection<Cycle>
        listPath={`/cycles/?farm=${farm.id}`}
        apiPath="/cycles/"
        canAdd={canEdit}
        addLabel="Add crop cycle"
        columns={[
          { head: "Crop", cell: (c) => <span className="font-medium">{c.crop_name}</span> },
          { head: "Field", cell: (c) => c.field_name ?? "–" },
          { head: "Area", cell: (c) => area(c.area_ha, unit), className: "num" },
          { head: "Start", cell: (c) => c.start_date, className: "num" },
          { head: "Expected end", cell: (c) => c.expected_end_date ?? "–", className: "num" },
          { head: "Planned yield", cell: (c) => `${num(c.planned_yield_kg)} kg`, className: "num" },
          ...(canEdit ? [{ head: "Planned profit", cell: (c: Cycle) => npr(c.planned_revenue - c.planned_cost), className: "num" }] : []),
          { head: "Status", cell: (c) => <Status tone={tone[c.status as keyof typeof tone]}>{c.status}</Status> },
          { head: "Source", cell: (c) => (c.from_plan ? "Plan" : "Manual") },
        ]}
        fields={[
          { name: "crop", label: "Crop", type: "select", required: true, options: (crops ?? []).map((c) => ({ value: c.id, label: c.name })) },
          { name: "field", label: "Field", type: "select", options: farm.fields.map((f) => ({ value: f.id, label: f.name })) },
          { name: "area", label: `Area (${unitLabel})`, type: "number", required: true },
          { name: "start_date", label: "Start date", type: "date", required: true },
          { name: "expected_end_date", label: "Expected end", type: "date" },
          { name: "status", label: "Status", type: "select", required: true, options: STATUS },
          { name: "planned_yield_kg", label: "Planned yield (kg)", type: "number" },
          { name: "planned_revenue", label: "Planned revenue (Rs)", type: "number" },
          { name: "planned_cost", label: "Planned cost (Rs)", type: "number" },
          { name: "notes", label: "Notes", type: "textarea" },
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
