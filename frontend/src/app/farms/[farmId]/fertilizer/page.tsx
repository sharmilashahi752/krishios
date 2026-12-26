"use client";
// From a dose of N, P and K to kilograms and bags for one field.
import { useState } from "react";

import { FirstField } from "@/components/NextStep";
import type { FieldSpec } from "@/components/RecordForm";
import { RecordsSection } from "@/components/RecordsPage";
import { SoilPhoto } from "@/components/SoilPhoto";
import { Alert, Card, Input, Label, PageHeader, Select, Stat } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, day, LAND_UNITS, num, today, unitName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { BAG_KG, fertilizer } from "@/lib/fertilizer";

interface Field {
  id: number;
  name: string;
  area_ha: number;
}

interface SoilTest {
  id: number;
  field: number;
  field_name: string;
  date: string;
  lab: string;
  ph: number | null;
  organic_matter_pct: number | null;
  nitrogen_pct: number | null;
  phosphorus_kg_ha: number | null;
  potash_kg_ha: number | null;
  dose_crop: string;
  dose_n_kg: number | null;
  dose_p_kg: number | null;
  dose_k_kg: number | null;
  dose_per: string;
}

const typed = (s: string) => (Number.isFinite(parseFloat(s)) ? Math.max(parseFloat(s), 0) : 0);

const doseText = (t: SoilTest) => tr("N {n}, P₂O₅ {p}, K₂O {k} kg for one {unit}", { n: num(t.dose_n_kg, 1), p: num(t.dose_p_kg, 1), k: num(t.dose_k_kg, 1), unit: unitName(t.dose_per) });
const phText = (v: number) => (v < 6 ? tr("acid") : v > 7.5 ? tr("alkaline") : tr("near neutral"));

export default function FertilizerPage() {
  const { farm, unit: farmUnit, canEdit } = useFarm();
  const { data: tests, reload } = useFetch<SoilTest[]>(`/soil-tests/?field__farm=${farm.id}`);
  const { data: fields } = useFetch<Field[]>(`/fields/?farm=${farm.id}`);
  const [field, setField] = useState("");
  const [size, setSize] = useState("");
  const [v, setV] = useState(0);
  const [per, setPer] = useState("ha");
  const [dose, setDose] = useState({ n: "", p: "", k: "" });
  const units = Object.keys(LAND_UNITS).map((u) => ({ value: u, label: unitName(u) }));

  const chosen = field === "other" ? null : (fields?.find((f) => String(f.id) === field) ?? fields?.[0] ?? null);
  const ha = chosen ? chosen.area_ha : typed(size) * LAND_UNITS[farmUnit].ha;
  const testFields: FieldSpec[] = [
    { name: "field", label: tr("Field"), type: "select", required: true, options: fields?.map((f) => ({ value: f.id, label: f.name })) ?? [] },
    { name: "date", label: tr("Date"), type: "date", required: true },
    { name: "lab", label: tr("Laboratory") },
    { name: "ph", label: "pH", type: "number" },
    { name: "organic_matter_pct", label: tr("Organic matter (%)"), type: "number" },
    { name: "nitrogen_pct", label: tr("Total nitrogen (%)"), type: "number" },
    { name: "phosphorus_kg_ha", label: tr("Available phosphorus, P₂O₅ (kg per hectare)"), type: "number" },
    { name: "potash_kg_ha", label: tr("Available potash, K₂O (kg per hectare)"), type: "number" },
    { name: "dose_crop", label: tr("Advised dose is for this crop") },
    { name: "dose_n_kg", label: tr("Nitrogen (N), kg"), type: "number" },
    { name: "dose_p_kg", label: tr("Phosphorus (P₂O₅), kg"), type: "number" },
    { name: "dose_k_kg", label: tr("Potash (K₂O), kg"), type: "number" },
    { name: "dose_per", label: tr("The dose is for one"), type: "select", required: true, options: units },
  ];
  // The newest test of this field that has a dose; tests come newest first.
  const advised = chosen && tests?.find((t) => t.field === chosen.id && (t.dose_n_kg || t.dose_p_kg || t.dose_k_kg));
  const each = (s: string) => typed(s) / LAND_UNITS[per].ha;
  const r = fertilizer({ n: each(dose.n), p: each(dose.p), k: each(dose.k) }, ha);
  const ready = ha > 0 && r.dap + r.urea + r.mop > 0;
  const kilos = (v: number) => `${num(v, v < 10 ? 1 : 0)} kg`;
  const bags = (v: number) => tr("{n} bags of {kg} kg", { n: num(v / BAG_KG, 1), kg: BAG_KG });

  return (
    <>
      <PageHeader title={tr("Soil and fertiliser")} subtitle={tr("Type the dose from your soil test or from an agriculture technician. KrishiOS works out how much urea, DAP and potash your field needs.")} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={tr("Fertiliser calculator")} icon="crop">
          <div className="space-y-4">
            <Label label={tr("Field")}>
              <Select value={chosen ? String(chosen.id) : "other"} onChange={(e) => setField(e.target.value)}>
                {fields?.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} ({area(f.area_ha, farmUnit)})
                  </option>
                ))}
                <option value="other">{tr("Another size")}</option>
              </Select>
            </Label>
            {!chosen && (
              <Label label={tr("Size ({unit})", { unit: unitName(farmUnit) })}>
                <Input type="number" min="0" step="any" value={size} onChange={(e) => setSize(e.target.value)} />
              </Label>
            )}
            {advised && (
              <button
                type="button"
                className="w-full rounded-xl border border-brand-200 bg-brand-50 px-3 py-2.5 text-left text-sm hover:border-brand-400"
                onClick={() => {
                  setPer(advised.dose_per);
                  setDose({ n: String(advised.dose_n_kg ?? ""), p: String(advised.dose_p_kg ?? ""), k: String(advised.dose_k_kg ?? "") });
                }}
              >
                <span className="font-medium">{tr("Use the dose from your soil test")}</span>
                <span className="block text-stone-600">
                  {[day(advised.date), advised.dose_crop, doseText(advised)].filter(Boolean).join(" · ")}
                </span>
              </button>
            )}
            <Label label={tr("The dose is for one")}>
              <Select value={per} onChange={(e) => setPer(e.target.value)}>
                {units.map((u) => (
                  <option key={u.value} value={u.value}>
                    {u.label}
                  </option>
                ))}
              </Select>
            </Label>
            <div className="grid grid-cols-3 gap-3">
              {(["n", "p", "k"] as const).map((x) => (
                <Label key={x} label={{ n: tr("Nitrogen (N), kg"), p: tr("Phosphorus (P₂O₅), kg"), k: tr("Potash (K₂O), kg") }[x]}>
                  <Input type="number" min="0" step="any" value={dose[x]} onChange={(e) => setDose({ ...dose, [x]: e.target.value })} />
                </Label>
              ))}
            </div>
            <p className="text-xs text-stone-500">{tr("KrishiOS does not suggest a dose: it depends on your soil, and we have no checked figures for every crop. Your Agriculture Knowledge Centre can test the soil.")}</p>
          </div>
        </Card>
        <div className="space-y-4">
          {!ready ? (
            <Card>
              <p className="text-sm text-stone-600">{tr("The amounts appear here after you type a dose.")}</p>
            </Card>
          ) : (
            <>
              <div className="grid gap-3 sm:grid-cols-3">
                <Stat label="DAP (18-46-0)" value={kilos(r.dap)} sub={bags(r.dap)} />
                <Stat label={tr("Urea (46-0-0)")} value={kilos(r.urea)} sub={bags(r.urea)} />
                <Stat label={tr("Potash, MOP (0-0-60)")} value={kilos(r.mop)} sub={bags(r.mop)} />
              </div>
              {r.extraN > 0.05 && <Alert tone="amber">{tr("The DAP alone brings {kg} kg more nitrogen than the dose asks for. Ask your technician about a fertiliser with less nitrogen.", { kg: num(r.extraN, 1) })}</Alert>}
              <Card>
                <p className="text-sm text-stone-600">
                  {tr("For {area}. The nitrogen in the DAP is already taken off the urea. Compost or manure also feeds the crop, so tell your technician how much you use. Ask when to give the urea: it is usually split into parts.", { area: area(ha, farmUnit) })}
                </p>
              </Card>
            </>
          )}
        </div>
      </div>
      <div className="mt-6">
        <RecordsSection<SoilTest>
          title={tr("Soil tests")}
          listPath={`/soil-tests/?field__farm=${farm.id}`}
          apiPath="/soil-tests/"
          canAdd={canEdit && Boolean(fields?.length)}
          first={fields?.length === 0 && <FirstField text={tr("A soil test belongs to a field. Add your fields first.")} />}
          addLabel={tr("Add soil test")}
          onChange={reload}
          columns={[
            { head: tr("Date"), cell: (t) => day(t.date), className: "num whitespace-nowrap" },
            { head: tr("Field"), cell: (t) => t.field_name },
            { head: "pH", cell: (t) => (t.ph == null ? "–" : `${num(t.ph, 1)} (${phText(t.ph)})`), className: "num" },
            { head: tr("Organic matter"), cell: (t) => (t.organic_matter_pct == null ? "–" : `${num(t.organic_matter_pct, 2)}%`), className: "num" },
            { head: tr("Nitrogen"), cell: (t) => (t.nitrogen_pct == null ? "–" : `${num(t.nitrogen_pct, 2)}%`), className: "num" },
            { head: tr("Phosphorus, kg/ha"), cell: (t) => num(t.phosphorus_kg_ha, 1), className: "num" },
            { head: tr("Potash, kg/ha"), cell: (t) => num(t.potash_kg_ha, 1), className: "num" },
            { head: tr("Advised dose"), cell: (t) => (t.dose_n_kg == null && t.dose_p_kg == null && t.dose_k_kg == null ? "–" : doseText(t)) },
          ]}
          key={`tests${v}`}
          actions={canEdit && fields?.length ? <SoilPhoto farm={farm.id} fields={testFields} field={fields[0].id} onSaved={() => (setV((x) => x + 1), reload())} /> : null}
          fields={testFields}
          newValues={() => ({ date: today(), field: fields?.[0]?.id, dose_per: "ha" })}
        />
        <p className="mt-2 text-xs text-stone-500">{tr("Copy the numbers as the laboratory wrote them. Whether they are low or high for your crop is for the laboratory or a technician to say.")}</p>
      </div>
    </>
  );
}
