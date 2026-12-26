"use client";
// Expenses from a CSV file. The person sees every row before it is saved; the file itself stays on the device.
import { useRef, useState } from "react";

import { ErrorNote } from "@/components/Billing";
import { Alert, Button, Modal, Table, Td } from "@/components/ui";
import { api, postOnce } from "@/lib/api";
import { downloadCsv } from "@/lib/csv";
import { CATEGORIES } from "@/lib/expenses";
import { day, npr, today } from "@/lib/format";
import { MAX_ROWS, readExpenses, type Note, type Problem, type Row } from "@/lib/importExpenses";
import { tr, type Key } from "@/lib/i18n";
import type { Cycle } from "@/lib/types";

const PROBLEMS: Record<Problem, Key> = {
  no_date: "no date",
  bad_date: "the date is not clear",
  future: "the date is in the future",
  no_amount: "no amount",
  bad_amount: "the amount is not a number",
  bad_paid: "paid is more than the amount, or not a number",
};
const NOTES: Record<Note, Key> = {
  day_first: "Dates like 03/04/2026 were read as day/month/year. Check them.",
  month_first: "Dates were read as month/day/year, because of a date like 04/25/2026. Check them.",
  bs_dates: "Bikram Sambat dates were changed to the date they stand for.",
  new_category: "Some categories have another name than in KrishiOS. These rows go to “Other”, with your word in the description.",
  new_crop: "Some crops have no crop cycle on this farm. These rows are saved for the whole farm.",
};

interface Saved {
  date: string;
  amount_npr: string;
  description: string;
  supplier: string;
}
const mark = (e: Saved) => [e.date, Number(e.amount_npr).toFixed(2), e.description.trim().toLowerCase(), e.supplier.trim().toLowerCase()].join("|");

export function ImportExpenses({ farm, cycles, onSaved }: { farm: number; cycles: Cycle[]; onSaved: () => void }) {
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
      const r = readExpenses(text, cycles, today());
      if (!r) return setWrong("No columns for the date and the amount were found. The first row must name the columns, such as Date and Amount.");
      if (!r.rows.length) return setWrong("This file has no rows.");
      if (r.rows.length > MAX_ROWS) return setWrong("This file has more than 500 rows. Split it, for example by year.");
      const saved = new Set((await api<Saved[]>(`/expenses/?farm=${farm}`)).map(mark));
      const old = new Set(r.rows.filter((x) => !x.problem && saved.has(mark(x))).map((x) => x.line));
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
      await postOnce(`/farms/${farm}/import-expenses/`, {
        rows: chosen.map((r) => ({ date: r.date, category: r.category, cycle: r.cycle, description: r.description, supplier: r.supplier, amount_npr: r.amount_npr, paid_npr: r.paid_npr })),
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
      <input ref={input} type="file" accept=".csv,.txt,.xlsx,.xls,text/csv" className="hidden" aria-label={tr("Expenses file")} onChange={(e) => read(e.target.files?.[0])} />
      <Modal open={open} onClose={close} title={tr("Expenses from Excel")} wide>
        <div className="space-y-4">
          {!rows && (
            <>
              <p className="text-sm text-stone-600">{tr("Do you already keep your costs in Excel or Google Sheets? Save the sheet as a CSV file and choose it here. It needs a column for the date and one for the amount. Description, shop, category, crop and paid are read too, in English or Nepali. You see every row before it is saved.")}</p>
              {wrong && <Alert tone="amber">{tr(wrong)}</Alert>}
              <div className="flex flex-wrap gap-2">
                <Button disabled={busy} onClick={() => input.current?.click()}>
                  {busy ? tr("Loading…") : tr("Choose a CSV file")}
                </Button>
                <Button
                  variant="ghost"
                  onClick={() =>
                    downloadCsv("krishios-expenses-example.csv", ["Date", "Category", "Crop", "Description", "Shop or person", "Amount (Rs)", "Paid (Rs)"], [
                      [today(), "Fertilizer and compost", "", "Urea 2 bags", "Agrovet", 2900, 2900],
                      [today(), "Labour", "", "Weeding", "", 1600, 1000],
                    ])
                  }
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
                        {r.description && ` (${r.description})`}
                      </li>
                    ))}
                    {bad.length > 8 && <li>…</li>}
                  </ul>
                </Alert>
              )}
              {before.size > 0 && <Alert tone="amber">{tr("Rows that are already in your expenses: {n}. They are not ticked.", { n: before.size })}</Alert>}
              {good.length > 0 && (
                <div className="max-h-96 overflow-y-auto px-4 sm:px-5" tabIndex={0} role="region" aria-label={tr("Rows of the file")}>
                  <Table stack={false} head={["", tr("Date"), tr("Description"), tr("Category"), tr("Crop"), tr("Amount")]}>
                    {good.map((r) => (
                      <tr key={r.line}>
                        <Td>
                          <input type="checkbox" className="h-5 w-5 accent-brand-600" checked={!out.has(r.line)} aria-label={tr("Row {n}", { n: r.line })} onChange={() => turn(r.line)} />
                        </Td>
                        <Td className="num whitespace-nowrap">{day(r.date)}</Td>
                        <Td>
                          {r.description || "–"}
                          {r.supplier && <span className="block text-xs text-stone-500">{r.supplier}</span>}
                        </Td>
                        <Td>{tr(CATEGORIES.find((c) => c.value === r.category)!.label)}</Td>
                        <Td>{cropOf(r.cycle) ?? tr("Whole farm")}</Td>
                        <Td className="num whitespace-nowrap text-right">
                          {npr(r.amount_npr)}
                          {r.paid_npr !== null && <span className="block text-xs text-amber-700">{tr("{amount} still to pay", { amount: npr(Number(r.amount_npr) - Number(r.paid_npr)) })}</span>}
                        </Td>
                      </tr>
                    ))}
                  </Table>
                </div>
              )}
              <p className="flex justify-between text-sm font-medium">
                <span>{tr("Total of the ticked rows")}</span>
                <span className="num">{npr(chosen.reduce((s, r) => s + Number(r.amount_npr), 0), 2)}</span>
              </p>
              <div className="flex flex-wrap gap-2">
                <Button disabled={busy || !chosen.length} onClick={save}>
                  {busy ? tr("Saving…") : chosen.length === 1 ? tr("Save 1 expense") : tr("Save {n} expenses", { n: chosen.length })}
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
