"use client";
import { useState } from "react";

import { RecordForm } from "@/components/RecordForm";
import { AppShell } from "@/components/AppShell";
import { Alert, Badge, Button, Card, Loading, Modal, PageHeader, Table, Td } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { npr, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Crop } from "@/lib/types";

export default function CropsPage() {
  const user = useRequireUser();
  const { data: crops, reload } = useFetch<Crop[]>(user ? "/crops/" : null);
  const [editing, setEditing] = useState<Crop | "new" | null>(null);
  const admin = !!user?.is_staff;

  return (
    <AppShell>
      <div className="w-full">
        <PageHeader
          title="Crop explorer"
          subtitle="Every crop KrishiOS can plan, with its season, costs, yield, price, water and labour needs per hectare. The planner filters unsuitable crops before optimizing. Only platform admins can change these defaults."
          actions={admin && <Button icon="plus" onClick={() => setEditing("new")}>New crop</Button>}
        />
        {crops?.some((c) => !c.reviewed) && (
          <div className="mb-4">
            <Alert tone="amber">Figures marked “not reviewed” are averages from published Nepal sources (shown under each crop), not checked by an expert for your farm. Water, labour and duration are estimates. Adjust them with expert review and your own records.</Alert>
          </div>
        )}
        <Card>
          {!crops ? (
            <Loading />
          ) : (
            <Table head={["Crop", "Yield kg/ha", "Price Rs/kg", "Cost Rs/ha", "Net Rs/ha", "Break-even", "Water m³/ha", "Labour days/ha", "Seasons", "Data", ""]}>
              {crops.map((c) => (
                <tr key={c.id}>
                  <Td className="font-medium">
                    {c.name} <span className="font-normal text-stone-500">{c.name_ne}</span>
                  </Td>
                  <Td className="num">{num(c.expected_yield_kg_per_ha)}</Td>
                  <Td className="num">{num(c.expected_price_npr_per_kg, 1)}</Td>
                  <Td className="num">{npr(c.cost_npr_per_ha)}</Td>
                  <Td className="num">{npr(c.net_return_per_ha)}</Td>
                  <Td className="num">{c.break_even_price ? npr(c.break_even_price, 1) : "–"}</Td>
                  <Td className="num">{num(c.water_m3_per_ha)}</Td>
                  <Td className="num">{num(c.labour_days_per_ha)}</Td>
                  <Td>{c.seasons.join(", ")}</Td>
                  <Td>
                    {c.reviewed ? <Badge tone="green">reviewed</Badge> : <Badge tone="amber">not reviewed</Badge>}
                    <div className="mt-1 max-w-48 text-xs text-stone-500">
                      {c.source_date ? `${c.source_date} · ` : ""}
                      {c.source}
                    </div>
                  </Td>
                  <Td>
                    {admin && (
                      <Button size="sm" variant="ghost" onClick={() => setEditing(c)}>
                        Edit
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
        <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? "Add crop" : "Edit crop data"}>
          {editing !== null && (
            <RecordForm
              fields={[
                { name: "name", label: "Name", required: true },
                { name: "name_ne", label: "Nepali name" },
                { name: "expected_yield_kg_per_ha", label: "Marketable yield (kg/ha)", type: "number", required: true },
                { name: "expected_price_npr_per_kg", label: "Farm-gate price (Rs/kg)", type: "number", required: true },
                { name: "cost_npr_per_ha", label: "Production cost (Rs/ha)", type: "number", required: true },
                { name: "water_m3_per_ha", label: "Water (m³/ha)", type: "number", required: true },
                { name: "labour_days_per_ha", label: "Labour (person-days/ha)", type: "number", required: true },
                { name: "duration_days", label: "Days from start to last harvest", type: "number", required: true },
                { name: "seasons_text", label: "Seasons", required: true, hint: "Comma separated: winter, spring, summer" },
                { name: "needs_irrigation", label: "Needs irrigation", type: "checkbox" },
                { name: "source", label: "Source of these figures", required: true },
                { name: "source_date", label: "Date of source", type: "date" },
                { name: "reviewed", label: "Reviewed by an expert", type: "checkbox" },
                { name: "active", label: "Show in the planner", type: "checkbox" },
              ]}
              initial={editing === "new" ? { needs_irrigation: true, active: true, duration_days: 90 } : { ...editing, seasons_text: editing.seasons.join(", ") }}
              onSubmit={(v) => {
                const { seasons_text, ...rest } = v;
                const body = { ...rest, seasons: String(seasons_text).split(",").map((s) => s.trim().toLowerCase()).filter(Boolean) };
                return editing === "new" ? post("/crops/", body) : patch(`/crops/${editing.id}/`, body);
              }}
              onDone={() => {
                setEditing(null);
                reload();
              }}
            />
          )}
        </Modal>
      </div>
    </AppShell>
  );
}
