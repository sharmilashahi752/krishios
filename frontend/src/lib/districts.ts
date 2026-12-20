"use client";
import { useFetch } from "./hooks";
import { getLang } from "./i18n";

/** The 77 districts as form options. The English name is what gets saved. */
export function useDistricts(load = true) {
  const { data } = useFetch<{ name: string; name_ne: string }[]>(load ? "/districts/" : null);
  return data?.map((d) => ({ value: d.name, label: getLang() === "ne" ? d.name_ne : d.name })) ?? null;
}
