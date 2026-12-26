"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { LanguageSwitch } from "@/components/LanguageSwitch";
import { Logo } from "@/components/Logo";
import { Alert, Button, Input, Label } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { tr } from "@/lib/i18n";

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [asked, setAsked] = useState(false); // the password is right, now the code from the phone
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (await login(username, password, asked ? code : undefined)) router.replace("/farms");
      else setAsked(true);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? tr("Wrong username or password.") : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative flex flex-1 items-center justify-center bg-[radial-gradient(ellipse_at_top,var(--color-brand-50),transparent_60%)] p-6">
      <div className="absolute right-4 top-4">
        <LanguageSwitch />
      </div>
      <div className="w-full max-w-[25rem]">
        <div className="mb-7 text-center">
          <Logo className="text-[1.625rem] [&_svg]:h-9 [&_svg]:w-9" />
          <p className="mt-2 text-[0.9375rem] text-stone-500">{tr("Plan, grow and earn with confidence.")}</p>
        </div>
        <form onSubmit={submit} className="space-y-4 rounded-3xl border border-line bg-white p-7 shadow-[0_20px_50px_-24px_rgba(0,0,0,0.18)]">
          {asked ? (
            <>
              <Label label={tr("Code from your phone")} hint={tr("Open your authenticator app and type the six numbers for KrishiOS. Lost your phone? Type a recovery code.")}>
                <Input value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" maxLength={20} autoFocus required />
              </Label>
              <button
                type="button"
                className="text-sm font-medium text-stone-500 hover:text-ink"
                onClick={() => {
                  setAsked(false);
                  setCode("");
                  setError(null);
                }}
              >
                {tr("Use another account")}
              </button>
            </>
          ) : (
            <>
              <Label label={tr("Username")}>
                <Input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" autoCapitalize="none" required />
              </Label>
              <Label label={tr("Password")}>
                <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
              </Label>
            </>
          )}
          {error && <Alert>{error}</Alert>}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? tr("Signing in…") : tr("Sign in")}
          </Button>
          <p className="text-center text-sm">
            <Link href="/reset-password" className="font-medium text-stone-500 hover:text-ink">
              {tr("Forgot your password?")}
            </Link>
          </p>
          <p className="pt-1 text-center text-sm text-stone-500">
            {tr("New farm?")}{" "}
            <Link href="/register" className="font-semibold text-brand-600 hover:text-brand-700">
              {tr("Create an account")}
            </Link>
          </p>
        </form>
      </div>
    </main>
  );
}
