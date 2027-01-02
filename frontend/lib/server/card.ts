import { deflateSync, inflateSync } from "node:zlib";
import type { Metal } from "../rate-board";
import { ART, LETTERS, PALETTE, PALETTE_SILVER } from "./card-art";

/*
 * Draws the picture for a shared link by laying ready-made letters on a ready-made background. The usual way, through
 * next/og, needs far more computing time than Cloudflare's free plan allows for one request.
 */

const WIDTH = 1200;
const HEIGHT = 630;
const ROW = WIDTH + 1; // a PNG row starts with one extra byte
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

let art: Uint8Array | undefined;
let table: Uint32Array | undefined;

function crc(bytes: Uint8Array): number {
  table ??= Uint32Array.from({ length: 256 }, (_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) c = table[(c ^ bytes[i]) & 255] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function chunk(name: string, data: Uint8Array): Uint8Array {
  const out = new Uint8Array(data.length + 12);
  const view = new DataView(out.buffer);
  view.setUint32(0, data.length);
  for (let i = 0; i < 4; i++) out[4 + i] = name.charCodeAt(i);
  out.set(data, 8);
  view.setUint32(data.length + 8, crc(out.subarray(4, data.length + 8)));
  return out;
}

/** Draws one centred line of letters, with its baseline at `y`. */
function line(picture: Uint8Array, source: Uint8Array, names: string[], y: number, squeeze = 0) {
  const letters = names.map((name) => LETTERS[name]);
  let x = (WIDTH - letters.reduce((sum, l) => sum + l[0] + squeeze, -squeeze)) / 2;
  for (const [advance, left, top, wide, high, from] of letters) {
    const start = Math.round(x) + left;
    for (let r = 0; r < high; r++) {
      const to = (y + top + r) * ROW + 1 + start;
      for (let c = 0; c < wide; c++) {
        const ink = source[ROW * HEIGHT + from + r * wide + c];
        if (ink > picture[to + c]) picture[to + c] = ink;
      }
    }
    x += advance + squeeze;
  }
}

const OWN = PALETTE.length / 6; // the card's own colours come first, a festival's after them

/** Lays a festival's ready-made band over the logo's place at the top: 200 colours, then 1200 dots a row. */
function lay(picture: Uint8Array, band: Uint8Array) {
  for (let from = 600, r = 0; from + WIDTH <= band.length; from += WIDTH, r++) {
    for (let c = 0; c < WIDTH; c++) picture[r * ROW + 1 + c] = OWN + band[from + c];
  }
}

/** `price` such as "₹11,560" and `date` such as "2026-12-23". Without them the card carries no rate. */
export function drawCard(share: { price: string; date: string } | null, festival: Uint8Array | null = null, metal: Metal = "gold"): Uint8Array<ArrayBuffer> {
  art ??= new Uint8Array(inflateSync(Buffer.from(ART, "base64")));
  const picture = art.slice(0, ROW * HEIGHT);
  const month = share ? Number(share.date.slice(5, 7)) - 1 : -1;
  if (share && MONTHS[month]) {
    line(picture, art, [metal === "gold" ? "lead" : "leadSilver", ...String(Number(share.date.slice(8))).split("").map((d) => `s${d}`), `m${month}`], 227);
    line(picture, art, [...share.price].map((c) => `b${c}`).filter((name) => LETTERS[name]), 381, -7);
    line(picture, art, ["unit"], 460);
  } else {
    line(picture, art, ["none"], 300);
  }
  const band = festival ? new Uint8Array(inflateSync(festival)) : null;
  if (band) lay(picture, band);
  const header = new Uint8Array(13);
  const view = new DataView(header.buffer);
  view.setUint32(0, WIDTH);
  view.setUint32(4, HEIGHT);
  header.set([8, 3, 0, 0, 0], 8);
  const parts = [
    Uint8Array.of(137, 80, 78, 71, 13, 10, 26, 10),
    chunk("IHDR", header),
    chunk("PLTE", Uint8Array.from([...Buffer.from(metal === "gold" ? PALETTE : PALETTE_SILVER, "hex"), ...(band ? band.subarray(0, 600) : [])])),
    chunk("IDAT", deflateSync(picture, { level: 1 })),
    chunk("IEND", new Uint8Array()),
  ];
  const png = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const part of parts) {
    png.set(part, at);
    at += part.length;
  }
  return png;
}
