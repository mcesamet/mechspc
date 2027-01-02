// Read only regular files and bound the allocation even if a file grows.
import { open } from "node:fs/promises";
import { inspectTdms, maxTdmsBytes } from "../../apps/web/app/instruments/tdms.ts";

async function main() {
  if (process.argv.length !== 3) throw Error("Usage: node tools/tdms/read.mjs FILE.tdms");
  const file = await open(process.argv[2], "r");
  try {
    const stat = await file.stat();
    if (!stat.isFile() || stat.size > maxTdmsBytes) throw Error("Expected a TDMS file up to 8 MB");
    const data = new Uint8Array(stat.size);
    let offset = 0;
    while (offset !== data.length) {
      const { bytesRead } = await file.read(data, offset, data.length - offset);
      if (!bytesRead) throw Error("File shortened during read");
      offset += bytesRead;
    }
    const after = await file.stat();
    if (stat.size !== after.size || stat.mtimeMs !== after.mtimeMs) throw Error("File changed during read");
    console.log(JSON.stringify(await inspectTdms(data.buffer)));
  } finally { await file.close(); }
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
