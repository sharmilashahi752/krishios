"use client";
import { useEffect, useState } from "react";

import { Button } from "./ui";
import { dateTime } from "@/lib/format";
import { td, tr } from "@/lib/i18n";
import { removeWaiting, sendWaiting, tryAgain, useOffline, useWaiting } from "@/lib/offline";

const RETRY_MS = 30_000;

/** Says when there is no internet and which records still have to be sent. */
export function OfflineBar({ farmId, canEdit }: { farmId?: number; canEdit?: boolean }) {
  const waiting = useWaiting();
  const offline = useOffline();
  const [open, setOpen] = useState(false);
  const refused = waiting.filter((w) => w.refused).length;

  // Have the field pages ready before they are needed. The dev server's files change under the same name.
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker
      .register(`/sw.js?v=${process.env.BUILD_NUMBER}`, { updateViaCache: "none" })
      .then((r) => {
        // After an update the new worker, not the one it replaces, must get the pages.
        const worker = r.installing ?? r.waiting ?? r.active;
        if (farmId) worker?.postMessage({ type: "keep", paths: ["/farms", ...["", "/tasks", "/activities", "/harvests", "/expenses", "/vision", "/weather"].map((p) => `/farms/${farmId}${p}`)] });
      })
      .catch(() => {});
  }, [farmId]);

  useEffect(() => {
    window.addEventListener("online", sendWaiting);
    return () => window.removeEventListener("online", sendWaiting);
  }, []);
  const toSend = waiting.length - refused;
  useEffect(() => {
    if (!toSend) return;
    const timer = setInterval(sendWaiting, RETRY_MS);
    return () => clearInterval(timer);
  }, [toSend]);

  if (offline === null && !waiting.length) return null;
  return (
    <div role="status" className="mx-4 mb-4 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 sm:mx-6">
      {offline !== null && (
        <p>
          {offline ? tr("No internet. You see what was saved on {time}.", { time: dateTime(new Date(offline).toISOString()) }) : tr("No internet.")}{" "}
          {canEdit ? tr("You can still record daily work, harvests, sales and expenses, mark tasks and take leaf photos.") : tr("You can still record daily work and harvests, mark tasks and take leaf photos.")}
        </p>
      )}
      {waiting.length > 0 && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{waiting.length === 1 ? tr("1 record is waiting to be sent.") : tr("{n} records are waiting to be sent.", { n: waiting.length })}</span>
            {refused > 0 && <span className="font-medium text-red-700">{tr("{n} could not be saved.", { n: refused })}</span>}
            <Button size="sm" variant="ghost" onClick={() => setOpen(!open)}>
              {open ? tr("Hide") : tr("Show")}
            </Button>
            {toSend > 0 && (
              <Button size="sm" variant="secondary" onClick={sendWaiting}>
                {tr("Send now")}
              </Button>
            )}
          </div>
          {open && (
            <ul className="mt-2 space-y-2">
              {waiting.map((w) => (
                <li key={w.key} className="flex flex-wrap items-center gap-2">
                  <span>{w.label}</span>
                  {w.refused && <span className="text-red-700">{td(w.refused)}</span>}
                  {w.refused && (
                    <Button size="sm" variant="ghost" onClick={() => tryAgain(w.key)}>
                      {tr("Try again")}
                    </Button>
                  )}
                  <Button size="sm" variant="ghost" onClick={() => confirm(tr("Delete this record?")) && removeWaiting(w.key)}>
                    {tr("Delete")}
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
