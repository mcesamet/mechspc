import { useEffect, useRef, useState } from "react";
import type { Design, Row } from "./design";

import { providers, requestBody, complete, proposal, gradeProposal } from "./llm";

export function Provider({ design, row, data, stage, gradeMode, clearPreview }: { clearPreview:()=>void; gradeMode:boolean; data:string; stage:(value:string)=>void; design: Design; row?: Row }) {
  const [provider, choose] = useState<keyof typeof providers>("OpenAI");
  const [model, setModel] = useState("");
  const [question, ask] = useState("What engineering checks should I perform before relying on this geometry?");
  const [reply, show] = useState("");
  const [busy, lock] = useState(false);
  const secret = useRef<HTMLInputElement>(null);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const { shape, outer_mm, inner_mm, length_mm, delta_k } = design;
  const [sources, includeSources] = useState(false);
  const [includeOrder, shareOrder] = useState(false);
  const stock = design.stocks[design.selected];
  const [map, mode] = useState(false);
  const [issue, report] = useState("");
  const content = map ? JSON.stringify({ readings:data }) :
    JSON.stringify({ shape, outer_mm, inner_mm, length_mm, delta_k,
      evidence:sources ? {readings:stock.readings,comparison:row?.source_comparison} : undefined,
      order:includeOrder && stock?.pack ? {
        quantity:design.quantity ?? 1, pack:stock.pack, price_usd:stock.price_usd,
        shared_usd:design.shared_usd, quote_status:row?.quote_status,
        plan:row?.procurement, cost_usd:row?.cost_usd,
      } : undefined,
      mass_g:row?.mass_g, movement_um:row?.movement_um, question });
  const payload = requestBody(provider, model, content, map, gradeMode, sources);
  useEffect(() => { show(""); report(""); active.current?.abort(); }, [payload]);

  async function send() {
    if (map) clearPreview();
    const key = secret.current!.value.trim();
    secret.current!.value = "";
    if (!key) return show("Enter your own provider key.");
    const ctrl = new AbortController();
    active.current = ctrl;
    lock(true); report("");
    show("");
    try {
      show(await complete(provider, key, payload, ctrl));
    } catch (e) {
      if (!ctrl.signal.aborted) show(String(e).replaceAll(key, "[redacted]"));
    } finally { lock(false); }
  }

  return <section className="trace-record">
    <h3>Ask a model · BYOK</h3>
    <p>Optional. Use a trusted local browser and a restricted key. The request goes directly to the provider and may incur charges. Browser extensions can access page data. Keep sensitive information out of the question.</p>
    <label>Provider<select value={provider} disabled={busy} onChange={e => {
      choose(e.target.value as keyof typeof providers);
      secret.current!.value = "";
      setModel(""); shareOrder(false); includeSources(false); show("");
    }}>{Object.keys(providers).map(k => <option key={k}>{k}</option>)}</select></label>
    <label>Model ID<input value={model} disabled={busy} maxLength={120} onChange={e => { setModel(e.target.value); show(""); }} /></label>
    <label><input type="checkbox" checked={map} disabled={busy} onChange={e => { mode(e.target.checked); shareOrder(false); includeSources(false); }} />Map lab data</label>
    {map && gradeMode && <p>Extract a polymer grade profile. Proposed data stays unverified until checked against the original measurement or datasheet.</p>}
    {map ? <p>Sends the entire Exchange data field including any MCP output. Remove confidential information and verify it belongs to {design.stocks[design.selected]?.name}. Limit 32,000 characters.</p> : <label>Question<textarea rows={3} disabled={busy} maxLength={4000} value={question}
      onChange={e => { ask(e.target.value); show(""); }} /></label>}
    {!map && !!stock?.readings?.length && <label className="trace-toggle">
      <input type="checkbox" checked={sources} disabled={busy} onChange={e=>includeSources(e.target.checked)}/>
      Compare property sources with AI · sends readings, citations, licenses and conditions
    </label>}
    {!map && stock?.pack && <label className="trace-toggle">
      <input type="checkbox" checked={includeOrder} disabled={busy} onChange={e => shareOrder(e.target.checked)} />
      Include selected pack dimensions, quantity, prices and order result
    </label>}
    <p>Request to {providers[provider]}</p>
    <pre className="exchange-data">{payload}</pre>
    <label>Provider API key<input ref={secret} type="password" autoComplete="off" disabled={busy} /></label>
    <button disabled={busy || !model.trim() || (map ? !data.trim() || data.length > 32000 : !question.trim()) || !row} onClick={send}>
      {busy ? "Waiting for provider…" : "Send to " + provider}
    </button>
    {reply && <div role="status"><h3>Advisory only · no changes applied</h3>
      <pre className="exchange-data">{reply}</pre>
      {map && <button onClick={() => {
        try {
          const source = (provider+" "+model.trim()).slice(0,80);
          stage(gradeMode ? gradeProposal(reply, stock.name, source) : proposal(reply, stock.name, source));
        }
        catch { report(gradeMode ? "Incomplete or unexpected grade evidence. Check the original source." : "Expected only a nonempty samples array. Check the original data."); }
      }}>Preview suggestion</button>}
      {issue && <p role="alert">{issue}</p>}</div>}
  </section>;
}
