"use client";
// Two-step sign-in: switch it on by scanning a QR code with an authenticator app, or off again.
import { useState, type FormEvent } from "react";

import { QrCode } from "@/components/BuyerPage";
import { Alert, Badge, Button, Card, Input, Label, Modal } from "@/components/ui";
import { api, del, post } from "@/lib/api";
import { useFetch } from "@/lib/hooks";
import { tr } from "@/lib/i18n";

export function TwoStepCard() {
  const { data, reload } = useFetch<{ on: boolean; recovery_left: number }>("/auth/two-step/");
  const [open, setOpen] = useState(false);
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function close() {
    setOpen(false);
    setSetup(null);
    setCodes(null);
    setPassword("");
    setCode("");
    setError(null);
    reload();
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (data?.on) {
        await del("/auth/two-step/", { password, code });
        close();
      } else if (!setup) {
        setSetup(await post("/auth/two-step/", { password }));
      } else {
        setCodes((await api<{ recovery_codes: string[] }>("/auth/two-step/", { method: "PUT", body: { code } })).recovery_codes);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!data) return null;
  const codeField = (hint?: string) => (
    <Label label={tr("Code from your phone")} hint={hint}>
      <Input value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" maxLength={20} required />
    </Label>
  );
  return (
    <Card title={tr("Two-step sign-in")} icon="shield" actions={data.on && <Badge tone="green">{tr("On")}</Badge>}>
      <p className="mb-4 max-w-2xl text-sm text-stone-600">
        {tr("After your password, KrishiOS also asks for a code from your phone. Someone who learns your password still cannot open your farm. It works without internet on the phone.")}
      </p>
      {data.on && data.recovery_left < 3 && (
        <div className="mb-4">
          <Alert tone="amber">{tr("You have {n} recovery codes left. Switch two-step sign-in off and on again to get new ones.", { n: data.recovery_left })}</Alert>
        </div>
      )}
      <Button variant="secondary" onClick={() => setOpen(true)}>
        {data.on ? tr("Switch off") : tr("Switch on two-step sign-in")}
      </Button>
      <Modal open={open} onClose={close} title={tr("Two-step sign-in")}>
        {codes ? (
          <div className="space-y-4">
            <Alert tone="green">{tr("Two-step sign-in is on.")}</Alert>
            <p className="text-sm">{tr("Write these recovery codes on paper and keep them safe. Each one works once if you lose your phone. They are shown only now.")}</p>
            <ul className="num grid grid-cols-2 gap-2 rounded-xl border border-line bg-stone-50 p-4 text-center font-mono" aria-label={tr("Recovery codes")}>
              {codes.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
            <Button onClick={close}>{tr("I have written them down")}</Button>
          </div>
        ) : (
          <form className="space-y-4" onSubmit={submit}>
            {setup ? (
              <>
                <p className="text-sm">{tr("Open an authenticator app on your phone, such as Google Authenticator, and scan this code. Then type the six numbers it shows.")}</p>
                <QrCode text={setup.uri} className="mx-auto h-52 w-52 rounded-xl border border-line" />
                <p className="text-xs text-stone-500">
                  {tr("Cannot scan? Type this key into the app:")} <span className="block break-all font-mono text-sm text-ink">{setup.secret.match(/.{1,4}/g)?.join(" ")}</span>
                </p>
                {codeField()}
              </>
            ) : (
              <>
                <Label label={tr("Your password")}>
                  <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
                </Label>
                {data.on && codeField(tr("Or one of your recovery codes."))}
              </>
            )}
            {error && <Alert>{error}</Alert>}
            <Button type="submit" disabled={busy}>
              {data.on ? tr("Switch off") : setup ? tr("Switch on") : tr("Continue")}
            </Button>
          </form>
        )}
      </Modal>
    </Card>
  );
}
