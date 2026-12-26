"use client";
import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { axis, C, grid, tooltip } from "@/components/charts";
import { Change, type FarmMarket } from "@/components/Market";
import { RecordsSection } from "@/components/RecordsPage";
import { PriceSeasonsCard } from "@/components/PriceSeasons";
import { Alert, Badge, Card, Loading, PageHeader, Segmented, Table, Td } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { dayMonth, npr, shortDate } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

interface PriceAlert {
  id: number;
  crop: number;
  crop_name: string;
  below: boolean;
  price_npr_per_kg: string;
}

export default function MarketPage() {
  const { farm, canEdit } = useFarm();
  const { data, error } = useFetch<FarmMarket>(`/farms/${farm.id}/market/`);
  const [picked, setPicked] = useState<string | null>(null);

  const priced = data?.crops.filter((r) => r.price) ?? [];
  const shown = priced.find((r) => String(r.crop) === picked) ?? priced[0];
  const low = priced.filter((r) => r.break_even && r.price!.avg < r.break_even);

  return (
    <>
      <PageHeader
        title={tr("Market prices")}
        subtitle={tr("Daily wholesale prices at Kalimati market in Kathmandu. Buyers at your farm usually pay less, because transport and commission come out of this price.")}
      />
      {error ? (
        <Alert>{error}</Alert>
      ) : !data ? (
        <Loading />
      ) : (
        <div className="space-y-6">
          {!data.reachable && (
            <Alert tone="amber">{priced.length ? tr("Kalimati market could not be reached. These are the last saved prices.") : tr("Kalimati market could not be reached and no prices are saved yet. Try again in a few minutes.")}</Alert>
          )}
          {low.map((r) => (
            <Alert key={r.crop} tone="red">
              {tr("{crop} sells for {price} per kg at Kalimati, below the {cost} per kg your plan needs to cover its cost.", { crop: td(r.name), price: npr(r.price!.avg, 1), cost: npr(r.break_even, 1) })}
            </Alert>
          ))}
          <Card title={tr("Price per kg")} icon="wallet">
            <Table head={[tr("Crop"), tr("Kalimati average"), tr("Change"), tr("Price date"), ...(canEdit ? [tr("Your break-even"), tr("Your last sale")] : [])]}>
              {data.crops.map((r) => (
                <tr key={r.crop}>
                  <Td className="whitespace-nowrap font-medium">
                    {td(r.name)} {r.growing && <Badge tone="green">{tr("you grow this")}</Badge>}
                  </Td>
                  <Td className="num font-semibold">{npr(r.price?.avg, 1)}</Td>
                  <Td>{r.price ? <Change price={r.price} /> : "–"}</Td>
                  <Td className="num whitespace-nowrap">{r.price ? dayMonth(r.price.date) : tr("no price")}</Td>
                  {canEdit && (
                    <>
                      <Td className="num">{npr(r.break_even, 1)}</Td>
                      <Td className="num whitespace-nowrap">
                        {r.last_sale ? <>{npr(r.last_sale.price, 1)} <span className="text-xs text-stone-500">{shortDate(r.last_sale.date)}</span></> : "–"}
                      </Td>
                    </>
                  )}
                </tr>
              ))}
            </Table>
            <p className="mt-3 text-xs text-stone-500">{tr("The average covers the varieties on sale that day. Imports from India are left out when Nepali produce is on sale.")}</p>
          </Card>

          {shown?.price && (
            <Card title={tr("By variety")} icon="crop">
              <div className="mb-4 overflow-x-auto">
                <Segmented value={String(shown.crop)} onChange={setPicked} options={priced.map((r) => ({ value: String(r.crop), label: td(r.name) }))} />
              </div>
              <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
                <div className="min-w-0 px-5">
                  <Table head={[tr("Variety"), tr("Lowest"), tr("Highest"), tr("Average")]}>
                    {shown.price.varieties.map((v) => (
                      <tr key={v.name}>
                        <Td className="font-medium">
                          {td(v.name)} {v.imported && <Badge>{tr("imported")}</Badge>}
                        </Td>
                        <Td className="num whitespace-nowrap">{npr(v.min, 1)}</Td>
                        <Td className="num whitespace-nowrap">{npr(v.max, 1)}</Td>
                        <Td className="num whitespace-nowrap font-semibold">{npr(v.avg, 1)}</Td>
                      </tr>
                    ))}
                  </Table>
                </div>
                {shown.price.history.length > 1 ? (
                  <div className="h-64 min-w-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={shown.price.history} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                        <CartesianGrid {...grid} />
                        <XAxis dataKey="date" {...axis} tickFormatter={dayMonth} minTickGap={24} />
                        <YAxis {...axis} width={40} domain={["auto", "auto"]} />
                        <Tooltip {...tooltip} formatter={(v: unknown) => [npr(Number(v), 1), tr("Kalimati average")]} labelFormatter={(d) => dayMonth(String(d))} />
                        <Line dataKey="avg" stroke={C.brand} strokeWidth={2} dot={{ r: 3 }} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="self-center text-sm text-stone-600">{tr("The price chart appears after prices from two days are saved. A day is saved when someone opens this page or the dashboard.")}</p>
                )}
              </div>
            </Card>
          )}
          {canEdit && (
            <div>
            <RecordsSection<PriceAlert>
              title={tr("Price alerts")}
              listPath={`/price-alerts/?farm=${farm.id}`}
              apiPath="/price-alerts/"
              canAdd
              addLabel={tr("Add price alert")}
              columns={[
                { head: tr("Crop"), cell: (a) => td(a.crop_name), className: "font-medium" },
                { head: tr("Tell me when"), cell: (a) => (a.below ? tr("it falls to {price}/kg", { price: npr(a.price_npr_per_kg, 1) }) : tr("it rises to {price}/kg", { price: npr(a.price_npr_per_kg, 1) })), className: "num" },
              ]}
              fields={[
                { name: "crop", label: tr("Crop"), type: "select", required: true, options: data.crops.map((r) => ({ value: r.crop, label: r.price ? `${td(r.name)} (${tr("now {price}/kg", { price: npr(r.price.avg, 1) })})` : td(r.name) })) },
                { name: "below", label: tr("Tell me when"), type: "select", required: true, options: [{ value: "false", label: tr("the price rises to") }, { value: "true", label: tr("the price falls to") }] },
                { name: "price_npr_per_kg", label: tr("Price in Rs per kg"), type: "number", required: true },
              ]}
              newValues={() => ({ crop: data.crops[0]?.crop, below: "false" })}
              toForm={(a) => ({ ...a, below: String(a.below) })}
              fromForm={(v) => ({ ...v, farm: farm.id, below: v.below === "true" })}
            />
            <p className="mt-2 text-xs text-stone-500">{tr("Choose a crop and a price. KrishiOS tells you when the Kalimati average reaches it.")}</p>
            </div>
          )}
          <PriceSeasonsCard />
          <p className="text-xs text-stone-500">
            {tr("Source:")}{" "}
            <a href="https://kalimatimarket.gov.np/price" target="_blank" rel="noreferrer" className="underline">
              {tr("Kalimati Fruits and Vegetable Market Development Board")}
            </a>
          </p>
        </div>
      )}
    </>
  );
}
