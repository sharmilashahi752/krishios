"use client";
// English / Nepali text for the whole UI.
//
// English is the key: tr("Add task") shows "Add task" or "काम थप्नुहोस्". A key
// missing from ne.ts is a type error, so new UI text cannot be left untranslated.
//   tr(key, params)   text written in the frontend
//   trx(key, nodes)   the same, with React elements in the {slots}
//   td(text)          text that comes from the API (statuses, crop names, messages)
import { createContext, Fragment, useContext, useEffect, useState, type ReactNode } from "react";

import { FIELD_NAMES } from "./fields";
import { ne, type Key } from "./ne";
import { nePatterns, neServer } from "./ne-server";

export type { Key };
export type Lang = "en" | "ne";

const STORE = "krishios.lang";
const KNOWN: Record<string, string> = { ...ne, ...neServer };

// Read by tr/td during render. LanguageProvider remounts the app when it changes.
let current: Lang = "en";

export const getLang = () => current;

type Params = Record<string, string | number>;

export function tr(key: Key, params: Params = {}): string {
  const text: string = current === "ne" ? ne[key] : key;
  return text.replace(/\{(\w+)\}/g, (slot, k) => (k in params ? String(params[k]) : slot));
}

export function trx(key: Key, nodes: Record<string, ReactNode>): ReactNode {
  return tr(key)
    .split(/(\{\w+\})/)
    .map((part, i) => {
      const slot = part.match(/^\{(\w+)\}$/)?.[1];
      return <Fragment key={i}>{slot && slot in nodes ? nodes[slot] : part}</Fragment>;
    });
}

export function td(text: string): string;
export function td(text: string | null | undefined): string | null | undefined;
export function td(text: string | null | undefined) {
  if (!text || current === "en") return text;
  if (Object.hasOwn(KNOWN, text)) return KNOWN[text];
  for (const [pattern, translate] of nePatterns) {
    const m = text.match(pattern);
    if (m) return translate(m.slice(1), (s) => td(s));
  }
  return text;
}

/** A form field's name for an error message. */
export function fieldName(key: string) {
  if (Object.hasOwn(FIELD_NAMES, key)) return FIELD_NAMES[key][current === "ne" ? 1 : 0];
  return td(key.replaceAll("_", " "));
}

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void } | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setState] = useState<Lang>("en");

  const apply = (l: Lang) => {
    current = l;
    document.documentElement.lang = l;
    setState(l);
  };
  // The server always renders English; the saved choice is applied after hydration.
  useEffect(() => {
    if (localStorage.getItem(STORE) === "ne") apply("ne");
  }, []);

  const setLang = (l: Lang) => {
    localStorage.setItem(STORE, l);
    apply(l);
  };
  return (
    <Ctx.Provider value={{ lang, setLang }}>
      <Fragment key={lang}>{children}</Fragment>
    </Ctx.Provider>
  );
}

export function useLang() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useLang outside LanguageProvider");
  return c;
}
