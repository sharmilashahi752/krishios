// Reads a QR code back, written apart from src/lib/qr.ts so that one mistake is not made twice:
// it takes the squares in reading order, checks the format against its own table and the bytes with syndromes.

// Format patterns for error correction M, masks 0 to 7, as printed in the standard's table (first bit first).
const FORMATS = ["101010000010010", "101000100100101", "101111001111100", "101101101001011", "100010111111001", "100000011001110", "100111110010111", "100101010100000"];
const BLOCKS = [0, 1, 1, 1, 2, 2, 4];
const EC = [0, 10, 16, 26, 18, 24, 16];

const EXP: number[] = [];
const LOG: number[] = [];
for (let i = 0, x = 1; i < 255; i++) {
  EXP[i] = x;
  LOG[x] = i;
  x *= 2;
  if (x > 255) x ^= 0x11d;
}

export function readQr(m: boolean[][]): string {
  const n = m.length;
  const version = (n - 17) / 4;
  const at = (row: number, col: number) => (m[row][col] ? "1" : "0");
  // Around the top left corner: along row 8, then up column 8.
  const one = [0, 1, 2, 3, 4, 5, 7, 8].map((c) => at(8, c)).join("") + [7, 5, 4, 3, 2, 1, 0].map((r) => at(r, 8)).join("");
  // The copy: up from the bottom left corner, then along to the top right one.
  let two = "";
  for (let r = n - 1; r > n - 8; r--) two += at(r, 8);
  for (let c = n - 8; c < n; c++) two += at(8, c);
  if (one !== two) throw new Error(`the two formats differ: ${one} ${two}`);
  const mask = FORMATS.indexOf(one);
  if (mask < 0) throw new Error(`unknown format ${one}`);
  if (!m[n - 8][8]) throw new Error("the dark square is missing");

  const corner = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"];
  for (const [r0, c0] of [[0, 0], [0, n - 7], [n - 7, 0]])
    corner.forEach((want, r) => {
      if ([...want].map((_, c) => at(r0 + r, c0 + c)).join("") !== want) throw new Error("bad corner mark");
    });

  const reserved = (r: number, c: number) =>
    (r < 9 && c < 9) || (r < 9 && c >= n - 8) || (r >= n - 8 && c < 9) || r === 6 || c === 6 || (version > 1 && Math.abs(r - (n - 7)) <= 2 && Math.abs(c - (n - 7)) <= 2);
  const flip = [
    (i: number, j: number) => (i + j) % 2,
    (i: number) => i % 2,
    (_: number, j: number) => j % 3,
    (i: number, j: number) => (i + j) % 3,
    (i: number, j: number) => ((i >> 1) + Math.trunc(j / 3)) % 2,
    (i: number, j: number) => ((i * j) % 2) + ((i * j) % 3),
    (i: number, j: number) => (((i * j) % 2) + ((i * j) % 3)) % 2,
    (i: number, j: number) => (((i + j) % 2) + ((i * j) % 3)) % 2,
  ][mask];
  let bits = "";
  let upwards = true;
  for (const c of Array.from({ length: n }, (_, k) => n - 1 - k).filter((k) => (k > 6 ? k % 2 === 0 : k % 2 === 1))) {
    for (let k = 0; k < n; k++) {
      const r = upwards ? n - 1 - k : k;
      for (const col of [c, c - 1]) if (!reserved(r, col)) bits += m[r][col] !== (flip(r, col) === 0) ? "1" : "0";
    }
    upwards = !upwards;
  }
  const bytes = (bits.match(/.{8}/g) ?? []).map((b) => parseInt(b, 2));

  const blocks = BLOCKS[version];
  let data: number[] = [];
  for (let b = 0; b < blocks; b++) {
    const block = bytes.filter((_, i) => i % blocks === b);
    for (let s = 0; s < EC[version]; s++) {
      const sum = block.reduce((acc, v) => (acc ? EXP[(LOG[acc] + s) % 255] : 0) ^ v, 0);
      if (sum) throw new Error("damaged bytes");
    }
    data = [...data, ...block.slice(0, -EC[version])];
  }
  const text = data.map((v) => v.toString(2).padStart(8, "0")).join("");
  if (text.slice(0, 4) !== "0100") throw new Error("not bytes");
  const length = parseInt(text.slice(4, 12), 2);
  return new TextDecoder().decode(Uint8Array.from({ length }, (_, i) => parseInt(text.slice(12 + i * 8, 20 + i * 8), 2)));
}
