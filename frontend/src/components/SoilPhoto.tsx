"use client";
// A photo of a soil laboratory's report -> the soil test form, filled in for the person to check. The photo goes to Google and is not kept.
import { useRef, useState } from "react";

import { ErrorNote } from "@/components/Billing";
import { RecordForm, type FieldSpec } from "@/components/RecordForm";
import { Alert, Button, Modal, Segmented } from "@/components/ui";
import { postOnce, upload } from "@/lib/api";
import { tr, type Key } from "@/lib/i18n";

interface Sample {
  name: string;
  values: Record<string, number | string | null>;
  notes: string[];
}
interface Read {
  is_report: boolean;
  lab: string;
  date: string | null;
  samples: Sample[];
  warnings: string[];
}

const NOTES: Record<string, Key> = {
  unsure: "Some numbers were hard to read. Compare every number with the report.",
  no_date: "The date could not be read. Choose it yourself.",
  strange: "A number that cannot be right for soil was left out. Look at the report and type it.",
  dose_unit: "The report gives a dose, but its land unit could not be read. Type the dose yourself.",
  phosphorus_unit: "Phosphorus is not in kg per hectare on this report, so it was left empty. Ask the laboratory for kg per hectare.",
  potassium_unit: "Potash is not in kg per hectare on this report, so it was left empty. Ask the laboratory for kg per hectare.",
  phosphorus_changed: "The report gives phosphorus as P. It was changed to P₂O₅ (times 2.29).",
  potassium_changed: "The report gives potash as K. It was changed to K₂O (times 1.2).",
  phosphorus_which: "The report does not say if phosphorus is P or P₂O₅. It was copied as it is. Ask the laboratory.",
  potassium_which: "The report does not say if potash is K or K₂O. It was copied as it is. Ask the laboratory.",
};

export function SoilPhoto({ farm, fields, field, onSaved }: { farm: number; fields: FieldSpec[]; field?: number; onSaved: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [photo, setPhoto] = useState<string | null>(null);
  const [found, setFound] = useState<Read | null>(null);
  const [n, setN] = useState("0");
  const sample = found?.is_report ? found.samples[Number(n)] : null;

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
    setN("0");
    setError(null);
    setBusy(true);
    try {
      const form = new FormData();
      form.append("image", file);
      setFound(await upload<Read>(`/farms/${farm}/read-soil-report/`, form));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = ""; // the same photo can be chosen again
    }
  }

  return (
    <>
      <Button size="sm" variant="secondary" icon="camera" onClick={() => setOpen(true)}>
        {tr("Photo of a report")}
      </Button>
      <input ref={input} type="file" accept="image/*" className="hidden" aria-label={tr("Photo of a report")} onChange={(e) => read(e.target.files?.[0])} />
      <Modal open={open} onClose={close} title={tr("Soil test from a photo")}>
        <div className="space-y-4">
          {photo && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={photo} alt={tr("Your report")} className="max-h-64 w-full rounded-xl border border-line bg-stone-50 object-contain" />
          )}
          {!sample && <p className="text-sm text-stone-600">{tr("Take a photo of the whole laboratory report in good light. The photo goes to Google Gemini, which copies the numbers, and uses one AI question. KrishiOS does not keep the photo, and nothing is saved before you check it.")}</p>}
          {found && !sample && <Alert tone="amber">{tr("No soil test numbers were found in this photo. Take a sharper photo, or type the numbers by hand.")}</Alert>}
          {error != null && <ErrorNote error={error} />}
          <Button icon="camera" variant={sample ? "ghost" : "primary"} disabled={busy} onClick={() => input.current?.click()}>
            {busy ? tr("Reading the report…") : photo ? tr("Take another photo") : tr("Take or choose a photo")}
          </Button>
          {found && sample && (
            <>
              <p className="text-sm font-medium">{tr("AI can misread a number. Compare every number with your report.")}</p>
              {[...found.warnings, ...sample.notes].map((w) => NOTES[w] && (
                <Alert key={w} tone="amber">
                  {tr(NOTES[w])}
                </Alert>
              ))}
              {found.samples.length > 1 && (
                <div>
                  <p className="mb-1.5 text-sm font-medium">{tr("The report has {n} samples. Choose the one for your field.", { n: found.samples.length })}</p>
                  <Segmented value={n} onChange={setN} options={found.samples.map((s, i) => ({ value: String(i), label: s.name || String(i + 1) }))} />
                </div>
              )}
              <RecordForm
                key={`${photo}${n}`}
                fields={fields}
                initial={{ field, dose_per: "ha", lab: found.lab, date: found.date ?? "", ...sample.values }}
                onSubmit={(v) => postOnce("/soil-tests/", v)}
                onDone={() => (close(), onSaved())}
              />
            </>
          )}
        </div>
      </Modal>
    </>
  );
}
