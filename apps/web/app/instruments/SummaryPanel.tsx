import { useEffect, useMemo, useRef, useState } from "react";
import { sha256 } from "../archive";
import { providers, providerReply } from "../llm";
import { file } from "../studyTools";
import { channelSummaries, grant, mappingBody, modelName, parseSuggestion, type Summary } from "./sharing";
import type { Attachment } from "./acquisition";

function Disclosure({ summary }: { summary: Summary }) {
  const [grantHash, setGrantHash] = useState("");
  const [provider, choose] = useState<keyof typeof providers>("OpenAI");
  const [model, setModel] = useState("");
  const [consent, allow] = useState(false);
  const [record, setRecord] = useState("");
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  const key = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const body = mappingBody(provider, model, summary);

  function reset() {
    allow(false);
    if (key.current) key.current.value = "";
    warn("");
    setRecord("");
  }

  async function download() {
    setGrantHash("");
    const data = grant(summary, Math.floor(Date.now() / 1000));
    try {
      const digest = await sha256(data);
      setGrantHash(digest);
      file("channel-grant.json", data, "application/json");
    } catch { warn("Cannot prepare grant. Use HTTPS or localhost."); }
  }

  async function send() {
    if (!consent || busy || !modelName(model)) return;
    const secret = key.current!.value.trim();
    reset();
    if (!secret || model.includes(secret)) return warn("Check the model ID and restricted key.");
    const ctrl = new AbortController();
    controller.current = ctrl;
    lock(true);
    try {
      const request_sha256 = await sha256(body);
      if (ctrl.signal.aborted) return;
      const approved_at = new Date().toISOString();
      const reply = await providerReply(provider, secret, body, ctrl);
      if (!reply.model || !modelName(reply.model)) throw Error();
      const proposal = parseSuggestion(reply.text, summary);
      if (!ctrl.signal.aborted) setRecord(JSON.stringify({ format: "mechspc.channel-proposal/1",
        advisory_only: true, applied: false, provider, requested_model: model,
        returned_model: reply.model, approved_at, request_sha256, summary, proposal,
        retention: "provider-policy", local_storage: "in-memory-unless-exported" }, null, 2));
    } catch {
      if (!ctrl.signal.aborted) warn("Request failed or the reply did not match the allowed unit and checks.");
    } finally { lock(false); }
  }

  return <>
    <p>Only the following counts and labels are eligible for sharing. Names, readings, calibration records,
      timestamps and project identifiers are excluded. Counts can still be sensitive.</p>
    <pre>{JSON.stringify(summary, null, 2)}</pre>
    <h3>Local MCP access</h3>
    <p>Downloading creates a 15-minute grant. The local bridge also needs the file path and exact digest.
      Remove the file to stop further reads. Already shared copies may persist.</p>
    <button onClick={download}>Download 15-minute MCP grant</button>
    {grantHash && <p>Grant SHA-256 <code>{grantHash}</code></p>}
    <details onToggle={e => { if (!e.currentTarget.open) { controller.current?.abort(); reset(); } }}>
      <summary>Optional model suggestion · BYOK</summary>
      <p>One direct request to the selected provider may incur charges. Provider retention terms apply.
        No automatic edits or device access. Use a trusted browser and a restricted key.</p>
      <div className="instrument-controls">
        <label>Summary provider<select value={provider} disabled={busy} onChange={e => {
          reset(); choose(e.target.value as keyof typeof providers); setModel("");
        }}>{Object.keys(providers).map(k => <option key={k}>{k}</option>)}</select></label>
        <label>Summary model ID<input value={model} maxLength={120} disabled={busy}
          onChange={e => { reset(); setModel(e.target.value); }} /></label>
      </div>
      <p>Request to {providers[provider]}</p>
      <pre>{body}</pre>
      <label><input type="checkbox" checked={consent} disabled={busy || !modelName(model)}
        onChange={e => { reset(); allow(e.target.checked); }} /> Allow this single summary request</label>
      <label>Summary API key<input type="password" ref={key} disabled={busy || !consent} autoComplete="off" /></label>
      <div className="dev-actions">
        <button disabled={busy || !consent} onClick={send}>Request mapping suggestion</button>
        {busy && <button onClick={() => controller.current?.abort()}>Cancel request</button>}
      </div>
      {record && <>
        <p role="status">Advisory only · no mapping applied</p>
        <pre>{record}</pre>
        <button onClick={() => file("channel-proposal.json", record, "application/json")}>Download suggestion record</button>
        <button onClick={reset}>Clear suggestion</button>
      </>}
      {error && <p role="alert">{error}</p>}
    </details>
  </>;
}

export function SummaryPanel({ capture }: { capture: Attachment }) {
  const channels = useMemo(() => channelSummaries(capture), [capture]);
  const [state, remember] = useState({ capture, generation: 0, index: 0 });
  if (state.capture !== capture) {
    remember({ capture, generation: state.generation + 1, index: 0 });
    return null;
  }
  const selected = channels[state.index];
  if (!selected) return null;
  return <details className="panel sharing-options" onToggle={e => {
    if (!e.currentTarget.open && e.target === e.currentTarget) remember(prev => ({...prev, generation: prev.generation + 1}));
  }}>
    <summary>Share a channel summary</summary>
    <label>Local channel<select value={state.index} onChange={e =>
      remember({ ...state, index: Number(e.target.value) })}>
      {channels.map((c,i) => <option value={i} key={i}>{c.localName}</option>)}
    </select></label>
    <Disclosure key={state.generation + "/" + state.index} summary={selected.summary} />
  </details>;
}
