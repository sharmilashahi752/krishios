"use client";
import { day } from "./format";
import { useFetch } from "./hooks";
import { td } from "./i18n";
import type { Cycle } from "./types";

export function useCycleOptions(farmId: number) {
  const { data } = useFetch<Cycle[]>(`/cycles/?farm=${farmId}`);
  const options = (data ?? []).map((c) => ({ value: c.id, label: `${td(c.crop_name)} – ${day(c.start_date)}${c.field_name ? ` (${c.field_name})` : ""}` }));
  return { cycles: data ?? [], options, ready: data !== null };
}
