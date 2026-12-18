"use client";
import { useRef, useState, type DragEvent } from "react";

import { Icon } from "@/components/Icon";
import { ProtectedImage } from "@/components/ProtectedImage";
import { Alert, Badge, Button, Card, cx, Label, Loading, Modal, PageHeader, Select, Status, Textarea } from "@/components/ui";
import { del, post, upload } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { labelize, pct } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { Crop, Disease, Inspection } from "@/lib/types";
import { useCycleOptions } from "@/lib/useCycles";

interface ModelStatus {
  available: boolean;
  error: string | null;
  classes: number;
  version: string | null;
  threshold: number;
}

const STATUS: Record<Inspection["status"], { tone: "green" | "amber" | "red" | "stone"; label: string }> = {
  confident: { tone: "green", label: "Confident" },
  uncertain: { tone: "amber", label: "Inspect further" },
  no_model: { tone: "stone", label: "Saved (no model yet)" },
  failed: { tone: "red", label: "Could not read" },
};

function resultTone(i: Inspection) {
  if (i.status !== "confident") return STATUS[i.status].tone;
  return i.disease_detail?.is_healthy ? "green" : "red";
}

function ResultView({ i, canEdit, diseases, onChange }: { i: Inspection; canEdit: boolean; diseases: Disease[]; onChange: (i: Inspection | null) => void }) {
  const d = i.disease_detail;
  const [wrong, setWrong] = useState(false);
  const [corrected, setCorrected] = useState<string>("");
  const [notes, setNotes] = useState(i.notes);

  async function feedback(fb: "correct" | "wrong") {
    onChange(await post<Inspection>(`/inspections/${i.id}/feedback/`, { feedback: fb, corrected_disease: corrected ? Number(corrected) : null, notes }));
    setWrong(false);
  }

  return (
    <div className="grid gap-5 md:grid-cols-[220px_1fr]">
      <ProtectedImage path={i.image_url} className="aspect-square w-full rounded-2xl border border-line object-cover" alt="Leaf photo" />
      <div className="min-w-0 space-y-4">
        <div>
          <Status tone={resultTone(i)}>{STATUS[i.status].label}</Status>
          <h3 className="mt-1 text-xl font-semibold">
            {d ? `${d.crop_name ?? ""} · ${d.name}` : i.predicted_label ? labelize(i.predicted_label) : i.status === "no_model" ? "Photo saved" : "No result"}
          </h3>
          {d?.pathogen && <p className="text-sm text-stone-500">{d.pathogen}</p>}
        </div>

        {i.confidence != null && (
          <div>
            <div className="mb-1 flex justify-between text-sm">
              <span className="text-stone-600">Model confidence</span>
              <span className="num font-semibold">{pct(i.confidence, 1)}</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-stone-100">
              <div className={cx("h-full rounded-full", i.status === "confident" ? "bg-brand-500" : "bg-amber-400")} style={{ width: `${i.confidence * 100}%` }} />
            </div>
          </div>
        )}

        {i.reasons.length > 0 && (
          <Alert tone={i.status === "no_model" ? "blue" : "amber"}>
            <ul className="list-disc space-y-0.5 pl-4">
              {i.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
            {i.status === "uncertain" && <p className="mt-1 font-medium">Please inspect the plant closely, take another photo, or ask an agriculture technician before treating.</p>}
          </Alert>
        )}
        {(i.quality.warnings?.length ?? 0) > 0 && (
          <div className="text-sm text-stone-600">
            <div className="font-medium text-ink">Photo tips</div>
            <ul className="list-disc pl-5">
              {i.quality.warnings!.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        {i.top_k.length > 1 && (
          <div>
            <div className="mb-1.5 text-sm font-medium">Other possibilities</div>
            <ul className="space-y-1 text-sm">
              {i.top_k.slice(1).map((t) => (
                <li key={t.label} className="flex justify-between">
                  <span>{labelize(t.label)}</span>
                  <span className="num text-stone-500">{pct(t.confidence, 1)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {d && !d.is_healthy && (
          <div className="space-y-3 rounded-2xl border border-line bg-stone-50/60 p-4 text-sm">
            <div>
              <div className="font-semibold">Symptoms</div>
              <p className="text-stone-600">{d.symptoms}</p>
            </div>
            <div>
              <div className="font-semibold">What to do now</div>
              <p className="text-stone-600">{d.management}</p>
            </div>
            <div>
              <div className="font-semibold">Prevent it next time</div>
              <p className="text-stone-600">{d.prevention}</p>
            </div>
            <p className="text-xs text-stone-400">{d.source}</p>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3 text-xs text-stone-500">
          {new Date(i.created_at).toLocaleString()} {i.created_by_name && `· ${i.created_by_name}`} {i.model_version && `· model ${i.model_version}`}
          {i.feedback && <Badge tone={i.feedback === "correct" ? "green" : "red"}>{i.feedback === "correct" ? "Confirmed by farm" : `Marked wrong${i.corrected_disease_name ? `: ${i.corrected_disease_name}` : ""}`}</Badge>}
        </div>

        {canEdit && (
          <div className="space-y-2">
            {wrong ? (
              <>
                <Label label="What was it really? (optional)">
                  <Select value={corrected} onChange={(e) => setCorrected(e.target.value)}>
                    <option value="">Not sure</option>
                    {diseases.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.crop_name} · {x.name}
                      </option>
                    ))}
                  </Select>
                </Label>
                <Textarea rows={2} placeholder="Notes, e.g. what the technician said" value={notes} onChange={(e) => setNotes(e.target.value)} />
                <div className="flex gap-2">
                  <Button size="sm" variant="danger" onClick={() => feedback("wrong")}>
                    Save correction
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setWrong(false)}>
                    Cancel
                  </Button>
                </div>
              </>
            ) : (
              i.status !== "no_model" &&
              i.status !== "failed" && (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" icon="check" onClick={() => feedback("correct")}>
                    Result was right
                  </Button>
                  <Button size="sm" variant="secondary" icon="close" onClick={() => setWrong(true)}>
                    Result was wrong
                  </Button>
                </div>
              )
            )}
            <Button
              size="sm"
              variant="ghost"
              icon="trash"
              onClick={async () => {
                if (!confirm("Delete this photo?")) return;
                await del(`/inspections/${i.id}/`);
                onChange(null);
              }}
            >
              Delete photo
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

export default function VisionPage() {
  const { farm, canEdit } = useFarm();
  const { data: status } = useFetch<ModelStatus>("/vision/status/");
  const { data: crops } = useFetch<Crop[]>("/crops/");
  const { data: diseases } = useFetch<Disease[]>("/diseases/");
  const { data: history, reload } = useFetch<Inspection[]>(`/inspections/?farm=${farm.id}`);
  const { cycles } = useCycleOptions(farm.id);
  const active = cycles.filter((c) => c.status !== "closed");

  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [cycle, setCycle] = useState("");
  const [crop, setCrop] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Inspection | null>(null);
  const [open, setOpen] = useState<Inspection | null>(null);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  function pick(f: File | undefined) {
    if (!f) return;
    if (!f.type.startsWith("image/")) return setError("Please choose a photo (JPG or PNG).");
    setError(null);
    setFile(f);
    setResult(null);
    if (preview) URL.revokeObjectURL(preview);
    setPreview(URL.createObjectURL(f));
  }

  async function check() {
    if (!file) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("farm", String(farm.id));
    form.append("image", file);
    if (cycle) form.append("cycle", cycle);
    else if (crop) form.append("crop", crop);
    try {
      const r = await upload<Inspection>("/inspections/", form);
      setResult(r);
      reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    pick(e.dataTransfer.files?.[0]);
  };

  return (
    <>
      <PageHeader title="Disease check" subtitle="Take a clear photo of one affected leaf in daylight. Krishi Vision suggests a possible disease and tells you when it is not sure." />
      {status && !status.available && (
        <div className="mb-4">
          <Alert tone="blue">
            The disease model is not installed yet, so photos are saved and checked for quality only. {status.error} Train it with <code className="rounded bg-white/70 px-1">ml/train_disease_model.py</code> (see README).
          </Alert>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="New photo" icon="camera" className="lg:col-span-2">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={onDrop}
            onClick={() => input.current?.click()}
            className={cx(
              "flex aspect-[4/3] cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed text-center transition",
              drag ? "border-brand-400 bg-brand-50" : "border-stone-200 bg-stone-50/60 hover:border-brand-300 hover:bg-brand-50/40",
            )}
          >
            {preview ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={preview} alt="Selected leaf" className="h-full w-full object-cover" />
            ) : (
              <>
                <span className="mb-3 inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-brand-600 shadow-sm">
                  <Icon name="upload" className="h-6 w-6" />
                </span>
                <span className="font-medium">Take or upload a photo</span>
                <span className="mt-1 text-sm text-stone-500">JPG or PNG, up to 8 MB</span>
              </>
            )}
          </div>
          <input ref={input} type="file" accept="image/*" capture="environment" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />

          <div className="mt-4 space-y-3">
            <Label label="Crop cycle (optional)" hint="Helps the model check that the photo matches the crop.">
              <Select value={cycle} onChange={(e) => setCycle(e.target.value)}>
                <option value="">Not linked</option>
                {active.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.crop_name} – {c.start_date}
                    {c.field_name ? ` (${c.field_name})` : ""}
                  </option>
                ))}
              </Select>
            </Label>
            {!cycle && (
              <Label label="Crop (optional)">
                <Select value={crop} onChange={(e) => setCrop(e.target.value)}>
                  <option value="">Not sure</option>
                  {crops?.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </Select>
              </Label>
            )}
            {error && <Alert>{error}</Alert>}
            <Button className="w-full" icon="vision" disabled={!file || busy} onClick={check}>
              {busy ? "Checking…" : "Check photo"}
            </Button>
          </div>
        </Card>

        <Card title="Result" icon="vision" className="lg:col-span-3">
          {result ? (
            <ResultView i={result} canEdit={canEdit} diseases={diseases ?? []} onChange={(r) => (setResult(r), reload())} />
          ) : (
            <div className="flex h-full min-h-60 flex-col items-center justify-center text-center text-sm text-stone-500">
              <Icon name="leaf" className="mb-2 h-8 w-8 text-stone-300" />
              The result appears here after you check a photo.
              <ul className="mt-4 space-y-1 text-left text-[0.8125rem]">
                <li>• One leaf, filling most of the frame</li>
                <li>• Daylight, no flash, not in harsh sun</li>
                <li>• Hold steady and tap to focus</li>
              </ul>
            </div>
          )}
        </Card>
      </div>

      <div className="mt-6">
        <Card title="Inspection history" icon="clock">
          {!history ? (
            <Loading />
          ) : history.length === 0 ? (
            <p className="text-sm text-stone-600">No photos checked yet.</p>
          ) : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {history.map((h) => (
                <button key={h.id} onClick={() => setOpen(h)} className="group overflow-hidden rounded-2xl border border-line bg-white text-left transition hover:border-brand-300 hover:shadow-[0_10px_30px_-12px_rgba(22,137,74,0.35)]">
                  <ProtectedImage path={h.image_url} className="aspect-square w-full object-cover" />
                  <div className="p-3">
                    <div className="truncate text-sm font-medium">{h.disease_detail ? h.disease_detail.name : h.predicted_label ? labelize(h.predicted_label) : "Photo"}</div>
                    <div className="mt-0.5 flex items-center justify-between">
                      <Status tone={resultTone(h)}>{h.status === "confident" ? pct(h.confidence) : STATUS[h.status].label}</Status>
                    </div>
                    <div className="mt-1 text-xs text-stone-500">
                      {h.crop_name ?? ""} · {new Date(h.created_at).toLocaleDateString()}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Modal open={open !== null} onClose={() => setOpen(null)} title="Inspection" wide>
        {open && (
          <ResultView
            i={open}
            canEdit={canEdit}
            diseases={diseases ?? []}
            onChange={(r) => {
              setOpen(r);
              reload();
            }}
          />
        )}
      </Modal>
    </>
  );
}
