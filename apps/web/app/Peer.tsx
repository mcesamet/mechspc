import { useEffect, useRef, useState } from "react";
import type { Client } from "@modelcontextprotocol/sdk/client/index.js";
import type { Tool } from "@modelcontextprotocol/sdk/types.js";

export function Peer({ stage, busy }: { stage:(value:string)=>void; busy:boolean }) {
  const credential = useRef<HTMLInputElement>(null);
  const token = useRef("");
  const client = useRef<Client | null>(null);
  const [endpoint, address] = useState("");
  const [tools, list] = useState<Tool[]>([]);
  const [selected, pick] = useState(0);
  const [args, edit] = useState("{}");
  const [result, show] = useState("");
  const [status, report] = useState("");
  const [pending, lock] = useState(false);
  const tool = tools[selected];

  function close() {
    token.current = "";
    const old = client.current;
    client.current = null;
    void old?.close().catch(() => {});
  }
  useEffect(() => close, []);
  async function connect() {
    close(); lock(true); list([]); pick(0); show(""); edit("{}"); report("");
    try {
      const key = credential.current!.value.trim();
      credential.current!.value = "";
      const url = new URL(endpoint);
      if (key && url.protocol !== "https:") throw Error("HTTPS required");
      token.current = key;
      const local = ["localhost","127.0.0.1","[::1]"].includes(url.hostname);
      if ((url.protocol !== "https:" && !(local && url.protocol === "http:")) ||
          url.username || url.password || url.search || url.hash) throw Error("Invalid address");
      const [{ Client }, { StreamableHTTPClientTransport }] = await Promise.all([
        import("@modelcontextprotocol/sdk/client/index.js"),
        import("@modelcontextprotocol/sdk/client/streamableHttp.js"),
      ]);
      if (!credential.current) return;
      const peer = new Client({ name:"mechspc", version:"0.1.0" });
      client.current = peer;
      const transport = new StreamableHTTPClientTransport(url, {
        fetch: (input, init) => {
          if ((input instanceof Request ? input.url : String(input)) !== url.href)
            throw Error("Unexpected endpoint");
          if (client.current !== peer) throw Error("Connection closed");
          const headers = new Headers(init?.headers);
          if (token.current) headers.set("Authorization", "Bearer " + token.current);
          return fetch(input, { ...init, headers, cache:"no-store", credentials:"omit", redirect:"error", referrerPolicy:"no-referrer" });
        },
      });
      await peer.connect(transport);
      if (client.current !== peer) return;
      const page = await peer.listTools();
      if (key && JSON.stringify(page.tools).includes(key)) throw Error("Credential echoed");
      const safe = page.tools.filter(t => t.annotations?.readOnlyHint && !t.annotations.destructiveHint);
      if (!safe.length) close();
      list(safe);
      report(safe.length ? "Showing read-only tools from the first page." : "No eligible tools on the first page.");
    } catch { close(); report("Connection failed. Check URL, browser access and Streamable HTTP support."); }
    finally { lock(false); }
  }
  async function call() {
    lock(true); show(""); report("");
    try {
      const input = JSON.parse(args);
      if (!input || typeof input !== "object" || Array.isArray(input)) throw Error();
      const out = await client.current!.callTool({ name:tool.name, arguments:input });
      if (out.isError) throw Error();
      const text = out.structuredContent ? JSON.stringify(out.structuredContent,null,2) :
        Array.isArray(out.content) && out.content.filter(c => c.type === "text").map(c => c.text).join("\n");
      if (!text || text.length > 2000000) throw Error();
      if (token.current && text.includes(token.current)) throw Error("Credential echoed");
      show(text);
    } catch { report("Check arguments and server. Expected text or structured data up to 2 million characters."); }
    finally { lock(false); }
  }
  return <details><summary>External MCP tools</summary>
    <p>Use a trusted server only. Read-only labels are server claims. Connecting sends client metadata. Calls send the arguments below. Optional bearer tokens require HTTPS. Use a separate read-only token for this endpoint.</p>
    <label>Streamable HTTP URL<input disabled={pending} placeholder="https://… or http://localhost:…"
      value={endpoint} onChange={e => { close(); credential.current!.value = ""; address(e.target.value); list([]); show(""); report(""); }} /></label>
    <label>MCP bearer token (optional)<input type="password" autoComplete="off" ref={credential} disabled={pending || !!tools.length}/></label>
    <button disabled={pending || !endpoint || !!tools.length} onClick={connect}>List tools</button>
    {tool && <button disabled={pending} onClick={() => {
      close(); list([]); show(""); report(""); edit("{}");
    }}>Disconnect MCP</button>}
    {tool && <>
      <label>MCP tool<select disabled={pending} value={selected} onChange={e => {
        pick(Number(e.target.value)); edit("{}"); show(""); report("");
      }}>{tools.map((t,i) => <option key={i} value={i}>{t.name}</option>)}</select></label>
      <pre className="exchange-data">{JSON.stringify(tool.inputSchema,null,2)}</pre>
      <label>Tool arguments<textarea disabled={pending} rows={3} maxLength={32000} value={args}
        onChange={e => { edit(e.target.value); show(""); }} /></label>
      <button disabled={pending} onClick={call}>Call read-only tool</button>
    </>}
    <p role="status">{pending ? "Contacting server…" : status}</p>
    {result && <><pre className="exchange-data">{result}</pre>
      <button disabled={busy} onClick={() => stage(result)}>Replace exchange data with result</button></>}
  </details>;
}
