"use client";
// A photo of a page of the farm's own notebook (khata) -> lines the person ticks and corrects -> expenses.
// The photo goes to Google and is not kept.
import { useRef, useState } from "react";

import { ErrorNote } from "@/components/Billing";
import { DateInput } from "@/components/DateInput";
import { Alert, Button, Input, Modal, Select } from "@/components/ui";
import { postOnce, upload } from "@/lib/api";
import { CATEGORIES } from "@/lib/expenses";
import { npr } from "@/lib/format";
import { cycleOn } from "@/lib/importRecords";
import { tr, type Key } from "@/lib/i18n";
import type { Cycle } from "@/lib/types";

interface Read {
  is_notebook: boolean;
  lines: { date: string | null; what: string; amount: number; crop: string; direction: "out" | "in" | "unsure"; category: string; hard: boolean; saved_before: boolean }[];
  total: number;
  warnings: string[];
}

interface Line {
  use: boolean;
  date: string;
  description: string;
  category: string;
  amount_npr: string;
  cycle: string;
  notes: Key[];
}

const WARNINGS: Record<string, Key> = {
  no_date: "Some lines have no clear date. Choose the date yourself.",
  date_from_above: "A line without a date got the date of the line above it.",
  does_not_add_up: "The lines do not add up to the total on the page. Look for a wrong or missing number.",
};

export function NotebookPhoto({ farm, cycles, options, onSaved }: { farm: number; cycles: Cycle[]; options: { value: string | number; label: string }[]; onSaved: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [photo, setPhoto] = useState<string | null>(null);
  const [found, setFound] = useState<Read | null>(null);
  const [lines, setLines] = useState<Line[]>([]);

  function close() {
    if (photo) URL.revokeObjectURL(photo);
    setOpen(false);
    setPhoto(null);
    setFound(null);
    setError(null);
  }

  async function read(file?: File) {
    if (!file) return;
    if (photo) URL.revokeObjectURL(photo);
    setPhoto(URL.createObjectURL(file));
    setFound(null);
    setError(null);
    setBusy(true);
    try {
      const form = new FormData();
      form.append("image", file);
      const r = await upload<Read>(`/farms/${farm}/read-notebook/`, form);
      setFound(r);
      if (r.is_notebook)
        setLines(
          r.lines.map((l) => ({
            use: l.direction === "out" && !l.saved_before,
            date: l.date ?? "",
            description: l.what,
            category: l.category,
            amount_npr: String(l.amount),
            cycle: String((l.date && cycleOn(cycles, l.crop, l.date, true)?.id) || ""),
            notes: [
              ...(l.direction === "in" ? ["This looks like money you received, so it is not ticked. Write it under Sales."] : []),
              ...(l.direction === "unsure" ? ["It is not clear if this was spent or received. Tick it if you spent it."] : []),
              ...(l.saved_before ? ["You already have an expense with this date and amount."] : []),
              ...(l.hard ? ["This line was hard to read."] : []),
            ] as Key[],
          })),
        );
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  const chosen = lines.map((l, i) => ({ ...l, line: i + 1 })).filter((l) => l.use);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await postOnce(`/farms/${farm}/import/expenses/`, {
        rows: chosen.map(({ line, date, description, category, amount_npr, cycle }) => ({ line, date, description, category, amount_npr, cycle: cycle ? Number(cycle) : null, supplier: "", paid_npr: null })),
      });
      close();
      onSaved();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const change = (i: number, part: Partial<Line>) => setLines(lines.map((l, j) => (j === i ? { ...l, ...part } : l)));

  return (
    <>
      <Button size="sm" variant="secondary" icon="camera" onClick={() => setOpen(true)}>
        {tr("Photo of a notebook")}
      </Button>
      <input ref={input} type="file" accept="image/*" className="hidden" aria-label={tr("Photo of a notebook")} onChange={(e) => read(e.target.files?.[0])} />
      <Modal open={open} onClose={close} title={tr("Expenses from your notebook (khata)")}>
        <div className="space-y-4">
          {photo && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={photo} alt={tr("Your notebook page")} className="max-h-72 w-full rounded-xl border border-line bg-stone-50 object-contain" />
          )}
          {!found?.is_notebook && (
            <>
              <p className="text-sm text-stone-600">{tr("Do you write your costs in a notebook? Take a photo of one page in good light, straight from above. The photo goes to Google Gemini, which copies the lines, and uses one AI question. KrishiOS does not keep the photo, and nothing is saved before you check it.")}</p>
              {found && <Alert tone="amber">{tr("No list with amounts was found in this photo. Take a sharper photo of one page, or add the expenses by hand.")}</Alert>}
              <Button icon="camera" disabled={busy} onClick={() => input.current?.click()}>
                {busy ? tr("Reading the page…") : photo ? tr("Take another photo") : tr("Take or choose a photo")}
              </Button>
            </>
          )}
          {found?.is_notebook && (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                save();
              }}
            >
              <p className="text-sm font-medium">{tr("AI can misread handwriting. Compare every line with your page, above all the dates. Only the ticked lines are saved.")}</p>
              {found.warnings.filter((w) => WARNINGS[w]).map((w) => (
                <Alert key={w} tone={w === "date_from_above" ? "blue" : "amber"}>
                  {tr(WARNINGS[w])}
                </Alert>
              ))}
              <ul className="space-y-3">
                {lines.map((l, i) => {
                  const n = { n: i + 1 };
                  return (
                    <li key={i} className={`grid grid-cols-2 gap-2 rounded-xl border border-line p-3 ${l.use ? "" : "bg-stone-50"}`}>
                      <div className="col-span-2 flex items-center gap-2">
                        <input type="checkbox" className="h-5 w-5 shrink-0 accent-brand-600" checked={l.use} aria-label={tr("Save line {n}", n)} onChange={(e) => change(i, { use: e.target.checked })} />
                        <Input className="flex-1" aria-label={tr("Item, line {n}", n)} value={l.description} maxLength={200} onChange={(e) => change(i, { description: e.target.value })} />
                      </div>
                      {l.notes.map((x) => (
                        <p key={x} className="col-span-2 text-xs text-amber-700">
                          {tr(x)}
                        </p>
                      ))}
                      <Input type="number" min="0.01" step="0.01" required={l.use} aria-label={tr("Amount in Rs, line {n}", n)} value={l.amount_npr} onChange={(e) => change(i, { amount_npr: e.target.value })} />
                      {l.use && (
                        <>
                          <Select aria-label={tr("Category, line {n}", n)} value={l.category} onChange={(e) => change(i, { category: e.target.value })}>
                            {CATEGORIES.map((c) => (
                              <option key={c.value} value={c.value}>
                                {tr(c.label)}
                              </option>
                            ))}
                          </Select>
                          <div className="col-span-2" role="group" aria-label={tr("Date, line {n}", n)}>
                            <DateInput value={l.date} required onChange={(date) => change(i, { date })} />
                          </div>
                          <Select className="col-span-2" aria-label={tr("Crop, line {n}", n)} value={l.cycle} onChange={(e) => change(i, { cycle: e.target.value })}>
                            <option value="">{tr("Whole farm")}</option>
                            {options.map((c) => (
                              <option key={c.value} value={c.value}>
                                {c.label}
                              </option>
                            ))}
                          </Select>
                        </>
                      )}
                    </li>
                  );
                })}
              </ul>
              <p className="flex justify-between text-sm font-medium">
                <span>{tr("Total of the ticked rows")}</span>
                <span className="num">{npr(chosen.reduce((s, l) => s + (Number(l.amount_npr) || 0), 0), 2)}</span>
              </p>
              {found.total > 0 && (
                <p className="flex justify-between text-sm text-stone-500">
                  <span>{tr("Total written on the page")}</span>
                  <span className="num">{npr(found.total, 2)}</span>
                </p>
              )}
              {error != null && <ErrorNote error={error} />}
              <div className="flex flex-wrap gap-2">
                <Button type="submit" disabled={busy || !chosen.length || chosen.some((l) => !l.date)}>
                  {busy ? tr("Saving…") : chosen.length === 1 ? tr("Save 1 expense") : tr("Save {n} expenses", { n: chosen.length })}
                </Button>
                <Button type="button" variant="ghost" disabled={busy} onClick={() => input.current?.click()}>
                  {tr("Take another photo")}
                </Button>
              </div>
            </form>
          )}
          {error != null && !found?.is_notebook && <ErrorNote error={error} />}
        </div>
      </Modal>
    </>
  );
}
