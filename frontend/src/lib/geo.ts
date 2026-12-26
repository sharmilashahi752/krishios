// The area of a field from the positions of its corners. Runs on the phone; the positions are never sent.

/** Degrees, and the accuracy the phone reports: it expects to be within `acc` metres of the truth 95% of the time. */
export type Position = { lat: number; lon: number; acc: number };

const EARTH_M = 6371008.8;
const rad = Math.PI / 180;

/** Metres east and north of the first corner. Flat is exact enough for land a person can walk around. */
export function flat(p: Position[]): [number, number][] {
  if (!p.length) return [];
  const o = p[0];
  return p.map((a) => [(a.lon - o.lon) * rad * EARTH_M * Math.cos(o.lat * rad), (a.lat - o.lat) * rad * EARTH_M]);
}

/** One position from several readings at the same spot: the exact ones count more. The error is not
 * called smaller than the best reading's, because GPS readings of one minute are wrong in the same direction. */
export function average(readings: Position[]): Position | null {
  if (!readings.length) return null;
  let w = 0, lat = 0, lon = 0;
  for (const r of readings) {
    const k = 1 / Math.max(r.acc, 1) ** 2;
    w += k;
    lat += k * r.lat;
    lon += k * r.lon;
  }
  return { lat: lat / w, lon: lon / w, acc: Math.min(...readings.map((r) => r.acc)) };
}

type P = [number, number];
const side = (a: P, b: P, c: P) => Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
const cross = (a: P, b: P, c: P, d: P) => side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;

/** Corners in the order they were walked. `errorHa`: the true area lies within it about 95% of the time, if the
 * errors of the corners are independent. `crossed`: the border cuts itself, so the area means nothing. */
export function measure(corners: Position[]) {
  const p = flat(corners);
  const n = p.length;
  let twice = 0, around = 0, variance = 0, crossed = false;
  for (let i = 0; i < n; i++) {
    const a = p[i], b = p[(i + 1) % n], before = p[(i + n - 1) % n];
    twice += a[0] * b[1] - b[0] * a[1];
    around += Math.hypot(b[0] - a[0], b[1] - a[1]);
    // 95% of a round error lies within 2.45 sigma; moving this corner changes the area by half the opposite chord.
    variance += (corners[i].acc / 2.45) ** 2 * ((b[0] - before[0]) ** 2 + (b[1] - before[1]) ** 2) / 4;
    for (let j = i + 2; j < n; j++) if ((j + 1) % n !== i && cross(a, b, p[j], p[(j + 1) % n])) crossed = true;
  }
  return { ha: Math.abs(twice) / 2 / 10000, errorHa: (1.96 * Math.sqrt(variance)) / 10000, aroundM: around, crossed };
}
