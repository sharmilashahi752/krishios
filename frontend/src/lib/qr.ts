// Makes a QR code (ISO/IEC 18004) for a short text: bytes, error correction M, versions 1 to 6.
// Enough for a web address of up to 106 letters. Checked with a separate reader, see e2e/qr-reader.ts.

const EC_PER_BLOCK = [0, 10, 16, 26, 18, 24, 16];
const BLOCKS = [0, 1, 1, 1, 2, 2, 4];
const TOTAL = [0, 26, 44, 70, 100, 134, 172]; // data and error correction bytes

const times = (a: number, b: number) => {
  let r = 0;
  for (let i = 7; i >= 0; i--) r = ((r << 1) ^ ((r >> 7) * 0x11d)) ^ (((b >> i) & 1) * a);
  return r;
};

/** Reed-Solomon error correction bytes. */
function correction(data: number[], n: number) {
  const gen = [...Array(n - 1).fill(0), 1];
  let root = 1;
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) gen[j] = times(gen[j], root) ^ (gen[j + 1] ?? 0);
    root = times(root, 2);
  }
  const rest: number[] = Array(n).fill(0);
  for (const b of data) {
    const f = b ^ rest.shift()!;
    rest.push(0);
    gen.forEach((g, i) => (rest[i] ^= times(g, f)));
  }
  return rest;
}

function codewords(bytes: number[], version: number) {
  const size = TOTAL[version] - EC_PER_BLOCK[version] * BLOCKS[version];
  const bits = [0, 1, 0, 0];
  const add = (v: number) => {
    for (let i = 7; i >= 0; i--) bits.push((v >> i) & 1);
  };
  add(bytes.length);
  bytes.forEach(add);
  for (let i = 0; i < 4; i++) bits.push(0);
  const data: number[] = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(""), 2));
  for (let pad = 0xec; data.length < size; pad ^= 0xec ^ 0x11) data.push(pad);

  // Shorter blocks come first; their bytes are then taken in turn.
  const n = BLOCKS[version];
  const short = Math.floor(size / n);
  const blocks: number[][] = [];
  for (let i = 0, at = 0; i < n; i++) {
    const len = short + (i >= n - (size % n) ? 1 : 0);
    blocks.push(data.slice(at, (at += len)));
  }
  const ec = blocks.map((b) => correction(b, EC_PER_BLOCK[version]));
  const out: number[] = [];
  for (let i = 0; i <= short; i++) for (const b of blocks) if (i < b.length) out.push(b[i]);
  for (let i = 0; i < EC_PER_BLOCK[version]; i++) for (const b of ec) out.push(b[i]);
  return out;
}

const MASKS: ((x: number, y: number) => boolean)[] = [
  (x, y) => (x + y) % 2 === 0,
  (x, y) => y % 2 === 0,
  (x) => x % 3 === 0,
  (x, y) => (x + y) % 3 === 0,
  (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0,
  (x, y) => ((x * y) % 2) + ((x * y) % 3) === 0,
  (x, y) => (((x * y) % 2) + ((x * y) % 3)) % 2 === 0,
  (x, y) => (((x + y) % 2) + ((x * y) % 3)) % 2 === 0,
];

/** How hard a pattern is to read: long runs, blocks, shapes like a corner mark, too dark or too light. */
function penalty(m: boolean[][]) {
  const n = m.length;
  let p = 0;
  let dark = 0;
  for (let a = 0; a < n; a++) {
    for (const at of [(b: number) => m[a][b], (b: number) => m[b][a]]) {
      let line = "";
      for (let b = 0; b < n; b++) line += at(b) ? "1" : "0";
      for (const run of line.match(/0{5,}|1{5,}/g) ?? []) p += run.length - 2;
      for (let b = 0; b + 11 <= n; b++) if (["10111010000", "00001011101"].includes(line.slice(b, b + 11))) p += 40;
    }
    for (let b = 0; b < n; b++) {
      if (m[a][b]) dark++;
      if (a && b && m[a][b] === m[a - 1][b] && m[a][b] === m[a][b - 1] && m[a][b] === m[a - 1][b - 1]) p += 3;
    }
  }
  return p + Math.floor(Math.abs((dark * 100) / (n * n) - 50) / 5) * 10;
}

/** Rows of squares, true for dark. A white edge of 4 squares belongs around it. */
export function qrCode(text: string): boolean[][] {
  const bytes = [...new TextEncoder().encode(text)];
  const version = [1, 2, 3, 4, 5, 6].find((v) => bytes.length + 2 <= TOTAL[v] - EC_PER_BLOCK[v] * BLOCKS[v]);
  if (!version) throw new Error("too long for a QR code");
  const n = version * 4 + 17;
  const m: boolean[][] = Array.from({ length: n }, () => Array(n).fill(false));
  const fixed: boolean[][] = Array.from({ length: n }, () => Array(n).fill(false));
  const set = (x: number, y: number, on: boolean) => {
    if (x < 0 || y < 0 || x >= n || y >= n) return;
    m[y][x] = on;
    fixed[y][x] = true;
  };

  for (let i = 0; i < n; i++) {
    set(6, i, i % 2 === 0);
    set(i, 6, i % 2 === 0);
  }
  for (const [cx, cy] of [[3, 3], [n - 4, 3], [3, n - 4]]) {
    for (let dy = -4; dy <= 4; dy++)
      for (let dx = -4; dx <= 4; dx++) {
        const d = Math.max(Math.abs(dx), Math.abs(dy));
        set(cx + dx, cy + dy, d !== 2 && d !== 4);
      }
  }
  if (version > 1) {
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) set(n - 7 + dx, n - 7 + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
  }

  const format = (mask: number) => {
    let rest = mask; // error correction M is 00
    for (let i = 0; i < 10; i++) rest = (rest << 1) ^ ((rest >> 9) * 0x537);
    const bits = ((mask << 10) | rest) ^ 0x5412;
    const bit = (i: number) => ((bits >> i) & 1) === 1;
    for (let i = 0; i < 6; i++) set(8, i, bit(i));
    set(8, 7, bit(6));
    set(8, 8, bit(7));
    set(7, 8, bit(8));
    for (let i = 9; i < 15; i++) set(14 - i, 8, bit(i));
    for (let i = 0; i < 8; i++) set(n - 1 - i, 8, bit(i));
    for (let i = 8; i < 15; i++) set(8, n - 15 + i, bit(i));
    set(8, n - 8, true);
  };
  format(0); // keeps the places free

  const data = codewords(bytes, version);
  let i = 0;
  for (let right = n - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5; // the dotted line
    const up = ((right + 1) & 2) === 0;
    for (let step = 0; step < n; step++) {
      const y = up ? n - 1 - step : step;
      for (const x of [right, right - 1]) {
        if (fixed[y][x]) continue;
        m[y][x] = i < data.length * 8 && ((data[i >> 3] >> (7 - (i & 7))) & 1) === 1;
        i++;
      }
    }
  }

  let best = { p: Infinity, m };
  MASKS.forEach((mask, k) => {
    format(k);
    const masked = m.map((row, y) => row.map((on, x) => on !== (!fixed[y][x] && mask(x, y))));
    const p = penalty(masked);
    if (p < best.p) best = { p, m: masked };
  });
  return best.m;
}
