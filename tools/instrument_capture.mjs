// Accept already translated readings from any logger over stdin. No device controls.
import { Capture } from "../apps/web/app/instruments/acquisition.ts";
import { Lines, clock } from "../apps/web/app/instruments/adapters.ts";

const capture = new Capture();
const lines = new Lines();
const packet = clock();
function add(raw) {
  if (!capture.push(packet(raw))) throw Error("Capture limit exceeded");
}
try {
  for await (const bytes of process.stdin) {
    for (const raw of lines.feed(bytes)) add(raw);
  }
  const last = lines.finish();
  if (last) add(last);
  if (!capture.channels.size) throw Error("No valid readings");
  console.error(
    capture.packets.length,
    "packets,",
    capture.rejected,
    "invalid,",
    capture.late,
    "late or duplicate",
  );
  console.log(
    JSON.stringify({
      format: "mechspc.capture/1",
      origin: "gateway",
      packets: capture.packets,
    }),
  );
} catch (error) {
  console.error("Capture failed.", error.message);
  process.exitCode = 1;
}
