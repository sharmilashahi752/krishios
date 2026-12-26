"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { LanguageSwitch } from "@/components/LanguageSwitch";
import { Logo } from "@/components/Logo";
import { Alert, Button, Input, Label } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { tr } from "@/lib/i18n";

export default function ResetPasswordPage() {
  const { resetPassword } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({ username: "", code: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      router.replace((await resetPassword(form.username, form.code, form.password)) ? "/farms" : "/login");
    } catch (err) {
      setError((err as Error).message);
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
          <p className="mt-2 text-[0.9375rem] text-stone-500">{tr("Choose a new password")}</p>
        </div>
        <form onSubmit={submit} className="space-y-4 rounded-3xl border border-line bg-white p-7 shadow-[0_20px_50px_-24px_rgba(0,0,0,0.18)]">
          <Alert tone="blue">{tr("You need a code. Workers and managers get one from their farm owner. Farm owners get one from the KrishiOS platform admin.")}</Alert>
          <Label label={tr("Username")}>
            <Input value={form.username} onChange={set("username")} autoComplete="username" autoCapitalize="none" required />
          </Label>
          <Label label={tr("Code")} hint={tr("8 letters and numbers, valid for 24 hours.")}>
            <Input value={form.code} onChange={set("code")} autoComplete="one-time-code" autoCapitalize="characters" required />
          </Label>
          <Label label={tr("New password")} hint={tr("At least 8 characters, not only numbers.")}>
            <Input type="password" value={form.password} onChange={set("password")} autoComplete="new-password" required />
          </Label>
          {error && <Alert>{error}</Alert>}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? tr("Saving…") : tr("Save and sign in")}
          </Button>
          <p className="pt-1 text-center text-sm">
            <Link href="/login" className="font-semibold text-brand-600 hover:text-brand-700">
              {tr("Back to sign in")}
            </Link>
          </p>
        </form>
      </div>
    </main>
  );
}
