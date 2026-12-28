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
