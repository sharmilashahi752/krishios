"use client";
// Daily workers: tick who worked, see what each one is owed, pay them.
import { useState } from "react";

import { DateInput } from "@/components/DateInput";
import { RecordsSection } from "@/components/RecordsPage";
import { Alert, Badge, Button, Card, cx, Input, Label, Modal, PageHeader, Select, Stat } from "@/components/ui";
import { postOnce } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { day, npr, num, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";
import { useCycleOptions } from "@/lib/useCycles";

interface Labourer {
  id: number;
  name: string;
  day_wage_npr: string;
  active: boolean;
  owed_npr: number;
}

interface WorkDay {
  id: number;
  name: string;
  date: string;
  days: number;
  crop_name: string | null;
  amount_npr: number;
  due_npr: number;
}

const DAYS = [0, 0.5, 1, 1.5];

function daysAgo(n: number) {
  const d = new Date(`${today()}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - n);
  return d.toISOString().slice(0, 10);
}

function RecordDay({ people, onSaved }: { people: Labourer[]; onSaved: () => void }) {
  const { farm } = useFarm();
  const { options } = useCycleOptions(farm.id);
  const [date, setDate] = useState(today());
  const [cycle, setCycle] = useState("");
  const [paid, setPaid] = useState(false);
  const [days, setDays] = useState<Record<number, number>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const rows = people.filter((p) => days[p.id]).map((p) => ({ labourer: p.id, days: days[p.id] }));
  const total = people.reduce((s, p) => s + (days[p.id] ?? 0) * Number(p.day_wage_npr), 0);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await postOnce(`/farms/${farm.id}/work/`, { date, cycle: cycle ? Number(cycle) : null, paid, rows });
      setDays({});
      setSaved(true);
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={tr("Record a day of work")} icon="diary">
      {people.length === 0 ? (
        <p className="text-sm text-stone-600">{tr("Add your daily workers below first.")}</p>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Label label={tr("Date")}>
              <DateInput value={date} required onChange={(d) => (setDate(d), setSaved(false))} />
            </Label>
            <Label label={tr("Worked on")}>
              <Select value={cycle} onChange={(e) => setCycle(e.target.value)}>
                <option value="">{tr("Whole farm")}</option>
                {options.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            </Label>
          </div>
          <ul className="divide-y divide-line">
            {people.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <span className="text-sm">
                  <span className="font-medium">{p.name}</span> <span className="text-stone-500">{tr("{amount} a day", { amount: npr(p.day_wage_npr) })}</span>
                </span>
                <span role="group" aria-label={tr("Days worked by {name}", { name: p.name })} className="inline-flex overflow-hidden rounded-full border border-line">
                  {DAYS.map((d) => (
                    <button
                      key={d}
                      type="button"
                      aria-pressed={(days[p.id] ?? 0) === d}
                      onClick={() => (setDays({ ...days, [p.id]: d }), setSaved(false))}
                      className={cx("num h-10 min-w-11 px-3 text-sm sm:h-8", (days[p.id] ?? 0) === d ? "bg-brand-600 font-medium text-white" : "bg-white hover:bg-stone-50")}
                    >
                      {d === 0 ? "–" : num(d, d % 1 ? 1 : 0)}
                    </button>
                  ))}
                </span>
              </li>
            ))}
          </ul>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={paid} onChange={(e) => setPaid(e.target.checked)} className="h-4 w-4 accent-brand-500" />
            {tr("Paid already")}
          </label>
          {error && <Alert>{error}</Alert>}
          {saved && <Alert tone="green">{tr("Saved. It is also in your expenses as labour.")}</Alert>}
          <Button disabled={!rows.length || !date || busy} onClick={save}>
            {busy ? tr("Saving…") : total ? tr("Save, {amount}", { amount: npr(total) }) : tr("Save")}
          </Button>
        </div>
      )}
    </Card>
  );
}

function Pay({ person, onDone, onClose }: { person: Labourer; onDone: () => void; onClose: () => void }) {
  const [amount, setAmount] = useState(person.owed_npr.toFixed(2).replace(/\.00$/, ""));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Modal open onClose={onClose} title={tr("Pay {name}", { name: person.name })}>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await postOnce(`/labourers/${person.id}/pay/`, { amount_npr: amount });
            onDone();
          } catch (err) {
            setError((err as Error).message);
            setBusy(false);
          }
        }}
      >
        <Label label={tr("Amount paid (Rs)")} hint={tr("{amount} is owed. The oldest days are paid first. KrishiOS only records it; no money is sent.", { amount: npr(person.owed_npr) })}>
          <Input type="number" min="0.01" step="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} />
        </Label>
        {error && <Alert>{error}</Alert>}
        <Button type="submit" disabled={busy}>
          {busy ? tr("Saving…") : tr("Record payment")}
        </Button>
      </form>
    </Modal>
  );
}

export default function WagesPage() {
  const { farm, canEdit } = useFarm();
  const [v, setV] = useState(0);
  const [paying, setPaying] = useState<Labourer | null>(null);
  const { data: people } = useFetch<Labourer[]>(`/labourers/?farm=${farm.id}&v=${v}`);
  const { data: work } = useFetch<WorkDay[]>(`/work-days/?labourer__farm=${farm.id}&v=${v}`);
  const bump = () => setV((x) => x + 1);
  const from = daysAgo(30);
  const now = work?.filter((w) => w.date > from) ?? [];

  return (
    <>
      <PageHeader title={tr("Workers and wages")} subtitle={tr("Tick who worked each day. KrishiOS counts the wages as a cost of the crop and remembers what you still owe.")} />
      <div className="mb-6 grid grid-cols-2 gap-3">
        <Stat icon="wallet" label={tr("Wages you owe")} value={people ? npr(people.reduce((s, p) => s + p.owed_npr, 0)) : "–"} />
        <Stat icon="people" label={tr("Days worked, last 30 days")} value={work ? num(now.reduce((s, w) => s + w.days, 0), 1) : "–"} />
      </div>
      <div className="space-y-6">
        {people && <RecordDay people={people.filter((p) => p.active)} onSaved={bump} />}
        <RecordsSection<Labourer>
          key={`people${v}`}
          title={tr("Daily workers")}
          listPath={`/labourers/?farm=${farm.id}`}
          apiPath="/labourers/"
          canAdd={canEdit}
          addLabel={tr("Add worker")}
          columns={[
            { head: tr("Name"), cell: (p) => <span className="font-medium">{p.name} {!p.active && <Badge>{tr("Not working now")}</Badge>}</span> },
            { head: tr("Wage for a day"), cell: (p) => npr(p.day_wage_npr), className: "num" },
            { head: tr("Still owed"), cell: (p) => npr(p.owed_npr), className: "num" },
            { head: "", cell: (p) => p.owed_npr > 0 && <Button size="sm" variant="secondary" onClick={() => setPaying(p)}>{tr("Pay")}</Button> },
          ]}
          fields={[
            { name: "name", label: tr("Name"), required: true },
            { name: "day_wage_npr", label: tr("Wage for a day (Rs)"), type: "number", required: true, hint: tr("A new wage counts from the next day you record.") },
            { name: "active", label: tr("Works here now"), type: "checkbox" },
          ]}
          newValues={() => ({ active: true })}
          fromForm={(x) => ({ ...x, farm: farm.id })}
          onChange={bump}
        />
        <RecordsSection<WorkDay>
          key={`work${v}`}
          title={tr("Days worked")}
          listPath={`/work-days/?labourer__farm=${farm.id}`}
          apiPath="/work-days/"
          canAdd={false}
          canDelete={canEdit}
          columns={[
            { head: tr("Date"), cell: (w) => day(w.date), className: "num whitespace-nowrap" },
            { head: tr("Name"), cell: (w) => w.name },
            { head: tr("Days"), cell: (w) => num(w.days, w.days % 1 ? 1 : 0), className: "num" },
            { head: tr("Crop"), cell: (w) => (w.crop_name ? td(w.crop_name) : tr("Whole farm")) },
            { head: tr("Amount"), cell: (w) => npr(w.amount_npr), className: "num" },
            { head: tr("Still owed"), cell: (w) => (w.due_npr > 0 ? npr(w.due_npr) : <Badge tone="green">{tr("Paid")}</Badge>), className: "num" },
          ]}
          fields={[]}
          newValues={() => ({})}
          onChange={bump}
        />
      </div>
      {paying && <Pay person={paying} onClose={() => setPaying(null)} onDone={() => (setPaying(null), bump())} />}
    </>
  );
}
