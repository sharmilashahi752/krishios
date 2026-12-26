"use client";
// Orders from buyers: what is promised, what is delivered, and whether the crop will be enough.
import { useState } from "react";

import { RecordForm } from "@/components/RecordForm";
import { RecordsSection } from "@/components/RecordsPage";
import { Alert, Badge, Button, Card, Modal, PageHeader, Table, Td } from "@/components/ui";
import { postOnce } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { day, kg, npr, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";
import type { Crop } from "@/lib/types";
import { useCycleOptions } from "@/lib/useCycles";

interface Order {
  id: number;
  crop: number;
  crop_name: string;
  buyer: string;
  quantity_kg: number;
  price_npr_per_kg: string | null;
  deliver_on: string;
  notes: string;
  closed: boolean;
  delivered_kg: number;
  left_kg: number;
}

interface Stock {
  crop: string;
  promised_kg: number;
  store_kg: number;
  coming_kg: number;
  short_kg: number;
}

const done = (o: Order) => o.left_kg <= 0.05;

function State({ o }: { o: Order }) {
  if (done(o)) return <Badge tone="green">{tr("Delivered")}</Badge>;
  if (o.closed) return <Badge>{tr("Closed")}</Badge>;
  if (o.deliver_on < today()) return <Badge tone="red">{tr("Late")}</Badge>;
  return <Badge tone="amber">{tr("Open")}</Badge>;
}

export default function OrdersPage() {
  const { farm, canEdit } = useFarm();
  const [v, setV] = useState(0);
  const [delivering, setDelivering] = useState<Order | null>(null);
  const { data: crops } = useFetch<Crop[]>("/crops/");
  const { cycles, options } = useCycleOptions(farm.id);
  const { data: stock } = useFetch<Stock[]>(`/farms/${farm.id}/order-stock/?v=${v}`);
  const bump = () => setV((x) => x + 1);
  const from = cycles.filter((c) => c.crop === delivering?.crop);

  return (
    <>
      <PageHeader title={tr("Orders")} subtitle={tr("Write down what buyers ask for, also before the harvest. Each delivery becomes a sale, so you never write it twice.")} />
      <div className="space-y-6">
        {stock?.filter((s) => s.short_kg >= 1).map((s) => (
          <Alert key={s.crop} tone="amber">
            {tr("You promised {promised} of {crop}, but about {short} may be missing.", { promised: kg(s.promised_kg), crop: td(s.crop), short: kg(s.short_kg) })}
          </Alert>
        ))}
        {stock && stock.length > 0 && (
          <Card title={tr("Is there enough?")} icon="harvest">
            <Table head={[tr("Crop"), tr("Promised"), tr("In store"), tr("Still to harvest, by your plan"), tr("Missing")]}>
              {stock.map((s) => (
                <tr key={s.crop}>
                  <Td className="font-medium">{td(s.crop)}</Td>
                  <Td className="num">{kg(s.promised_kg)}</Td>
                  <Td className="num">{kg(s.store_kg)}</Td>
                  <Td className="num">{kg(s.coming_kg)}</Td>
                  <Td className={`num ${s.short_kg >= 1 ? "font-medium text-red-700" : ""}`}>{s.short_kg >= 1 ? kg(s.short_kg) : "–"}</Td>
                </tr>
              ))}
            </Table>
          </Card>
        )}
        <RecordsSection<Order>
          key={v}
          title={tr("Orders")}
          listPath={`/orders/?farm=${farm.id}`}
          apiPath="/orders/"
          canAdd={canEdit && Boolean(crops?.length)}
          addLabel={tr("Add order")}
          onChange={bump}
          columns={[
            { head: tr("Deliver on"), cell: (o) => day(o.deliver_on), className: "num whitespace-nowrap" },
            { head: tr("Buyer"), cell: (o) => <span className="font-medium">{o.buyer}</span> },
            { head: tr("Crop"), cell: (o) => td(o.crop_name) },
            { head: tr("Ordered"), cell: (o) => kg(o.quantity_kg, 1), className: "num" },
            { head: tr("Still to deliver"), cell: (o) => (done(o) ? "–" : kg(o.left_kg, 1)), className: "num" },
            { head: tr("Price"), cell: (o) => (o.price_npr_per_kg ? tr("{price}/kg", { price: npr(o.price_npr_per_kg, 2) }) : tr("On delivery")), className: "num" },
            { head: tr("Status"), cell: (o) => <State o={o} /> },
            {
              head: "",
              cell: (o) =>
                !o.closed && !done(o) && (
                  <Button size="sm" variant="secondary" onClick={() => setDelivering(o)}>
                    {tr("Deliver")}
                  </Button>
                ),
            },
          ]}
          fields={[
            { name: "buyer", label: tr("Buyer"), required: true },
            { name: "crop", label: tr("Crop"), type: "select", required: true, options: crops?.map((c) => ({ value: c.id, label: td(c.name) })) ?? [] },
            { name: "quantity_kg", label: tr("Quantity (kg)"), type: "number", required: true },
            { name: "price_npr_per_kg", label: tr("Agreed price (Rs/kg)"), type: "number", hint: tr("Leave empty if you agree on the price when you deliver.") },
            { name: "deliver_on", label: tr("Deliver on"), type: "date", required: true },
            { name: "notes", label: tr("Notes") },
            { name: "closed", label: tr("Closed: cancelled, or nothing more will be delivered"), type: "checkbox" },
          ]}
          newValues={() => ({ deliver_on: today(), crop: cycles.find((c) => c.status !== "closed")?.crop ?? crops?.[0]?.id, closed: false })}
          fromForm={(x) => ({ ...x, farm: farm.id })}
        />
      </div>
      <Modal open={delivering !== null} onClose={() => setDelivering(null)} title={tr("Deliver to {buyer}", { buyer: delivering?.buyer ?? "" })}>
        {delivering && from.length === 0 && <Alert tone="amber">{tr("There is no crop cycle of {crop} on this farm to deliver from.", { crop: td(delivering.crop_name) })}</Alert>}
        {delivering && from.length > 0 && (
          <RecordForm
            submitLabel={tr("Save delivery")}
            fields={[
              { name: "cycle", label: tr("From this crop cycle"), type: "select", required: true, options: options.filter((o) => from.some((c) => c.id === o.value)) },
              { name: "date", label: tr("Date"), type: "date", required: true },
              { name: "quantity_kg", label: tr("Quantity (kg)"), type: "number", required: true, hint: tr("It can be less than ordered. The rest stays open.") },
              { name: "price_npr_per_kg", label: tr("Price you received (Rs/kg)"), type: "number", required: true },
              { name: "paid_npr", label: tr("Received so far (Rs)"), type: "number", hint: tr("Only if the buyer will pay later (udharo). Leave empty if paid in full.") },
            ]}
            initial={{ cycle: (from.find((c) => c.status !== "closed") ?? from[0]).id, date: today(), quantity_kg: Math.round(delivering.left_kg * 100) / 100, price_npr_per_kg: delivering.price_npr_per_kg ?? "" }}
            onSubmit={(x) => postOnce(`/orders/${delivering.id}/deliver/`, x)}
            onDone={() => (setDelivering(null), bump())}
          />
        )}
      </Modal>
    </>
  );
}
