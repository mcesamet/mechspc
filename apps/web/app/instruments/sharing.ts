import { strictJson } from "../strictJson.mjs";
import { attachment, Capture, type Attachment } from "./acquisition.ts";

const quantities = {
  K: "temperature", "°C": "temperature", V: "voltage", A: "current", W: "power",
  rpm: "rotational_speed", "N·m": "torque", Pa: "pressure", unlisted: "unknown",
} as const;
type Unit = keyof typeof quantities;

export function channelSummaries(capture: Attachment) {
  const { recording } = attachment(capture);
  const run = new Capture();
  for (const packet of recording.packets) run.push(packet);
  return Array.from(run.channels.values(), c => {
    // Never copy a device, timestamp, raw measurement or arbitrary text into the summary.
    const unit = Object.hasOwn(quantities, c.latest.unit) ? c.latest.unit as Unit : "unlisted";
    const summary = { format: "mechspc.channel-summary/1", origin: recording.origin, unit,
      accepted: c.history.length, sequence_gaps: c.gaps, late: c.late,
      unknown_utc: c.history.filter(p => p.utc_us === null).length,
      missing_u: c.history.filter(p => p.u === undefined).length };
    return { localName: c.latest.device + " / " + c.latest.channel, summary };
  });
}

export type Summary = ReturnType<typeof channelSummaries>[number]["summary"];

export function grant(summary: Summary, issued_s: number) {
  return JSON.stringify({ format: "mechspc.channel-grant/1", issued_s, expires_s: issued_s + 900, summary });
}

export const modelName = (s: string) => /^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$/.test(s);

export function mappingBody(provider: "OpenAI" | "Anthropic", model: string, summary: Summary) {
  const system = 'Suggest a review only. Output exactly {"quantity":"unknown","checks":["unit"]} with quantity replaced by ' +
    quantities[summary.unit] + ' or unknown. Choose one to four unique checks from unit, sequence, clock, uncertainty. ' +
    'Only channel counts and a unit are supplied. Never infer readings, accept a calibration or request control.';
  const user = { role: "user", content: JSON.stringify(summary) };
  return JSON.stringify({model, ...(provider === "OpenAI" ?
    {messages: [{role:"system", content:system}, user], store:false, max_completion_tokens:400} :
    {system, messages:[user], max_tokens:400})}, null, 2);
}

export function parseSuggestion(text: string, summary: Summary) {
  if (text.length > 2048) throw Error("Oversized suggestion");
  const response = strictJson(text, "suggestion");
  if (!response || Object.keys(response).length !== 2 || typeof response.quantity !== "string" ||
      !["unknown", quantities[summary.unit]].includes(response.quantity) ||
      !Array.isArray(response.checks) || !response.checks.length || response.checks.length > 4 ||
      new Set(response.checks).size !== response.checks.length ||
      !response.checks.every((x: unknown) => typeof x === "string" &&
        ["unit", "sequence", "clock", "uncertainty"].includes(x)))
    throw Error("Unsupported mapping or check");
  return { quantity: response.quantity as string, checks: response.checks as string[] };
}
