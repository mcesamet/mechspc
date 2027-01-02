// Closed, little-endian TDMS segments. The header, metadata and raw data each
// have a separate end bound. No seek can consume bytes from the next section.
function safe(value: bigint) {
  const n = Number(value);
  if (!Number.isSafeInteger(n)) throw Error("TDMS integer exceeds safe precision");
  return n;
}

const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
const million = BigInt(1_000_000);
const scale = BigInt(2) ** BigInt(64);
const unixOrigin = BigInt(2_082_844_800);
const widths = new Map([[1, 1], [2, 2], [3, 4], [4, 8], [5, 1], [6, 2], [7, 4], [8, 8], [9, 4], [10, 8]]);

export function width(type: number) {
  const bytes = widths.get(type);
  if (!bytes) throw Error("Unsupported TDMS numeric type");
  return bytes;
}

export class Section {
  private view: DataView;
  private position: number;
  private end: number;

  constructor(view: DataView, start = 0, end = view.byteLength) {
    this.view = view;
    this.position = start;
    this.end = end;
  }

  get remaining() { return this.end - this.position; }

  private take(size: number) {
    if (size < 0 || size > this.remaining) throw Error("Truncated TDMS section");
    const p = this.position;
    this.position += size;
    return p;
  }

  split(size: number) {
    const start = this.take(size);
    return new Section(this.view, start, start + size);
  }

  u32() { return this.view.getUint32(this.take(4), true); }
  u64() { return safe(this.view.getBigUint64(this.take(8), true)); }

  text() {
    const size = this.u32();
    if (!size || size > 512) throw Error("Invalid TDMS label length");
    const p = this.take(size);
    const value = decoder.decode(new Uint8Array(this.view.buffer, this.view.byteOffset + p, size));
    if (value.trim() !== value || /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u.test(value))
      throw Error("Unsafe TDMS label");
    return value;
  }

  timestamp() {
    const ticks = this.view.getBigUint64(this.take(8), true);
    const seconds = this.view.getBigInt64(this.take(8), true);
    const nearest = (ticks * million + scale / BigInt(2)) / scale;
    const epoch_us = safe((seconds - unixOrigin) * million + nearest);
    return { seconds_1904: seconds.toString(), fraction_ticks: ticks.toString(), epoch_us };
  }

  number(type: number) {
    const p = this.take(width(type));
    const v = this.view;
    let n: number;
    switch (type) {
      case 1: return v.getInt8(p);
      case 2: return v.getInt16(p, true);
      case 3: return v.getInt32(p, true);
      case 4: return safe(v.getBigInt64(p, true));
      case 5: return v.getUint8(p);
      case 6: return v.getUint16(p, true);
      case 7: return v.getUint32(p, true);
      case 8: return safe(v.getBigUint64(p, true));
      case 9: n = v.getFloat32(p, true); break;
      default: n = v.getFloat64(p, true);
    }
    if (!Number.isFinite(n) || Math.abs(n) > Number.MAX_VALUE / 2)
      throw Error("TDMS value outside finite plot range");
    return n;
  }
}
