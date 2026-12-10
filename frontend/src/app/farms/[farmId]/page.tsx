"use client";
import { useState } from "react";

import { RecordForm } from "@/components/RecordForm";
import { Alert, Badge, Button, Card, Modal, PageHeader, Stat, Table, Td, TextLink } from "@/components/ui";
import { del, patch, post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { area, fromHa, LAND_UNITS, num, toHa } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Field, Task } from "@/lib/types";

interface Summary {
  open_tasks: number;
  overdue_tasks: number;
  due_this_week: number;
  active_cycles: number;
  low_stock: { id: number; name: string; quantity: number; unit: string }[];
  harvest_kg_total: number;
}

export default function FarmOverview() {
  const { farm, canEdit, unit, reloadFarm } = useFarm();
  const { data: s } = useFetch<Summary>(`/farms/${farm.id}/summary/`);
  const { data: tasks } = useFetch<Task[]>(`/tasks/?farm=${farm.id}&status=todo`);
  const [editing, setEditing] = useState<Field | "new" | null>(null);
  const unitLabel = LAND_UNITS[unit]?.label ?? unit;

  return (
    <>
      <PageHeader
        title={farm.name}
        subtitle={`${[farm.municipality, farm.district].filter(Boolean).join(", ") || "Location not set"} · ${area(farm.total_area_ha, unit)} in ${farm.fields.length} fields (${area(farm.irrigated_area_ha, unit)} irrigated)`}
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon="tasks" label="Open tasks" value={s?.open_tasks ?? "–"} sub={s && `${s.due_this_week} due this week`} />
        <Stat icon="clock" label="Overdue" value={s?.overdue_tasks ?? "–"} tone={s && s.overdue_tasks > 0 ? "bad" : undefined} />
        <Stat icon="sprout" label="Active crop cycles" value={s?.active_cycles ?? "–"} />
        <Stat icon="harvest" label="Harvested so far" value={s ? `${num(s.harvest_kg_total)} kg` : "–"} />
      </div>

      {s && s.low_stock.length > 0 && (
        <div className="mt-4">
          <Alert tone="amber">Low stock: {s.low_stock.map((i) => `${i.name} (${num(i.quantity, 1)} ${i.unit})`).join(", ")}</Alert>
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Fields" icon="farms" actions={canEdit && <Button size="sm" icon="plus" onClick={() => setEditing("new")}>Add field</Button>}>
          {farm.fields.length === 0 ? (
            <p className="text-sm text-stone-600">Add your fields so the planner knows how much land and irrigation you have.</p>
          ) : (
            <Table head={["Field", "Area", "Irrigated", "Soil", ""]}>
              {farm.fields.map((f) => (
                <tr key={f.id}>
                  <Td className="font-medium">{f.name}</Td>
                  <Td className="num">{area(f.area_ha, unit)}</Td>
                  <Td>{f.irrigated ? <Badge tone="blue">Yes</Badge> : <Badge>No</Badge>}</Td>
                  <Td>{f.soil_type || "–"}</Td>
                  <Td className="text-right">
                    {canEdit && (
                      <Button size="sm" variant="ghost" onClick={() => setEditing(f)}>
                        Edit
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>

        <Card title="Next tasks" icon="tasks" actions={<TextLink href={`/farms/${farm.id}/tasks`}>All tasks</TextLink>}>
          {!tasks || tasks.length === 0 ? (
            <p className="text-sm text-stone-600">No open tasks.</p>
          ) : (
            <ul className="divide-y divide-stone-100 text-sm">
              {tasks.slice(0, 7).map((t) => (
                <li key={t.id} className="flex justify-between gap-3 py-2">
                  <span>{t.title}</span>
                  <span className="num whitespace-nowrap text-stone-500">{t.due_date ?? ""}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {canEdit && farm.fields.length > 0 && (
        <div className="mt-6">
          <Alert tone="green">
            Ready to plan a season? Open the <TextLink href={`/farms/${farm.id}/planner`}>crop planner</TextLink> to find the most profitable crop mix for your land, budget, water and labour.
          </Alert>
        </div>
      )}

      <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? "Add field" : "Edit field"}>
        {editing !== null && (
          <>
            <RecordForm
              fields={[
                { name: "name", label: "Field name", required: true },
                { name: "area", label: `Area (${unitLabel})`, type: "number", required: true },
                { name: "irrigated", label: "This field has irrigation", type: "checkbox" },
                { name: "soil_type", label: "Soil type", placeholder: "e.g. sandy loam" },
              ]}
              initial={
                editing === "new"
                  ? { irrigated: true }
                  : { ...editing, area: Number(fromHa(editing.area_ha, unit).toFixed(4)) }
              }
              onSubmit={(v) => {
                const body = { farm: farm.id, name: v.name, irrigated: v.irrigated, soil_type: v.soil_type ?? "", area_ha: toHa(Number(v.area), unit) };
                return editing === "new" ? post("/fields/", body) : patch(`/fields/${editing.id}/`, body);
              }}
              onDone={() => {
                setEditing(null);
                reloadFarm();
              }}
            />
            {editing !== "new" && (
              <Button
                variant="danger"
                size="sm"
                className="mt-2"
                onClick={async () => {
                  if (!confirm(`Delete field ${editing.name}?`)) return;
                  await del(`/fields/${editing.id}/`);
                  setEditing(null);
                  reloadFarm();
                }}
              >
                Delete field
              </Button>
            )}
          </>
        )}
      </Modal>
    </>
  );
}
