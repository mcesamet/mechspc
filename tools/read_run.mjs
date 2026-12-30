// Verify an industrial archive or extract a bounded capture. Node 24.
import { openAsBlob, lstatSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { parseArgs, isDeepStrictEqual } from "node:util";
import { createHash } from "node:crypto";
import { strictJson } from "../apps/web/app/strictJson.mjs";
import { indexRun, verifyRun, runWindow, incomplete } from "../apps/web/app/instruments/runArchive.ts";
import { maxBytes, parseProject, unseal } from "../apps/web/app/archive.ts";
import { attachment, decode, recording } from "../apps/web/app/instruments/acquisition.ts";

const usage = `node --experimental-strip-types tools/read_run.mjs RUN [--recover] [--mapping MAP]
  Verify every complete block by default, or choose one operation
  --from-ms N --until-ms N --output CAPTURE [--events-out EVENTS] [--receipt RECEIPT]
  --check-receipt RECEIPT [--check-capture CAPTURE] [--check-events EVENTS] [--check-project PROJECT]`;
const string = { type: "string" };
const options = {
  "from-ms": string, "until-ms": string, output: string, receipt: string, "events-out": string,
  "check-receipt": string, "check-capture": string, "check-events": string, "check-project": string, mapping: string,
  recover: { type: "boolean" }, help: { type: "boolean" },
};

async function bytes(path, max) {
  const file = await openAsBlob(path);
  if (!file.size || file.size > max) throw Error("Incorrect evidence file size.");
  return new Uint8Array(await file.arrayBuffer());
}

async function check(path, max, expected, kind) {
  if (path !== undefined && createHash("sha256").update(await bytes(path, max)).digest("hex") !== expected)
    throw Error(kind + " checksum mismatch.");
}

async function read() {
  const { values: args, positionals, tokens } = parseArgs({ options, tokens: true, allowPositionals: true });
  if (args.help) return console.log(usage);
  const names = tokens.filter(t => t.kind === "option").map(t => t.name);
  if (positionals.length !== 1 || new Set(names).size !== names.length ||
      Object.values(args).includes("")) throw Error(usage);
  const writing = names.some(n => ["from-ms", "until-ms", "output", "receipt", "events-out"].includes(n));
  const checking = names.some(n => n.startsWith("check-"));
  if ((checking && (writing || !args["check-receipt"])) ||
      (writing && (!args.output || !/^\d+$/.test(args["from-ms"]) || !/^\d+$/.test(args["until-ms"]))))
    throw Error(usage);
  const run = await indexRun(await openAsBlob(positionals[0]));
  if (incomplete(run) && !args.recover)
    throw Error("Incomplete recording (" + run.end + "). Use --recover to inspect complete blocks only.");
  await check(args.mapping, 65536, run.header.mapping_sha256, "Mapping");
  if (!writing && !checking) {
    await verifyRun(run, decode);
    return console.log(JSON.stringify({ ...run.header, end: run.end, ignored_bytes: run.ignored,
      blocks_checked: run.blocks.length, frames: run.frames, packets: run.packets,
      first_ms: run.blocks[0].first_ms, last_ms: run.blocks.at(-1).last_ms, index_sha256: run.digest }));
  }
  const expected = checking
    ? strictJson(new TextDecoder("utf-8", { fatal: true }).decode(await bytes(args["check-receipt"], 4096)), "receipt")
    : undefined;
  const { capture, receipt, source } = await runWindow(run, {
    from: checking ? expected?.from_ms : Number(args["from-ms"]),
    until: checking ? expected?.until_ms : Number(args["until-ms"]),
    recover: args.recover,
  }, decode);
  const text = JSON.stringify(capture);
  recording(text);
  if (checking) {
    if (!isDeepStrictEqual(expected, receipt)) throw Error("Receipt differs from the recording.");
    await check(args["check-capture"], 4000256, receipt.capture_sha256, "Capture");
    await check(args["check-events"], 8000000, receipt.events_sha256, "Events");
    if (args["check-project"]) {
      const data = await bytes(args["check-project"], maxBytes);
      const project = await unseal(parseProject(new TextDecoder("utf-8", { fatal: true }).decode(data)));
      if (!project?.capture || JSON.stringify(attachment(project.capture).recording) !== text)
        throw Error("Project capture differs from the recording window.");
    }
  } else {
    const files = [[args.output, text], [args["events-out"], source], [args.receipt, JSON.stringify(receipt)]]
      .filter(([path]) => path);
    const paths = files.map(([path]) => resolve(path));
    if (new Set(paths).size !== paths.length || paths.some(p => lstatSync(p, { throwIfNoEntry: false })))
      throw Error("Choose distinct new output paths.");
    for (const [path, data] of files) writeFileSync(path, data, { flag: "wx", mode: 0o600 });
  }
  console.log(JSON.stringify(receipt));
}

read().catch(error => {
  // Do not reflect malformed JSON fragments from private measurements.
  console.error(error instanceof SyntaxError ? "Invalid JSON in recording or evidence." : error.message);
  process.exitCode = 1;
});
