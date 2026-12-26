"use client";
import { useMemo, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { Icon } from "@/components/Icon";
import { RecordForm } from "@/components/RecordForm";
import { Badge, Button, Card, Input, Loading, Modal, PageHeader, Segmented } from "@/components/ui";
import { patch, post } from "@/lib/api";
import { useRequireUser } from "@/lib/auth";
import { useFetch } from "@/lib/hooks";
import type { Crop, Disease } from "@/lib/types";
import { diseaseName } from "@/lib/format";
import { getLang, td, tr } from "@/lib/i18n";

const SEV = { low: "green", medium: "amber", high: "red" } as const;

export default function DiseasesPage() {
  const user = useRequireUser();
  const { data: diseases, reload } = useFetch<Disease[]>(user ? "/diseases/" : null);
  const { data: crops } = useFetch<Crop[]>(user ? "/crops/" : null);
  const [crop, setCrop] = useState("all");
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState<Disease | "new" | null>(null);
  const admin = !!user?.is_staff;

  const shown = useMemo(
    () =>
      (diseases ?? []).filter(
        (d) => (crop === "all" || d.crop_name === crop) && (!q || `${d.name} ${d.name_ne} ${d.symptoms} ${d.pathogen} ${td(d.name)} ${td(d.symptoms)}`.toLowerCase().includes(q.toLowerCase())),
      ),
    [diseases, crop, q],
  );

  return (
    <AppShell>
      <div className="w-full">
        <PageHeader
          title={tr("Disease library")}
          subtitle={tr("The diseases Krishi Vision can recognise, with symptoms and what to do. Guidance is general: follow pesticide labels and ask your local Agriculture Knowledge Centre.")}
          actions={admin && <Button icon="plus" onClick={() => setEditing("new")}>{tr("New entry")}</Button>}
        />
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Segmented value={crop} onChange={setCrop} options={[{ value: "all", label: tr("All crops") }, ...(crops ?? []).map((c) => ({ value: c.name, label: td(c.name) }))]} />
          <div className="relative ml-auto w-full max-w-xs">
            <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-stone-500" />
            <Input aria-label={tr("Search symptoms…")} value={q} onChange={(e) => setQ(e.target.value)} placeholder={tr("Search symptoms…")} className="pl-9" />
          </div>
        </div>
        {!diseases ? (
          <Loading />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {shown.map((d) => (
              <Card key={d.id} className="flex flex-col">
                <div className="mb-3 flex items-start justify-between gap-2">
                  <div>
                    <div className="text-xs font-medium text-brand-700">{td(d.crop_name)}</div>
                    <h3 className="text-[1rem] font-semibold">
                      {diseaseName(d)} <span className="font-normal text-stone-500">{getLang() === "ne" ? d.name : d.name_ne}</span>
                    </h3>
                    {d.pathogen && <p className="text-xs text-stone-500">{d.pathogen}</p>}
                  </div>
                  {d.is_healthy ? <Badge tone="green">{tr("healthy")}</Badge> : <Badge tone={SEV[d.severity]}>{tr("{level} risk", { level: td(d.severity) })}</Badge>}
                </div>
                <div className="space-y-2 text-sm text-stone-600">
                  <p>
                    <span className="font-medium text-ink">{tr("Symptoms.")} </span>
                    {td(d.symptoms)}
                  </p>
                  {!d.is_healthy && (
                    <>
                      <p>
                        <span className="font-medium text-ink">{tr("What to do.")} </span>
                        {td(d.management)}
                      </p>
                      <p>
                        <span className="font-medium text-ink">{tr("Prevention.")} </span>
                        {td(d.prevention)}
                      </p>
                    </>
                  )}
                </div>
                <div className="mt-auto flex items-center justify-between pt-3 text-[0.6875rem] text-stone-500">
                  <code>{d.label}</code>
                  {admin && (
                    <Button size="sm" variant="ghost" onClick={() => setEditing(d)}>
                      {tr("Edit")}
                    </Button>
                  )}
                </div>
              </Card>
            ))}
          </div>
        )}
        <Modal open={editing !== null} onClose={() => setEditing(null)} title={editing === "new" ? tr("New disease entry") : tr("Edit disease entry")} wide>
          {editing !== null && (
            <RecordForm
              fields={[
                { name: "crop", label: tr("Crop"), type: "select", options: (crops ?? []).map((c) => ({ value: c.id, label: td(c.name) })) },
                { name: "label", label: tr("Model class label"), required: true, hint: tr("Must match a class in ml_models/labels.json, e.g. Tomato___Early_blight") },
                { name: "name", label: tr("Name"), required: true },
                { name: "name_ne", label: tr("Nepali name") },
                { name: "is_healthy", label: tr("This class means the leaf is healthy"), type: "checkbox" },
                { name: "pathogen", label: tr("Cause / pathogen") },
                { name: "severity", label: tr("Severity"), type: "select", required: true, options: [{ value: "low", label: tr("Low") }, { value: "medium", label: tr("Medium") }, { value: "high", label: tr("High") }] },
                { name: "symptoms", label: tr("Symptoms"), type: "textarea" },
                { name: "management", label: tr("What to do"), type: "textarea" },
                { name: "prevention", label: tr("Prevention"), type: "textarea" },
                { name: "source", label: tr("Source") },
              ]}
              initial={editing === "new" ? { severity: "medium" } : (editing as unknown as Record<string, unknown>)}
              onSubmit={(v) => (editing === "new" ? post("/diseases/", v) : patch(`/diseases/${editing.id}/`, v))}
              onDone={() => {
                setEditing(null);
                reload();
              }}
            />
          )}
        </Modal>
      </div>
    </AppShell>
  );
}
