"use client";
import Link from "next/link";
import { useEffect, useRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";

import { Icon, type IconName } from "./Icon";
import { tr } from "@/lib/i18n";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost"; size?: "sm" | "md"; icon?: IconName };

export function Button({ variant = "primary", size = "md", icon, className, children, ...p }: BtnProps) {
  return (
    <button
      {...p}
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-full font-medium transition disabled:cursor-not-allowed disabled:opacity-50",
        // Bigger on phones so they are easy to tap.
        size === "sm" ? "h-10 px-3.5 text-[0.8125rem] sm:h-8 sm:px-3" : "h-11 px-4 text-sm sm:h-10",
        variant === "primary" && "bg-brand-600 text-white shadow-[0_4px_12px_-4px_rgba(22,137,74,0.6)] hover:bg-brand-700",
        variant === "secondary" && "border border-line bg-white text-ink hover:bg-stone-50",
        variant === "danger" && "bg-red-600 text-white hover:bg-red-700",
        variant === "ghost" && "text-stone-600 hover:bg-stone-100 hover:text-ink",
        className,
      )}
    >
      {icon && <Icon name={icon} className={size === "sm" ? "h-[0.9375rem] w-[0.9375rem] shrink-0" : "h-4 w-4 shrink-0"} />}
      {children}
    </button>
  );
}

export function Card({ title, icon, actions, children, className }: { title?: ReactNode; icon?: IconName; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("min-w-0 rounded-2xl border border-line bg-white p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)] sm:p-5", className)}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          {title && (
            <h2 className="flex items-center gap-2.5 text-[1rem] font-semibold text-ink">
              {icon && (
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                  <Icon name={icon} className="h-4 w-4" />
                </span>
              )}
              {title}
            </h2>
          )}
          {actions && <div className="ml-auto flex flex-wrap items-center justify-end gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[1.375rem] font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-[0.9375rem] text-stone-500">{subtitle}</p>}
      </div>
      {actions && <div className="ml-auto flex flex-wrap items-center justify-end gap-2">{actions}</div>}
    </div>
  );
}

export function Label({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block min-w-0 text-sm">
      <span className="mb-1.5 block font-medium text-stone-700">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-stone-500">{hint}</span>}
    </label>
  );
}

const inputCls =
  "w-full rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-stone-400 focus:border-brand-400 focus:ring-4 focus:ring-brand-100";

export const Input = (p: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cx(inputCls, p.className)} />;
export const Select = (p: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cx(inputCls, p.className)} />;
export const Textarea = (p: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cx(inputCls, p.className)} />;

/** Soft chip, like the "Referral" / "Wedding" tags in the reference. */
export function Badge({ children, tone = "stone" }: { children: ReactNode; tone?: "stone" | "green" | "amber" | "red" | "blue" }) {
  const tones = {
    stone: "bg-stone-100 text-stone-700",
    green: "bg-brand-50 text-brand-700",
    amber: "bg-amber-50 text-amber-700",
    red: "bg-red-50 text-red-700",
    blue: "bg-sky-50 text-sky-700",
  };
  return <span className={cx("inline-flex items-center rounded-md px-2 py-0.5 text-[0.8125rem] font-medium", tones[tone])}>{children}</span>;
}

/** Coloured dot + label, like the "● New" / "● Contacted" stage cells in the reference. */
export function Status({ children, tone = "stone" }: { children: ReactNode; tone?: "stone" | "green" | "amber" | "red" | "blue" }) {
  const tones = {
    stone: ["bg-stone-400", "text-stone-600"],
    green: ["bg-brand-500", "text-brand-700"],
    amber: ["bg-amber-500", "text-amber-700"],
    red: ["bg-red-500", "text-red-700"],
    blue: ["bg-sky-500", "text-sky-700"],
  }[tone];
  return (
    <span className={cx("inline-flex items-center gap-1.5 text-[0.875rem] font-medium capitalize", tones[1])}>
      <span className={cx("h-2 w-2 rounded-full", tones[0])} />
      {children}
    </span>
  );
}

export function Stat({ label, value, sub, tone, icon }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "good" | "bad"; icon?: IconName }) {
  return (
    <div className="rounded-2xl border border-line bg-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
      <div className="flex items-center gap-2 text-[0.9375rem] font-semibold text-ink">
        {icon && <Icon name={icon} className="h-[1.125rem] w-[1.125rem] text-stone-500" />}
        {label}
      </div>
      <div className={cx("num mt-3 text-[1.375rem] font-semibold leading-tight tracking-tight sm:text-[1.75rem] sm:leading-none", tone === "good" && "text-brand-600", tone === "bad" && "text-red-700")}>{value}</div>
      {sub && <div className="mt-2 text-[0.8125rem] text-stone-500">{sub}</div>}
    </div>
  );
}

/** On phones (below 640 px) each row becomes a small card with the column name
 * beside each value, so nothing is hidden off the right edge. Pass stack={false}
 * for a table that should keep its columns (it then scrolls sideways). */
export function Table({ head, children, empty, stack = true }: { head: ReactNode[]; children: ReactNode; empty?: boolean; stack?: boolean }) {
  const ref = useRef<HTMLTableElement>(null);
  useEffect(() => {
    const table = ref.current;
    if (!table || !stack) return;
    const label = () => {
      const names = [...table.querySelectorAll("thead th")].map((th) => th.textContent?.trim() ?? "");
      table.querySelectorAll("tbody > tr").forEach((tr) =>
        [...tr.children].forEach((td, i) => td.setAttribute("data-label", (td as HTMLTableCellElement).colSpan > 1 ? "" : names[i] ?? "")),
      );
    };
    label();
    const obs = new MutationObserver(label);
    obs.observe(table, { childList: true, subtree: true, characterData: true });
    return () => obs.disconnect();
  }, [stack]);
  return (
    <div className="-mx-4 overflow-x-auto sm:-mx-5">
      <table ref={ref} className={cx("w-full text-[0.875rem]", stack && "stack-table")}>
        <thead>
          <tr className="border-y border-line text-left text-stone-500">
            {head.map((h, i) => (
              <th key={i} className="whitespace-nowrap border-r border-line px-4 py-2.5 font-medium last:border-r-0">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line [&>tr:hover]:bg-stone-50/70 [&>tr]:transition-colors">{children}</tbody>
      </table>
      {empty && <p className="py-8 text-center text-sm text-stone-500">{tr("Nothing recorded yet.")}</p>}
    </div>
  );
}

export const Td = ({ children, className }: { children?: ReactNode; className?: string }) => (
  <td className={cx("px-4 py-3 align-middle text-ink", className)}>{children}</td>
);

export function Alert({ children, tone = "red" }: { children: ReactNode; tone?: "red" | "amber" | "green" | "blue" }) {
  const t = {
    red: "border-red-100 bg-red-50 text-red-700",
    amber: "border-amber-200/70 bg-amber-50 text-amber-800",
    green: "border-brand-100 bg-brand-50 text-brand-800",
    blue: "border-sky-100 bg-sky-50 text-sky-800",
  };
  return <div className={cx("rounded-xl border px-4 py-2.5 text-sm", t[tone])}>{children}</div>;
}

export function Loading() {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-sm text-stone-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-200 border-t-brand-500" />
      {tr("Loading…")}
    </div>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [open]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/30 p-4 backdrop-blur-[2px] sm:p-10" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} className={cx("w-full rounded-3xl border border-line bg-white p-6 shadow-2xl", wide ? "max-w-3xl" : "max-w-lg")} onClick={(e) => e.stopPropagation()}>
        <div className="mb-5 flex items-center justify-between">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button onClick={onClose} className="flex h-9 w-9 items-center justify-center rounded-full border border-line text-stone-600 hover:bg-stone-50 hover:text-ink" aria-label={tr("Close")}>
            <Icon name="close" className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="inline-block py-2 text-sm font-medium text-brand-600 hover:text-brand-700 sm:py-0">
      {children} ›
    </Link>
  );
}

/** Pill segmented control, like the "All · 7D · 14D · 30D" range picker in the reference. */
export function Segmented<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <div className="inline-flex max-w-full overflow-x-auto rounded-full border border-line bg-white p-1">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx("shrink-0 whitespace-nowrap rounded-full px-3.5 py-2 text-[0.8125rem] font-medium transition sm:py-1", value === o.value ? "bg-brand-600 text-white shadow-sm" : "text-stone-600 hover:text-ink")}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
