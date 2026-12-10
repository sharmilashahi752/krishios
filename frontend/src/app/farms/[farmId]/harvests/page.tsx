"use client";
import { useState } from "react";

import { RecordsSection } from "@/components/RecordsPage";
import { PageHeader } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { npr, num, today } from "@/lib/format";
import { useCycleOptions } from "@/lib/useCycles";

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
      <PageHeader title="Harvests and sales" subtitle="Record each harvest batch and each sale against its crop cycle. This is what the plan vs actual report uses." />
      <div className="space-y-6">
        <RecordsSection<Harvest>
          title="Harvests"
          listPath={`/harvests/?cycle__farm=${farm.id}`}
          apiPath="/harvests/"
          canAdd={options.length > 0}
          canEdit={(h) => canEdit || h.recorded_by === user?.id}
          addLabel="Record harvest"
          columns={[
            { head: "Date", cell: (h) => h.date, className: "num" },
            { head: "Crop", cell: (h) => h.crop_name },
            { head: "Quantity", cell: (h) => `${num(h.quantity_kg, 1)} kg`, className: "num" },
            { head: "Grade", cell: (h) => h.grade || "–" },
            { head: "By", cell: (h) => h.recorded_by_name },
          ]}
          footer={(rows) => <p className="mt-3 text-right text-sm font-medium">Total {num(rows.reduce((s, r) => s + r.quantity_kg, 0))} kg</p>}
          fields={[
            { name: "cycle", label: "Crop cycle", type: "select", required: true, options },
            { name: "date", label: "Date", type: "date", required: true },
            { name: "quantity_kg", label: "Quantity (kg)", type: "number", required: true },
            { name: "grade", label: "Grade", placeholder: "A, B, reject…" },
            { name: "notes", label: "Notes" },
          ]}
          newValues={() => ({ date: today(), cycle: options[0]?.value })}
          onChange={() => setV((x) => x + 1)}
        />
        {canEdit && (
          <RecordsSection<Sale>
            title="Sales"
            listPath={`/sales/?cycle__farm=${farm.id}`}
            apiPath="/sales/"
            canAdd={options.length > 0}
            addLabel="Record sale"
            columns={[
              { head: "Date", cell: (s) => s.date, className: "num" },
              { head: "Crop", cell: (s) => s.crop_name },
              { head: "Buyer", cell: (s) => s.buyer || "–" },
              { head: "Quantity", cell: (s) => `${num(s.quantity_kg, 1)} kg`, className: "num" },
              { head: "Price", cell: (s) => `${npr(s.price_npr_per_kg, 2)}/kg`, className: "num" },
              { head: "Amount", cell: (s) => npr(s.amount_npr), className: "num text-right" },
            ]}
            footer={(rows) => <p className="mt-3 text-right text-sm font-medium">Total {npr(rows.reduce((s, r) => s + r.amount_npr, 0))}</p>}
            fields={[
              { name: "cycle", label: "Crop cycle", type: "select", required: true, options },
              { name: "date", label: "Date", type: "date", required: true },
              { name: "buyer", label: "Buyer" },
              { name: "quantity_kg", label: "Quantity (kg)", type: "number", required: true },
              { name: "price_npr_per_kg", label: "Price you received (Rs/kg)", type: "number", required: true, hint: "Your farm-gate price, not the Kalimati rate." },
            ]}
            newValues={() => ({ date: today(), cycle: options[0]?.value })}
          />
        )}
      </div>
    </>
  );
}
