"use client";
import { useState } from "react";

import { RecordForm } from "@/components/RecordForm";
import { AppShell } from "@/components/AppShell";
import { Alert, Badge, Button, Card, Loading, Modal, PageHeader, Table, Td } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { day, npr, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Crop } from "@/lib/types";
import { getLang, td, tr } from "@/lib/i18n";

export default function CropsPage() {
  const user = useRequireUser();
  const { data: crops, reload } = useFetch<Crop[]>(user ? "/crops/" : null);
  const [editing, setEditing] = useState<Crop | "new" | null>(null);
  const admin = !!user?.is_staff;

  return (
    <AppShell>
      <div className="w-full">
        <PageHeader
          title={tr("Crop explorer")}
          subtitle={tr("Every crop KrishiOS can plan, with its season, costs, yield, price, water and labour needs per hectare. The planner filters unsuitable crops before optimizing. Only platform admins can change these defaults.")}
          actions={admin && <Button icon="plus" onClick={() => setEditing("new")}>{tr("New crop")}</Button>}
        />
        {crops?.some((c) => !c.reviewed) && (
          <div className="mb-4">
            <Alert tone="amber">{tr("Figures marked “not reviewed” are averages from published Nepal sources (shown under each crop), not checked by an expert for your farm. Water, labour and duration are estimates. Adjust them with expert review and your own records.")}</Alert>
          </div>
        )}
        <Card>
          {!crops ? (
            <Loading />
          ) : (
            <Table head={[tr("Crop"), tr("Yield kg/ha"), tr("Price Rs/kg"), tr("Cost Rs/ha"), tr("Net Rs/ha"), tr("Break-even"), tr("Water m³/ha"), tr("Labour days/ha"), tr("Seasons"), tr("Data"), ""]}>
              {crops.map((c) => (
                <tr key={c.id}>
                  <Td className="font-medium">
                    {td(c.name)} <span className="font-normal text-stone-500">{getLang() === "ne" ? c.name : c.name_ne}</span>
                  </Td>
                  <Td className="num">{num(c.expected_yield_kg_per_ha)}</Td>
                  <Td className="num">{num(c.expected_price_npr_per_kg, 1)}</Td>
                  <Td className="num">{npr(c.cost_npr_per_ha)}</Td>
                  <Td className="num">{npr(c.net_return_per_ha)}</Td>
                  <Td className="num">{c.break_even_price ? npr(c.break_even_price, 1) : "–"}</Td>
                  <Td className="num">{num(c.water_m3_per_ha)}</Td>
                  <Td className="num">{num(c.labour_days_per_ha)}</Td>
                  <Td>{c.seasons.map((s) => td(s)).join(", ")}</Td>
                  <Td>
                    {c.reviewed ? <Badge tone="green">{tr("reviewed")}</Badge> : <Badge tone="amber">{tr("not reviewed")}</Badge>}
                    <div className="mt-1 max-w-48 text-xs text-stone-500">
                      {c.source_date ? `${day(c.source_date)} · ` : ""}
                      {c.source}
                    </div>
                  </Td>
                  <Td>
                    {admin && (
                      <Button size="sm" variant="ghost" onClick={() => setEditing(c)}>
                        {tr("Edit")}
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
        <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? tr("Add crop") : tr("Edit crop data")}>
          {editing !== null && (
            <RecordForm
              fields={[
                { name: "name", label: tr("Name"), required: true },
                { name: "name_ne", label: tr("Nepali name") },
                { name: "expected_yield_kg_per_ha", label: tr("Marketable yield (kg/ha)"), type: "number", required: true },
                { name: "expected_price_npr_per_kg", label: tr("Farm-gate price (Rs/kg)"), type: "number", required: true },
                { name: "cost_npr_per_ha", label: tr("Production cost (Rs/ha)"), type: "number", required: true },
                { name: "water_m3_per_ha", label: tr("Water (m³/ha)"), type: "number", required: true },
                { name: "labour_days_per_ha", label: tr("Labour (person-days/ha)"), type: "number", required: true },
                { name: "duration_days", label: tr("Days from start to last harvest"), type: "number", required: true },
                { name: "seasons_text", label: tr("Seasons"), required: true, hint: tr("Comma separated: winter, spring, summer") },
                { name: "needs_irrigation", label: tr("Needs irrigation"), type: "checkbox" },
                { name: "source", label: tr("Source of these figures"), required: true },
                { name: "source_date", label: tr("Date of source"), type: "date" },
                { name: "reviewed", label: tr("Reviewed by an expert"), type: "checkbox" },
                { name: "active", label: tr("Show in the planner"), type: "checkbox" },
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
