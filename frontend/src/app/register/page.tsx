"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { LanguageSwitch } from "@/components/LanguageSwitch";
import { Logo } from "@/components/Logo";
import { Alert, Button, Input, Label } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { tr } from "@/lib/i18n";

export default function RegisterPage() {
  const { register } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({ first_name: "", username: "", email: "", password: "", organization_name: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form);
      router.replace("/farms");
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
          <p className="mt-2 text-[0.9375rem] text-stone-500">{tr("Create your farm account. You will be its owner.")}</p>
        </div>
        <form onSubmit={submit} className="space-y-4 rounded-3xl border border-line bg-white p-7 shadow-[0_20px_50px_-24px_rgba(0,0,0,0.18)]">
          <Label label={tr("Your name")}>
            <Input value={form.first_name} onChange={set("first_name")} />
          </Label>
          <Label label={tr("Farm business name")} hint={tr("For example, Sita Vegetable Farm")}>
            <Input value={form.organization_name} onChange={set("organization_name")} required />
          </Label>
          <Label label={tr("Username")} hint={tr("Letters and numbers, no spaces.")}>
            <Input value={form.username} onChange={set("username")} autoComplete="username" autoCapitalize="none" required />
          </Label>
          <Label label={tr("Email (optional)")}>
            <Input type="email" value={form.email} onChange={set("email")} />
          </Label>
          <Label label={tr("Password")} hint={tr("At least 8 characters, not only numbers.")}>
            <Input type="password" value={form.password} onChange={set("password")} autoComplete="new-password" required />
          </Label>
          {error && <Alert>{error}</Alert>}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? tr("Creating…") : tr("Create account")}
          </Button>
          <p className="pt-1 text-center text-sm text-stone-500">
            {tr("Already registered?")}{" "}
            <Link href="/login" className="font-semibold text-brand-600 hover:text-brand-700">
              {tr("Sign in")}
            </Link>
          </p>
        </form>
      </div>
    </main>
  );
}
