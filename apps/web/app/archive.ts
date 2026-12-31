import { strictJson } from "./strictJson.mjs";
import { checkCalibration } from "./instruments/calibration.ts";
import type { Project } from "./project";

export async function sha256(text: string) {
  if (!globalThis.crypto?.subtle)
    throw Error("Use HTTPS or localhost to verify file integrity.");
  const result = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(result), x => x.toString(16).padStart(2, "0")).join("");
}

export const maxBytes = 8_000_000;
const format = "mechspc.project/2";
const probeFormat = "mechspc.project/3";
const calibrationFormat = "mechspc.project/5";
const gridFormat = "mechspc.project/4";

// Keep writing the oldest envelope that can represent all selected sections.
function version(payload: Pick<Project, "probes" | "grid" | "calibration">) {
  if (payload.calibration !== undefined) return calibrationFormat;
  return payload.grid !== undefined ? gridFormat : payload.probes !== undefined ? probeFormat : format;
}
const encoder = new TextEncoder();

export function projectName(value: string) {
  const base = value.replace(/[^\p{L}\p{N} ._-]/gu, "_").trim()
    .replace(/\.mechspc$/i, "").slice(0, 72).replace(/^[. ]+|[. ]+$/g, "");
  return (/^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)/i.test(base) ? "_" : "") +
    (base || "Project") + ".mechspc";
}

function checkSize(text: string) {
  if (encoder.encode(text).byteLength > maxBytes) throw Error("Project exceeds 8 MB");
}

export function object(x: unknown): x is Record<string, unknown> {
  return !!x && typeof x === "object" && !Array.isArray(x);
}

export function parseProject(text: string) {
  checkSize(text);
  const data = strictJson(text, "project");
  if (!object(data)) throw Error("Expected a MECHSPC project");
  return data;
}

export async function seal(payload: Project) {
  if (payload.calibration !== undefined) await checkCalibration(payload.calibration, payload.capture, sha256);
  const body = JSON.stringify(payload);
  checkSize(body);
  const text = JSON.stringify({
    format: version(payload),
    sha256: await sha256(body), payload,
  });
  checkSize(text);
  return text;
}

export async function unseal(doc: Record<string, unknown>): Promise<Project | undefined> {
  if (doc.format === format || doc.format === probeFormat || doc.format === gridFormat || doc.format === calibrationFormat) {
    if (Object.keys(doc).length !== 3 || !object(doc.payload) || !object(doc.payload.design) ||
        doc.format !== version(doc.payload) ||
        Object.keys(doc.payload).some(k => !["design", "radio", "mission", "capture", "probes", "grid", "calibration"].includes(k)))
      throw Error("Invalid project envelope");
    if (doc.sha256 !== await sha256(JSON.stringify(doc.payload))) throw Error("Project checksum mismatch");
    if ("probes" in doc.payload) {
      const probes = doc.payload.probes;
      if (!object(probes) || typeof probes.source !== "string" ||
          probes.sha256 !== await sha256(probes.source))
        throw Error("Probe source checksum mismatch");
    }
    const project = doc.payload as Project;
    if (project.calibration !== undefined) await checkCalibration(project.calibration, project.capture, sha256);
    return project;
  }
  if ("payload" in doc || "sha256" in doc) throw Error("Unrecognized project envelope");
}
