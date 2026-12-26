"use client";
// Expenses, harvests or sales from a CSV file. The person sees every row before it is saved; the file itself stays on the device.
import { useRef, useState } from "react";

import { ErrorNote } from "@/components/Billing";
import { Alert, Button, Modal, Table, Td } from "@/components/ui";
import { api, postOnce } from "@/lib/api";
import { downloadCsv } from "@/lib/csv";
import { CATEGORIES } from "@/lib/expenses";
import { day, kg, npr, today } from "@/lib/format";
import { MAX_ROWS, readRecords, type Kind, type Note, type Problem, type Row } from "@/lib/importRecords";
import { td, tr, type Key } from "@/lib/i18n";
import type { Cycle } from "@/lib/types";

const PROBLEMS: Record<Problem, Key> = {
  no_date: "no date",
  bad_date: "the date is not clear",
  future: "the date is in the future",
  no_amount: "no amount",
  bad_amount: "the amount is not a number",
  bad_paid: "paid is more than the amount, or not a number",
  no_crop: "no crop",
  no_cycle: "no crop cycle of this crop had started by this date",
  no_kg: "no quantity",
  bad_kg: "the quantity is not a number",
  bad_unit: "the unit of the quantity is not known; use kg",
  bad_price: "the price is missing or not a number",
  bad_total: "price times quantity is not the amount in the file",
};
const NOTES: Record<Note, Key> = {
  day_first: "Dates like 03/04/2026 were read as day/month/year. Check them.",
  month_first: "Dates were read as month/day/year, because of a date like 04/25/2026. Check them.",
  bs_dates: "Bikram Sambat dates were changed to the date they stand for.",
  new_category: "Some categories have another name than in KrishiOS. These rows go to “Other”, with your word in the description.",
  price_from_total: "The price per kg was worked out from the total amount.",
  other_unit: "Quantities or prices in another unit were changed to kg. Check them.",
  new_crop: "Some crops have no crop cycle on this farm. These rows are saved for the whole farm.",
};

interface About {
  title: Key;
  file: Key;
  intro: Key;
  noColumns: Key;
  list: (farm: number) => string;
  /** Rows with the same words here are the same record. */
  same: (r: Record<string, unknown>) => unknown[];
  what: (v: Row["values"]) => string | null;
  more: (v: Row["values"]) => string | null;
  example: { head: string[]; rows: (string | number)[][] };
}
const text = (v: unknown) => String(v ?? "").trim().toLowerCase();
const money = (v: unknown) => Number(v).toFixed(2);
const ABOUT: Record<Kind, About> = {
  expenses: {
    title: "Expenses from Excel",
    file: "Expenses file",
    intro: "Do you already keep your costs in Excel or Google Sheets? Save the sheet as a CSV file and choose it here. It needs a column for the date and one for the amount. Description, shop, category, crop and paid are read too, in English or Nepali. You see every row before it is saved.",
    noColumns: "No columns for the date and the amount were found. The first row must name the columns, such as Date and Amount.",
    list: (farm) => `/expenses/?farm=${farm}`,
    same: (r) => [money(r.amount_npr), text(r.description), text(r.supplier)],
    what: (v) => v.description,
    more: (v) => v.supplier,
    example: { head: ["Date", "Category", "Crop", "Description", "Shop or person", "Amount (Rs)", "Paid (Rs)"], rows: [["Fertilizer and compost", "", "Urea 2 bags", "Agrovet", 2900, 2900], ["Labour", "", "Weeding", "", 1600, 1000]] },
  },
  harvests: {
    title: "Harvests from Excel",
    file: "Harvests file",
    intro: "Save your sheet as a CSV file and choose it here. It needs columns for the date, the crop and the quantity in kg. Grade and notes are read too, in English or Nepali. Each crop needs its crop cycle on this farm first. You see every row before it is saved.",
    noColumns: "The columns date, crop and quantity were not all found. The first row must name the columns.",
    list: (farm) => `/harvests/?cycle__farm=${farm}`,
    same: (r) => [r.cycle, Number(r.quantity_kg), text(r.grade)],
    what: (v) => v.grade,
    more: (v) => v.notes,
    example: { head: ["Date", "Crop", "Quantity (kg)", "Grade", "Notes"], rows: [["Tomato", 120, "A", ""], ["Tomato", 15, "B", "Small"]] },
  },
  sales: {
    title: "Sales from Excel",
    file: "Sales file",
    intro: "Save your sheet as a CSV file and choose it here. It needs columns for the date, the crop, the quantity in kg, and the price per kg or the total amount. Buyer and received are read too, in English or Nepali. Bring in the harvests first, because a crop can only be sold after it was picked. You see every row before it is saved.",
    noColumns: "The columns date, crop, quantity and price were not all found. The first row must name the columns.",
    list: (farm) => `/sales/?cycle__farm=${farm}`,
    same: (r) => [r.cycle, Number(r.quantity_kg), money(r.price_npr_per_kg), text(r.buyer)],
    what: (v) => v.buyer,
    more: () => null,
    example: { head: ["Date", "Crop", "Buyer", "Quantity (kg)", "Price (Rs/kg)", "Received (Rs)"], rows: [["Tomato", "Ram", 100, 45, 4500], ["Tomato", "Hotel", 20, 50, 0]] },
  },
};

export function ImportRecords({ kind, farm, cycles, onSaved }: { kind: Kind; farm: number; cycles: Cycle[]; onSaved: () => void }) {
  const about = ABOUT[kind];
  const mark = (r: Record<string, unknown>) => [r.date, ...about.same(r)].join("|");
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [wrong, setWrong] = useState<Key | null>(null);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [notes, setNotes] = useState<Note[]>([]);
  const [before, setBefore] = useState<Set<number>>(new Set());
  const [out, setOut] = useState<Set<number>>(new Set());

  function close() {
    setOpen(false);
    setRows(null);
    setError(null);
    setWrong(null);
  }

  async function read(file?: File) {
    if (!file) return;
    setRows(null);
    setError(null);
    setWrong(null);
    setBusy(true);
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (/\.xlsx?$/i.test(file.name) || (bytes[0] === 0x50 && bytes[1] === 0x4b)) return setWrong("This is an Excel workbook. In Excel choose File, Save as, “CSV UTF-8”, and choose that file here.");
      let text: string;
      try {
        text = new TextDecoder(bytes[0] === 0xff && bytes[1] === 0xfe ? "utf-16le" : "utf-8", { fatal: true }).decode(bytes);
      } catch {
        text = new TextDecoder("windows-1252").decode(bytes);
      }
      const r = readRecords(kind, text, cycles, today());
      if (!r) return setWrong(about.noColumns);
      if (!r.rows.length) return setWrong("This file has no rows.");
      if (r.rows.length > MAX_ROWS) return setWrong("This file has more than 500 rows. Split it, for example by year.");
      const saved = new Set((await api<Record<string, unknown>[]>(about.list(farm))).map(mark));
      const old = new Set(r.rows.filter((x) => !x.problem && saved.has(mark({ ...x.values, date: x.date, cycle: x.cycle }))).map((x) => x.line));
      setBefore(old);
      setOut(new Set(old));
      setNotes(r.notes);
      setRows(r.rows);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  const good = rows?.filter((r) => !r.problem) ?? [];
  const bad = rows?.filter((r) => r.problem) ?? [];
  const chosen = good.filter((r) => !out.has(r.line));

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await postOnce(`/farms/${farm}/import/${kind}/`, {
        rows: chosen.map((r) => ({ ...r.values, line: r.line, date: r.date, cycle: r.cycle })),
      });
      close();
      onSaved();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const turn = (line: number) => {
    const next = new Set(out);
    if (!next.delete(line)) next.add(line);
    setOut(next);
  };
  const cropOf = (id: number | null) => cycles.find((c) => c.id === id)?.crop_name;

  return (
    <>
      <Button size="sm" variant="secondary" icon="report" onClick={() => setOpen(true)}>
        {tr("From Excel")}
      </Button>
      <input ref={input} type="file" accept=".csv,.txt,.xlsx,.xls,text/csv" className="hidden" aria-label={tr(about.file)} onChange={(e) => read(e.target.files?.[0])} />
      <Modal open={open} onClose={close} title={tr(about.title)} wide>
        <div className="space-y-4">
          {!rows && (
            <>
              <p className="text-sm text-stone-600">{tr(about.intro)}</p>
              {wrong && <Alert tone="amber">{tr(wrong)}</Alert>}
              <div className="flex flex-wrap gap-2">
                <Button disabled={busy} onClick={() => input.current?.click()}>
                  {busy ? tr("Loading…") : tr("Choose a CSV file")}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => downloadCsv(`krishios-${kind}-example.csv`, about.example.head, about.example.rows.map((r) => [today(), ...r]))}
                >
                  {tr("Download an example")}
                </Button>
              </div>
            </>
          )}
          {rows && (
            <>
              {notes.map((n) => (
                <Alert key={n} tone={n === "bs_dates" ? "blue" : "amber"}>
                  {tr(NOTES[n])}
                </Alert>
              ))}
              {bad.length > 0 && (
                <Alert tone="amber">
                  <span className="font-medium">{tr("Rows that are not saved: {n}", { n: bad.length })}</span>
                  <ul className="mt-1">
                    {bad.slice(0, 8).map((r) => (
                      <li key={r.line}>
                        {tr("Row {n}", { n: r.line })}: {tr(PROBLEMS[r.problem!])}
                        {about.what(r.values) && ` (${about.what(r.values)})`}
                      </li>
                    ))}
                    {bad.length > 8 && <li>…</li>}
                  </ul>
                </Alert>
              )}
              {before.size > 0 && <Alert tone="amber">{tr("Rows that you already have: {n}. They are not ticked.", { n: before.size })}</Alert>}
              {good.length > 0 && (
                <div className="max-h-96 overflow-y-auto px-4 sm:px-5" tabIndex={0} role="region" aria-label={tr("Rows of the file")}>
                  <Table stack={false} head={["", tr("Date"), ...(kind === "expenses" ? [] : [tr("Quantity")]), ...(kind === "harvests" ? [] : [tr("Amount")]), { expenses: tr("Description"), harvests: tr("Grade"), sales: tr("Buyer") }[kind], ...(kind === "expenses" ? [tr("Category")] : []), tr("Crop")]}>
                    {good.map((r) => (
                      <tr key={r.line}>
                        <Td>
                          <input type="checkbox" className="h-5 w-5 accent-brand-600" checked={!out.has(r.line)} aria-label={tr("Row {n}", { n: r.line })} onChange={() => turn(r.line)} />
                        </Td>
                        <Td className="num whitespace-nowrap">{day(r.date)}</Td>
                        {kind !== "expenses" && <Td className="num whitespace-nowrap">{kg(Number(r.values.quantity_kg), 1)}</Td>}
                        {kind !== "harvests" && (
                          <Td className="num whitespace-nowrap">
                            {npr(r.amount)}
                            {kind === "sales" && <span className="block text-xs text-stone-500">{tr("{price}/kg", { price: npr(r.values.price_npr_per_kg, 2) })}</span>}
                            {r.due > 0 && <span className="block text-xs text-amber-700">{kind === "sales" ? tr("{amount} not received yet", { amount: npr(r.due) }) : tr("{amount} still to pay", { amount: npr(r.due) })}</span>}
                          </Td>
                        )}
                        <Td>
                          {about.what(r.values) || "–"}
                          {about.more(r.values) && <span className="block text-xs text-stone-500">{about.more(r.values)}</span>}
                        </Td>
                        {kind === "expenses" && <Td>{tr(CATEGORIES.find((c) => c.value === r.values.category)!.label)}</Td>}
                        <Td>{td(cropOf(r.cycle)) ?? tr("Whole farm")}</Td>
                      </tr>
                    ))}
                  </Table>
                </div>
              )}
              <p className="flex justify-between text-sm font-medium">
                <span>{tr("Total of the ticked rows")}</span>
                <span className="num">{kind === "harvests" ? kg(chosen.reduce((s, r) => s + Number(r.values.quantity_kg), 0), 1) : npr(chosen.reduce((s, r) => s + (r.amount ?? 0), 0), 2)}</span>
              </p>
              <div className="flex flex-wrap gap-2">
                <Button disabled={busy || !chosen.length} onClick={save}>
                  {busy ? tr("Saving…") : chosen.length === 1 ? tr("Save 1 row") : tr("Save {n} rows", { n: chosen.length })}
                </Button>
                <Button variant="ghost" disabled={busy} onClick={() => input.current?.click()}>
                  {tr("Choose another file")}
                </Button>
              </div>
            </>
          )}
          {error != null && <ErrorNote error={error} />}
        </div>
      </Modal>
    </>
  );
}
