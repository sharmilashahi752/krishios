"use client";
import { useState } from "react";

import { RecordsSection } from "@/components/RecordsPage";
import { PageHeader } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { day, kg, npr, num, today } from "@/lib/format";
import { useCycleOptions } from "@/lib/useCycles";
import { td, tr } from "@/lib/i18n";

interface Harvest {
  id: number;
  cycle: number;
  crop_name: string;
  date: string;
  quantity_kg: number;
  grade: string;
  notes: string;
  recorded_by: number;
  recorded_by_name: string;
}

interface Sale {
  id: number;
  cycle: number;
  crop_name: string;
  date: string;
  buyer: string;
  quantity_kg: number;
  price_npr_per_kg: string;
  amount_npr: number;
}

export default function HarvestsPage() {
  const { farm, canEdit } = useFarm();
  const { user } = useAuth();
  const { options } = useCycleOptions(farm.id);
  const [, setV] = useState(0);

  return (
    <>
      <PageHeader title={tr("Harvests and sales")} subtitle={tr("Record each harvest batch and each sale against its crop cycle. This is what the plan vs actual report uses.")} />
      <div className="space-y-6">
        <RecordsSection<Harvest>
          title={tr("Harvests")}
          listPath={`/harvests/?cycle__farm=${farm.id}`}
          apiPath="/harvests/"
          canAdd={options.length > 0}
          canEdit={(h) => canEdit || h.recorded_by === user?.id}
          addLabel={tr("Record harvest")}
          columns={[
            { head: tr("Date"), cell: (h) => day(h.date), className: "num" },
            { head: tr("Crop"), cell: (h) => td(h.crop_name) },
            { head: tr("Quantity"), cell: (h) => kg(h.quantity_kg, 1), className: "num" },
            { head: tr("Grade"), cell: (h) => h.grade || "–" },
            { head: tr("By"), cell: (h) => h.recorded_by_name },
          ]}
          footer={(rows) => <p className="mt-3 text-right text-sm font-medium">{tr("Total {amount}", { amount: kg(rows.reduce((s, r) => s + r.quantity_kg, 0)) })}</p>}
          fields={[
            { name: "cycle", label: tr("Crop cycle"), type: "select", required: true, options },
            { name: "date", label: tr("Date"), type: "date", required: true },
            { name: "quantity_kg", label: tr("Quantity (kg)"), type: "number", required: true },
            { name: "grade", label: tr("Grade"), placeholder: tr("A, B, reject…") },
            { name: "notes", label: tr("Notes") },
          ]}
          newValues={() => ({ date: today(), cycle: options[0]?.value })}
          onChange={() => setV((x) => x + 1)}
        />
        {canEdit && (
          <RecordsSection<Sale>
            title={tr("Sales")}
            listPath={`/sales/?cycle__farm=${farm.id}`}
            apiPath="/sales/"
            canAdd={options.length > 0}
            addLabel={tr("Record sale")}
            columns={[
              { head: tr("Date"), cell: (s) => day(s.date), className: "num" },
              { head: tr("Crop"), cell: (s) => td(s.crop_name) },
              { head: tr("Buyer"), cell: (s) => s.buyer || "–" },
              { head: tr("Quantity"), cell: (s) => kg(s.quantity_kg, 1), className: "num" },
              { head: tr("Price"), cell: (s) => tr("{price}/kg", { price: npr(s.price_npr_per_kg, 2) }), className: "num" },
              { head: tr("Amount"), cell: (s) => npr(s.amount_npr), className: "num text-right" },
            ]}
            footer={(rows) => <p className="mt-3 text-right text-sm font-medium">{tr("Total {amount}", { amount: npr(rows.reduce((s, r) => s + r.amount_npr, 0)) })}</p>}
            fields={[
              { name: "cycle", label: tr("Crop cycle"), type: "select", required: true, options },
              { name: "date", label: tr("Date"), type: "date", required: true },
              { name: "buyer", label: tr("Buyer") },
              { name: "quantity_kg", label: tr("Quantity (kg)"), type: "number", required: true },
              { name: "price_npr_per_kg", label: tr("Price you received (Rs/kg)"), type: "number", required: true, hint: tr("Your farm-gate price, not the Kalimati rate.") },
            ]}
            newValues={() => ({ date: today(), cycle: options[0]?.value })}
          />
        )}
      </div>
    </>
  );
}
