"use client";
import { useState } from "react";

import { FirstCycle } from "@/components/NextStep";
import { RecordsSection } from "@/components/RecordsPage";
import { Owed } from "@/components/Owed";
import { ImportRecords } from "@/components/ImportRecords";
import { HarvestForecast } from "@/components/HarvestForecast";
import { BuyerPageModal } from "@/components/BuyerPage";
import { Alert, Button, PageHeader } from "@/components/ui";
import { downloadCsv } from "@/lib/csv";
import { useAuth } from "@/lib/auth";
import { useFarm } from "@/lib/farm";
import { day, kg, npr, num, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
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
  public_token: string | null;
}

interface Wait {
  cycle: number;
  crop: string;
  item: string;
  used: string;
  until: string;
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
  paid_npr: string | null;
  due_npr: number;
}

export default function HarvestsPage() {
  const { farm, canEdit } = useFarm();
  const { user } = useAuth();
  const { options, cycles, ready } = useCycleOptions(farm.id);
  const [v, setV] = useState(0);
  const [sold, setSold] = useState(0);
  const [picked, setPicked] = useState(0);
  const [shown, setShown] = useState<number | null>(null);
  const { data: waits } = useFetch<Wait[]>(`/farms/${farm.id}/waiting-days/`);

  return (
    <>
      <PageHeader title={tr("Harvests and sales")} subtitle={tr("Record each harvest batch and each sale against its crop cycle. This is what the plan vs actual report uses.")} />
      <div className="space-y-6">
        {waits?.map((w) => (
          <Alert key={w.cycle} tone="amber">
            {tr("Do not pick the {crop} before {date}: {item} was used on {used}.", { crop: td(w.crop), date: day(w.until), item: w.item, used: day(w.used) })}
          </Alert>
        ))}
        <HarvestForecast key={`forecast${picked}`} farm={farm.id} />
        <RecordsSection<Harvest>
          onChange={() => setPicked((x) => x + 1)}
          key={`harvests${v}`}
          title={tr("Harvests")}
          actions={canEdit && options.length > 0 && <ImportRecords kind="harvests" farm={farm.id} cycles={cycles} onSaved={() => (setV((x) => x + 1), setPicked((x) => x + 1))} />}
          listPath={`/harvests/?cycle__farm=${farm.id}`}
          apiPath="/harvests/"
          canAdd={options.length > 0}
          first={ready && <FirstCycle />}
          canEdit={(h) => canEdit || h.recorded_by === user?.id}
          addLabel={tr("Record harvest")}
          columns={[
            { head: tr("Date"), cell: (h) => day(h.date), className: "num whitespace-nowrap" },
            { head: tr("Crop"), cell: (h) => td(h.crop_name) },
            { head: tr("Quantity"), cell: (h) => kg(h.quantity_kg, 1), className: "num" },
            { head: tr("Grade"), cell: (h) => h.grade || "–" },
            { head: tr("By"), cell: (h) => h.recorded_by_name },
            ...(canEdit
              ? [{ head: tr("Buyers"), cell: (h: Harvest) => <Button size="sm" variant="ghost" onClick={() => setShown(h.id)}>{h.public_token ? tr("QR code") : tr("Make a page")}</Button> }]
              : []),
          ]}
          footer={(rows) => <p className="mt-3 text-right text-sm font-medium">{tr("Total {amount}", { amount: kg(rows.reduce((s, r) => s + r.quantity_kg, 0)) })}</p>}
          fields={[
            { name: "cycle", label: tr("Crop cycle"), type: "select", required: true, options },
            { name: "date", label: tr("Date"), type: "date", required: true },
            { name: "quantity_kg", label: tr("Quantity (kg)"), type: "number", required: true },
            { name: "grade", label: tr("Grade"), placeholder: tr("A, B, reject…") },
            { name: "notes", label: tr("Notes") },
          ]}
          waitLabel={(v) => `${tr("Harvests")}, ${day(String(v.date))}: ${options.find((o) => o.value === v.cycle)?.label ?? ""}, ${kg(Number(v.quantity_kg), 1)}`}
          newValues={() => ({ date: today(), cycle: options[0]?.value })}
        />
        {canEdit && (
          <RecordsSection<Sale>
            key={`sales${sold}`}
            title={tr("Sales")}
            actions={options.length > 0 && <ImportRecords kind="sales" farm={farm.id} cycles={cycles} onSaved={() => setSold((x) => x + 1)} />}
            listPath={`/sales/?cycle__farm=${farm.id}`}
            apiPath="/sales/"
            canAdd={options.length > 0}
            first={ready && <FirstCycle />}
            addLabel={tr("Record sale")}
            columns={[
              { head: tr("Date"), cell: (s) => day(s.date), className: "num whitespace-nowrap" },
              { head: tr("Crop"), cell: (s) => td(s.crop_name) },
              { head: tr("Buyer"), cell: (s) => s.buyer || "–" },
              { head: tr("Quantity"), cell: (s) => kg(s.quantity_kg, 1), className: "num" },
              { head: tr("Price"), cell: (s) => tr("{price}/kg", { price: npr(s.price_npr_per_kg, 2) }), className: "num" },
              { head: tr("Amount"), cell: (s) => npr(s.amount_npr), className: "num text-right" },
              { head: tr("Payment"), cell: (s) => <Owed due={s.due_npr} />, className: "whitespace-nowrap" },
            ]}
            footer={(rows) => {
              const due = rows.reduce((s, r) => s + r.due_npr, 0);
              return (
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm">
                  <Button
                    size="sm"
                    variant="ghost"
                    icon="report"
                    onClick={() =>
                      downloadCsv(`${farm.name}-sales.csv`, ["Date", "Crop", "Buyer", "Quantity (kg)", "Price (Rs/kg)", "Amount (Rs)", "Received (Rs)", "Still owed (Rs)"],
                        rows.map((r) => [r.date, r.crop_name, r.buyer, r.quantity_kg, r.price_npr_per_kg, r.amount_npr.toFixed(2), r.paid_npr ?? r.amount_npr.toFixed(2), r.due_npr.toFixed(2)]))
                    }
                  >
                    {tr("Download CSV")}
                  </Button>
                  <p className="font-medium">
                    {tr("Total {amount}", { amount: npr(rows.reduce((s, r) => s + r.amount_npr, 0)) })}
                    {due > 0.005 && <span className="ml-2 text-amber-700">{tr("{amount} not received yet", { amount: npr(due) })}</span>}
                  </p>
                </div>
              );
            }}
            fields={[
              { name: "cycle", label: tr("Crop cycle"), type: "select", required: true, options },
              { name: "date", label: tr("Date"), type: "date", required: true },
              { name: "buyer", label: tr("Buyer") },
              { name: "quantity_kg", label: tr("Quantity (kg)"), type: "number", required: true },
              { name: "price_npr_per_kg", label: tr("Price you received (Rs/kg)"), type: "number", required: true, hint: tr("Your farm-gate price, not the Kalimati rate.") },
              { name: "paid_npr", label: tr("Received so far (Rs)"), type: "number", hint: tr("Only if the buyer will pay later (udharo). Leave empty if paid in full.") },
            ]}
            waitLabel={(v) => `${tr("Sales")}, ${day(String(v.date))}: ${options.find((o) => o.value === v.cycle)?.label ?? ""}, ${kg(Number(v.quantity_kg), 1)}, ${npr(Number(v.quantity_kg) * Number(v.price_npr_per_kg))}`}
            newValues={() => ({ date: today(), cycle: options[0]?.value })}
          />
        )}
      </div>
      {shown !== null && <BuyerPageModal harvest={shown} onClose={() => (setShown(null), setV((x) => x + 1))} />}
    </>
  );
}
