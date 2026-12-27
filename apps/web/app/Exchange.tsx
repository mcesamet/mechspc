import { useState } from "react";
import { file, post } from "./studyTools";
import type { Design, Row } from "./design";
import { Provider } from "./Provider";

import { freecad, periodic, elements, verify, elementStock } from "./catalogs";
import { Sources } from "./Sources";
import { Peer } from "./Peer";
import { labData, labCSV } from "./lab";

const formats = {
  evidence: "Property evidence · JSON",
  series: "Temperature series · CSV",
  polymer: "Polymer grade evidence · JSON",
  lab: "Lab or simulation · JSON",
  lab_csv: "Lab or simulation · CSV",
  fenics: "FEniCSx · fixed-ends-1 JSON",
  project: "Project or saved revision · JSON",
  patch: "Partial project · JSON patch",
  dxf: "Circular profile · ASCII DXF",
  materials: "Material library · JSON",
  csv: "Supplier table · CSV",
  fcmat: "FreeCAD material · FCMat",
};
type Format = keyof typeof formats;
type Preview = { design: Design; changed: string[]; warnings: string[] };

function profile(d: Design) {
  const circles = [d.outer_mm, d.inner_mm].filter(n => n > 0).map((n, i) =>
    [0,"CIRCLE",5,100+i,100,"AcDbEntity",8,0,100,"AcDbCircle",10,0,20,0,30,0,40,n/2]);
  return [0,"SECTION",2,"HEADER",9,"$ACADVER",1,"AC1015",9,"$INSUNITS",70,4,0,"ENDSEC",
    0,"SECTION",2,"ENTITIES",...circles.flat(),0,"ENDSEC",0,"EOF",""].join("\r\n");
}

async function readText(stream: ReadableStream<Uint8Array> | null) {
  if (!stream) throw Error("Empty document");
  const reader = stream.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
  let text = "", size = 0;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return text + decoder.decode();
      size += value.length;
      if (size > 2000000) throw Error("Document exceeds 2 MB");
      text += decoder.decode(value, { stream: true });
    }
  } finally { await reader.cancel(); }
}

export function Exchange({ design, row, apply }: {
  design: Design; row?: Row; apply: (design: Design) => void;
}) {
  const [format, choose] = useState<Format>("project");
  const [text, edit] = useState("");
  const [element, pick] = useState(elements[0]);
  const [url, address] = useState("");
  const [preview, show] = useState<Preview>();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");

  function reset() { show(undefined); warn(""); }
  async function run(action: () => Promise<void>) {
    reset(); lock(true);
    try { await action(); } catch (e) { warn(String(e)); } finally { lock(false); }
  }
  async function retrieve(symbol?:string) {
    const source = new URL(symbol ? periodic.url : url);
    if (source.protocol !== "https:" || source.username || source.password || source.search || source.hash)
      throw Error("Use a public HTTPS address without credentials, query or fragment.");
    const response = await fetch(source, { credentials: "omit", redirect: "error",
      referrerPolicy: "no-referrer", signal: AbortSignal.timeout(15000) });
    if (!response.ok) throw Error("Material source returned HTTP " + response.status);
    const content = await readText(response.body);
    const pinned = symbol ? periodic : freecad.find(x=>x.url===source.href);
    if (pinned) await verify(content,pinned.hash);
    edit(symbol ? elementStock(content,symbol) : content);
  }
  const selected = design.stocks[design.selected];
  function save(name: string, content: object) {
    file(name + ".json", JSON.stringify(content, null, 2), "application/json");
  }
  return <div className="material-tools exchange">
    <p>Keep the original CAD project in its authoring tool. Exchange dimensions and engineering inputs here. Nothing is saved automatically.</p>
    <div className="exchange-buttons">
      <button disabled={!row} onClick={() => save("project",{ format:"mechspc.project/1", design })}>Download project</button>
      <button disabled={!row} onClick={() => save("materials",{ format:"mechspc.materials/1", stocks:design.stocks })}>Download materials</button>
      {!!selected?.readings?.length && <button disabled={!row} onClick={() => save("evidence",{
        format:"mechspc.evidence/1",stock:selected.name,readings:selected.readings,
      })}>Export property evidence</button>}
      {selected?.polymer && <button disabled={!row} onClick={() => save("polymer",{
        format:"mechspc.polymer/1", stock:selected.name, evidence:selected.polymer,
      })}>Export grade JSON</button>}
      <button disabled={!row} onClick={() => save("lab", labData(design))}>Export lab JSON</button>
      <button disabled={!row} onClick={() => {
        try { file("lab.csv", labCSV(labData(design)), "text/csv"); } catch (e) { warn(String(e)); }
      }}>Export lab CSV</button>
      <button disabled={!row} onClick={() => file("profile.dxf",profile(design),"application/dxf")}>Export DXF</button>
    </div>
    <p>DXF contains only the circular profile in millimeters. For STEP solids use the optional tools/cad.py converter.</p>
    <p>Lab exports contain selected scalar inputs, mass fractions and temperature change. Keep the project for curves and evidence.</p>
    {design.last_lab_import && <p className="exchange-data">Last lab import · {design.last_lab_import}</p>}
    {design.source_link && <p>Source · {design.source_link.application} · {design.source_link.document} {design.source_link.revision}</p>}
    <Sources reset={reset} stock={selected} row={row} busy={busy} select={value => {
      void run(async () => show(await post<Preview>("exchange/preview",{base:design,format:"select_source",text:value})));
    }}/>
    <label>Import format<select disabled={busy} value={format} onChange={e => {
      reset(); edit(""); address(""); choose(e.target.value as Format);
    }}>{Object.entries(formats).map(([key,title]) => <option value={key} key={key}>{title}</option>)}</select></label>
    <label>Open UTF-8 file · up to 2 MB<input type="file" key={format} disabled={busy} onChange={e => {
      const f = e.target.files?.[0];
      e.target.value = "";
      if (f) { edit(""); void run(async () => edit(await readText(f.stream()))); }
    }}/></label>
    {["materials","csv","fcmat","evidence","series"].includes(format) && <>
      {format === "fcmat" && <label>FreeCAD catalog<select value={url} disabled={busy} onChange={e=>{
        reset(); edit(""); address(e.target.value);
      }}><option value="">Custom card</option>{freecad.map(x=><option key={x.name} value={x.url}>{x.name}</option>)}</select></label>}
      {format === "materials" && <>
        <label>Element catalog<select disabled={busy} value={element} onChange={e=>{reset();edit("");pick(e.target.value);}}>
          {elements.map(e=><option key={e}>{e}</option>)}</select></label>
        <button disabled={busy} onClick={()=>{edit("");address("");void run(()=>retrieve(element));}}>Fetch element</button>
        <p>Solid density from Bowserinator/Periodic-Table-JSON · CC BY-SA 3.0. Only a starting estimate.</p>
      </>}
      <label>Public material URL<input type="url" disabled={busy} value={url} placeholder="https://…"
        onChange={e => { address(e.target.value); reset(); }} /></label>
      <button disabled={busy || !url} onClick={() => { edit(""); void run(() => retrieve()); }}>Fetch materials</button>
      <p>The source must allow browser access (CORS). Otherwise download the file and open it here. Check its license and provenance.</p>
    </>}
    {format === "evidence" && <p>Add measurements to {selected.name}. Then reopen Exchange and compare sources before choosing an active value.</p>}
    {format === "series" && <p>Import 2–100 measured points for {selected.name}. Check the temperature, expansion and thermal units in each row.</p>}
    {format === "polymer" && <p>Link the selected stock to its exact polymer family in Identity and grade first. Upload a grade record or use Map lab data to extract grade evidence for review.</p>}
    <label>Exchange data<textarea disabled={busy} value={text} rows={5} maxLength={2000000}
      onChange={e => { edit(e.target.value); reset(); }} /></label>
    <button disabled={busy || !text} onClick={() => run(async () =>
      show(await post<Preview>("exchange/preview",{ base:design, format, text })))}>
      {busy ? "Reading…" : "Preview import"}
    </button>
    {error && <p role="alert">{error}</p>}
    {preview && <section className="trace-record">
      <h3>{preview.design.name}</h3>
      <p>{preview.design.shape} · outer {preview.design.outer_mm} mm · bore {preview.design.inner_mm} mm · length {preview.design.length_mm} mm</p>
      <p>Changes · {preview.changed.join(", ") || "None"}</p>
      {preview.warnings.map(w => <p key={w}>{w}</p>)}
      <p>{preview.design.stocks.map(s => s.name).join(" · ")}</p>
      <details><summary>Review all proposed inputs</summary>
        <pre className="exchange-data">{JSON.stringify(preview.design,null,2)}</pre></details>
      <button disabled={!preview.changed.length} onClick={() => apply(preview.design)}>Apply to draft</button>
    </section>}
    <Peer busy={busy} stage={value => { reset(); edit(value); }} />
    <details><summary>AI assistance · BYOK</summary>
      <Provider clearPreview={reset} key={format} gradeMode={format === "polymer"} design={design} row={row} data={text} stage={value => {
        if (!busy) void run(async () => show(await post<Preview>("exchange/preview",{ base:design, format:format === "polymer" ? "polymer" : "lab", text:value })));
      }} />
    </details>
  </div>;
}
