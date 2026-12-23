import { td, tr } from "@/lib/i18n";

export type Swings = Record<string, { swing: number; years: number; from: number; to: number; sources?: string[] }>;

/** Says for which crops the price risk comes from real prices. Nothing when there are none. */
export function PriceSwings({ swings }: { swings?: Swings }) {
  const crops = Object.entries(swings ?? {}).map(([crop, s]) => tr("{crop} {n}% ({from} to {to})", { crop: td(crop), n: Math.round(s.swing * 100), from: s.from, to: s.to }));
  const sources = [...new Set(Object.values(swings ?? {}).flatMap((s) => s.sources ?? []))];
  return crops.length ? (
    <>
      {tr("Measured from Kalimati prices instead of assumed: {crops}.", { crops: crops.join(", ") })}
      {sources.length > 0 && <> {tr("Older prices collected by {names} (CC BY 4.0), with only our crops kept.", { names: sources.join(", ") })}</>}
    </>
  ) : null;
}
