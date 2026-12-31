import { bindCalibration } from "../apps/web/app/instruments/calibration.ts";
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtempSync, writeFileSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { downloadProject, uploadProject, listProjects, ExpiredGrant } from "../apps/web/app/drive.ts";
import { seal, unseal, parseProject, projectName, sha256 } from "../apps/web/app/archive.ts";
import { recording, Capture, timingSnapshot } from "../apps/web/app/instruments/acquisition.ts";
import { raster, width } from "../apps/web/app/fields/surfaceMesh.ts";
import { checkGridReference } from "../apps/web/app/fields/reference.ts";
import { parseProbes, checkStudy, series } from "../apps/web/app/instruments/openfoam.ts";
import { reduceSeries } from "../apps/web/app/instruments/reduction.ts";

const grant = { token: "fixture", expires: Date.now() + 300_000 };
const signal = new AbortController().signal;
const design = { name: 'ΔT · "温度" \\ {foo}', delta_k: 35.7 };

test("portable project checksum agrees with Node for UTF-8 inputs", async () => {
  const payload = { design };
  const text = await seal(payload);
  const envelope = parseProject(text);
  assert.equal(envelope.sha256, createHash("sha256").update(JSON.stringify(payload)).digest("hex"));
  assert.deepEqual(await unseal(parseProject(JSON.stringify(envelope, null, 2))), payload);
  assert.throws(() => parseProject('{"a":1,"\\u0061":2}'), /Duplicate/);
  assert.throws(() => parseProject('{"nested": [{"x":1,"x":2}]}'), /Duplicate/);
  assert.throws(() => parseProject('{"bad":1e9999}'), /number/);
  assert.throws(() => parseProject('{"x":' + "[".repeat(65) + "]".repeat(65) + "}"), /deep/);
  assert.throws(() => parseProject("🍏".repeat(2000001)), /8 MB/);
  assert.throws(() => parseProject("[]"), /Expected/);
  await assert.rejects(unseal({ ...envelope, format: "mechspc.project/1" }), /Unrecognized/);
  await assert.rejects(unseal({ ...envelope, extra: "" }), /envelope/);
  await assert.rejects(unseal({ ...envelope, payload: { design, review: {} } }), /envelope/);
  await assert.rejects(unseal({ ...envelope, sha256: "0".repeat(64) }), /checksum/);
  assert.equal(projectName("Test/角度"), "Test_角度.mechspc");
  assert.equal(projectName("  .. "), "Project.mechspc");
  assert.equal(projectName("LPT1.mechspc"), "_LPT1.mechspc");
});

test("offline replay detects a changed packet even when the project checksum was replaced", async t => {
  const data = recording(readFileSync("docs/examples/clock-study.json","utf8"));
  const input = { recording: data, tolerance_us: 1000, frozen_ms: 200 };
  const run = new Capture();
  for (const p of data.packets) run.push(p);
  const digest = await sha256(JSON.stringify(data));
  const report = { input: { ...timingSnapshot([...run.channels.values()], 200, 1000), capture_sha256: digest } };
  const dir = mkdtempSync(join(tmpdir(), "project-test-"));
  t.after(() => rmSync(dir, { recursive: true }));
  const path = join(dir, "sample.mechspc"), check = join(dir, "check.json");
  writeFileSync(check, JSON.stringify(report));
  for (const status of [0, 1]) {
    writeFileSync(path, await seal({ design, capture: input }));
    const result = spawnSync(process.execPath, ["--experimental-strip-types", "tools/check_project.mjs", path, check]);
    assert.equal(result.status, status, result.stderr.toString());
    if (!status) assert.equal(JSON.parse(result.stdout).timing_inputs_match, true);
    else assert.match(result.stderr.toString(), /differ/);
    data.packets[0].raw += " ";
  }
});

const exported = readFileSync("docs/examples/openfoam/T", "utf8");
const header = "# Probe 0 (0 0 0)\n# Time 0\n";
const probes = {
  field: "T", producer: "OpenFOAM Foundation 13", region: "housing", unit: "K",
  lengthUnit: "m", timeUnit: "s", probe: 0, segment: 0,
  source: exported, sha256: createHash("sha256").update(exported).digest("hex"),
};

test("OpenFOAM scalar exports map locations by column ID, including out-of-bounds probes", () => {
  const reference = checkStudy(probes);
  assert.equal(reference.count, 6);
  assert.deepEqual(reference.probes.map(p => p.xyz), [[0.005, 0.005, 0.005], [0.015, 0.005, 0.005]]);
  assert.deepEqual(reference.segments[0].map(r => [r.time, ...r.values]), [
    [0, 293.15, 294.25], [0.25, 295.4, 295.85], [0.5, 299.25, 298.5],
    [0.75, 304.35, 300.65], [1, 303.75, 301.15], [1.25, 302.55, 300.85],
  ]);
  for (const layout of ["omitted", "sentinel"]) {
    const rows = parseProbes(readFileSync("docs/examples/openfoam/" + layout + "/T", "utf8"));
    assert.equal(rows.probes[1].missing, true);
    assert.ok(rows.segments[0].every(row => row.values[1] === null));
    assert.throws(() => series(rows, 1, 0), /available/);
    assert.deepEqual(series(rows, 2, 0), series(reference, 1, 0));
  }
  const reversed = parseProbes("# Probe 0 (0 0 0)\n# Probe 1 (1 0 0)\n# Time 1 0\n0 310 290");
  assert.deepEqual(reversed.segments[0][0].values, [290, 310]);
});

test("published study retains the writer bytes and the independent motor capture", async () => {
  const text = readFileSync("docs/examples/probe-and-timing.mechspc", "utf8");
  const study = await unseal(parseProject(text));
  assert.equal(study.probes.sha256, "95a34f1620e58c4083cffb46b249eb52c023a2985fdbefee9e0b5290b48bb5f9");
  assert.equal(study.probes.source.replace(/ +$/gm, ""), exported);
  assert.deepEqual(checkStudy(study.probes), parseProbes(exported));
  assert.deepEqual(study.capture.recording, JSON.parse(readFileSync("docs/examples/clock-study.json", "utf8")));
});

test("restarted times, missing values and simulation coordinates stay separate", () => {
  const source = "\uFEFF" + (header + "-1 3e2\n0 -1e+300\n.5 -1e37\n1 290\n1 295\n0 280").replaceAll("\n", "\r\n");
  const table = parseProbes(source);
  assert.deepEqual(table.segments.map(rows => rows.length), [4, 1, 1]);
  assert.equal(table.missingValues, 2);
  const points = series(table, 0, 0);
  assert.deepEqual(points, [{ time: -1, seq: 0, value: 300, gap: 0 }, { time: 1, seq: 3, value: 290, gap: 2 }]);
  const plot = reduceSeries(points, p => p.time, { start: -1, end: 1 });
  assert.deepEqual(plot.vertices.map(p => [p.x, p.move]), [[0, true], [1, true]]);
  assert.equal(series(table, 0, 1)[0].value, 295);
  assert.equal(series(table, 0, 2)[0].value, 280);
  assert.throws(() => checkStudy({ ...probes, source: header + "0 -1e300\n0 300" }), /No readings/);
});

test("invalid probe formats, dimensions, metadata and unbounded histories are rejected", () => {
  for (const source of [
    null, "", "#include foo\n", "# Probe 2 (0 0 0)\n# Time 2\n0 300",
    "# Probe 0 (0 0)\n# Time 0\n0 300", "# Probe 0 (0 0 0)\n0 300",
    "# Probe 0 (0 0 0)\n# Time 0 0\n0 1 2", "# Probe 0 (0 0 0)\n# Time 1\n0 300",
    "# Probe 0 (0 0 0) # Not Found\n# Time 0\n0 300", exported + exported,
    " ".repeat(2_000_001), "\n".repeat(10100), header + " ".repeat(8193),
    header + "0 300\n".repeat(65),
    header + Array.from({length:5001}, (_, i) => i + " 300").join("\n"),
    Array.from({length:65}, (_, i) => "# Probe " + i + " (0 0 0)\n").join("") + "# Time 0\n0 300",
    ...["", "0", "0 1 2", "0 (1 2 3)", "1e13 300", "0 0x12", "0 -1e300", "0 -273.16",
        "0 Infinity", "0 NaN", "0 1e500", "0 1e-500", "0 1\u0000", "0 1\n#codeStream"].map(s => header + s),
  ]) assert.throws(() => parseProbes(source));
  for (const edit of [
    { extra: true }, { field: "p" }, { unit: "F" }, { producer: " " }, { region: "a\nb" },
    { timeUnit: "UTC" }, { lengthUnit: "cm" }, { probe: 2 }, { segment: -1 }, { probe: "0" },
    { sha256: "no" }, { source: header + "0 -1" },
  ]) assert.throws(() => checkStudy({ ...probes, ...edit }));
  assert.equal(checkStudy({ ...probes, source: header + "0 -273.15", unit: "°C" }).count, 1);
});

test("only a project with temperature probes uses v3 and the source checksum is independent", async t => {
  const plain = parseProject(await seal({ design }));
  const full = parseProject(await seal({ design, probes }));
  assert.equal(plain.format, "mechspc.project/2");
  assert.equal(full.format, "mechspc.project/3");
  assert.deepEqual(await unseal(full), { design, probes });
  await assert.rejects(unseal({ ...plain, format: full.format }), /envelope/);
  await assert.rejects(unseal({ ...full, format: plain.format }), /envelope/);
  const dir = mkdtempSync(join(tmpdir(), "probe-test-"));
  t.after(() => rmSync(dir, { recursive: true }));
  const path = join(dir, "study.mechspc");
  for (const [edit, status] of [[{}, 0], [{ source: exported + " " }, 1], [{ unit: "Pa" }, 1]]) {
    const text = await seal({ design, probes: { ...probes, ...edit } });
    if (edit.source) await assert.rejects(unseal(parseProject(text)), /Probe source checksum/);
    writeFileSync(path, text);
    const result = spawnSync(process.execPath, ["--experimental-strip-types", "tools/check_project.mjs", path]);
    assert.equal(result.status, status, result.stderr.toString());
    if (!status) {
      const report = JSON.parse(result.stdout);
      assert.equal(report.probes.rows, 6);
      assert.equal(report.probes.sha256, probes.sha256);
      assert.equal(report.capture, undefined);
    }
  }
});

test("surface picking resolves depth locally even for crossing triangles with equal mean depth", () => {
  // Invert the orthographic projection at zero yaw. The two triangles
  // occupy identical screen space and swap which one is closer halfway.
  const xyz = (x, y, depth) => [x, Math.sqrt(0.75)*depth-0.5*y, -0.5*depth-Math.sqrt(0.75)*y];
  const grid = {
    points: { values: [-1, 1].flatMap(d => [
      ...xyz(-1,-1,d), ...xyz(1,-1,-d), ...xyz(0,1,0),
    ]) },
    bounds: [[-1,1],[-2,2],[-2,2]], cells: [[0,1,2],[3,4,5]], types: [5,5],
  };
  for (const left of [0,1]) {
    const { faces, owner } = raster(grid, 30);
    assert.equal(faces[owner[250 * width + 502]].cell, left);
    assert.equal(faces[owner[250 * width + 770]].cell, 1-left);
    assert.equal(owner[0], -1);
    grid.cells.reverse();
  }
});

test("external grids use v4, can move and never resolve a path from the project", async t => {
  const text = readFileSync("docs/examples/openfoam/housing.vtu", "utf8");
  const grid = {
    format: "vtk.vtu/1", sha256: await sha256(text), bytes: Buffer.byteLength(text),
    producer: "OpenCFD v2312", region: "region0", lengthUnit: "m", time: 0.75,
    timeUnit: "s", name: "T", unit: "K", association: "CellData",
  };
  checkGridReference(grid);
  for (const edit of [
    { path: "other.vtu" }, { bytes: 8000001 }, { sha256: "invalid" }, { timeUnit: null },
    { time: Infinity }, { name: "<T>" }, { association: "any" }, { region: "" }, { unit: " " },
  ]) assert.throws(() => checkGridReference({ ...grid, ...edit }));
  const dir = mkdtempSync(join(tmpdir(), "grid-study-"));
  t.after(() => rmSync(dir, { recursive: true }));
  const file = join(dir, "study.mechspc"), moved = join(dir, "renamed.vtu");
  const run = (...args) => spawnSync(process.execPath,
    ["--experimental-strip-types", "tools/check_project.mjs", file, ...args], { encoding: "utf8" });
  for (const payload of [{ design, grid }, { design, probes, grid }]) {
    const encoded = await seal(payload);
    const envelope = parseProject(encoded);
    assert.equal(envelope.format, "mechspc.project/4");
    assert.deepEqual(await unseal(envelope), payload);
    await assert.rejects(unseal({ ...envelope, format: "mechspc.project/3" }), /envelope/);
    assert.ok(!encoded.includes("<VTKFile"));
    writeFileSync(file, encoded);
    assert.equal(JSON.parse(run().stdout).grid.file_checked, false);
    writeFileSync(moved, text);
    assert.equal(JSON.parse(run("--grid", moved).stdout).grid.file_checked, true);
    writeFileSync(moved, text.replace("304.35", "304.36"));
    const modified = run("--grid", moved);
    assert.equal(modified.status, 1);
    assert.match(modified.stderr, /checksum mismatch/);
  }
  assert.equal(run("--grid", join(dir, "missing.vtu")).status, 1);
  const tampered = await seal({ design, grid, probes: { ...probes, source: "changed" } });
  await assert.rejects(unseal(parseProject(tampered)), /Probe source checksum/);
});

test("resumable upload accepts only the expected Drive endpoint and checks read-back", async t => {
  const text = "µ".repeat(2500001);
  let calls = 0;
  const base = "https://www.googleapis.com/upload/drive/v3/files";
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(options.credentials, "omit");
    assert.equal(options.redirect, "error");
    assert.equal(options.headers.Authorization, "Bearer fixture");
    if (++calls === 1) {
      assert.equal(options.method, "POST");
      assert.equal(options.headers["X-Upload-Content-Length"], "5000002");
      assert.equal(JSON.parse(options.body).name, "large.mechspc");
      assert.equal(new URL(url).searchParams.get("uploadType"), "resumable");
      return new Response("", {headers:{Location:base + "?upload_id=abcdefgh"}});
    }
    if (calls === 2) {
      assert.equal(options.method, "PUT");
      assert.equal(options.body, text);
      return Response.json({id:"new_file"});
    }
    assert.equal(url, "https://www.googleapis.com/drive/v3/files/new_file?alt=media");
    return new Response(text);
  });
  assert.equal(await uploadProject(grant, "large.mechspc", text, signal), "new_file");
  assert.equal(calls, 3);
});

test("untrusted upload destinations, invalid IDs, restricted responses and huge streams fail closed", async t => {
  const mock = t.mock.method(globalThis, "fetch", async () => new Response("", {
    headers: {Location:"https://invalid.example/upload/drive/v3/files?upload_id=abc"},
  }));
  await assert.rejects(downloadProject(grant, "../outside", 12, signal), /file ID/);
  await assert.rejects(listProjects({...grant,expires:0},signal), ExpiredGrant);
  assert.equal(mock.mock.calls.length, 0);
  await assert.rejects(uploadProject(grant, "abc.mechspc", "a".repeat(5000001), signal), /destination/);
  assert.equal(mock.mock.calls.length, 1);
  mock.mock.mockImplementation(async () => new Response("a".repeat(40)));
  await assert.rejects(downloadProject(grant, "abc", 20, signal), /8 MB/);
  mock.mock.mockImplementation(async () => new Response("", {headers:{"Content-Length":"8000001"}}));
  await assert.rejects(downloadProject(grant, "abc", 8000000, signal), /oversized/);
  mock.mock.mockImplementation(async () => new Response(new Uint8Array([0xff])));
  await assert.rejects(downloadProject(grant, "abc", 10, signal), TypeError);
  mock.mock.mockImplementation(async () => Response.json({ files: [{ name:"invalid" }] }));
  await assert.rejects(listProjects(grant, signal), /listing/);
  mock.mock.mockImplementation(async () => new Response("", {status: 401}));
  await assert.rejects(listProjects(grant, signal), ExpiredGrant);
});

test("gateway archives retain whole frames across block boundaries, interruption and tampering", async t => {
  const { decode } = await import("../apps/web/app/instruments/acquisition.ts");
  const { indexRun, verifyRun, runWindow, incomplete } = await import("../apps/web/app/instruments/runArchive.ts");
  const folder = mkdtempSync(join(tmpdir(), "mechspc-run-"));
  t.after(() => rmSync(folder, { recursive: true, force: true }));
  const path = name => join(folder, name);
  const map = JSON.parse(readFileSync("docs/examples/industrial.json"));
  map.sources.length = 1;
  writeFileSync(path("map"), JSON.stringify(map));
  const events = Array.from({ length: 3200 }, (_, i) => JSON.stringify({
    // Equal timestamps on either side of the first 256-frame boundary.
    device: "Drive", elapsed_ms: 20 + (i === 256 ? 255 : i) * 3, received_us: 1700000000000000 + i * 3000,
    frame: { registers: [i, 65500] },
  }) + "\r\n");
  writeFileSync(path("events"), events.join(""));
  const cmd = spawnSync(process.platform === "win32" ? "python" : "python3",
    ["-m", "tools.industrial", path("map"), "--events", path("events"), "--archive", path("run")]);
  assert.equal(cmd.status, 0, cmd.stderr?.toString());
  const bytes = readFileSync(path("run"));
  const run = await indexRun(new Blob([bytes]));
  assert.equal(run.packets, 6400);
  assert.equal(run.blocks.length, 13);
  assert.equal(run.end, "offline");
  await verifyRun(run, decode);
  await assert.rejects(verifyRun(run, decode, { signal: AbortSignal.abort() }), /abort/i);
  const range = { from: 784, until: 791 };
  const { capture, source, receipt } = await runWindow(run, range, decode);
  assert.equal(receipt.blocks_checked, 2);
  assert.equal(receipt.origin_ms, 785);
  assert.equal(source, events.slice(255, 257).join(""));
  assert.deepEqual(capture.packets.map(p => decode(p.raw).seq), [255, 255, 256, 256]);
  assert.deepEqual(capture.packets.map(p => p.elapsed_ms), [0, 0, 0, 0]);
  assert.equal(capture.packets[2].received_us, JSON.parse(events[256]).received_us);
  assert.deepEqual(recording(JSON.stringify(capture)), capture);
  await assert.rejects(runWindow(run, { from: 0, until: 9999 }, decode), /smaller/);
  await assert.rejects(runWindow(run, { from: 0, until: 20 }, decode), /No observations/);
  await assert.rejects(runWindow(run, { from: 3, until: 3 }, decode), /milliseconds/);
  await assert.rejects(runWindow(run, { from: 0.5, until: 3 }, decode), /milliseconds/);
  const late = await runWindow(run, { from: 9019, until: 9024 }, decode);
  assert.equal(decode(late.capture.packets[0].raw).seq, 3000);
  assert.deepEqual(late.capture.packets.map(p => p.elapsed_ms), [0, 0, 3, 3]);

  // A power cut can leave no footer, a partial index entry or a partial frame.
  const firstEnd = run.blocks[0].offset + run.blocks[0].bytes;
  for (const stop of [firstEnd, firstEnd + 8, run.blocks[1].offset + 7]) {
    const cut = await indexRun(new Blob([bytes.subarray(0, stop)]));
    assert.equal(incomplete(cut), true);
    assert.equal(cut.frames, 256);
    assert.equal(cut.ignored, stop - firstEnd);
    await assert.rejects(runWindow(cut, range, decode), /Confirm recovery/);
    const recovered = await runWindow(cut, { ...range, recover: true }, decode);
    assert.equal(recovered.receipt.frames, 1);
    assert.equal(recovered.receipt.end, "interrupted");
    assert.equal(recovered.source, events[255]);
  }
  await assert.rejects(indexRun(new Blob([bytes.subarray(0, firstEnd - 1)])), /No complete/);
  const changed = Buffer.from(bytes);
  changed[run.blocks[4].offset + 20] ^= 1;
  const bad = await indexRun(new Blob([changed]));
  assert.deepEqual((await runWindow(bad, range, decode)).receipt, receipt);
  await assert.rejects(verifyRun(bad, decode), /Checksum mismatch in archive block 5/);
  await assert.rejects(runWindow(bad, { from: 3100, until: 3110, recover: true }, decode), /Checksum mismatch/);
  const remove = run.blocks[1].offset + run.blocks[1].bytes;
  await assert.rejects(indexRun(new Blob([bytes.subarray(0, firstEnd), bytes.subarray(remove)])), /reordered/);
  await assert.rejects(indexRun(new Blob([bytes, "extra"])), /trailing/);
  const changedMap = Buffer.from(bytes);
  changedMap[changedMap.indexOf(run.header.mapping_sha256)] = 120;
  await assert.rejects(indexRun(new Blob([changedMap])), /checksum mismatch/);

  const cli = (...args) => spawnSync(process.execPath,
    ["--experimental-strip-types", "tools/read_run.mjs", path("run"), ...args], { encoding: "utf8" });
  const extract = ["--from-ms", "784", "--until-ms", "791", "--output", path("out"),
    "--receipt", path("receipt"), "--events-out", path("original")];
  const output = cli(...extract);
  assert.equal(output.status, 0, output.stderr);
  assert.deepEqual(JSON.parse(output.stdout), receipt);
  assert.equal(readFileSync(path("original"), "utf8"), source);
  assert.notEqual(cli(...extract).status, 0);
  const check = ["--check-receipt", path("receipt"), "--check-capture", path("out"),
    "--check-events", path("original"), "--mapping", path("map")];
  assert.equal(cli(...check).status, 0);
  writeFileSync(path("project"), await seal({ design, capture: { recording: capture, frozen_ms: 0, tolerance_us: 1000 } }));
  assert.equal(cli(...check, "--check-project", path("project")).status, 0);
  const frozen = { recording: capture, frozen_ms: 0, tolerance_us: 1000 };
  const calibration = await bindCalibration(readFileSync("docs/examples/calibration-reference.json", "utf8"), frozen, sha256);
  writeFileSync(path("project"), await seal({ design, capture: frozen, calibration }));
  assert.equal(cli(...check, "--check-project", path("project")).status, 0);
  writeFileSync(path("project"), await seal({ design, capture: { recording: late.capture, frozen_ms: 3, tolerance_us: 1000 } }));
  assert.match(cli(...check, "--check-project", path("project")).stderr, /Project capture differs/);
  writeFileSync(path("out"), "{}");
  assert.match(cli(...check).stderr, /Capture checksum mismatch/);
  writeFileSync(path("receipt"), JSON.stringify({ ...receipt, origin_ms: 0 }));
  assert.match(cli(...check).stderr, /Receipt differs/);
  assert.match(cli("--mapping", path("events")).stderr, /file size|checksum mismatch/);
});
