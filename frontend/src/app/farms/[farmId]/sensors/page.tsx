"use client";
// Soil moisture sensors: the newest reading of each, the last week, and what the farmer set as dry, wet and too dry.
import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { axis, C, grid, tooltip } from "@/components/charts";
import { FirstField } from "@/components/NextStep";
import { RecordForm, type FieldSpec } from "@/components/RecordForm";
import { Alert, Button, Card, Loading, Modal, PageHeader, Status } from "@/components/ui";
import { API_URL, del, orAlert, patch, post, postOnce } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { dateTime, num } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import { sketch } from "@/lib/sensorSketch";
import type { Field } from "@/lib/types";

interface Sensor {
  id: number;
  field: number;
  field_name: string;
  name: string;
  dry_raw: number | null;
  wet_raw: number | null;
  water_below_pct: number | null;
  last_raw: number | null;
  last_pct: number | null;
  last_temperature_c: number | null;
  last_at: string | null;
}

const DAY_MS = 24 * 3600 * 1000;

function SensorCard({ s, canEdit, now, onChange, onEdit, onConnect }: { s: Sensor; canEdit: boolean; now: number; onChange: () => void; onEdit: () => void; onConnect: () => void }) {
  const { data: points } = useFetch<{ at: string; moisture_pct: number | null }[]>(s.last_at ? `/sensors/${s.id}/readings/?t=${s.last_at}` : null);
  const old = s.last_at !== null && now - new Date(s.last_at).getTime() >= DAY_MS;
  const setUp = s.dry_raw !== null && s.wet_raw !== null;
  const dry = !old && s.last_pct !== null && s.water_below_pct !== null && s.last_pct < s.water_below_pct;
  const mark = (part: Partial<Sensor>) => orAlert(async () => {
    await patch(`/sensors/${s.id}/`, part);
    onChange();
  });

  return (
    <Card title={`${s.name} · ${s.field_name}`} icon="sprout">
      {s.last_at === null ? (
        <p className="text-sm text-stone-600">{tr("Nothing received yet. Connect the board with its key, and the first reading shows here.")}</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <span className="num text-3xl font-semibold">{s.last_pct === null ? "–" : `${num(s.last_pct)}%`}</span>
            {old ? (
              <Status tone="stone">{tr("No reading for a day")}</Status>
            ) : dry ? (
              <Status tone="amber">{tr("Too dry: water this field")}</Status>
            ) : s.last_pct !== null && s.water_below_pct !== null ? (
              <Status tone="green">{tr("Moist enough")}</Status>
            ) : null}
            {s.last_temperature_c !== null && <span className="num text-sm text-stone-600">{num(s.last_temperature_c, 1)} °C</span>}
          </div>
          <p className="mt-1 text-xs text-stone-500">{tr("Last reading {date}", { date: dateTime(s.last_at) })}</p>
          {s.last_pct !== null && s.water_below_pct === null && <p className="mt-3 text-sm text-stone-600">{tr("Press Edit and choose below which percentage you water. Then KrishiOS tells you when the field is too dry.")}</p>}
        </>
      )}
      {canEdit && s.last_raw !== null && !(setUp && s.last_pct !== null) && (
        <div className="mt-3">
          <Alert tone="blue">
            {tr("Every sensor counts differently. Teach KrishiOS yours: put it in dry soil, wait for a reading and press “Dry now”. Then water around it, wait for a reading and press “Wet now”. The EN button on the board sends a reading at once.")}
          </Alert>
        </div>
      )}
      {points && points.filter((p) => p.moisture_pct !== null).length > 1 && (
        <div className="mt-4 h-44 min-w-0">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid {...grid} />
              <XAxis dataKey="at" {...axis} fontSize={11} minTickGap={50} tickFormatter={(v: string) => dateTime(v).split(",")[0]} />
              <YAxis {...axis} width={40} domain={[0, 100]} tickFormatter={(v: number) => `${v}%`} />
              {s.water_below_pct !== null && <ReferenceLine y={s.water_below_pct} stroke={C.amber} strokeDasharray="4 4" />}
              <Tooltip {...tooltip} labelFormatter={(v) => dateTime(String(v))} formatter={(v: unknown) => [`${num(Number(v))}%`, tr("Soil moisture")]} />
              <Line dataKey="moisture_pct" stroke={C.brand} strokeWidth={2} dot={false} connectNulls />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      {canEdit && (
        <div className="mt-4 flex flex-wrap gap-2">
          {s.last_raw !== null && !old && (
            <>
              <Button size="sm" variant="secondary" onClick={() => (s.dry_raw === null || confirm(tr("Replace what you taught as dry soil?"))) && mark({ dry_raw: s.last_raw })}>
                {tr("Dry now")}
              </Button>
              <Button size="sm" variant="secondary" onClick={() => (s.wet_raw === null || confirm(tr("Replace what you taught as wet soil?"))) && mark({ wet_raw: s.last_raw })}>
                {tr("Wet now")}
              </Button>
            </>
          )}
          <Button size="sm" variant="secondary" onClick={onConnect}>
            {tr("Connect the board")}
          </Button>
          <Button size="sm" variant="ghost" onClick={onEdit}>
            {tr("Edit")}
          </Button>
        </div>
      )}
    </Card>
  );
}

function Connect({ s, onClose }: { s: Sensor; onClose: () => void }) {
  const [key, setKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const url = `${API_URL}/sensor-reading/`;
  const program = sketch(url, key ?? "");
  return (
    <Modal open onClose={onClose} title={tr("Connect {name}", { name: s.name })}>
      {!key ? (
        <div className="space-y-4 text-sm">
          <p>{tr("The board sends its readings with a secret key. KrishiOS shows the key once, inside a ready program for an ESP32 board.")}</p>
          {s.last_at && <Alert tone="amber">{tr("This sensor already sends readings. With a new key the old one stops working at once.")}</Alert>}
          <Button onClick={() => orAlert(async () => setKey((await post<{ key: string }>(`/sensors/${s.id}/key/`, {})).key))}>{tr("Make a key")}</Button>
        </div>
      ) : (
        <div className="space-y-4 text-sm">
          <Alert tone="amber">{tr("Copy this now: the key is not shown again. Anyone who has it can send readings for this sensor.")}</Alert>
          <ol className="list-decimal space-y-1 pl-5">
            <li>{tr("Open the Arduino program on a computer and paste the text below.")}</li>
            <li>{tr("Write the name and password of your WiFi in it.")}</li>
            <li>{tr("Send it to the ESP32 board. The first reading shows here within a minute.")}</li>
          </ol>
          {/localhost|127\.0\.0\.1/.test(url) && <Alert tone="blue">{tr("This KrishiOS runs on one computer only. A board in the field can reach it once it is online.")}</Alert>}
          <pre className="max-h-72 overflow-auto rounded-xl border border-line bg-stone-50 p-3 text-xs" tabIndex={0} aria-label={tr("Program for the board")}>
            {program}
          </pre>
          <Button
            icon="check"
            onClick={() =>
              orAlert(async () => {
                await navigator.clipboard.writeText(program);
                setCopied(true);
              })
            }
          >
            {copied ? tr("Copied") : tr("Copy the program")}
          </Button>
          <p className="text-xs text-stone-500">{tr("Another device can send too: POST {url} with the header X-Sensor-Key and {body}. This program has not been tried on a real board yet.", { url, body: '{"raw": 2310} / {"moisture_pct": 41.5}' })}</p>
        </div>
      )}
    </Modal>
  );
}

export default function SensorsPage() {
  const { farm, canEdit } = useFarm();
  const { data: sensors, error, reload } = useFetch<Sensor[]>(`/sensors/?field__farm=${farm.id}`);
  const { data: fields } = useFetch<Field[]>(`/fields/?farm=${farm.id}`);
  const [editing, setEditing] = useState<Sensor | "new" | null>(null);
  const [connecting, setConnecting] = useState<Sensor | null>(null);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => {
      setNow(Date.now());
      void reload();
    }, 60_000);
    return () => clearInterval(t);
  }, [reload]);

  const form: FieldSpec[] = [
    { name: "name", label: tr("Name"), required: true, placeholder: tr("Middle of the field") },
    { name: "field", label: tr("Field"), type: "select", required: true, options: fields?.map((f) => ({ value: f.id, label: f.name })) ?? [] },
    { name: "water_below_pct", label: tr("Water below (%)"), type: "number", hint: tr("Your own limit: 0% is your dry soil, 100% is just watered. Look at the plants for a week, then choose. Leave empty for no warnings.") },
  ];

  return (
    <>
      <PageHeader
        title={tr("Soil sensors")}
        subtitle={tr("Small boards in the field measure how moist the soil is. KrishiOS shows it here and tells you when a field needs water.")}
        actions={canEdit && !!fields?.length && <Button icon="plus" onClick={() => setEditing("new")}>{tr("Add sensor")}</Button>}
      />
      {error ? (
        <Alert>{error}</Alert>
      ) : !sensors ? (
        <Loading />
      ) : fields?.length === 0 ? (
        <FirstField text={tr("A sensor belongs to a field. Add your fields first.")} />
      ) : sensors.length === 0 ? (
        <Card title={tr("How to start")} icon="sprout">
          <p className="text-sm text-stone-600">{tr("No sensors yet. You need a soil moisture sensor and a board with WiFi, such as an ESP32.")}</p>
          <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm">
            <li>{tr("Connect the sensor to the ESP32: VCC to 3V3, GND to GND, and AOUT to pin 34.")}</li>
            <li>{tr("Press “Add sensor” here and choose the field.")}</li>
            <li>{tr("Press “Connect the board” and send the ready program to the ESP32.")}</li>
            <li>{tr("Teach KrishiOS dry soil and wet soil with one press each.")}</li>
            <li>{tr("Choose below which percentage you water. KrishiOS then tells you when the field is too dry.")}</li>
          </ol>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {sensors.map((s) => (
            <SensorCard key={s.id} s={s} canEdit={canEdit} now={now} onChange={reload} onEdit={() => setEditing(s)} onConnect={() => setConnecting(s)} />
          ))}
        </div>
      )}
      <p className="mt-4 text-xs text-stone-500">{tr("The percentage lies between your own dry and wet reading. It is not the water content a laboratory measures.")}</p>
      <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? tr("Add sensor") : tr("Edit")}>
        {editing !== null && (
          <>
            <RecordForm
              fields={form}
              initial={editing === "new" ? { field: fields?.[0]?.id } : { ...editing }}
              onSubmit={(v) => (editing === "new" ? postOnce("/sensors/", v) : patch(`/sensors/${editing.id}/`, v))}
              onDone={() => {
                setEditing(null);
                reload();
              }}
            />
            {editing !== "new" && (
              <Button
                variant="danger"
                size="sm"
                className="mt-2"
                onClick={() => {
                  if (confirm(tr("Delete this sensor and all its readings?")))
                    void orAlert(async () => {
                      await del(`/sensors/${editing.id}/`);
                      setEditing(null);
                      reload();
                    });
                }}
              >
                {tr("Delete")}
              </Button>
            )}
          </>
        )}
      </Modal>
      {connecting && <Connect s={connecting} onClose={() => (setConnecting(null), reload())} />}
    </>
  );
}
