"use client";
// How much each growing crop may still give (backend/diary/forecast.py).
import { Alert, Card, Table, Td } from "@/components/ui";
import { kg } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

interface Row {
  cycle: number;
  crop: string;
  field: string;
  picked_kg: number;
  planned_kg: number;
  forecast_kg: number;
  still_kg: number;
  low_kg: number | null;
  high_kg: number | null;
  seasons: number;
  late: boolean;
}

export function HarvestForecast({ farm }: { farm: number }) {
  const { data: rows } = useFetch<Row[]>(`/farms/${farm}/forecast/`);
  if (!rows?.length) return null;
  return (
    <Card title={tr("What may still come")} icon="sprout">
      <div className="space-y-3">
        {rows.filter((r) => r.late).map((r) => (
          <Alert key={r.cycle} tone="amber">
            {tr("{crop}: in your past seasons picking had started by this day. Look at the crop, or record what was picked.", { crop: td(r.crop) })}
          </Alert>
        ))}
        <Table head={[tr("Crop"), tr("Picked so far"), tr("May still come"), tr("Whole season"), tr("Plan"), tr("Based on")]}>
          {rows.map((r) => (
            <tr key={r.cycle}>
              <Td>
                {td(r.crop)}
                {r.field && <span className="text-stone-500"> · {r.field}</span>}
              </Td>
              <Td className="num">{kg(r.picked_kg)}</Td>
              <Td className="num font-medium">{kg(r.still_kg)}</Td>
              <Td className="num">
                {kg(r.forecast_kg)}
                {r.low_kg !== null && r.high_kg !== null && <span className="block text-xs text-stone-500">{tr("{low} to {high}", { low: kg(r.low_kg), high: kg(r.high_kg) })}</span>}
              </Td>
              <Td className="num">{kg(r.planned_kg)}</Td>
              <Td>{r.seasons ? tr("Your own finished seasons: {n}", { n: r.seasons }) : tr("Only the plan")}</Td>
            </tr>
          ))}
        </Table>
        <p className="text-xs text-stone-500">{tr("An estimate, not a promise. It adds what your past seasons gave after this day of the crop to what you have picked. It does not know this season's weather or disease. The range appears after two finished seasons of a crop.")}</p>
      </div>
    </Card>
  );
}
