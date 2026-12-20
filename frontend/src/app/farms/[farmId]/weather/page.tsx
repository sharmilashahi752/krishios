"use client";
import { useState } from "react";

import { RecordForm } from "@/components/RecordForm";
import { Alert, Button, Card, Loading, Modal, PageHeader, Table, Td } from "@/components/ui";
import { WateringCard } from "@/components/Watering";
import { AdviceList, condition, DayStrip, districtName, type FarmWeather } from "@/components/Weather";
import { patch } from "@/lib/api";
import { useDistricts } from "@/lib/districts";
import { useFarm } from "@/lib/farm";
import { dateTime, dayMonth, num, weekday } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { tr } from "@/lib/i18n";

export default function WeatherPage() {
  const { farm, canEdit, reloadFarm } = useFarm();
  const { data: w, error, reload } = useFetch<FarmWeather>(`/farms/${farm.id}/weather/`);
  const [choosing, setChoosing] = useState(false);
  const districts = useDistricts();

  return (
    <>
      <PageHeader
        title={tr("Weather")}
        subtitle={w?.status === "ok" ? tr("Forecast for {place}, {district}. Your own fields can be a little different, above all in the hills.", { place: w.headquarters ?? "", district: districtName(w) }) : undefined}
        actions={canEdit && <Button variant={w?.status === "no_district" ? "primary" : "secondary"} icon="edit" onClick={() => setChoosing(true)}>{w?.status === "no_district" ? tr("Choose district") : tr("Change district")}</Button>}
      />
      {error ? (
        <Alert>{error}</Alert>
      ) : !w ? (
        <Loading />
      ) : w.status === "no_district" ? (
        <Alert tone="amber">
          {farm.district ? tr("“{name}” is not one of the 77 districts.", { name: farm.district }) : tr("This farm has no district yet.")}{" "}
          {canEdit ? tr("Choose your farm's district to see the weather.") : tr("Ask the farm owner or manager to choose it.")}
        </Alert>
      ) : w.status === "unavailable" ? (
        <div className="space-y-3">
          <Alert tone="amber">{tr("The weather service could not be reached. Try again in a few minutes.")}</Alert>
          <Button variant="secondary" icon="refresh" onClick={reload}>{tr("Try again")}</Button>
        </div>
      ) : (
        <div className="space-y-6">
          {w.stale && <Alert tone="amber">{tr("The weather service could not be reached, so this is an older forecast from {time}.", { time: dateTime(w.fetched_at ?? "") })}</Alert>}
          <Card title={tr("What it means for your farm")} icon="sprout">
            {w.advice.length ? <AdviceList advice={w.advice} /> : <p className="text-sm text-stone-600">{tr("No weather warnings for your crops this week.")}</p>}
          </Card>
          <Card title={tr("Next 7 days")} icon="cloudSun">
            <DayStrip days={w.days} />
          </Card>
          {w.irrigation.length > 0 && <WateringCard rows={w.irrigation} />}
          <Card title={tr("Details")} icon="report">
            <Table head={[tr("Day"), tr("Weather"), tr("Temperature"), tr("Rain"), tr("Chance of rain"), tr("Strongest wind")]}>
              {w.days.map((d) => (
                <tr key={d.date}>
                  <Td className="whitespace-nowrap font-medium">{weekday(d.date)} <span className="font-normal text-stone-500">{dayMonth(d.date)}</span></Td>
                  <Td className="whitespace-nowrap">{tr(condition(d.code).label)}</Td>
                  <Td className="num whitespace-nowrap">{num(d.temp_min)} – {num(d.temp_max)} °C</Td>
                  <Td className="num whitespace-nowrap">{tr("{n} mm", { n: num(d.rain_mm, 1) })}</Td>
                  <Td className="num">{d.rain_chance === null ? "–" : `${d.rain_chance}%`}</Td>
                  <Td className="num whitespace-nowrap">{d.wind_kmh === null ? "–" : tr("{n} km/h", { n: num(d.wind_kmh) })}</Td>
                </tr>
              ))}
            </Table>
          </Card>
          <p className="text-xs text-stone-500">
            {tr("Warnings use general limits that a Nepali agronomist has not checked yet. For flood and storm alerts, follow the Department of Hydrology and Meteorology.")}{" "}
            <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className="underline">{tr("Weather data by Open-Meteo.com")}</a> · {dateTime(w.fetched_at ?? "")}
          </p>
        </div>
      )}

      <Modal open={choosing} onClose={() => setChoosing(false)} title={tr("Choose district")}>
        {!districts ? (
          <Loading />
        ) : (
          <RecordForm
            fields={[{ name: "district", label: tr("District"), type: "select", required: true, options: districts }]}
            initial={{ district: w?.district ?? undefined }}
            onSubmit={(v) => patch(`/farms/${farm.id}/`, { district: v.district })}
            onDone={() => {
              setChoosing(false);
              reloadFarm();
              reload();
            }}
          />
        )}
      </Modal>
    </>
  );
}
