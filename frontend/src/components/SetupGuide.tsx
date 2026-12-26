"use client";
// First steps on a new farm. Goes away when they are done, or when the person hides it.
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Icon } from "./Icon";
import { Button, Card, cx } from "./ui";
import { useFarm } from "@/lib/farm";
import { tr, type Key } from "@/lib/i18n";

export function SetupGuide({ hasCrops, hasCosts, onAddField }: { hasCrops: boolean; hasCosts: boolean; onAddField: () => void }) {
  const { farm, canEdit } = useFarm();
  const router = useRouter();
  const store = `krishios.setup.${farm.id}`;
  const [hidden, setHidden] = useState(true);
  useEffect(() => setHidden(localStorage.getItem(store) === "hidden"), [store]);

  const go = (path: string) => () => router.push(`/farms/${farm.id}${path}`);
  const steps: { done: boolean; title: Key; text: Key; button: Key; act: () => void }[] = [
    { done: !!farm.district, title: "Choose your district", text: "For the weather forecast and frost, rain and disease warnings.", button: "Choose", act: go("/weather") },
    { done: farm.fields.length > 0, title: "Add your fields", text: "How much land you have, and which part has irrigation.", button: "Add field", act: onAddField },
    { done: hasCrops, title: "Plan your crops", text: "Compare three plans for your land, water and budget, then approve one.", button: "Open planner", act: go("/planner") },
    { done: hasCosts, title: "Record your first expense", text: "Seeds, fertilizer or labour. This is how KrishiOS knows your real profit.", button: "Add expense", act: go("/expenses") },
  ];
  const done = steps.filter((s) => s.done).length;
  const next = steps.findIndex((s) => !s.done);
  if (!canEdit || hidden || next < 0) return null;

  return (
    <Card
      title={tr("Set up your farm")}
      icon="sprout"
      className="mb-4"
      actions={
        <>
          <span className="num text-sm text-stone-500">{tr("{n} of {total} done", { n: done, total: steps.length })}</span>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              localStorage.setItem(store, "hidden");
              setHidden(true);
            }}
          >
            {tr("Hide")}
          </Button>
        </>
      }
    >
      <ol className="divide-y divide-line">
        {steps.map((s, i) => (
          <li key={s.title} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
            <span className={cx("num flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[0.8125rem] font-semibold", s.done ? "bg-brand-600 text-white" : "border border-line text-stone-500")}>
              {s.done ? <Icon name="check" className="h-4 w-4" /> : i + 1}
            </span>
            <div className="min-w-0 flex-1 text-sm">
              <div className={cx("font-medium", s.done && "text-stone-500")}>{tr(s.title)}</div>
              {!s.done && <div className="text-stone-500">{tr(s.text)}</div>}
            </div>
            {!s.done && (
              <Button size="sm" variant={i === next ? "primary" : "secondary"} onClick={s.act}>
                {tr(s.button)}
              </Button>
            )}
          </li>
        ))}
      </ol>
    </Card>
  );
}
