"use client";
// Forecast strip and farm warnings, shared by the dashboard and the Weather page.
import { Icon, type IconName } from "./Icon";
import { Alert, Card, cx, Loading, TextLink } from "./ui";
import { useFarm } from "@/lib/farm";
import { dayMonth, num, weekday } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { getLang, td, tr, type Key } from "@/lib/i18n";

export interface WeatherDay {
  date: string;
  code: number | null;
  temp_max: number;
  temp_min: number;
  rain_mm: number;
  rain_chance: number | null;
  wind_kmh: number | null;
  humid_hours: number;
}

export interface WaterNeed {
  cycle: number;
  crop: string;
  field: string | null;
  area_ha: number;
  days: number;
  /** null: no water figures for this crop. In the nursery there are no amounts yet. */
  stage: null | "nursery" | "initial" | "development" | "mid" | "late";
  use_mm?: number;
  rain_mm?: number;
  net_mm?: number;
  net_m3?: number;
}

type Level = "red" | "amber" | "blue" | "green";
export type Advice = { level: Level; dates: string[] } & (
  | { code: "heavy_rain"; mm: number }
  | { code: "cold_night" | "heat"; temp: number; crops: string[] }
  | { code: "late_blight"; crops: string[] }
  | { code: "task_in_rain"; task: string; mm: number }
  | { code: "dry_week"; mm: number; days: number }
  | { code: "dry_calm_days" }
);

export interface FarmWeather {
  status: "ok" | "no_district" | "unavailable";
  district: string | null;
  district_ne?: string;
  headquarters?: string;
  days: WeatherDay[];
  fetched_at?: string;
  stale?: boolean;
  advice: Advice[];
  irrigation: WaterNeed[];
}

export const districtName = (w: FarmWeather) => (getLang() === "ne" ? w.district_ne : w.district) ?? "";

/** WMO weather codes, grouped the way a farmer would say them. */
export function condition(code: number | null): { icon: IconName; label: Key } {
  if (code === null) return { icon: "cloud", label: "No data" };
  if (code <= 1) return { icon: "sun", label: "Clear sky" };
  if (code === 2) return { icon: "cloudSun", label: "Partly cloudy" };
  if (code === 3) return { icon: "cloud", label: "Cloudy" };
  if (code <= 48) return { icon: "fog", label: "Fog" };
  if (code >= 95) return { icon: "storm", label: "Thunderstorm" };
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return { icon: "snow", label: "Snow" };
  return { icon: "rain", label: "Rain" };
}

const DAY_MS = 86400000;

/** "21 Dec, 23 Dec – 25 Dec": three or more days in a row become a range. */
function dayList(dates: string[]) {
  const runs: string[][] = [];
  for (const d of dates) {
    const run = runs[runs.length - 1];
    if (run && Date.parse(d) - Date.parse(run[run.length - 1]) === DAY_MS) run.push(d);
    else runs.push([d]);
  }
  return runs.flatMap((r) => (r.length > 2 ? [`${dayMonth(r[0])} – ${dayMonth(r[r.length - 1])}`] : r.map(dayMonth))).join(", ");
}

function adviceText(a: Advice) {
  const days = dayList(a.dates);
  const crops = "crops" in a ? a.crops.map((c) => td(c)).join(", ") : "";
  switch (a.code) {
    case "heavy_rain":
      return tr("Heavy rain expected: {days} (up to {mm} mm in a day). Clear the drainage channels and harvest what is ready.", { days, mm: num(a.mm) });
    case "cold_night":
      return tr("Cold nights: {days} (down to {temp} °C). Frost can damage {crops}. Cover young plants in the evening.", { days, crops, temp: num(a.temp) });
    case "late_blight":
      return tr("Mild, very humid weather: {days}. Late blight can spread in {crops}. Check both sides of the leaves.", { days, crops });
    case "task_in_rain":
      return tr("“{task}” is due on {days}, when {mm} mm of rain is expected. Consider another day.", { task: td(a.task), days, mm: num(a.mm) });
    case "heat":
      return tr("Very hot days: {days} (up to {temp} °C). {crops} can drop flowers. Water early in the morning.", { days, crops, temp: num(a.temp) });
    case "dry_week":
      return tr("Little or no rain in the next {n} days ({mm} mm in all). Plan your irrigation.", { mm: num(a.mm, 1), n: a.days });
    case "dry_calm_days":
      return tr("Dry days with light wind: {days}. Better for harvesting, or for spraying if you need to. Follow the product label.", { days });
  }
}

export function AdviceList({ advice }: { advice: Advice[] }) {
  return (
    <div className="space-y-2">
      {advice.map((a, i) => (
        <Alert key={i} tone={a.level}>{adviceText(a)}</Alert>
      ))}
    </div>
  );
}

export function DayStrip({ days }: { days: WeatherDay[] }) {
  return (
    <div className="-mx-5 overflow-x-auto px-5">
      <ul className="grid min-w-[38rem] grid-cols-7 gap-2">
        {days.map((d, i) => {
          const c = condition(d.code);
          return (
            <li key={d.date} className={cx("rounded-xl border px-2 py-3 text-center", i === 0 ? "border-brand-100 bg-brand-50" : "border-line")}>
              <div className="text-[0.8125rem] font-medium">{weekday(d.date)}</div>
              <div className="text-xs text-stone-500">{dayMonth(d.date)}</div>
              <Icon name={c.icon} className="mx-auto my-2 h-6 w-6 text-brand-600" />
              <div className="text-xs text-stone-600">{tr(c.label)}</div>
              <div className="num mt-1 text-sm font-semibold">
                {num(d.temp_max)}° <span className="font-normal text-stone-500">{num(d.temp_min)}°</span>
              </div>
              <div className={cx("num mt-1 text-xs", d.rain_mm >= 1 ? "font-medium text-sky-700" : "text-stone-500")}>{tr("{n} mm", { n: num(d.rain_mm, 1) })}</div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Dashboard card: the week and the urgent warnings only. Loads on its own so a slow forecast never holds up the page. */
export function WeatherCard() {
  const { farm } = useFarm();
  const { data: w, error } = useFetch<FarmWeather>(`/farms/${farm.id}/weather/`);
  const urgent = w?.advice.filter((a) => a.level === "red" || a.level === "amber").slice(0, 3) ?? [];
  return (
    <Card
      title={w?.district ? tr("Weather in {district}", { district: districtName(w) }) : tr("Weather")}
      icon="cloudSun"
      className="mt-4"
      actions={<TextLink href={`/farms/${farm.id}/weather`}>{tr("Full forecast")}</TextLink>}
    >
      {error ? (
        <Alert>{error}</Alert>
      ) : !w ? (
        <Loading />
      ) : w.status === "no_district" ? (
        <p className="text-sm text-stone-600">{tr("Choose your farm's district to see the weather.")}</p>
      ) : w.status === "unavailable" ? (
        <p className="text-sm text-stone-600">{tr("The weather service could not be reached. Try again in a few minutes.")}</p>
      ) : (
        <div className="space-y-3">
          <DayStrip days={w.days} />
          {urgent.length > 0 && <AdviceList advice={urgent} />}
        </div>
      )}
    </Card>
  );
}
