"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { useAuth } from "@/lib/auth";
import { keepPush } from "@/lib/push";
import { useFetch } from "@/lib/hooks";
import type { Farm } from "@/lib/types";
import { td, tr, type Key } from "@/lib/i18n";

import { Bell } from "./Bell";
import { OfflineBar } from "./OfflineBar";
import { Icon, type IconName } from "./Icon";
import { LanguageSwitch } from "./LanguageSwitch";
import { Logo, LogoMark } from "./Logo";
import { cx } from "./ui";

interface NavItem {
  href: string;
  label: Key;
  icon: IconName;
  editorsOnly?: boolean;
  staffOnly?: boolean;
}

interface NavGroup {
  title?: Key;
  icon?: IconName;
  items: NavItem[];
}

// The six KrishiOS modules: Decide, Finance, Manage, Vision, Copilot, Analytics.
const FARM_GROUPS: NavGroup[] = [
  {
    items: [
      { href: "", label: "Dashboard", icon: "dashboard" },
      { href: "/weather", label: "Weather", icon: "cloudSun" },
      { href: "/market", label: "Market prices", icon: "wallet" },
    ],
  },
  {
    title: "Krishi Decide",
    icon: "decide",
    items: [
      { href: "/planner", label: "Crop planner", icon: "planner", editorsOnly: true },
      { href: "/rotation", label: "Crop rotation", icon: "refresh", editorsOnly: true },
      { href: "/plans", label: "Plans", icon: "plans", editorsOnly: true },
    ],
  },
  {
    title: "Krishi Finance",
    icon: "finance",
    items: [
      { href: "/finance", label: "Investment & risk", icon: "wallet", editorsOnly: true },
      { href: "/expenses", label: "Expenses", icon: "expenses", editorsOnly: true },
      { href: "/wages", label: "Workers and wages", icon: "people", editorsOnly: true },
      { href: "/money", label: "Money owed", icon: "wallet", editorsOnly: true },
      { href: "/loans", label: "Loans and subsidies", icon: "finance", editorsOnly: true },
    ],
  },
  {
    title: "Krishi Manage",
    icon: "manage",
    items: [
      { href: "/cycles", label: "Crop cycles", icon: "cycles" },
      { href: "/tasks", label: "Tasks", icon: "tasks" },
      { href: "/activities", label: "Daily log", icon: "diary" },
      { href: "/inventory", label: "Inventory", icon: "inventory" },
      { href: "/harvests", label: "Harvests & sales", icon: "harvest" },
      { href: "/orders", label: "Orders", icon: "tasks", editorsOnly: true },
      { href: "/fertilizer", label: "Soil and fertiliser", icon: "crop" },
      { href: "/sensors", label: "Soil sensors", icon: "sprout" },
    ],
  },
  { title: "Krishi Vision", icon: "vision", items: [{ href: "/vision", label: "Disease check", icon: "camera" }] },
  { title: "Krishi Copilot", icon: "copilot", items: [{ href: "/copilot", label: "Ask Copilot", icon: "sparkle" }] },
  {
    title: "Krishi Analytics",
    icon: "analytics",
    items: [
      { href: "/analytics", label: "Performance", icon: "analytics", editorsOnly: true },
      { href: "/report", label: "Plan vs actual", icon: "report", editorsOnly: true },
      { href: "/season", label: "Season review", icon: "sparkle", editorsOnly: true },
      { href: "/statement", label: "Farm statement", icon: "book", editorsOnly: true },
    ],
  },
  {
    title: "Workspace",
    icon: "settings",
    items: [
      { href: "/knowledge", label: "Knowledge base", icon: "book", editorsOnly: true },
      { href: "/members", label: "People", icon: "people", editorsOnly: true },
    ],
  },
];

const FARM_NAV: NavItem[] = FARM_GROUPS.flatMap((g) => g.items);

/** Pages about money, plans and people, which a worker cannot open even by typing the address. */
export const isEditorsOnly = (pathname: string) => FARM_NAV.some((n) => n.editorsOnly && pathname.split("/")[3] === n.href.slice(1));

const GLOBAL_NAV: NavItem[] = [
  { href: "/farms", label: "My farms", icon: "farms" },
  { href: "/crops", label: "Crop explorer", icon: "crop" },
  { href: "/diseases", label: "Disease library", icon: "leaf" },
  { href: "/billing", label: "Plan and usage", icon: "wallet", editorsOnly: true },
  { href: "/account", label: "My account", icon: "people" },
  { href: "/admin-panel", label: "Platform admin", icon: "shield", staffOnly: true },
];

function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
}

export function Avatar({ name, className = "h-7 w-7 text-[0.6875rem]" }: { name: string; className?: string }) {
  return (
    <span className={cx("inline-flex shrink-0 items-center justify-center rounded-full bg-stone-500 font-semibold text-white", className)}>
      {initials(name) || "?"}
    </span>
  );
}

function NavLink({ item, href, active, collapsed, onNavigate }: { item: NavItem; href: string; active: boolean; collapsed: boolean; onNavigate?: () => void }) {
  return (
    <Link
      href={href}
      onClick={onNavigate}
      title={collapsed ? tr(item.label) : undefined}
      className={cx(
        "group flex items-center gap-3 rounded-xl px-3 py-[0.5625rem] text-[0.9375rem] transition",
        collapsed && "justify-center px-0",
        active
          ? "bg-brand-600 font-medium text-white shadow-[0_4px_14px_-4px_rgba(22,137,74,0.55)]"
          : "text-stone-700 hover:bg-stone-100 hover:text-ink",
      )}
    >
      <Icon name={item.icon} className={cx("h-[1.1875rem] w-[1.1875rem] shrink-0", active ? "text-white" : "text-stone-600 group-hover:text-ink")} />
      {!collapsed && <span className="truncate">{tr(item.label)}</span>}
    </Link>
  );
}

/** The current farm and its business; opens a list of the person's other farms. */
function FarmSwitcher({ farm, onNavigate }: { farm: Farm; onNavigate?: () => void }) {
  const [open, setOpen] = useState(false);
  const { data: farms } = useFetch<Farm[]>("/farms/");
  const others = (farms ?? []).filter((f) => f.id !== farm.id);
  const label = (
    <>
      <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
        <Icon name="sprout" className="h-4 w-4" />
      </span>
      <span className="min-w-0 flex-1 text-left">
        <span className="block truncate text-sm font-semibold">{farm.name}</span>
        <span className="block truncate text-xs text-stone-500">{farm.organization_name}</span>
      </span>
    </>
  );
  const box = "flex w-full items-center gap-2 rounded-xl border border-line px-3 py-2";
  if (others.length === 0) return <div className={cx("mb-2 mt-1", box)}>{label}</div>;
  return (
    <div className="mb-2 mt-1">
      <button onClick={() => setOpen(!open)} aria-expanded={open} aria-label={tr("Switch farm")} className={cx(box, "hover:bg-stone-50")}>
        {label}
        <Icon name="chevronDown" className={cx("h-4 w-4 shrink-0 text-stone-500 transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="mt-1 rounded-xl border border-line p-1">
          {others.map((f) => (
            <Link
              key={f.id}
              href={`/farms/${f.id}`}
              onClick={() => {
                setOpen(false);
                onNavigate?.();
              }}
              className="block rounded-lg px-2.5 py-2 hover:bg-stone-100"
            >
              <span className="block truncate text-sm font-medium">{f.name}</span>
              <span className="block truncate text-xs text-stone-500">
                {f.organization_name} · {td(f.my_role)}
              </span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function Sidebar({ farm, collapsed, setCollapsed, onNavigate }: { farm?: Farm; collapsed: boolean; setCollapsed: (v: boolean) => void; onNavigate?: () => void }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  useEffect(() => {
    if (user) void keepPush(user.id);
  }, [user]);
  const base = farm ? `/farms/${farm.id}` : "";
  const name = user ? user.first_name || user.username : "";
  // Outside a farm there is one role to show only if it is the same in every business.
  const roles = [...new Set(user?.memberships?.map((m) => m.role))];
  const role = farm?.my_role ?? (roles.length > 1 ? "" : (roles[0] ?? (user?.is_staff ? "admin" : "member")));

  return (
    <aside className={cx("flex h-full flex-col rounded-2xl border border-line bg-white p-3 shadow-[0_1px_2px_rgba(0,0,0,0.03)]", collapsed ? "w-[4.5rem]" : "w-[16.5rem]")}>
      <div className={cx("mb-4 flex items-center px-2 pt-1", collapsed ? "flex-col gap-3" : "justify-between")}>
        <Link href="/farms" onClick={onNavigate}>
          {collapsed ? <LogoMark /> : <Logo />}
        </Link>
        <div className={cx("flex items-center gap-1 text-stone-500", collapsed && "flex-col")}>
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="hidden rounded-lg p-1.5 hover:bg-stone-100 hover:text-ink md:block"
            title={collapsed ? tr("Expand sidebar") : tr("Collapse sidebar")}
            aria-label={collapsed ? tr("Expand sidebar") : tr("Collapse sidebar")}
          >
            <Icon name={collapsed ? "expand" : "collapse"} />
          </button>
        </div>
      </div>

      <nav className="-mx-1 flex-1 space-y-0.5 overflow-y-auto px-1 pb-2">
        {farm && (
          <>
            {!collapsed && (
              <FarmSwitcher farm={farm} onNavigate={onNavigate} />
            )}
            {FARM_GROUPS.map((g, gi) => {
              const items = g.items.filter((n) => !n.editorsOnly || farm.my_role !== "worker");
              if (items.length === 0) return null;
              return (
                <div key={gi} className={cx(gi > 0 && "pt-2")}>
                  {g.title &&
                    (collapsed ? (
                      <div className="mx-3 mb-1.5 border-t border-line" />
                    ) : (
                      <div className="flex items-center gap-1.5 px-3 pb-1 pt-1 text-[0.6875rem] font-semibold uppercase tracking-[0.06em] text-stone-500">
                        {g.icon && <Icon name={g.icon} className="h-3.5 w-3.5" />}
                        {tr(g.title)}
                      </div>
                    ))}
                  <div className="space-y-0.5">
                    {items.map((n) => {
                      const href = base + n.href;
                      const active = n.href === "" ? pathname === base : pathname.startsWith(href);
                      return <NavLink key={n.href} item={n} href={href} active={active} collapsed={collapsed} onNavigate={onNavigate} />;
                    })}
                  </div>
                </div>
              );
            })}
            <div className="mx-2 my-3 border-t border-line" />
          </>
        )}
        {GLOBAL_NAV.filter((n) => (!n.staffOnly || user?.is_staff) && (!n.editorsOnly || user?.memberships?.some((m) => m.role !== "worker"))).map((n) => (
          <NavLink key={n.href} item={n} href={n.href} active={pathname.startsWith(n.href) && (n.href !== "/farms" || !farm)} collapsed={collapsed} onNavigate={onNavigate} />
        ))}
      </nav>

      {user && (
        <div className={cx("mt-3 flex items-center gap-2 px-1 pt-2", collapsed && "flex-col")}>
          <Avatar name={name} />
          {!collapsed && (
            <div className="min-w-0 flex-1 truncate text-sm">
              <span className="font-medium">{name.split(" ")[0]}</span>
              {role && <span className="text-stone-500"> · {td(role.charAt(0).toUpperCase() + role.slice(1))}</span>}
            </div>
          )}
          <div className={cx("flex items-center text-stone-500", collapsed && "flex-col")}>
            <button onClick={logout} className="rounded-lg p-1.5 hover:bg-stone-100 hover:text-ink" title={tr("Sign out")} aria-label={tr("Sign out")}>
              <Icon name="logout" />
            </button>
          </div>
        </div>
      )}
    </aside>
  );
}

const SEGMENT_LABELS: Record<string, Key> = Object.fromEntries(FARM_NAV.filter((n) => n.href).map((n) => [n.href.slice(1), n.label]));

function Breadcrumb({ farm }: { farm?: Farm }) {
  const pathname = usePathname();
  const crumbs: { label: string; href?: string }[] = [];
  const global = GLOBAL_NAV.find((n) => n.href !== "/farms" && pathname.startsWith(n.href));
  if (global) crumbs.push({ label: tr(global.label) });
  else {
    crumbs.push({ label: tr("My farms"), href: "/farms" });
    if (farm) {
      const rest = pathname.split("/").slice(3);
      crumbs.push({ label: farm.name, href: rest.length ? `/farms/${farm.id}` : undefined });
      if (rest[0]) crumbs.push({ label: SEGMENT_LABELS[rest[0]] ? tr(SEGMENT_LABELS[rest[0]]) : rest[0], href: rest[1] ? `/farms/${farm.id}/${rest[0]}` : undefined });
      if (rest[1]) crumbs.push({ label: `#${rest[1]}` });
    }
  }
  return (
    <nav className="flex min-w-0 items-center gap-2 text-[0.9375rem]">
      {crumbs.map((c, i) => (
        <span key={i} className={cx("min-w-0 items-center gap-2", c.href ? "hidden sm:flex" : "flex") /* a phone has room for the page only; the back button does the rest */}>
          {i > 0 && <span className="hidden text-stone-500 sm:inline">/</span>}
          {c.href ? (
            <Link href={c.href} className="truncate py-1 text-stone-500 hover:text-ink">
              {c.label}
            </Link>
          ) : (
            <span className="truncate font-medium text-ink">{c.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}

export function AppShell({ farm, children }: { farm?: Farm; children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    setCollapsed(localStorage.getItem("krishios.sidebar") === "collapsed");
  }, []);
  const toggle = (v: boolean) => {
    setCollapsed(v);
    localStorage.setItem("krishios.sidebar", v ? "collapsed" : "open");
  };

  return (
    <div className="flex min-h-screen w-full">
      {/* Desktop sidebar */}
      <div className="sticky top-0 hidden h-screen shrink-0 p-4 pr-0 md:block print:hidden">
        <Sidebar farm={farm} collapsed={collapsed} setCollapsed={toggle} />
      </div>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 bg-black/25 md:hidden" onClick={() => setMobileOpen(false)}>
          <div className="h-full w-fit p-3" onClick={(e) => e.stopPropagation()}>
            <Sidebar farm={farm} collapsed={false} setCollapsed={() => {}} onNavigate={() => setMobileOpen(false)} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex print:hidden h-[4.75rem] items-center gap-3 bg-canvas/90 px-4 backdrop-blur sm:px-6">
          <button onClick={() => setMobileOpen(true)} className="rounded-full border border-line bg-white p-2 md:hidden" aria-label={tr("Open menu")}>
            <Icon name="menu" />
          </button>
          {pathname !== "/farms" && (
            <button
              onClick={() => router.back()}
              className="hidden h-10 w-10 shrink-0 items-center justify-center rounded-full border border-line bg-white text-ink shadow-[0_1px_2px_rgba(0,0,0,0.04)] hover:bg-stone-50 md:flex"
              aria-label={tr("Back")}
            >
              <Icon name="chevronLeft" />
            </button>
          )}
          <Breadcrumb farm={farm} />
          <div className="ml-auto flex items-center gap-2">
            <Bell />
            <LanguageSwitch />
          </div>
        </header>
        <div className="print:hidden">
          <OfflineBar farmId={farm?.id} canEdit={!!farm && farm.my_role !== "worker"} />
        </div>
        <main className="min-w-0 flex-1 px-4 pb-10 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
