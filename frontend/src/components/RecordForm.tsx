"use client";
// A small form builder so every diary page can declare its fields instead of
// repeating the same input code.
import { Fragment, useState, type FormEvent, type ReactNode } from "react";

import { ErrorNote } from "./Billing";
import { DateInput } from "./DateInput";
import { Button, Input, Label, Select, Textarea } from "./ui";
import { tr } from "@/lib/i18n";

export type FieldSpec = {
  name: string;
  label: string;
  type?: "text" | "number" | "date" | "select" | "textarea" | "checkbox";
  options?: { value: string | number; label: string }[];
  required?: boolean;
  step?: string;
  hint?: string;
  placeholder?: string;
  /** Something below the input that can fill it in. */
  tool?: (fill: (v: unknown) => void) => ReactNode;
};

export function RecordForm({
  fields,
  initial,
  submitLabel = tr("Save"),
  onSubmit,
  onDone,
}: {
  fields: FieldSpec[];
  initial: Record<string, unknown>;
  submitLabel?: string;
  onSubmit: (values: Record<string, unknown>) => Promise<unknown>;
  onDone?: () => void;
}) {
  const [values, setValues] = useState<Record<string, unknown>>(initial);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const set = (k: string, v: unknown) => setValues((s) => ({ ...s, [k]: v }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const clean: Record<string, unknown> = {};
    for (const f of fields) {
      let v = values[f.name];
      if (v === "" && !f.required) v = !f.type || f.type === "text" || f.type === "textarea" ? "" : null;
      if (f.type === "number" && v !== null && v !== "" && v !== undefined) v = Number(v);
      if (f.type === "select" && v !== null && v !== "" && f.options?.every((o) => typeof o.value === "number")) v = Number(v);
      clean[f.name] = v;
    }
    try {
      await onSubmit(clean);
      onDone?.();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      {fields.map((f) => {
        const v = values[f.name];
        if (f.type === "checkbox")
          return (
            <label key={f.name} className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={!!v} onChange={(e) => set(f.name, e.target.checked)} />
              {f.label}
            </label>
          );
        return (
          <Fragment key={f.name}>
          <Label label={f.required ? f.label : tr("{label} (optional)", { label: f.label })} hint={f.hint}>
            {f.type === "select" ? (
              <Select value={(v as string) ?? ""} required={f.required} onChange={(e) => set(f.name, e.target.value)}>
                {!f.required && <option value="">—</option>}
                {f.required && v === undefined && <option value="">{tr("Choose…")}</option>}
                {f.options?.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            ) : f.type === "textarea" ? (
              <Textarea rows={3} value={(v as string) ?? ""} required={f.required} onChange={(e) => set(f.name, e.target.value)} />
            ) : f.type === "date" ? (
              <DateInput value={(v as string) ?? ""} required={f.required} onChange={(d) => set(f.name, d)} />
            ) : (
              <Input
                type={f.type ?? "text"}
                step={f.step ?? (f.type === "number" ? "any" : undefined)}
                value={(v as string) ?? ""}
                required={f.required}
                placeholder={f.placeholder}
                onChange={(e) => set(f.name, e.target.value)}
              />
            )}
          </Label>
          {f.tool?.((x) => set(f.name, x))}
          </Fragment>
        );
      })}
      {error != null && <ErrorNote error={error} />}
      <div className="flex justify-end gap-2 pt-2">
        <Button type="submit" disabled={busy}>
          {busy ? tr("Saving…") : submitLabel}
        </Button>
      </div>
    </form>
  );
}
