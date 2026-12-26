"use client";
// Measure a field by standing at each corner with the phone. The positions stay in this page; only the area goes into the form.
import { useEffect, useRef, useState } from "react";

import { Alert, Button } from "./ui";
import { area, num } from "@/lib/format";
import { average, flat, measure, type Position } from "@/lib/geo";
import { tr } from "@/lib/i18n";

const STAND_MS = 5000; // readings of this long are put together for one corner
const GIVE_UP_MS = 25000;
const WEAK_M = 25; // a corner this uncertain would spoil the area of a small field

// A finger beside the window closes it; the corners already walked must not be lost by that.
let walked: Position[] = [];

export function MeasureField({ unit, onUse }: { unit: string; onUse: (ha: number) => void }) {
  const [open, setOpen] = useState(false);
  const [corners, setCorners] = useState<Position[]>(walked);
  const [here, setHere] = useState<Position | null>(null);
  const [standing, setStanding] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const readings = useRef<Position[]>([]);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => {
    if (!open || !navigator.geolocation) return;
    const watch = navigator.geolocation.watchPosition(
      ({ coords: c }) => {
        const p = { lat: c.latitude, lon: c.longitude, acc: c.accuracy };
        setHere(p);
        readings.current.push(p);
        setProblem(null);
      },
      (e) => setProblem(e.code === e.PERMISSION_DENIED ? tr("This page may not use your position. Allow it in the browser and try again.") : tr("No GPS signal. Go outside, away from trees and walls, and wait a little.")),
      { enableHighAccuracy: true, maximumAge: 0, timeout: 30000 },
    );
    // A phone that switches its screen off stops the GPS too.
    let lock: WakeLockSentinel | undefined, gone = false;
    navigator.wakeLock?.request("screen").then((l) => (gone ? void l.release() : (lock = l)), () => {});
    return () => {
      gone = true;
      navigator.geolocation.clearWatch(watch);
      clearTimeout(timer.current);
      void lock?.release();
    };
  }, [open]);

  const keep = (c: Position[]) => {
    walked = c;
    setCorners(c);
  };

  function mark() {
    readings.current = [];
    setStanding(true);
    setProblem(null);
    const started = Date.now();
    const look = () => {
      const p = average(readings.current);
      if (!p && Date.now() - started < GIVE_UP_MS) {
        timer.current = setTimeout(look, 1000);
        return;
      }
      setStanding(false);
      if (!p) setProblem(tr("No GPS signal. Go outside, away from trees and walls, and wait a little."));
      else if (p.acc > WEAK_M) setProblem(tr("The GPS is only sure within {m} m here, so this corner was not marked. Wait a little and try again.", { m: num(p.acc) }));
      else keep([...walked, p]);
    };
    timer.current = setTimeout(look, STAND_MS);
  }

  if (!open)
    return (
      <Button type="button" size="sm" variant="secondary" onClick={() => setOpen(true)}>
        {tr("Measure by walking")}
      </Button>
    );

  const m = measure(corners);
  const done = corners.length >= 3 && !m.crossed && m.ha > 0;
  const p = flat(corners);
  const xs = p.map((c) => c[0]), ys = p.map((c) => -c[1]);
  const wide = Math.max(...xs) - Math.min(...xs), high = Math.max(...ys) - Math.min(...ys);
  const size = Math.max(wide, high, 5);
  const pad = size * 0.12;

  return (
    <div role="group" aria-label={tr("Measure by walking")} className="space-y-3 rounded-2xl border border-line bg-stone-50 p-4 text-sm">
      <p>{tr("Walk around the field. At each corner stand still and press “Mark this corner”. Go in order, without crossing the field.")}</p>
      {typeof navigator !== "undefined" && !navigator.geolocation ? (
        <Alert>{tr("This device cannot find its position.")}</Alert>
      ) : (
        <>
          {problem && <Alert tone="amber">{problem}</Alert>}
          <p className="text-xs text-stone-500" aria-live="polite">
            {here ? tr("GPS is sure within {m} m. {n} corners marked.", { m: num(here.acc), n: corners.length }) : tr("Looking for your position…")}
          </p>
          {p.length > 1 && (
            <svg viewBox={`${Math.min(...xs) - pad} ${Math.min(...ys) - pad} ${wide + 2 * pad} ${high + 2 * pad}`} className="mx-auto h-44 w-full" role="img" aria-label={tr("Shape of the field")}>
              <polygon points={p.map((c) => `${c[0]},${-c[1]}`).join(" ")} className={m.crossed ? "fill-red-100 stroke-red-600" : "fill-brand-100 stroke-brand-600"} strokeWidth={2} vectorEffect="non-scaling-stroke" />
              {p.map((c, i) => (
                <circle key={i} cx={c[0]} cy={-c[1]} r={size * 0.025} className="fill-brand-700" />
              ))}
            </svg>
          )}
          {m.crossed && <Alert>{tr("The border crosses itself. Remove the last corner, or start again and go in order.")}</Alert>}
          {done && (
            <div>
              <p className="num text-xl font-semibold">{area(m.ha, unit)}</p>
              <p className="text-xs text-stone-500">
                {tr("Probably between {low} and {high}. {m} m around.", { low: area(Math.max(m.ha - m.errorHa, 0), unit), high: area(m.ha + m.errorHa, unit), m: num(m.aroundM) })}
              </p>
              {m.errorHa > m.ha * 0.25 && (
                <div className="mt-2">
                  <Alert tone="amber">{tr("This field is small for GPS, so the area is rough. Use the area on your land paper (lalpurja) if you have it.")}</Alert>
                </div>
              )}
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" variant={done ? "secondary" : "primary"} disabled={standing} onClick={mark}>
              {standing ? tr("Stand still…") : tr("Mark this corner")}
            </Button>
            {done && (
              <Button
                type="button"
                size="sm"
                icon="check"
                disabled={standing}
                onClick={() => {
                  onUse(m.ha);
                  keep([]);
                  setOpen(false);
                }}
              >
                {tr("Use this area")}
              </Button>
            )}
            {corners.length > 0 && !standing && (
              <>
                <Button type="button" size="sm" variant="ghost" onClick={() => keep(corners.slice(0, -1))}>
                  {tr("Remove the last corner")}
                </Button>
                <Button type="button" size="sm" variant="ghost" onClick={() => keep([])}>
                  {tr("Start again")}
                </Button>
              </>
            )}
          </div>
          <p className="text-xs text-stone-500">{tr("Your position stays on this phone. Only the area is saved.")}</p>
        </>
      )}
    </div>
  );
}
