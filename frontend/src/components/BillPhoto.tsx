"use client";
// A photo of a shop bill -> lines the person checks and corrects -> expenses. The photo goes to Google and is not kept.
import { useRef, useState } from "react";

import { ErrorNote } from "@/components/Billing";
import { DateInput } from "@/components/DateInput";
import { Alert, Button, Input, Label, Modal, Select } from "@/components/ui";
import { postOnce, upload } from "@/lib/api";
import { CATEGORIES } from "@/lib/expenses";
import { npr } from "@/lib/format";
import { tr, type Key } from "@/lib/i18n";

interface Read {
  is_bill: boolean;
  shop: string;
  date: string | null;
  lines: { what: string; category: string; amount: number }[];
  total: number;
  paid: number | null;
  warnings: string[];
}

interface Line {
  description: string;
  category: string;
  amount_npr: string;
}

const WARNINGS: Record<string, Key> = {
  unsure: "Some numbers were hard to read. Compare every line with the bill.",
  no_total: "No total was found on the bill. Check that no line is missing.",
  no_date: "The date could not be read. Choose it yourself.",
  spread: "The discount, VAT or transport on the bill is shared over the lines, so each line shows what it really cost.",
  saved_before: "Your expenses already have this shop, date and total. This bill may be saved already.",
};

export function BillPhoto({ farm, cycles, onSaved }: { farm: number; cycles: { value: string | number; label: string }[]; onSaved: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [photo, setPhoto] = useState<string | null>(null);
  const [found, setFound] = useState<Read | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [date, setDate] = useState("");
  const [shop, setShop] = useState("");
  const [cycle, setCycle] = useState("");
  const [paid, setPaid] = useState("");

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
      const r = await upload<Read>(`/farms/${farm}/read-bill/`, form);
      setFound(r);
      if (r.is_bill) {
        setLines(r.lines.map((l) => ({ description: l.what, category: l.category, amount_npr: String(l.amount) })));
        setDate(r.date ?? "");
        setShop(r.shop);
        setPaid(r.paid == null ? "" : String(r.paid));
      }
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = ""; // the same photo can be chosen again
    }
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await postOnce(`/farms/${farm}/save-bill/`, { date, supplier: shop, cycle: cycle ? Number(cycle) : null, paid_npr: paid === "" ? null : paid, rows: lines });
      close();
      onSaved();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const change = (i: number, part: Partial<Line>) => setLines(lines.map((l, j) => (j === i ? { ...l, ...part } : l)));
  const sum = lines.reduce((s, l) => s + (Number(l.amount_npr) || 0), 0);
  const off = found?.is_bill && Math.abs(sum - found.total) > 1;

  return (
    <>
      <Button size="sm" variant="secondary" icon="camera" onClick={() => setOpen(true)}>
        {tr("Photo of a bill")}
      </Button>
      <input ref={input} type="file" accept="image/*" className="hidden" aria-label={tr("Photo of a bill")} onChange={(e) => read(e.target.files?.[0])} />
      <Modal open={open} onClose={close} title={tr("Expense from a bill")}>
        <div className="space-y-4">
          {photo && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={photo} alt={tr("Your bill")} className="max-h-64 w-full rounded-xl border border-line bg-stone-50 object-contain" />
          )}
          {!found?.is_bill && (
            <>
              <p className="text-sm text-stone-600">{tr("Take a photo of the whole bill in good light. The photo goes to Google Gemini, which copies the lines, and uses one AI question. KrishiOS does not keep the photo, and nothing is saved before you check it.")}</p>
              {found && <Alert tone="amber">{tr("No amounts were found in this photo. Take a sharper photo of the bill, or add the expense by hand.")}</Alert>}
              <Button icon="camera" disabled={busy} onClick={() => input.current?.click()}>
                {busy ? tr("Reading the bill…") : photo ? tr("Take another photo") : tr("Take or choose a photo")}
              </Button>
            </>
          )}
          {found?.is_bill && (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                save();
              }}
            >
              <p className="text-sm font-medium">{tr("AI can misread a number. Compare these lines with your bill.")}</p>
              {found.warnings.filter((w) => WARNINGS[w]).map((w) => (
                <Alert key={w} tone={w === "spread" ? "blue" : "amber"}>
                  {tr(WARNINGS[w])}
                </Alert>
              ))}
              <div className="grid gap-3 sm:grid-cols-2">
                <Label label={tr("Date")}>
                  <DateInput value={date} required onChange={setDate} />
                </Label>
                <Label label={tr("Shop or person")}>
                  <Input value={shop} maxLength={120} onChange={(e) => setShop(e.target.value)} />
                </Label>
              </div>
              <ul className="space-y-3">
                {lines.map((l, i) => (
                  <li key={i} className="grid grid-cols-2 gap-2 rounded-xl border border-line p-3">
                    <Input className="col-span-2" aria-label={tr("Item, line {n}", { n: i + 1 })} value={l.description} maxLength={200} onChange={(e) => change(i, { description: e.target.value })} />
                    <Select aria-label={tr("Category, line {n}", { n: i + 1 })} value={l.category} onChange={(e) => change(i, { category: e.target.value })}>
                      {CATEGORIES.map((c) => (
                        <option key={c.value} value={c.value}>
                          {tr(c.label)}
                        </option>
                      ))}
                    </Select>
                    <Input type="number" min="0.01" step="0.01" required aria-label={tr("Amount in Rs, line {n}", { n: i + 1 })} value={l.amount_npr} onChange={(e) => change(i, { amount_npr: e.target.value })} />
                    {lines.length > 1 && (
                      <button type="button" className="col-span-2 justify-self-end py-1 text-xs text-stone-500 underline hover:text-ink" onClick={() => setLines(lines.filter((_, j) => j !== i))}>
                        {tr("Leave this line out")}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
              <p className="flex justify-between text-sm font-medium">
                <span>{tr("Total of these lines")}</span>
                <span className="num">{npr(sum, 2)}</span>
              </p>
              {off && <Alert tone="amber">{tr("The total on the bill was read as {amount}. The lines do not add up to that.", { amount: npr(found.total, 2) })}</Alert>}
              <Label label={tr("Crop cycle")} hint={tr("Leave empty for whole-farm costs such as tools.")}>
                <Select value={cycle} onChange={(e) => setCycle(e.target.value)}>
                  <option value="">—</option>
                  {cycles.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </Select>
              </Label>
              <Label label={tr("Paid so far (Rs)")} hint={tr("Only if bought on credit (udharo). Leave empty if paid in full.")}>
                <Input type="number" min="0" step="0.01" value={paid} onChange={(e) => setPaid(e.target.value)} />
              </Label>
              {error != null && <ErrorNote error={error} />}
              <div className="flex flex-wrap gap-2">
                <Button type="submit" disabled={busy || !date}>
                  {busy ? tr("Saving…") : lines.length === 1 ? tr("Save 1 expense") : tr("Save {n} expenses", { n: lines.length })}
                </Button>
                <Button type="button" variant="ghost" disabled={busy} onClick={() => input.current?.click()}>
                  {tr("Take another photo")}
                </Button>
              </div>
            </form>
          )}
          {error != null && !found?.is_bill && <ErrorNote error={error} />}
        </div>
      </Modal>
    </>
  );
}
