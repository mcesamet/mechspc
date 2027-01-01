import { readFileSync, statSync } from "node:fs";
import { parseProject, sha256, maxBytes } from "../apps/web/app/archive.ts";
import { documentLimit } from "../apps/web/app/instruments/calibration.ts";
import { assess, parsePlan } from "./bench_review.mjs";

function read(path, limit = 16384) {
  const stat = statSync(path);
  if (!stat.isFile() || stat.size > limit) throw Error("Invalid input or size");
  const bytes = readFileSync(path);
  if (bytes.length !== stat.size) throw Error("File changed");
  return bytes;
}
const text = (path, size) => new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(read(path, size));

try {
  const [plan, expected, observation, project, binding, document] = process.argv.slice(2);
  if (![3, 8].includes(process.argv.length))
    throw Error("Usage: node tools/bench.mjs plan [expectedDigest observation project binding document]");
  const source = text(plan);
  parsePlan(source);
  const digest = await sha256(source);
  if (!expected && process.argv.length === 3) console.log(digest);
  else {
    if (digest !== expected) throw Error("The predeclared plan changed");
    const result = await assess(source, expected, text(observation), parseProject(text(project, maxBytes)),
      text(binding), Uint8Array.from(read(document, documentLimit)).buffer);
    console.log(JSON.stringify(result, null, 2));
    if (result.outcome !== "inside") process.exitCode = 2;
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
