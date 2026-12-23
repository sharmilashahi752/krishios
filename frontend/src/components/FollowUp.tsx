"use client";
// After a sick leaf: two tasks with one press, and the other photos of the same crop to see if it gets better.
import { useState } from "react";

import { Icon } from "@/components/Icon";
import { ProtectedImage } from "@/components/ProtectedImage";
import { Button, cx } from "@/components/ui";
import { orAlert, post } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { diseaseName, shortDate, today } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";
import type { Disease, Inspection, Task } from "@/lib/types";

const RECHECK_DAYS = 5; // the same as in backend/advisor/signals.py
const SHOWN = 6;

/** What the photo shows once the farm's own correction is counted. Null when nobody knows. */
export function realDisease(i: Inspection, diseases: Disease[]): Disease | null {
  if (i.feedback === "wrong") return diseases.find((d) => d.id === i.corrected_disease) ?? null;
  return i.status === "confident" || i.feedback === "correct" ? i.disease_detail : null;
}

function inDays(n: number) {
  const d = new Date(`${today()}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function FollowUp({ i, history, diseases, canEdit, onOpen }: { i: Inspection; history: Inspection[]; diseases: Disease[]; canEdit: boolean; onOpen?: (i: Inspection) => void }) {
  const { farm } = useFarm();
  const d = realDisease(i, diseases);
  const sick = d !== null && !d.is_healthy;
  const { data: tasks, reload } = useFetch<Task[]>(sick && canEdit ? `/tasks/?farm=${farm.id}&open=1` : null);
  const [busy, setBusy] = useState(false);

  const crop = d?.crop_name ?? i.crop_name;
  const others = history.filter((h) => h.id !== i.id && crop && h.crop_name === crop).slice(0, SHOWN);
  const wanted = d
    ? [
        { title: tr("Check {crop} for {disease}", { crop: td(crop ?? ""), disease: td(d.name) }), due_date: today() },
        { title: tr("Take a new photo of the {crop}", { crop: td(crop ?? "") }), due_date: inDays(RECHECK_DAYS) },
      ]
    : [];
  const missing = wanted.filter((w) => !tasks?.some((t) => t.title === w.title));

  async function add() {
    setBusy(true);
    await orAlert(async () => {
      for (const w of missing) await post("/tasks/", { farm: farm.id, cycle: i.cycle, ...w });
    });
    await reload();
    setBusy(false);
  }

  if (!others.length && !(sick && canEdit)) return null;
  return (
    <div className="space-y-3 rounded-2xl border border-line p-4 text-sm">
      {sick && canEdit && tasks && (
        <div className="space-y-2">
          <div className="font-semibold">{tr("Follow it until it is better")}</div>
          <p className="text-stone-600">{tr("Check the plants today, and take a new photo in {n} days to see if it is spreading.", { n: RECHECK_DAYS })}</p>
          {missing.length ? (
            <Button size="sm" variant="secondary" icon="plus" disabled={busy} onClick={add}>
              {tr("Add both to my tasks")}
            </Button>
          ) : (
            <span className="inline-flex items-center gap-1 text-stone-500">
              <Icon name="check" className="h-3.5 w-3.5" />
              {tr("In your tasks")}
            </span>
          )}
        </div>
      )}
      {others.length > 0 && (
        <div>
          <div className="mb-2 font-semibold">{tr("Other photos of this crop")}</div>
          <div className="flex gap-2 overflow-x-auto pb-1">
            {others.map((h) => {
              const r = realDisease(h, diseases);
              return (
                <button key={h.id} disabled={!onOpen} onClick={() => onOpen?.(h)} className="w-24 shrink-0 text-left">
                  <ProtectedImage path={h.image_url} className="aspect-square w-full rounded-xl border border-line object-cover" alt={tr("Leaf photo")} />
                  <div className="mt-1 text-xs text-stone-500">{shortDate(h.created_at)}</div>
                  <div className={cx("text-xs font-medium", r ? (r.is_healthy ? "text-brand-700" : "text-red-700") : "text-stone-500")}>{r ? diseaseName(r) : tr("Not sure")}</div>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
