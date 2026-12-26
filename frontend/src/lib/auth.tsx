"use client";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { stopOnSignOut } from "./push";
import { api, finishSignOut, isSignedIn, onOtherTab, signedIn, signOut } from "./api";
import { tr } from "./i18n";
import { setOwner, waitingCount } from "./offline";
import { watchForProblems } from "./problems";
import type { User } from "./types";

interface AuthState {
  user: User | null;
  ready: boolean;
  /** False when the password is right and the code from the phone is still needed. */
  login: (username: string, password: string, code?: string) => Promise<boolean>;
  register: (data: Record<string, string>) => Promise<void>;
  /** False when the person must still sign in with the code from the phone. */
  resetPassword: (username: string, code: string, next: string) => Promise<boolean>;
  changePassword: (current: string, next: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(async () => {
    if (!isSignedIn()) {
      setUser(null);
      setReady(true);
      return;
    }
    try {
      const me = await api<User>("/auth/me/");
      setUser(me);
      setOwner(me.id);
    } catch {
      setUser(null);
    }
    setReady(true);
  }, []);

  useEffect(watchForProblems, []);
  useEffect(() => {
    // Keys saved by older versions, readable by any script.
    localStorage.removeItem("krishios.access");
    localStorage.removeItem("krishios.refresh");
    finishSignOut();
    refresh();
    return onOtherTab(() => location.reload());
  }, [refresh]);

  async function login(username: string, password: string, code?: string) {
    const d = await api<{ access?: string }>("/auth/token/", { method: "POST", body: { username, password, code } });
    if (!d.access) return false;
    signedIn(d.access);
    await refresh();
    return true;
  }

  async function register(data: Record<string, string>) {
    const d = await api<{ access: string }>("/auth/register/", { method: "POST", body: data });
    signedIn(d.access);
    await refresh();
  }

  async function resetPassword(username: string, code: string, new_password: string) {
    const d = await api<{ access?: string }>("/auth/reset-password/", { method: "POST", body: { username, code, new_password } });
    if (!d.access) return false;
    signedIn(d.access);
    await refresh();
    return true;
  }

  async function changePassword(current_password: string, new_password: string) {
    // The old sign-in stops working everywhere, so keep the new one for this browser.
    const d = await api<{ access: string }>("/auth/password/", { method: "POST", body: { current_password, new_password } });
    signedIn(d.access);
    await refresh();
  }

  async function logout() {
    const n = waitingCount();
    if (n && !confirm(tr("{n} records are not sent yet. They stay on this phone until you sign in here again. Sign out?", { n }))) return;
    await stopOnSignOut();
    await signOut();
    setUser(null);
    location.href = "/login";
  }

  return <Ctx.Provider value={{ user, ready, login, register, resetPassword, changePassword, logout, refresh }}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}

/** Redirects to /login when signed out. Returns the user once known. */
export function useRequireUser() {
  const { user, ready } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);
  return user;
}
