"use client";
// One crop season looked back at: planned and actual, what changed the profit, and an AI review of it.
import { useRouter, useSearchParams } from "next/navigation";
import { FirstCycle } from "@/components/NextStep";
import { Suspense, useState } from "react";

import { AiText, type AiWritten } from "@/components/Advisor";
import { ErrorNote } from "@/components/Billing";
import { Alert, Button, Card, cx, Loading, PageHeader, Select, Table, Td } from "@/components/ui";
import { post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { day, kg, npr, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { getLang, td, tr, type Key } from "@/lib/i18n";
import { useCycleOptions } from "@/lib/useCycles";

type Part = "harvest" | "not_sold" | "price" | "cost";
interface Figures {
  crop: string;
  status: string;
  started: string;
  first_harvest: string | null;
  last_harvest: string | null;
  planned: { harvest_kg: number; price_per_kg: number | null; revenue: number; cost: number; profit: number };
  actual: { harvest_kg: number; sold_kg: number; not_sold_kg: number; price_per_kg: number | null; revenue: number; cost: number; profit: number; cost_per_kg_harvested: number | null };
  profit_difference: number | null;
  why_profit_differs: Record<Part, number> | null;
  costs: { what: string; amount: number; percent_of_cost: number }[];
  diseases_on_photos: Record<string, number>;
  missing_records: string[];
}
interface Review extends AiWritten {
  strange_numbers: string[];
  old: boolean;
}

const PARTS: { key: Part; label: Key }[] = [
  { key: "harvest", label: "Harvested more or less than planned" },
  { key: "not_sold", label: "Harvested but not recorded as sold" },
  { key: "price", label: "Better or worse price" },
  { key: "cost", label: "Spent less or more than planned" },
];
const MISSING: Record<string, Key> = {
  harvest: "No harvest is recorded.",
  sales: "No sale is recorded.",
  costs: "No cost is recorded on this crop.",
  labour: "No labour cost is recorded on this crop. Your own family's work is not counted either.",
  plan: "There was no planned harvest, so there is nothing to compare with.",
};
const signed = (v: number) => `${v < 0 ? "−" : "+"}${npr(Math.abs(v))}`;
const tone = (v: number) => cx("num text-right", v < 0 ? "text-red-700" : "text-brand-700");

function Season({ id }: { id: number }) {
  const path = `/cycles/${id}/review/`;
  const { data, error, setData } = useFetch<{ figures: Figures; ai: boolean; review: Review | null }>(`${path}?lang=${getLang()}`);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <Loading />;
  const { figures: f, review } = data;
  const price = (v: number | null) => (v == null ? "–" : npr(v, 1));

  async function write() {
    if (!data) return;
    setBusy(true);
    setFailed(null);
    try {
      setData({ ...data, review: await post<Review>(path, { lang: getLang() }) });
    } catch (e) {
      setFailed(e);
    } finally {
      setBusy(false);
    }
  }

  const rows: [string, string, string][] = [
    [tr("Harvest"), kg(f.planned.harvest_kg), kg(f.actual.harvest_kg)],
    [tr("Sold"), "–", kg(f.actual.sold_kg)],
    [tr("Price for one kg"), price(f.planned.price_per_kg), price(f.actual.price_per_kg)],
    [tr("Sales"), npr(f.planned.revenue), npr(f.actual.revenue)],
    [tr("Costs"), npr(f.planned.cost), npr(f.actual.cost)],
    [tr("Cost of one kg harvested"), "–", price(f.actual.cost_per_kg_harvested)],
    [tr("Profit"), npr(f.planned.profit), npr(f.actual.profit)],
  ];
  return (
    <div className="space-y-6">
      {f.status !== "closed" && <Alert tone="blue">{tr("This season is not closed yet, so the figures can still change.")}</Alert>}
      {f.missing_records.length > 0 && (
        <Alert tone="amber">
          {f.missing_records.map((m) => MISSING[m] && tr(MISSING[m])).join(" ")}
        </Alert>
      )}
      <Card
        title={tr("Review of the season")}
        icon="sparkle"
        actions={
          data.ai &&
          f.actual.harvest_kg > 0 && (
            <Button size="sm" variant={review ? "secondary" : "primary"} icon={review ? "refresh" : "sparkle"} disabled={busy} onClick={write}>
              {busy ? tr("Writing…") : review ? tr("Write again") : tr("Write the review")}
            </Button>
          )
        }
      >
        <div className="space-y-3">
          {failed != null && <ErrorNote error={failed} />}
          {review ? (
            <>
              {review.old && <Alert tone="amber">{tr("Your records changed after this was written. Write it again for the new figures.")}</Alert>}
              {review.strange_numbers.length > 0 && <Alert tone="amber">{tr("Check these numbers, they are not in your records: {numbers}", { numbers: review.strange_numbers.join("; ") })}</Alert>}
              <AiText key={review.created_at} text={review} />
            </>
          ) : (
            <p className="text-sm text-stone-600">
              {!data.ai
                ? tr("The AI service is not set up on this server.")
                : f.actual.harvest_kg > 0
                  ? tr("AI writes what went well, what reduced the profit and what to do next time, from the figures below and the farming guides. It uses one AI question.")
                  : tr("Record the harvest first. Without it there is nothing to review.")}
            </p>
          )}
        </div>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={tr("Planned and actual")} icon="report">
          <Table stack={false} head={["", tr("Planned"), tr("Actual")]}>
            {rows.map(([name, planned, actual], i) => (
              <tr key={name} className={i === rows.length - 1 ? "font-semibold" : ""}>
                <Td>{name}</Td>
                <Td className="num">{planned}</Td>
                <Td className="num">{actual}</Td>
              </tr>
            ))}
          </Table>
          {f.first_harvest && f.last_harvest && (
            <p className="mt-3 text-sm text-stone-600">{tr("Planted on {start}, harvested from {first} to {last}.", { start: day(f.started), first: day(f.first_harvest), last: day(f.last_harvest) })}</p>
          )}
        </Card>
        {f.why_profit_differs && f.profit_difference != null && (
          <Card title={tr("What changed the profit")} icon="analytics">
            <Table stack={false} head={[tr("Reason"), tr("Effect on profit")]}>
              {PARTS.map((p) => (
                <tr key={p.key}>
                  <Td>{tr(p.label)}</Td>
                  <Td className={tone(f.why_profit_differs![p.key])}>{signed(f.why_profit_differs![p.key])}</Td>
                </tr>
              ))}
              <tr className="font-semibold">
                <Td>{tr("Compared with the plan")}</Td>
                <Td className={tone(f.profit_difference)}>{signed(f.profit_difference)}</Td>
              </tr>
            </Table>
            <p className="mt-3 text-xs text-stone-500">{tr("The lines add up to the difference. Harvest and unsold crop are counted at the planned price.")}</p>
          </Card>
        )}
        {f.costs.length > 0 && (
          <Card title={tr("Where the money went")} icon="expenses">
            <Table stack={false} head={[tr("Cost"), tr("Amount"), tr("Share")]}>
              {f.costs.map((c) => (
                <tr key={c.what}>
                  <Td>{td(c.what)}</Td>
                  <Td className="num">{npr(c.amount)}</Td>
                  <Td className="num">{num(c.percent_of_cost)}%</Td>
                </tr>
              ))}
            </Table>
          </Card>
        )}
        {Object.keys(f.diseases_on_photos).length > 0 && (
          <Card title={tr("Diseases seen on photos")} icon="camera">
            <ul className="space-y-1 text-sm">
              {Object.entries(f.diseases_on_photos).map(([name, n]) => (
                <li key={name} className="flex justify-between gap-4">
                  <span>{td(name)}</span>
                  <span className="num">{tr("{n} photos", { n })}</span>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
    </div>
  );
}

function Inner() {
  const { farm } = useFarm();
  const router = useRouter();
  const { cycles, options, ready } = useCycleOptions(farm.id);
  const asked = Number(useSearchParams().get("cycle"));
  const first = cycles.find((c) => c.status === "closed") ?? cycles.find((c) => c.status === "harvesting") ?? cycles[0];
  const id = cycles.some((c) => c.id === asked) ? asked : first?.id;
  return (
    <>
      <PageHeader
        title={tr("Season review")}
        subtitle={tr("Look back at one crop: what you planned, what happened, and why the profit was different.")}
        actions={
          options.length > 0 && (
            <Select aria-label={tr("Crop cycle")} className="w-auto" value={id} onChange={(e) => router.replace(`/farms/${farm.id}/season?cycle=${e.target.value}`)}>
              {options.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
          )
        }
      />
      {id ? <Season key={id} id={id} /> : ready ? <Card><FirstCycle /></Card> : <Loading />}
    </>
  );
}

export default function SeasonPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Inner />
    </Suspense>
  );
}
