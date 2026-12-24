"use client";
// Which crop diseases other joined farms in the district found lately (backend/vision/nearby.py).
import { useState } from "react";

import { Badge, Button, Card } from "./ui";
import { orAlert, patch } from "@/lib/api";
import { useFarm } from "@/lib/farm";
import { useFetch } from "@/lib/hooks";
import { td, tr } from "@/lib/i18n";

interface Nearby {
  joined: boolean;
  district: string;
  days: number;
  min_farms: number;
  rows: { crop: string; disease: string; farms: number }[];
}

export function NearbyDiseases() {
  const { farm, role } = useFarm();
  const { data, reload } = useFetch<Nearby>(`/farms/${farm.id}/nearby-diseases/`);
  const [busy, setBusy] = useState(false);
  if (!data) return null;
  const { joined, rows, days: n, min_farms: min } = data;
  const district = td(data.district);

  async function change(share_diseases: boolean) {
    setBusy(true);
    await orAlert(() => patch(`/organizations/${farm.organization}/`, { share_diseases }));
    await reload();
    setBusy(false);
  }

  return (
    <div className="mt-6">
      <Card
        title={tr("Disease near you")}
        icon="alert"
        actions={joined && role === "owner" && <Button size="sm" variant="ghost" disabled={busy} onClick={() => change(false)}>{tr("Leave the warnings")}</Button>}
      >
        {!data.district ? (
          <p className="text-sm text-stone-600">{tr("Add the district of this farm first.")}</p>
        ) : !joined ? (
          <div className="max-w-2xl space-y-3 text-sm text-stone-600">
            <p className="font-medium text-ink">{tr("Get a warning when other farms in {district} find a disease on their crops.", { district })}</p>
            <p>{tr("It works both ways: joined businesses see how many farms found a disease in the last {n} days, once at least {min} did. Nobody sees which farm it was, any name or any photo.", { n, min })}</p>
            {role === "owner" ? <Button disabled={busy} onClick={() => change(true)}>{tr("Join")}</Button> : <p>{tr("The farm owner can switch this on.")}</p>}
          </div>
        ) : rows.length === 0 ? (
          <p className="text-sm text-stone-600">{tr("No disease was found by {min} or more other joined farms in {district} in the last {n} days. That does not mean there is none.", { n, min, district })}</p>
        ) : (
          <>
            <ul className="divide-y divide-line">
              {rows.map((r) => (
                <li key={`${r.crop} ${r.disease}`} className="flex items-center justify-between gap-3 py-2.5 text-sm">
                  <span>
                    {td(r.crop)} · <span className="font-medium">{td(r.disease)}</span>
                  </span>
                  <Badge tone="amber">{tr("{n} farms", { n: r.farms })}</Badge>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-stone-500">{tr("From leaf photos of joined farms in {district}, last {n} days. The photo results are not checked by an expert.", { n, district })}</p>
          </>
        )}
      </Card>
    </div>
  );
}
