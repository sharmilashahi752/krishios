"use client";
// What to do first on a page that cannot be used yet, with the way there.
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui";
import { useFarm } from "@/lib/farm";
import { tr } from "@/lib/i18n";

export function NextStep({ text, links = [] }: { text: string; links?: { href: string; label: string }[] }) {
  const router = useRouter();
  return (
    <div className="flex flex-col items-center gap-3 py-6 text-center">
      <p className="max-w-md text-sm text-stone-600">{text}</p>
      {links.length > 0 && (
        <div className="flex flex-wrap justify-center gap-2">
          {links.map((l, i) => (
            <Button key={l.href} size="sm" variant={i ? "secondary" : "primary"} onClick={() => router.push(l.href)}>
              {l.label}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}

export function FirstCycle() {
  const { farm, canEdit } = useFarm();
  if (!canEdit) return <NextStep text={tr("No crop is recorded on this farm yet. Ask the owner or manager to add one.")} />;
  return (
    <NextStep
      text={tr("Harvests, sales and reviews belong to a crop. Make a crop plan, or add the crop that is already growing.")}
      links={[
        { href: `/farms/${farm.id}/cycles`, label: tr("Add a growing crop") },
        { href: `/farms/${farm.id}/planner`, label: tr("Open planner") },
      ]}
    />
  );
}

export function FirstField({ text }: { text: string }) {
  const { farm, canEdit } = useFarm();
  return <NextStep text={text} links={canEdit ? [{ href: `/farms/${farm.id}`, label: tr("Add field") }] : []} />;
}
