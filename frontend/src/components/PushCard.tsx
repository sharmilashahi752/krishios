"use client";
// Switch alerts on or off for the phone or computer in use.
import { useEffect, useState } from "react";

import { Alert, Button, Card } from "./ui";
import { tr, type Key } from "@/lib/i18n";
import { pushState, turnOff, turnOn, type PushState } from "@/lib/push";

const WHY: Partial<Record<PushState, Key>> = {
  blocked: "Alerts are blocked for KrishiOS in this browser. Allow notifications for this site in the browser's settings, then open this page again.",
  "home-screen": "On an iPhone or iPad, first add KrishiOS to the home screen (Share, then Add to Home Screen) and open it from there.",
  unsupported: "This browser cannot show alerts while KrishiOS is closed. Try Chrome or Edge. The bell at the top still shows everything.",
};

export function PushCard() {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<{ tone: "green" | "amber"; text: Key } | null>(null);

  useEffect(() => {
    const look = () => void pushState().then(setState);
    look();
    // The very first visit is still setting up the part that shows alerts.
    navigator.serviceWorker?.ready.then(look);
  }, []);

  async function change() {
    setBusy(true);
    setSaid(null);
    try {
      if (state === "on") await turnOff();
      else if (await turnOn()) setSaid({ tone: "green", text: "Alerts are on. A first one is on its way to this device." });
      else if (Notification.permission === "granted") setSaid({ tone: "amber", text: "Alerts are on, but the first one could not be sent now." });
    } catch {
      setSaid({ tone: "amber", text: "Alerts could not be switched on. Check your internet and try again." });
    }
    setState(await pushState());
    setBusy(false);
  }

  return (
    <div id="alerts">
    <Card title={tr("Alerts on this device")} icon="bell">
      <p className="mb-4 max-w-2xl text-sm text-stone-600">
        {tr("Hear about disease weather, cold nights, late work and new tasks even when KrishiOS is closed. The lock screen shows only a short text, without amounts or names.")}
      </p>
      {state && WHY[state] && <Alert tone="amber">{tr(WHY[state])}</Alert>}
      {(state === "on" || state === "off") && (
        <Button variant={state === "on" ? "secondary" : "primary"} disabled={busy} onClick={change}>
          {busy ? tr("Please wait…") : state === "on" ? tr("Switch alerts off") : tr("Switch alerts on")}
        </Button>
      )}
      {said && (
        <div className="mt-4">
          <Alert tone={said.tone}>{tr(said.text)}</Alert>
        </div>
      )}
    </Card>
    </div>
  );
}
