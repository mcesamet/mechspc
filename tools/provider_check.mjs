// Use the production payload builder and response parser with synthetic data only.
import {
  complete,
  requestBody,
  proposal,
  providers,
} from "../apps/web/app/llm.ts";
import assert from "node:assert/strict";

const data = JSON.stringify({
  readings: "Synthetic specimen. Density 2777 kg/m3 at 20 C.",
});
const answer = JSON.stringify({
  samples: [{ quantity: "density", value: 2777, unit: "kg/m3" }],
});
const live = process.argv[2] === "--live";

async function probe(provider) {
  const prefix = provider === "OpenAI" ? "OPENAI" : "ANTHROPIC";
  const model = live ? process.env[prefix + "_MODEL"] : "fixture";
  const key = live ? process.env[prefix + "_API_KEY"] : "test-key";
  if (!model || !key) throw Error("Missing provider settings");
  const body = requestBody(provider, model, data, true, false, false);
  if (body.includes(key)) throw Error("Credential found in payload");
  if (!live) {
    globalThis.fetch = async (url, init) => {
      assert.equal(url, providers[provider]);
      assert.equal(init.body, body);
      assert.equal(init.redirect, "error");
      assert.equal(init.cache, "no-store");
      assert.equal(init.credentials, "omit");
      assert.equal(init.referrerPolicy, "no-referrer");
      const openai = provider === "OpenAI";
      assert.equal(
        openai ? init.headers.Authorization : init.headers["x-api-key"],
        openai ? "Bearer " + key : key,
      );
      return Response.json(
        openai
          ? { choices: [{ message: { content: answer } }] }
          : { content: [{ text: answer }] },
      );
    };
  }
  const text = await complete(provider, key, body, new AbortController());
  const mapped = JSON.parse(proposal(text, "Synthetic specimen", "Test"));
  assert.deepEqual(mapped.samples, JSON.parse(answer).samples);
  if (!live) {
    globalThis.fetch = async () =>
      Response.json({
        choices: [{ message: { content: key } }],
        content: [{ text: key }],
      });
    assert.equal(
      await complete(provider, key, body, new AbortController()),
      "[redacted]",
    );
    globalThis.fetch = async () => new Response(null, { status: 429 });
    await assert.rejects(
      complete(provider, key, body, new AbortController()),
      /HTTP 429/,
    );
  }
  console.log(provider, live ? "live" : "simulated", "mapping check passed");
}

if (live) {
  const provider = process.argv[3];
  if (!Object.hasOwn(providers, provider))
    throw Error("Select OpenAI or Anthropic");
  try {
    await probe(provider);
  } catch {
    console.error(
      "Live check failed. Check the model, key, quota and mapping contract.",
    );
    process.exitCode = 1;
  }
} else {
  for (const provider of Object.keys(providers)) await probe(provider);
}
