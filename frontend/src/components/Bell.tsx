"use client";
// The bell in the header: alerts from the advisor, new tasks and plan messages.
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "./Icon";
import { cx } from "./ui";
import { api, post } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";
import { tr } from "@/lib/i18n";
import { pushState } from "@/lib/push";
import { signalText, type Level } from "@/lib/signals";

interface Note {
  id: number;
  code: string;
  params: Record<string, unknown>;
  level: Level;
  link: string;
  farm_name: string | null;
  read_at: string | null;
  created_at: string;
}

const EVERY_MS = 120_000;
const DOT = { red: "bg-red-500", amber: "bg-amber-500", green: "bg-brand-500", blue: "bg-sky-500" };

export function Bell() {
  const { user } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const box = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<Note[] | null>(null);
  const [canPush, setCanPush] = useState(false);
  const signedIn = !!user;
  const unread = data?.filter((n) => !n.read_at).length ?? 0;

  const reload = useCallback(async () => {
    // Quiet when it fails: the page has its own message about a lost connection.
    if (signedIn) await api<Note[]>("/notifications/").then(setData, () => {});
  }, [signedIn]);

  useEffect(() => {
    void reload();
    const t = setInterval(() => document.visibilityState === "visible" && void reload(), EVERY_MS);
    return () => clearInterval(t);
  }, [reload, pathname]);

  useEffect(() => {
    if (!open) return;
    void pushState().then((s) => setCanPush(s === "off"));
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  async function read(id?: number) {
    await post("/notifications/read/", id ? { id } : {}).catch(() => {});
    await reload();
  }

  return (
    <div ref={box} className="relative">
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-label={unread ? tr("Notifications, {n} new", { n: unread }) : tr("Notifications")}
        className="relative flex h-10 w-10 items-center justify-center rounded-full border border-line bg-white text-ink hover:bg-stone-50"
      >
        <Icon name="bell" />
        {unread > 0 && <span className="num absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-[0.6875rem] font-semibold text-white">{unread > 9 ? "9+" : unread}</span>}
      </button>
      {open && (
        <div className="fixed inset-x-3 top-[4.5rem] z-40 overflow-hidden rounded-2xl border border-line bg-white shadow-[0_20px_50px_-20px_rgba(0,0,0,0.3)] sm:absolute sm:inset-x-auto sm:right-0 sm:top-12 sm:w-96">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <span className="font-semibold">{tr("Notifications")}</span>
            {unread > 0 && (
              <button onClick={() => read()} className="text-[0.8125rem] font-medium text-brand-600 hover:text-brand-700">
                {tr("Mark all as read")}
              </button>
            )}
          </div>
          <ul className="max-h-[60vh] divide-y divide-line overflow-y-auto">
            {!data?.length && <li className="px-4 py-8 text-center text-sm text-stone-500">{tr("No notifications yet.")}</li>}
            {data?.map((n) => (
              <li key={n.id}>
                <button
                  onClick={() => {
                    setOpen(false);
                    if (!n.read_at) void read(n.id);
                    if (n.link) router.push(n.link);
                  }}
                  className={cx("flex w-full gap-3 px-4 py-3 text-left text-sm hover:bg-stone-50", !n.read_at && "bg-brand-50/40")}
                >
                  <span className={cx("mt-1.5 h-2 w-2 shrink-0 rounded-full", DOT[n.level] ?? DOT.blue)} />
                  <span className="min-w-0">
                    <span className={cx("block", !n.read_at && "font-medium")}>{signalText(n.code, n.params)}</span>
                    <span className="mt-0.5 block text-xs text-stone-500">
                      {[n.farm_name, dateTime(n.created_at)].filter(Boolean).join(" · ")}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {canPush && (
            <button onClick={() => { setOpen(false); router.push("/account#alerts"); }} className="w-full border-t border-line px-4 py-3 text-left text-[0.8125rem] font-medium text-brand-600 hover:text-brand-700">
              {tr("Get alerts when KrishiOS is closed")}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
