"use client";
import { useEffect, useRef, useState, type DragEvent } from "react";

import { ErrorNote, UsageLeft } from "@/components/Billing";
import { FollowUp } from "@/components/FollowUp";
import { Icon } from "@/components/Icon";
import { NearbyDiseases } from "@/components/NearbyDiseases";
import { SecondOpinion } from "@/components/SecondOpinion";
import { ProtectedImage } from "@/components/ProtectedImage";
import { Alert, Badge, Button, Card, cx, Label, Loading, Modal, PageHeader, Select, Status, Textarea } from "@/components/ui";
import { del, post, orAlert } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { dateTime, day, diseaseName, labelize, pct, shortDate } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { checkOrWait, onSent } from "@/lib/offline";
import type { Crop, Disease, Inspection } from "@/lib/types";
import { useCycleOptions } from "@/lib/useCycles";
import { td, tr, trx, type Key } from "@/lib/i18n";

interface ModelStatus {
  available: boolean;
  error: string | null;
  classes: number;
  version: string | null;
  threshold: number;
  second_opinion: boolean;
}

const STATUS: Record<Inspection["status"], { tone: "green" | "amber" | "red" | "stone"; label: Key }> = {
  confident: { tone: "green", label: "Confident" },
  uncertain: { tone: "amber", label: "Inspect further" },
  no_model: { tone: "stone", label: "Saved (no model yet)" },
  failed: { tone: "red", label: "Could not read" },
};

function resultTone(i: Inspection) {
  if (i.status !== "confident") return STATUS[i.status].tone;
  return i.disease_detail?.is_healthy ? "green" : "red";
}

function ResultView({ i, canEdit, gemini, diseases, history, onOpen, onChange }: { i: Inspection; history: Inspection[]; onOpen: (i: Inspection) => void; canEdit: boolean; gemini: boolean; diseases: Disease[]; onChange: (i: Inspection | null) => void }) {
  const d = i.disease_detail;
  const [wrong, setWrong] = useState(false);
  const [corrected, setCorrected] = useState<string>("");
  const [notes, setNotes] = useState(i.notes);

  async function feedback(fb: "correct" | "wrong") {
    await orAlert(async () => {
      onChange(await post<Inspection>(`/inspections/${i.id}/feedback/`, { feedback: fb, corrected_disease: corrected ? Number(corrected) : null, notes }));
      setWrong(false);
    });
  }

  return (
    <div className="grid gap-5 md:grid-cols-[220px_1fr]">
      <ProtectedImage path={i.image_url} className="aspect-square w-full rounded-2xl border border-line object-cover" alt={tr("Leaf photo")} />
      <div className="min-w-0 space-y-4">
        <div>
          <Status tone={resultTone(i)}>{tr(STATUS[i.status].label)}</Status>
          <h3 className="mt-1 text-xl font-semibold">
            {d ? `${td(d.crop_name) ?? ""} · ${diseaseName(d)}` : i.predicted_label ? td(labelize(i.predicted_label)) : i.status === "no_model" ? tr("Photo saved") : tr("No result")}
          </h3>
          {d?.pathogen && <p className="text-sm text-stone-500">{d.pathogen}</p>}
        </div>

        {i.confidence != null && (
          <div>
            <div className="mb-1 flex justify-between text-sm">
              <span className="text-stone-600">{tr("Model confidence")}</span>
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
                <li key={r}>{td(r)}</li>
              ))}
            </ul>
            {i.status === "uncertain" && <p className="mt-1 font-medium">{tr("Please inspect the plant closely, take another photo, or ask an agriculture technician before treating.")}</p>}
          </Alert>
        )}
        {(i.quality.warnings?.length ?? 0) > 0 && (
          <div className="text-sm text-stone-600">
            <div className="font-medium text-ink">{tr("Photo tips")}</div>
            <ul className="list-disc pl-5">
              {i.quality.warnings!.map((w) => (
                <li key={w}>{td(w)}</li>
              ))}
            </ul>
          </div>
        )}

        {i.status !== "failed" && (gemini || i.second_opinion) && <SecondOpinion i={i} diseases={diseases} onChange={onChange} />}

        {i.top_k.length > 1 && (
          <div>
            <div className="mb-1.5 text-sm font-medium">{tr("Other possibilities")}</div>
            <ul className="space-y-1 text-sm">
              {i.top_k.slice(1).map((t) => (
                <li key={t.label} className="flex justify-between">
                  <span>{td(labelize(t.label))}</span>
                  <span className="num text-stone-500">{pct(t.confidence, 1)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {d && !d.is_healthy && (
          <div className="space-y-3 rounded-2xl border border-line bg-stone-50/60 p-4 text-sm">
            <div>
              <div className="font-semibold">{tr("Symptoms")}</div>
              <p className="text-stone-600">{td(d.symptoms)}</p>
            </div>
            <div>
              <div className="font-semibold">{tr("What to do now")}</div>
              <p className="text-stone-600">{td(d.management)}</p>
            </div>
            <div>
              <div className="font-semibold">{tr("Prevent it next time")}</div>
              <p className="text-stone-600">{td(d.prevention)}</p>
            </div>
            <p className="text-xs text-stone-500">{td(d.source)}</p>
          </div>
        )}

        <FollowUp key={i.id} i={i} history={history} diseases={diseases} canEdit={canEdit} onOpen={onOpen} />

        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3 text-xs text-stone-500">
          {dateTime(i.created_at)} {i.created_by_name && `· ${i.created_by_name}`} {i.model_version && tr("· model {version}", { version: i.model_version })}
          {i.feedback && <Badge tone={i.feedback === "correct" ? "green" : "red"}>{i.feedback === "correct" ? tr("Confirmed by farm") : i.corrected_disease_name ? tr("Marked wrong: {name}", { name: td(i.corrected_disease_name) }) : tr("Marked wrong")}</Badge>}
        </div>

        {canEdit && (
          <div className="space-y-2">
            {wrong ? (
              <>
                <Label label={tr("What was it really? (optional)")}>
                  <Select value={corrected} onChange={(e) => setCorrected(e.target.value)}>
                    <option value="">{tr("Not sure")}</option>
                    {diseases.map((x) => (
                      <option key={x.id} value={x.id}>
                        {td(x.crop_name)} · {diseaseName(x)}
                      </option>
                    ))}
                  </Select>
                </Label>
                <Textarea rows={2} placeholder={tr("Notes, e.g. what the technician said")} value={notes} onChange={(e) => setNotes(e.target.value)} />
                <div className="flex gap-2">
                  <Button size="sm" variant="danger" onClick={() => feedback("wrong")}>
                    {tr("Save correction")}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setWrong(false)}>
                    {tr("Cancel")}
                  </Button>
                </div>
              </>
            ) : (
              i.status !== "no_model" &&
              i.status !== "failed" && (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" icon="check" onClick={() => feedback("correct")}>
                    {tr("Result was right")}
                  </Button>
                  <Button size="sm" variant="secondary" icon="close" onClick={() => setWrong(true)}>
                    {tr("Result was wrong")}
                  </Button>
                </div>
              )
            )}
            <Button
              size="sm"
              variant="ghost"
              icon="trash"
              onClick={async () => {
                if (!confirm(tr("Delete this photo?"))) return;
                await orAlert(async () => {
                  await del(`/inspections/${i.id}/`);
                  onChange(null);
                });
              }}
            >
              {tr("Delete photo")}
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
  const [error, setError] = useState<unknown>(null);
  const [result, setResult] = useState<Inspection | null>(null);
  const [open, setOpen] = useState<Inspection | null>(null);
  const [kept, setKept] = useState(false);
  useEffect(() => onSent(() => (setKept(false), reload())), [reload]);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  function pick(f: File | undefined) {
    if (!f) return;
    if (!f.type.startsWith("image/")) return setError(new Error(tr("Please choose a photo (JPG or PNG).")));
    setError(null);
    setFile(f);
    setResult(null);
    setKept(false);
    if (preview) URL.revokeObjectURL(preview);
    setPreview(URL.createObjectURL(f));
  }

  async function check() {
    if (!file) return;
    setBusy(true);
    setError(null);
    const body = { farm: farm.id, ...(cycle ? { cycle } : crop ? { crop } : {}) };
    const of = active.find((c) => String(c.id) === cycle)?.crop_name ?? crops?.find((c) => String(c.id) === crop)?.name;
    try {
      const r = await checkOrWait<Inspection>("/inspections/", body, file, [tr("Leaf photo"), of && td(of), dateTime(new Date().toISOString())].filter(Boolean).join(", "));
      setResult(r);
      if (r) return reload();
      setKept(true);
      setFile(null); // so that it is not kept twice
      setPreview(null);
    } catch (e) {
      setError(e);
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
      <PageHeader title={tr("Disease check")} subtitle={tr("Take a clear photo of one affected leaf in daylight. Krishi Vision suggests a possible disease and tells you when it is not sure.")} />
      {status && !status.available && (
        <div className="mb-4">
          <Alert tone="blue">
            {tr("The disease model is not installed yet, so photos are saved and checked for quality only.")} {td(status.error)}{" "}
            {trx("Train it with {script} (see README).", { script: <code className="rounded bg-white/70 px-1">ml/train_disease_model.py</code> })}
          </Alert>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        <Card title={tr("New photo")} icon="camera" className="lg:col-span-2">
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
              <img src={preview} alt={tr("Selected leaf")} className="h-full w-full object-cover" />
            ) : (
              <>
                <span className="mb-3 inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-brand-600 shadow-sm">
                  <Icon name="upload" className="h-6 w-6" />
                </span>
                <span className="font-medium">{tr("Take or upload a photo")}</span>
                <span className="mt-1 text-sm text-stone-500">{tr("JPG or PNG, up to 8 MB")}</span>
              </>
            )}
          </div>
          <input ref={input} type="file" accept="image/*" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />

          <div className="mt-4 space-y-3">
            <Label label={tr("Crop cycle (optional)")} hint={tr("Helps the model check that the photo matches the crop.")}>
              <Select value={cycle} onChange={(e) => setCycle(e.target.value)}>
                <option value="">{tr("Not linked")}</option>
                {active.map((c) => (
                  <option key={c.id} value={c.id}>
                    {td(c.crop_name)} – {day(c.start_date)}
                    {c.field_name ? ` (${c.field_name})` : ""}
                  </option>
                ))}
              </Select>
            </Label>
            {!cycle && (
              <Label label={tr("Crop (optional)")}>
                <Select value={crop} onChange={(e) => setCrop(e.target.value)}>
                  <option value="">{tr("Not sure")}</option>
                  {crops?.map((c) => (
                    <option key={c.id} value={c.id}>
                      {td(c.name)}
                    </option>
                  ))}
                </Select>
              </Label>
            )}
            {error != null && <ErrorNote error={error} />}
            <Button className="w-full" icon="vision" disabled={!file || busy} onClick={check}>
              {busy ? tr("Checking…") : tr("Check photo")}
            </Button>
            {error == null && <UsageLeft org={farm.organization} kind="leaf_photos" refresh={result?.id} />}
          </div>
        </Card>

        <Card title={tr("Result")} icon="vision" className="lg:col-span-3">
          {result ? (
            <ResultView i={result} canEdit={canEdit} gemini={status?.second_opinion ?? false} diseases={diseases ?? []} history={history ?? []} onOpen={setOpen} onChange={(r) => (setResult(r), reload())} />
          ) : (
            <div className="flex h-full min-h-60 flex-col items-center justify-center text-center text-sm text-stone-500">
              {kept && <Alert tone="blue">{tr("The photo is kept on this phone. It is checked when you are online again, and the result comes under Inspection history.")}</Alert>}
              <Icon name="leaf" className="mb-2 h-8 w-8 text-stone-300" />
              {tr("The result appears here after you check a photo.")}
              <ul className="mt-4 space-y-1 text-left text-[0.8125rem]">
                <li>{tr("• One leaf, filling most of the frame")}</li>
                <li>{tr("• Daylight, no flash, not in harsh sun")}</li>
                <li>{tr("• Hold steady and tap to focus")}</li>
              </ul>
            </div>
          )}
        </Card>
      </div>

      <NearbyDiseases />

      <div className="mt-6">
        <Card title={tr("Inspection history")} icon="clock">
          {!history ? (
            <Loading />
          ) : history.length === 0 ? (
            <p className="text-sm text-stone-600">{tr("No photos checked yet.")}</p>
          ) : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {history.map((h) => (
                <button key={h.id} onClick={() => setOpen(h)} className="group overflow-hidden rounded-2xl border border-line bg-white text-left transition hover:border-brand-300 hover:shadow-[0_10px_30px_-12px_rgba(22,137,74,0.35)]">
                  <ProtectedImage path={h.image_url} className="aspect-square w-full object-cover" />
                  <div className="p-3">
                    <div className="truncate text-sm font-medium">{h.disease_detail ? diseaseName(h.disease_detail) : h.predicted_label ? td(labelize(h.predicted_label)) : tr("Photo")}</div>
                    <div className="mt-0.5 flex items-center justify-between">
                      <Status tone={resultTone(h)}>{h.status === "confident" ? pct(h.confidence) : tr(STATUS[h.status].label)}</Status>
                    </div>
                    <div className="mt-1 text-xs text-stone-500">
                      {td(h.crop_name) ?? ""} · {shortDate(h.created_at)}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )}
        </Card>
      </div>

      <Modal open={open !== null} onClose={() => setOpen(null)} title={tr("Inspection")} wide>
        {open && (
          <ResultView
            key={open.id}
            i={open}
            canEdit={canEdit}
            gemini={status?.second_opinion ?? false}
            diseases={diseases ?? []}
            history={history ?? []}
            onOpen={setOpen}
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
