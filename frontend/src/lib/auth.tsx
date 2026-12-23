"use client";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { api, clearTokens, hasToken, saveTokens } from "./api";
import type { User } from "./types";

interface AuthState {
  user: User | null;
  ready: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (data: Record<string, string>) => Promise<void>;
  resetPassword: (username: string, code: string, next: string) => Promise<void>;
  changePassword: (current: string, next: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(async () => {
    if (!hasToken()) {
      setUser(null);
      setReady(true);
      return;
    }
    try {
      setUser(await api<User>("/auth/me/"));
    } catch {
      setUser(null);
    }
    setReady(true);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function login(username: string, password: string) {
    const d = await api<{ access: string; refresh: string }>("/auth/token/", { method: "POST", body: { username, password } });
    saveTokens(d.access, d.refresh);
    await refresh();
  }

  async function register(data: Record<string, string>) {
    const d = await api<{ access: string; refresh: string }>("/auth/register/", { method: "POST", body: data });
    saveTokens(d.access, d.refresh);
    await refresh();
  }

  async function resetPassword(username: string, code: string, new_password: string) {
    const d = await api<{ access: string; refresh: string }>("/auth/reset-password/", { method: "POST", body: { username, code, new_password } });
    saveTokens(d.access, d.refresh);
    await refresh();
  }

  async function changePassword(current_password: string, new_password: string) {
    // The old sign-in stops working everywhere, so keep the new one for this browser.
    const d = await api<{ access: string; refresh: string }>("/auth/password/", { method: "POST", body: { current_password, new_password } });
    saveTokens(d.access, d.refresh);
    await refresh();
  }

  function logout() {
    clearTokens();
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
