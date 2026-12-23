"use client";
import Link from "next/link";
import { useState } from "react";

import { RecordForm } from "@/components/RecordForm";
import { Icon, type IconName } from "@/components/Icon";
import { MarketCard } from "@/components/Market";
import { WeatherCard } from "@/components/Weather";
import { Alert, Badge, Button, Card, cx, Loading, Modal, PageHeader, Stat, Status, Table, Td, TextLink } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { del, orAlert, patch, post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { area, day, fromHa, kg, labelize, npr, num, pct, toHa, unitName } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Field } from "@/lib/types";
import { td, tr, trx, type Key } from "@/lib/i18n";

interface FocusTask { id: number; title: string; due_date: string | null; status: string; overdue: boolean; crop: string | null; assigned_to: string | null }
interface Summary {
  open_tasks: number;
  overdue_tasks: number;
  due_this_week: number;
  active_cycles: number;
  low_stock: { id: number; name: string; quantity: number; unit: string }[];
  harvest_kg_total: number;
  today: string;
  focus_tasks: FocusTask[];
  recent_inspections: { id: number; status: string; crop: string | null; result: string; healthy: boolean; confidence: number | null; created_at: string }[];
  disease_alerts: number;
  crops_growing: { id: number; crop: string; status: string; area_ha: number; start_date: string; expected_end_date: string | null }[];
  money?: { spent: number; revenue: number; profit: number; owed_to_you: number; you_owe: number; other_income: number; interest: number; loans_owed: number; loans_overdue: number };
  season?: { plan: number; name: string; budget: number; expected_profit: number; expected_revenue: number; spent: number; remaining: number };
}

const MODULES: { key: string; title: Key; text: Key; icon: IconName; href: string; editors?: boolean }[] = [
  { key: "decide", title: "Krishi Decide", text: "Decides what is worth growing.", icon: "decide", href: "/planner", editors: true },
  { key: "finance", title: "Krishi Finance", text: "Evaluates investment, risk and profitability.", icon: "finance", href: "/finance", editors: true },
  { key: "manage", title: "Krishi Manage", text: "Manages the entire seed-to-sale lifecycle.", icon: "manage", href: "/cycles" },
  { key: "vision", title: "Krishi Vision", text: "Assesses crop disease using deep learning.", icon: "vision", href: "/vision" },
  { key: "copilot", title: "Krishi Copilot", text: "Provides personalised agricultural intelligence.", icon: "copilot", href: "/copilot" },
  { key: "analytics", title: "Krishi Analytics", text: "Measures outcomes and supports future decisions.", icon: "analytics", href: "/analytics", editors: true },
];

function daysBetween(a: string, b: string) {
  return Math.round((new Date(b).getTime() - new Date(a).getTime()) / 86400000);
}

function Progress({ value, tone = "green" }: { value: number; tone?: "green" | "amber" | "red" }) {
  const c = { green: "bg-brand-500", amber: "bg-amber-400", red: "bg-red-500" }[tone];
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-stone-100">
      <div className={cx("h-full rounded-full transition-all", c)} style={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }} />
    </div>
  );
}

export default function FarmOverview() {
  const { farm, canEdit, unit, reloadFarm } = useFarm();
  const { user } = useAuth();
  const { data: s } = useFetch<Summary>(`/farms/${farm.id}/summary/`);
  const [editing, setEditing] = useState<Field | "new" | null>(null);
  const unitLabel = unitName(unit);
  const base = `/farms/${farm.id}`;
  const name = user?.first_name || user?.username || "";

  return (
    <>
      <PageHeader
        title={name ? tr("Namaste, {name}", { name }) : tr("Namaste")}
        subtitle={`${farm.name} · ${[farm.municipality, farm.district].filter(Boolean).join(", ") || tr("Location not set")} · ${tr("{area} in {n} fields ({irrigated} irrigated)", { area: area(farm.total_area_ha, unit), n: farm.fields.length, irrigated: area(farm.irrigated_area_ha, unit) })}`}
        actions={
          <>
            <Link href={`${base}/vision`}>
              <Button variant="secondary" icon="camera">{tr("Check a leaf")}</Button>
            </Link>
            <Link href={`${base}/copilot`}>
              <Button icon="sparkle">{tr("Ask Copilot")}</Button>
            </Link>
          </>
        }
      />

      {s?.season && (
        <section className="mb-4 overflow-hidden rounded-2xl border border-brand-100 bg-gradient-to-br from-brand-50 via-white to-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="text-[0.8125rem] font-medium text-brand-700">{tr("Current season")}</div>
              <div className="mt-0.5 text-lg font-semibold">{s.season.name}</div>
              <div className="mt-1 text-sm text-stone-500">{tr("Expected profit {profit} on {revenue} revenue", { profit: npr(s.season.expected_profit), revenue: npr(s.season.expected_revenue) })}</div>
            </div>
            <TextLink href={`${base}/finance`}>{tr("Investment & risk")}</TextLink>
          </div>
          <div className="mt-4 grid gap-2">
            <div className="flex justify-between text-sm">
              <span className="text-stone-600">
                {trx("Spent {spent} of {budget} budget", { spent: <span className="num font-semibold text-ink">{npr(s.season.spent)}</span>, budget: npr(s.season.budget) })}
              </span>
              <span className={cx("num font-medium", s.season.remaining < 0 ? "text-red-600" : "text-brand-700")}>{tr("{amount} left", { amount: npr(s.season.remaining) })}</span>
            </div>
            <Progress value={s.season.spent / (s.season.budget || 1)} tone={s.season.spent > s.season.budget ? "red" : s.season.spent > 0.85 * s.season.budget ? "amber" : "green"} />
          </div>
        </section>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat icon="tasks" label={tr("Open tasks")} value={s?.open_tasks ?? "–"} sub={s && tr("{n} due this week", { n: s.due_this_week })} />
        <Stat icon="clock" label={tr("Overdue")} value={s?.overdue_tasks ?? "–"} tone={s && s.overdue_tasks > 0 ? "bad" : undefined} />
        <Stat icon="sprout" label={tr("Active crop cycles")} value={s?.active_cycles ?? "–"} />
        <Stat icon="harvest" label={tr("Harvested so far")} value={s ? kg(s.harvest_kg_total) : "–"} />
        {s?.money && (
          <>
            <Stat icon="expenses" label={tr("Total spent")} value={npr(s.money.spent)} />
            <Stat
              icon="wallet"
              label={tr("Sales recorded")}
              value={npr(s.money.revenue)}
              sub={s.money.owed_to_you > 0 ? tr("{amount} not received yet", { amount: npr(s.money.owed_to_you) }) : undefined}
            />
            <Stat icon="report" label={tr("Profit so far")} value={npr(s.money.profit)} tone={s.money.profit >= 0 ? "good" : "bad"} sub={s.money.other_income || s.money.interest ? tr("Sales and subsidies minus expenses and loan interest") : tr("Sales minus all recorded expenses")} />
            <Stat icon="vision" label={tr("Disease alerts")} value={s.disease_alerts} sub={tr("Last 14 days")} tone={s.disease_alerts > 0 ? "bad" : undefined} />
          </>
        )}
      </div>

      {s && (s.low_stock.length > 0 || s.overdue_tasks > 0 || s.disease_alerts > 0 || (s.money?.loans_overdue ?? 0) > 0) && (
        <div className="mt-4 space-y-2">
          {(s.money?.loans_overdue ?? 0) > 0 && <Alert tone="red">{tr("A loan is past its due date; interest keeps growing.")} <TextLink href={`${base}/loans`}>{tr("Open loans")}</TextLink></Alert>}
          {s.overdue_tasks > 0 && <Alert tone="red">{tr(s.overdue_tasks > 1 ? "{n} tasks are overdue." : "{n} task is overdue.", { n: s.overdue_tasks })} <TextLink href={`${base}/tasks`}>{tr("Open tasks")}</TextLink></Alert>}
          {s.disease_alerts > 0 && <Alert tone="amber">{tr("Krishi Vision found a possible disease in the last two weeks.")} <TextLink href={`${base}/vision`}>{tr("Review photos")}</TextLink></Alert>}
          {s.low_stock.length > 0 && <Alert tone="amber">{tr("Low stock: {items}", { items: s.low_stock.map((i) => `${i.name} (${num(i.quantity, 1)} ${td(i.unit)})`).join(", ") })}</Alert>}
        </div>
      )}

      <WeatherCard />
      <MarketCard />

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title={tr("Today's focus")} icon="tasks" className="lg:col-span-2" actions={<TextLink href={`${base}/tasks`}>{tr("All tasks")}</TextLink>}>
          {!s ? (
            <Loading />
          ) : s.focus_tasks.length === 0 ? (
            <p className="text-sm text-stone-600">{tr("Nothing due today. 🎉")}</p>
          ) : (
            <ul className="divide-y divide-line">
              {s.focus_tasks.map((t) => (
                <li key={t.id} className="flex items-center gap-3 py-2.5 text-sm">
                  <span className={cx("h-2 w-2 shrink-0 rounded-full", t.overdue ? "bg-red-500" : "bg-brand-500")} />
                  <span className="min-w-0 flex-1 truncate">
                    {td(t.title)}
                    {t.crop && <span className="text-stone-500"> · {td(t.crop)}</span>}
                  </span>
                  {t.assigned_to && <Badge>{t.assigned_to}</Badge>}
                  <span className={cx("num whitespace-nowrap text-[0.8125rem]", t.overdue ? "text-red-600" : "text-stone-500")}>{t.overdue ? tr("overdue {date}", { date: t.due_date ? day(t.due_date) : "" }) : tr("today")}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title={tr("Recent leaf checks")} icon="vision" actions={<TextLink href={`${base}/vision`}>{tr("Vision")}</TextLink>}>
          {!s ? (
            <Loading />
          ) : s.recent_inspections.length === 0 ? (
            <p className="text-sm text-stone-600">{tr("No photos checked yet. Spot something on a leaf? Take a photo.")}</p>
          ) : (
            <ul className="space-y-2.5 text-sm">
              {s.recent_inspections.map((i) => (
                <li key={i.id} className="flex items-center justify-between gap-2">
                  <span className="min-w-0 truncate">
                    {td(i.crop) ?? tr("Leaf")} · <span className="font-medium">{td(labelize(i.result)) || (i.status === "no_model" ? tr("saved") : td(i.status))}</span>
                  </span>
                  <Status tone={i.status === "confident" ? (i.healthy ? "green" : "red") : i.status === "uncertain" ? "amber" : "stone"}>
                    {i.status === "confident" ? pct(i.confidence) : i.status === "uncertain" ? tr("unsure") : tr("no model")}
                  </Status>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title={tr("Crops in the ground")} icon="sprout" actions={<TextLink href={`${base}/cycles`}>{tr("Crop cycles")}</TextLink>}>
          {!s ? (
            <Loading />
          ) : s.crops_growing.length === 0 ? (
            <p className="text-sm text-stone-600">{tr("No active crop cycles.")} {canEdit && tr("Approve a plan in Krishi Decide to create them.")}</p>
          ) : (
            <ul className="space-y-4">
              {s.crops_growing.map((c) => {
                const total = c.expected_end_date ? daysBetween(c.start_date, c.expected_end_date) : 0;
                const done = daysBetween(c.start_date, s.today);
                const share = total > 0 ? done / total : 0;
                return (
                  <li key={c.id}>
                    <div className="mb-1.5 flex items-center justify-between text-sm">
                      <span className="font-medium">
                        {td(c.crop)} <span className="font-normal text-stone-500">· {area(c.area_ha, unit)}</span>
                      </span>
                      <span className="text-[0.8125rem] text-stone-500">
                        {done < 0 ? tr("starts in {n} days", { n: -done }) : total ? tr("day {n} of {total}", { n: done, total }) : tr("day {n}", { n: done })} · <span className="capitalize">{td(c.status)}</span>
                      </span>
                    </div>
                    <Progress value={share} tone={share > 1 ? "amber" : "green"} />
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card title={tr("Fields")} icon="farms" actions={canEdit && <Button size="sm" icon="plus" onClick={() => setEditing("new")}>{tr("Add field")}</Button>}>
          {farm.fields.length === 0 ? (
            <p className="text-sm text-stone-600">{tr("Add your fields so the planner knows how much land and irrigation you have.")}</p>
          ) : (
            <Table head={[tr("Field"), tr("Area"), tr("Irrigated"), tr("Soil"), ""]}>
              {farm.fields.map((f) => (
                <tr key={f.id}>
                  <Td className="font-medium">{f.name}</Td>
                  <Td className="num">{area(f.area_ha, unit)}</Td>
                  <Td>{f.irrigated ? <Badge tone="blue">{tr("Yes")}</Badge> : <Badge>{tr("No")}</Badge>}</Td>
                  <Td>{f.soil_type || "–"}</Td>
                  <Td className="text-right">
                    {canEdit && (
                      <Button size="sm" variant="ghost" onClick={() => setEditing(f)}>
                        {tr("Edit")}
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      </div>

      <section className="mt-6">
        <h2 className="mb-3 text-[1rem] font-semibold">{tr("KrishiOS modules")}</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {MODULES.filter((m) => canEdit || !m.editors).map((m) => (
            <Link
              key={m.key}
              href={base + m.href}
              className="group flex items-start gap-3 rounded-2xl border border-line bg-white p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)] transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-[0_10px_30px_-12px_rgba(22,137,74,0.35)]"
            >
              <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                <Icon name={m.icon} className="h-5 w-5" />
              </span>
              <span>
                <span className="block font-semibold">{tr(m.title)}</span>
                <span className="block text-sm text-stone-500">{tr(m.text)}</span>
              </span>
            </Link>
          ))}
        </div>
      </section>

      <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? tr("Add field") : tr("Edit field")}>
        {editing !== null && (
          <>
            <RecordForm
              fields={[
                { name: "name", label: tr("Field name"), required: true },
                { name: "area", label: tr("Area ({unit})", { unit: unitLabel }), type: "number", required: true },
                { name: "irrigated", label: tr("This field has irrigation"), type: "checkbox" },
                { name: "soil_type", label: tr("Soil type"), placeholder: tr("e.g. sandy loam") },
              ]}
              initial={
                editing === "new"
                  ? { irrigated: true }
                  : { ...editing, area: Number(fromHa(editing.area_ha, unit).toFixed(4)) }
              }
              onSubmit={(v) => {
                const body = { farm: farm.id, name: v.name, irrigated: v.irrigated, soil_type: v.soil_type ?? "", area_ha: toHa(Number(v.area), unit) };
                return editing === "new" ? post("/fields/", body) : patch(`/fields/${editing.id}/`, body);
              }}
              onDone={() => {
                setEditing(null);
                reloadFarm();
              }}
            />
            {editing !== "new" && (
              <Button
                variant="danger"
                size="sm"
                className="mt-2"
                onClick={async () => {
                  if (!confirm(tr("Delete field {name}?", { name: editing.name }))) return;
                  await orAlert(async () => {
                    await del(`/fields/${editing.id}/`);
                    setEditing(null);
                    reloadFarm();
                  });
                }}
              >
                {tr("Delete field")}
              </Button>
            )}
          </>
        )}
      </Modal>
    </>
  );
}
