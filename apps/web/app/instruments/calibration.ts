import { interpolate, interval, validateCurve, type Curve } from "./curve.ts";
import { strictJson } from "../strictJson.mjs";
import { attachment, Capture, type Attachment, type Point } from "./acquisition.ts";

// Metadata and measured inputs are portable. Document bytes and their local
// verification state never are. No path or URL is resolved here.
export const referenceLimit = 16_384;
export const documentLimit = 16_000_000;
export type Certificate = {
  correlation_basis: string;
  id: string;
  device: string;
  channel: string;
  quantity: "temperature";
  unit: "K";
  laboratory: string;
  traceability: string;
  document_sha256: string;
  issued_us: number;
  valid_from_us: number;
  valid_until_us: number;
  minimum: number;
  maximum: number;
} & (Curve | {
  format: "mechspc.calibration/1";
  model: "additive";
  correction: number;
  uncertainty: number;
  kind: "standard" | "expanded";
  k: number;
  reading_u: "excludes-correction";
  correlation: number;
});
export type Calibration = {
  source: string;
  source_sha256: string;
  capture_sha256: string;
};
type Digest = (text: string) => Promise<string>;
const bytes = new TextEncoder();
const keys = ("format id device channel quantity unit laboratory traceability document_sha256 " +
  "issued_us valid_from_us valid_until_us minimum maximum model correction uncertainty kind k " +
  "reading_u correlation correlation_basis").split(" ");
const curveKeys = keys.filter(k => !["correction", "uncertainty", "kind", "k", "correlation"].includes(k))
  .concat("knots", "knot_correlation");
function exact(x: unknown, fields: string[]) {
  return !!x && typeof x === "object" && !Array.isArray(x) &&
    Object.keys(x).length === fields.length && fields.every(f => Object.hasOwn(x, f));
}
function label(s: unknown, max = 80) {
  return typeof s === "string" && !!s && s.trim() === s && s.length <= max &&
    !/[\p{Cc}\p{Cs}\p{Cf}]/u.test(s);
}

export function certificate(source: string): Certificate {
  if (typeof source !== "string" || bytes.encode(source).length > referenceLimit)
    throw Error("Expected a calibration reference up to 16 KiB");
  const c: Certificate = strictJson(source, "calibration");
  if (!exact(c, c?.model === "piecewise-linear" ? curveKeys : keys) ||
      ![c.id, c.device, c.channel].every(s => label(s)) ||
      ![c.laboratory, c.traceability, c.correlation_basis].every(s => label(s, 256)) ||
      typeof c.document_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(c.document_sha256))
    throw Error("Invalid calibration identity, traceability, digest or fields");
  if (c.quantity !== "temperature" || c.unit !== "K" ||
      ![c.minimum, c.maximum].every(v => Number.isFinite(v) && Math.abs(v) <= 1e6) ||
      c.minimum < 0 || c.maximum <= c.minimum)
    throw Error("Expected a valid kelvin range");
  if (![c.issued_us, c.valid_from_us, c.valid_until_us].every(Number.isSafeInteger) ||
      c.issued_us < 0 || c.issued_us > c.valid_from_us || c.valid_from_us >= c.valid_until_us)
    throw Error("Invalid issue or validity interval (UTC microseconds)");
  if (c.model === "piecewise-linear") {
    validateCurve(c);
    return c;
  }
  if (c.format !== "mechspc.calibration/1" || c.model !== "additive" ||
      !Number.isFinite(c.correction) || Math.abs(c.correction) > 1e6 || c.minimum + c.correction < 0 ||
      c.reading_u !== "excludes-correction" ||
      !Number.isFinite(c.uncertainty) || c.uncertainty < 1e-12 || c.uncertainty > 1e6 ||
      !Number.isFinite(c.k) || !(c.kind === "standard" ? c.k === 1 :
        c.kind === "expanded" && c.k > 1 && c.k <= 100) ||
      !Number.isFinite(c.correlation) || Math.abs(c.correlation) >= 1)
    throw Error("Unsupported uncertainty, coverage factor or correlation");
  return c;
}

export async function bindCalibration(source: string, capture: Attachment, digest: Digest): Promise<Calibration> {
  certificate(source);
  const raw = JSON.stringify(attachment(capture).recording);
  return { source, source_sha256: await digest(source), capture_sha256: await digest(raw) };
}

export async function checkCalibration(link: Calibration, capture: Attachment | undefined, digest: Digest) {
  if (!capture || !exact(link, ["source", "source_sha256", "capture_sha256"]))
    throw Error("Calibration requires a frozen capture and reference digests");
  const expected = await bindCalibration(link.source, capture, digest);
  if (expected.source_sha256 !== link.source_sha256) throw Error("Calibration reference checksum mismatch");
  if (expected.capture_sha256 !== link.capture_sha256) throw Error("Calibration capture checksum mismatch");
}

export async function documentMatches(c: Certificate, data: ArrayBuffer) {
  if (!data.byteLength || data.byteLength > documentLimit) throw Error("Expected a document up to 16 MB");
  const hash = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join("") === c.document_sha256;
}

// Evaluate variance in a non-cancelling form near anticorrelation.
export function propagate(value: number, u: number, c: Certificate) {
  if (c.model === "piecewise-linear") return interpolate(value, u, c);
  const b = c.uncertainty / c.k;
  const covariance = u * b * c.correlation;
  const variance = c.correlation < 0
    ? (u - b) ** 2 + 2 * u * b * (1 + c.correlation)
    : u * u + b * b + 2 * covariance;
  return { corrected: value + c.correction, correction_u: b, covariance, variance, combined_u: Math.sqrt(variance) };
}

function assess(p: Point, c: Certificate) {
  if (p.calibration === undefined) return "missing-label";
  if (p.calibration !== c.id || p.unit !== c.unit) return "mismatch";
  if (p.utc_us === null || p.uncertainty_us === undefined) return "unknown-time";
  const lo = p.utc_us - p.uncertainty_us, hi = p.utc_us + p.uncertainty_us;
  if (hi < c.valid_from_us) return "not-yet-valid";
  if (lo >= c.valid_until_us) return "expired";
  if (lo < c.valid_from_us || hi >= c.valid_until_us) return "ambiguous-time";
  if (p.value < c.minimum || p.value > c.maximum) return "out-of-range";
  if (p.u === undefined || p.u < 1e-12 || p.u > 1e6) return "unsupported-reading-uncertainty";
  if (c.model === "piecewise-linear" && interval(p.value, p.u, c.knots) < 1) return "ambiguous-segment";
  return "applicable";
}

export function review(capture: Attachment, c: Certificate, document: "unchecked" | "matched" | "mismatch") {
  const { recording } = attachment(capture);
  const run = new Capture();
  for (const packet of recording.packets) run.push(packet);
  const channel = run.channels.get(JSON.stringify([c.device, c.channel]));
  const issues: string[] = [];
  if (!channel) issues.push("missing-channel");
  if (recording.expected_channels !== undefined && recording.expected_channels !== run.channels.size)
    issues.push("incomplete-channel-set");
  if (run.rejected) issues.push("invalid-packets");
  if (run.late) issues.push("late-or-duplicate");
  if ([...run.channels.values()].some(ch => ch.gaps)) issues.push("sequence-gaps");
  if (document !== "matched") issues.push(document === "unchecked" ? "unverified-document" : "document-mismatch");
  const rows = (channel?.history ?? []).map(p => {
    const status = assess(p, c);
    const result = !issues.length && status === "applicable" ? propagate(p.value, p.u!, c) : undefined;
    return { seq: p.seq, reported: p.value, unit: p.unit, label: p.calibration, reading_u: p.u,
      utc_us: p.utc_us, uncertainty_us: p.uncertainty_us, status, result };
  });
  return { format: "mechspc.calibration-review/1", solver: c.model === "piecewise-linear" ? "curve-1" : "calibration-1",
    origin: recording.origin, document, issues, expected_channels: recording.expected_channels,
    observed_channels: run.channels.size, evaluated: rows.filter(r => r.result).length, rows };
}
