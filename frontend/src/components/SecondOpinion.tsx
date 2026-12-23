"use client";
// A second look at a leaf photo by Gemini. The figures come from ml/second_opinion_results.json. The photo leaves our server, so it starts only on this button.
import { useState } from "react";

import { ErrorNote } from "@/components/Billing";
import { Icon } from "@/components/Icon";
import { Button } from "@/components/ui";
import { post } from "@/lib/api";
import { diseaseName } from "@/lib/format";
import { getLang, td, tr, type Key } from "@/lib/i18n";
import type { Disease, Inspection } from "@/lib/types";

const CERTAINTY: Record<"low" | "medium" | "high", Key> = { low: "not very sure", medium: "fairly sure", high: "it says it is sure" };

export function SecondOpinion({ i, diseases, onChange }: { i: Inspection; diseases: Disease[]; onChange: (i: Inspection) => void }) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<unknown>(null);
  const o = i.second_opinion;
  const found = diseases.find((d) => d.label === o?.answer);

  async function ask() {
    setBusy(true);
    setFailed(null);
    try {
      onChange(await post<Inspection>(`/inspections/${i.id}/second-opinion/`, { lang: getLang() }));
    } catch (e) {
      setFailed(e);
    } finally {
      setBusy(false);
    }
  }

  if (!o)
    return (
      <div className="space-y-2 rounded-2xl border border-line p-4 text-sm">
        <Button size="sm" variant="secondary" icon="sparkle" disabled={busy} onClick={ask}>
          {busy ? tr("Looking at the photo…") : tr("Ask Gemini for a second opinion")}
        </Button>
        <p className="text-xs text-stone-500">{tr("This sends this photo to Google, without its place and time, and uses one AI question.")}</p>
        {failed != null && <ErrorNote error={failed} />}
      </div>
    );

  const same = Boolean(i.predicted_label) && o.answer === i.predicted_label;
  return (
    <div className="space-y-2 rounded-2xl border border-line bg-white p-4 text-sm">
      <div className="flex items-center gap-2 text-xs font-medium text-stone-500">
        <Icon name="sparkle" className="h-3.5 w-3.5 text-brand-600" />
        {tr("Second opinion from Gemini")}
      </div>
      <div className="font-semibold">
        {o.answer === "cannot_tell" ? tr("It cannot tell from this photo") : o.answer === "other" ? tr("Something that is not in our list") : found ? `${td(found.crop_name) ?? ""} · ${diseaseName(found)}` : o.answer}
        {o.answer !== "cannot_tell" && <span className="font-normal text-stone-500"> ({tr(CERTAINTY[o.certainty])})</span>}
      </div>
      <p className="text-stone-600">{o.seen}</p>
      {o.check && (
        <div>
          <div className="font-semibold">{tr("Check on the plant")}</div>
          <p className="text-stone-600">{o.check}</p>
        </div>
      )}
      <p className="rounded-xl bg-stone-50 px-3 py-2 text-stone-700">
        {same
          ? tr("Both gave the same answer. In our small test on field photos that was right about 8 times in 10, so still check the plant before you treat.")
          : i.predicted_label && found
            ? tr("The two answers differ. In our small test neither was right even half of the time then, so do not treat on this photo alone. Take another photo or ask an agriculture technician.")
            : tr("Check the plant closely or ask an agriculture technician before you treat.")}
      </p>
    </div>
  );
}
