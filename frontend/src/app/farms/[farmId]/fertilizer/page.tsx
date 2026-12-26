"use client";
// From a dose of N, P and K to kilograms and bags for one field.
import { useState } from "react";

import { Alert, Card, Input, Label, PageHeader, Select, Stat } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { area, LAND_UNITS, num, unitName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { BAG_KG, fertilizer } from "@/lib/fertilizer";

interface Field {
  id: number;
  name: string;
  area_ha: number;
}

const typed = (s: string) => (Number.isFinite(parseFloat(s)) ? Math.max(parseFloat(s), 0) : 0);

export default function FertilizerPage() {
  const { farm, unit: farmUnit } = useFarm();
  const { data: fields } = useFetch<Field[]>(`/fields/?farm=${farm.id}`);
  const [field, setField] = useState("");
  const [size, setSize] = useState("");
  const [per, setPer] = useState("ha");
  const [dose, setDose] = useState({ n: "", p: "", k: "" });

  const chosen = field === "other" ? null : (fields?.find((f) => String(f.id) === field) ?? fields?.[0] ?? null);
  const ha = chosen ? chosen.area_ha : typed(size) * LAND_UNITS[farmUnit].ha;
  const each = (s: string) => typed(s) / LAND_UNITS[per].ha;
  const r = fertilizer({ n: each(dose.n), p: each(dose.p), k: each(dose.k) }, ha);
  const ready = ha > 0 && r.dap + r.urea + r.mop > 0;
  const kilos = (v: number) => `${num(v, v < 10 ? 1 : 0)} kg`;
  const bags = (v: number) => tr("{n} bags of {kg} kg", { n: num(v / BAG_KG, 1), kg: BAG_KG });

  return (
    <>
      <PageHeader title={tr("Fertiliser calculator")} subtitle={tr("Type the dose from your soil test or from an agriculture technician. KrishiOS works out how much urea, DAP and potash your field needs.")} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={tr("Field and dose")} icon="crop">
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
            <Label label={tr("The dose is for one")}>
              <Select value={per} onChange={(e) => setPer(e.target.value)}>
                {Object.keys(LAND_UNITS).map((u) => (
                  <option key={u} value={u}>
                    {unitName(u)}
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
    </>
  );
}
