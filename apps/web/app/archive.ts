import { strictJson } from "./strictJson.mjs";
import type { Project } from "./project";

export async function sha256(text: string) {
  if (!globalThis.crypto?.subtle)
    throw Error("Use HTTPS or localhost to verify file integrity.");
  const result = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(result), x => x.toString(16).padStart(2, "0")).join("");
}

export const maxBytes = 8_000_000;
const format = "mechspc.project/2";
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
  const body = JSON.stringify(payload);
  checkSize(body);
  const text = JSON.stringify({ format, sha256: await sha256(body), payload });
  checkSize(text);
  return text;
}

export async function unseal(doc: Record<string, unknown>): Promise<Project | undefined> {
  if (doc.format === format) {
    if (Object.keys(doc).length !== 3 || !object(doc.payload) || !object(doc.payload.design) ||
        Object.keys(doc.payload).some(k => !["design", "radio", "mission", "capture"].includes(k)))
      throw Error("Invalid project envelope");
    if (doc.sha256 !== await sha256(JSON.stringify(doc.payload))) throw Error("Project checksum mismatch");
    return doc.payload as Project;
  }
  if ("payload" in doc || "sha256" in doc) throw Error("Unrecognized project envelope");
}
