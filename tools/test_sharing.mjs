import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { channelSummaries, grant, mappingBody, parseSuggestion, modelName } from "../apps/web/app/instruments/sharing.ts";
import { providerReply } from "../apps/web/app/llm.ts";

const recording = JSON.parse(readFileSync("docs/examples/calibration-capture.json", "utf8"));
const capture = {recording, frozen_ms: 3, tolerance_us: 1000};
const {summary} = channelSummaries(capture)[0];

test("redaction is a projection and arbitrary labels never leave the tab", () => {
  assert.deepEqual(summary, {format:"mechspc.channel-summary/1",origin:"simulated",unit:"K",
    accepted:4,sequence_gaps:0,late:0,unknown_utc:0,missing_u:0});
  const edited = structuredClone(capture);
  for (const p of edited.recording.packets) {
    const r=JSON.parse(p.raw);
    p.raw=JSON.stringify({...r,unit:"private lab instruction",device:"private",channel:"private"});
  }
  const safe=channelSummaries(edited)[0].summary;
  assert.equal(safe.unit,"unlisted");
  assert.deepEqual(JSON.parse(grant(safe,1000)),{format:"mechspc.channel-grant/1",issued_s:1000,expires_s:1900,summary:safe});
  for (const id of ["OpenAI","Anthropic"]) {
    const body=mappingBody(id,"synthetic",safe);
    assert(!/private|SYNTHETIC-001|reading_u|utc_us|jacket/.test(body));
    assert.deepEqual(JSON.parse(JSON.parse(body).messages.at(-1).content),safe);
  }
  for(const model of ["", " ".repeat(2), "credentials?", "a".repeat(121)]) assert(!modelName(model));
});

test("only dimensionally compatible suggestions and known check codes survive", () => {
  const proposal={quantity:"temperature",checks:["clock","unit"]};
  assert.deepEqual(parseSuggestion(JSON.stringify(proposal),summary),proposal);
  for(const extra of [{checks:[]},{checks:["unit","unit"]},{quantity:"power"},{apply:true},
    {checks:["export"]},{checks:[1]}])
    assert.throws(()=>parseSuggestion(JSON.stringify({...proposal,...extra}),summary));
  assert.throws(()=>parseSuggestion('{"quantity":"temperature","checks":["unit"],"checks":["clock"]}',summary));
});

test("both providers refuse oversized and duplicate responses and record returned models", async t => {
  const original=globalThis.fetch;
  t.after(()=>{globalThis.fetch=original;});
  for (const provider of ["OpenAI","Anthropic"]) {
    const call=()=>providerReply(provider,"test-secret","{}",new AbortController());
    globalThis.fetch=async()=>new Response("x".repeat(262145));
    await assert.rejects(call(),/too large/);
    globalThis.fetch=async()=>new Response('{"model":"x","model":"y"}');
    await assert.rejects(call(),/Duplicate/);
    globalThis.fetch=async()=>Response.json({model:"test-revision",content:[{text:"hello"}],choices:[{message:{content:"hello"}}]});
    assert.deepEqual(await call(),{model:"test-revision",text:"hello"});
  }
});
