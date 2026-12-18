"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Logo } from "@/components/Logo";
import { Alert, Button, Input, Label } from "@/components/ui";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username, password);
      router.replace("/farms");
    } catch {
      setError("Wrong username or password.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex flex-1 items-center justify-center bg-[radial-gradient(ellipse_at_top,var(--color-brand-50),transparent_60%)] p-6">
      <div className="w-full max-w-[25rem]">
        <div className="mb-7 text-center">
          <Logo className="text-[1.625rem] [&_svg]:h-9 [&_svg]:w-9" />
          <p className="mt-2 text-[0.9375rem] text-stone-500">Plan, grow and earn with confidence.</p>
        </div>
        <form onSubmit={submit} className="space-y-4 rounded-3xl border border-line bg-white p-7 shadow-[0_20px_50px_-24px_rgba(0,0,0,0.18)]">
          <Label label="Username">
            <Input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
          </Label>
          <Label label="Password">
            <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
          </Label>
          {error && <Alert>{error}</Alert>}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </Button>
          <p className="pt-1 text-center text-sm text-stone-500">
            New farm?{" "}
            <Link href="/register" className="font-semibold text-brand-600 hover:text-brand-700">
              Create an account
            </Link>
          </p>
        </form>
      </div>
    </main>
  );
}
