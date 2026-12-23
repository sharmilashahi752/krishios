import { td, tr } from "@/lib/i18n";

export type Swings = Record<string, { swing: number; years: number; from: number; to: number }>;

/** Says for which crops the price risk comes from real prices. Nothing when there are none. */
export function PriceSwings({ swings }: { swings?: Swings }) {
  const crops = Object.entries(swings ?? {}).map(([crop, s]) => tr("{crop} {n}% ({from} to {to})", { crop: td(crop), n: Math.round(s.swing * 100), from: s.from, to: s.to }));
  return crops.length ? <>{tr("Measured from Kalimati prices instead of assumed: {crops}.", { crops: crops.join(", ") })}</> : null;
}
