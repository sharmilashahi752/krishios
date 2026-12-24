"use client";
// The harvest page for buyers: what they read, its QR code, and how an owner or manager publishes it.
import { useEffect, useState } from "react";

import { Icon } from "./Icon";
import { Alert, Badge, Button, Loading, Modal } from "./ui";
import { api, del, orAlert, post } from "@/lib/api";
import { day } from "@/lib/format";
import { td, tr } from "@/lib/i18n";
import { qrCode } from "@/lib/qr";

export interface BuyerPageData {
  farm: string;
  municipality: string;
  district: string;
  crop: string;
  planted: string;
  harvested: string;
  grade: string;
  sprays: { name: string; date: string; days: number; waiting_days: number | null; ok: boolean | null }[];
}

export function QrCode({ text, className }: { text: string; className?: string }) {
  const m = qrCode(text);
  const path = m.flatMap((row, y) => row.map((on, x) => (on ? `M${x + 4} ${y + 4}h1v1h-1z` : ""))).join("");
  return (
    <svg viewBox={`0 0 ${m.length + 8} ${m.length + 8}`} className={className} role="img" aria-label={tr("QR code")} shapeRendering="crispEdges">
      <rect width="100%" height="100%" fill="#fff" />
      <path d={path} fill="#000" />
    </svg>
  );
}

export const place = (p: BuyerPageData) => [p.municipality, td(p.district)].filter(Boolean).join(", ");

export function BuyerPageView({ p }: { p: BuyerPageData }) {
  const facts = [
    [tr("Farm"), [p.farm, place(p)].filter(Boolean).join(", ")],
    [tr("Picked on"), day(p.harvested)],
    [tr("Planted on"), day(p.planted)],
    ...(p.grade ? [[tr("Grade"), p.grade]] : []),
  ];
  return (
    <div>
      <p className="text-2xl font-semibold">{td(p.crop)}</p>
      <dl className="mt-3 divide-y divide-line text-sm">
        {facts.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4 py-2">
            <dt className="text-stone-500">{k}</dt>
            <dd className="text-right font-medium">{v}</dd>
          </div>
        ))}
      </dl>
      <h2 className="mt-5 font-semibold">{tr("Pesticides used on this crop")}</h2>
      {p.sprays.length === 0 ? (
        <p className="mt-1 text-sm text-stone-600">{tr("The farm has recorded none.")}</p>
      ) : (
        <ul className="mt-2 space-y-2">
          {p.sprays.map((s, i) => (
            <li key={i} className="rounded-xl border border-line p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium">{s.name}</span>
                <Badge tone={s.ok ? "green" : s.ok === null ? "stone" : "red"}>{s.ok ? tr("Waited long enough") : s.ok === null ? tr("Waiting days not recorded") : tr("Picked too early")}</Badge>
              </div>
              <p className="mt-1 text-stone-600">
                {tr("Used on {date}, {n} days before picking.", { date: day(s.date), n: s.days })}{" "}
                {s.waiting_days !== null && tr("The label asks for {n} days.", { n: s.waiting_days })}
              </p>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-5 text-xs text-stone-500">{tr("The farm wrote these records itself in KrishiOS. KrishiOS and laboratories have not checked them. Wash vegetables before you eat them.")}</p>
    </div>
  );
}

interface Share {
  token: string | null;
  page: BuyerPageData;
  without_crop: number;
}

export function BuyerPageModal({ harvest, onClose }: { harvest: number; onClose: () => void }) {
  const url = `/harvests/${harvest}/share/`;
  const [data, setData] = useState<Share | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    void orAlert(async () => setData(await api<Share>(url)));
  }, [url]);

  async function run(work: () => Promise<unknown>) {
    setBusy(true);
    await orAlert(async () => {
      await work();
      setData(await api<Share>(url));
    });
    setBusy(false);
  }

  const link = data?.token ? `${location.origin}/h/${data.token}` : "";
  const local = typeof location !== "undefined" && ["localhost", "127.0.0.1"].includes(location.hostname);
  return (
    <Modal open onClose={onClose} title={tr("Page for buyers")}>
      {!data ? (
        <Loading />
      ) : (
        <div className="space-y-5">
          {link ? (
            <div className="flex flex-wrap items-center gap-5">
              <QrCode text={link} className="h-40 w-40 rounded-xl border border-line" />
              <div className="min-w-0 flex-1 space-y-2">
                <a href={link} target="_blank" className="block break-all text-sm font-medium text-brand-600 hover:text-brand-700">
                  {link}
                </a>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" onClick={() => navigator.clipboard.writeText(link).then(() => setCopied(true))}>
                    {copied ? tr("Copied") : tr("Copy link")}
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => window.open(`${link}?label=1`, "_blank")}>
                    {tr("Print label")}
                  </Button>
                  <Button size="sm" variant="ghost" disabled={busy} onClick={() => confirm(tr("Close this page? Codes you already printed will stop working.")) && run(() => del(url))}>
                    {tr("Close the page")}
                  </Button>
                </div>
                {local && <p className="text-xs text-amber-700">{tr("KrishiOS runs only on this computer now, so buyers cannot open the link yet. Print codes after it is online.")}</p>}
              </div>
            </div>
          ) : (
            <p className="text-sm text-stone-600">{tr("Buyers scan a code on the crate and see the page below. It shows no money, amounts or names of people. Anyone with the link can open it.")}</p>
          )}
          {data.without_crop > 0 && <Alert tone="amber">{tr("{n} pesticide uses in this time are not linked to a crop, so they are missing here. If one was on this crop, link it under Inventory.", { n: data.without_crop })}</Alert>}
          <div className="rounded-2xl border border-line p-4">
            <BuyerPageView p={data.page} />
          </div>
          {!link && (
            <Button disabled={busy} onClick={() => run(() => post(url, {}))}>
              <Icon name="check" /> {tr("Make the page and QR code")}
            </Button>
          )}
        </div>
      )}
    </Modal>
  );
}
