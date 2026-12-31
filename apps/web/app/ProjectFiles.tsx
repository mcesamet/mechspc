import { useEffect, useRef, useState } from "react";
import { Cloud, Download, FolderOpen } from "lucide-react";
import type { Design } from "./design";
import type { Scenario } from "./Radio";
import { missionSettings, type MissionDraft } from "./Mission";
import { Capture, type Attachment } from "./instruments/acquisition";
import { file } from "./studyTools";
import { maxBytes, projectName } from "./archive";
import { openProject, pack, type Preview, type Project } from "./project";
import {
  connect, downloadProject, ExpiredGrant, listProjects, uploadProject, type Grant, type Listing,
} from "./drive";
import "./projects.css";

type Props = {
  design: Design;
  radio?: Scenario;
  mission?: MissionDraft;
  attached?: Attachment;
  calibration?: Project["calibration"];
  probes?: Project["probes"];
  grid?: Project["grid"];
  apply: (project: Project) => void;
};
type Picker = (options: { suggestedName: string; types: object[] }) =>
  Promise<{ createWritable: () => Promise<WritableStream<string>> }>;

function Contents({ project }: { project: Project }) {
  const { design, radio, mission, capture, probes, grid } = project;
  const raw = capture?.recording;
  const [summary] = useState(() => {
    if (!raw) return;
    const run = new Capture();
    for (const packet of raw.packets) run.push(packet);
    return run.channels.size + " channels · " + run.rejected + " invalid · " + run.late + " late or duplicate";
  });
  return <ul>
    {design && <li>{design.name} · {design.stocks.length} {design.stocks.length === 1 ? "material" : "materials"} · {design.stocks[design.selected].name} selected</li>}
    {radio && <li>Radio · {radio.frequency_mhz} MHz · {radio.range_km} km</li>}
    {mission && <li>Mission · {mission.name} · {mission.station}</li>}
    {probes && <li>OpenFOAM · {probes.producer} · {probes.region} · T ({probes.unit}) · probe {probes.probe} · segment {probes.segment + 1}</li>}
    {grid && <li>VTK link · {grid.region} · {grid.association === "CellData" ? "Cell" : "Point"} {grid.name} ({grid.unit}) · {grid.sha256.slice(0, 12)}… · separate file required</li>}
    {project.calibration && <li>Calibration reference · {project.calibration.source_sha256.slice(0, 12)}… · separate document required</li>}
    {raw && <li>Frozen {raw.origin} capture · {raw.packets.length} packets · {summary}</li>}
  </ul>;
}

export function ProjectFiles({ design, radio, mission, attached, calibration, probes, grid, apply }: Props) {
  const [name, rename] = useState(design.name);
  const [link, includeLink] = useState(!!radio);
  const [study, includeStudy] = useState(!!mission);
  const [withCalibration, includeCalibration] = useState(!!calibration);
  const [capture, includeCapture] = useState(!!attached);
  const [withProbes, includeProbes] = useState(!!probes);
  const [withGrid, includeGrid] = useState(!!grid);
  const [busy, lock] = useState(false);
  const [message, notify] = useState("");
  const [problem, warn] = useState("");
  const [preview, show] = useState<Preview>();
  const [client, edit] = useState("");
  const [grant, authorize] = useState<Grant>();
  const [listing, list] = useState<Listing>();
  const [saved, locate] = useState("");
  const [prepared, stage] = useState<{ name: string; text: string; project: Project }>();
  const active = useRef<AbortController | null>(null);
  const filename = projectName(name);
  const picker = typeof window === "undefined" ? undefined :
    (window as Window & { showSaveFilePicker?: Picker }).showSaveFilePicker;

  useEffect(() => {
    const ctrl = new AbortController();
    fetch("/drive-connect?config", {cache:"no-store", signal:ctrl.signal})
      .then(r => r.json()).then(data => { if (data.clientId) edit(c => c || data.clientId); })
      .catch(() => {});
    return () => { ctrl.abort(); active.current?.abort(); };
  }, []);
  useEffect(() => {
    if (!grant) return;
    const timer = setTimeout(() => {
      authorize(undefined); list(undefined); stage(undefined); locate("");
      notify("Drive access expired. Reconnect to continue.");
    }, Math.max(0, grant.expires - Date.now()));
    return () => clearTimeout(timer);
  }, [grant]);

  function reset() { notify(""); warn(""); show(undefined); stage(undefined); locate(""); }
  function disconnect() { reset(); authorize(undefined); list(undefined); }
  async function run(action: (signal: AbortSignal) => Promise<void>, upload = false) {
    if (active.current) return;
    const ctrl = new AbortController();
    active.current = ctrl;
    reset(); lock(true);
    try { await action(ctrl.signal); }
    catch (e) {
      notify("");
      if (e instanceof ExpiredGrant) disconnect();
      const detail = e instanceof Error ? e.message : "Project operation failed";
      if (e instanceof DOMException && e.name === "AbortError") notify("Cancelled.");
      else warn(upload ? detail + ". Save unconfirmed. Check Drive before retrying." : detail);
    } finally { active.current = null; lock(false); }
  }
  function selection(): Project {
    return { design, radio: link ? radio : undefined,
      mission: link && study && mission ? missionSettings(mission) : undefined,
      calibration: capture && withCalibration ? calibration : undefined,
      capture: capture ? attached : undefined, probes: withProbes ? probes : undefined,
      grid: withGrid ? grid : undefined };
  }
  async function local(signal: AbortSignal) {
    const text = await pack(selection(), signal);
    if (signal.aborted) return;
    file(filename, text, "application/json");
    notify("Download started · " + filename);
  }
  async function folder(signal: AbortSignal) {
    // Pick a destination during the activation. Create the writer only after validation.
    const handle = await picker!.call(window, { suggestedName: filename, types: [
      { description: "MECHSPC project", accept: { "application/json": [".mechspc"] } },
    ] });
    const text = await pack(selection(), signal);
    if (signal.aborted) return;
    const writer = (await handle.createWritable()).getWriter();
    try { await writer.write(text); await writer.close(); }
    catch (error) { await writer.abort().catch(() => {}); throw error; }
    notify("Saved to the selected location.");
  }
  async function inspect(text: string, signal: AbortSignal) {
    show(await openProject(text, signal));
  }
  return <div className="project-files">
    <p>Save a portable <b>.mechspc</b> file or review a previous project. Load a revision from History first to save that design.</p>
    <fieldset disabled={busy}>
      <label>Project file name<input value={name} maxLength={80} onChange={e => { reset(); rename(e.target.value); }} /></label>
      <p>{filename} · {design.stocks.length} {design.stocks.length === 1 ? "material" : "materials"}</p>
      {radio && <label className="include"><input type="checkbox" checked={link}
        onChange={e => { reset(); includeLink(e.target.checked); }} />Include radio and power settings</label>}
      {mission && link && <label className="include"><input type="checkbox" checked={study}
        onChange={e => { reset(); includeStudy(e.target.checked); }} />Include mission inputs</label>}
      {attached && <label className="include"><input type="checkbox" checked={capture}
        onChange={e => { reset(); includeCapture(e.target.checked); }} />Include attached capture · {attached.recording.packets.length} raw packets</label>}
      {calibration && capture && <label className="include"><input type="checkbox" checked={withCalibration}
        onChange={e => { reset(); includeCalibration(e.target.checked); }} />Include calibration reference and lab metadata · excludes document</label>}
      {probes && <label className="include"><input type="checkbox" checked={withProbes}
        onChange={e => { reset(); includeProbes(e.target.checked); }} />Include attached OpenFOAM source · {probes.region} · probe {probes.probe}</label>}
      {grid && <label className="include"><input type="checkbox" checked={withGrid}
        onChange={e => { reset(); includeGrid(e.target.checked); }} />Include VTK link · {grid.region} · {grid.name}</label>}
      {calibration && capture && withCalibration
        ? <p>Version 5 requires the separate calibration document{grid && withGrid ? " and grid file" : ""} for rechecking.</p>
        : grid && withGrid
        ? <p>A version 4 project saves the grid reference. Keep the original .vtu file separately.</p>
        : probes && withProbes && <p>Including the raw temperature file requires a version 3 project. Older readers can open a copy saved without it.</p>}
      <div className="project-buttons">
        <button className="primary" onClick={() => run(local)}><Download />Download .mechspc</button>
        {picker && <button onClick={() => run(folder)}><FolderOpen />Save as…</button>}
      </div>
      <p>For Google Drive for desktop, save to your synced folder. Only selected attachments are included.</p>
      <label>Open a project or existing JSON
        <input type="file" accept=".mechspc,.json,application/json" onChange={e => {
          const chosen = e.target.files?.[0];
          e.target.value = "";
          if (chosen) void run(async signal => {
            if (chosen.size > maxBytes) throw Error("Project exceeds 8 MB");
            const text = new TextDecoder("utf-8", {fatal:true}).decode(await chosen.arrayBuffer());
            await inspect(text, signal);
          });
        }}/>
      </label>
    </fieldset>
    <details className="drive">
      <summary><Cloud />Google Drive</summary>
      <p>Drive uses your Google account and access to app files only. Closing Project files clears this connection. No automatic uploads.</p>
      {!grant ? <>
        <label>Google OAuth web client ID
          <input value={client} autoComplete="off" disabled={busy} spellCheck={false}
            placeholder="…apps.googleusercontent.com" onChange={e => edit(e.target.value)} />
        </label>
        <p>Use an ID registered for this workbench. Never enter a client secret. <a target="_blank" rel="noreferrer"
          href="https://github.com/mcesamet/mechspc/blob/main/docs/PROJECTS.md#connect-google-drive">Setup guide</a></p>
        <button disabled={busy || !client.trim()} onClick={() => run(async signal => {
          notify("Continue in the Google Drive sign-in window.");
          const access = await connect(client.trim(), signal);
          authorize(access); notify("Connected. Choose a project action.");
        })}>Connect Google Drive</button>
      </> : <>
        <div className="project-buttons">
          <button disabled={busy} onClick={() => run(async signal => {
            const project = selection();
            stage({ name: filename, text: await pack(project, signal), project });
          })}>Review upload</button>
          <button disabled={busy} onClick={() => run(async signal => list(await listProjects(grant, signal)))}>
            List Drive projects
          </button>
          <button disabled={busy} onClick={disconnect}>Disconnect</button>
        </div>
        {listing && <>
          {!listing.files.length && <p>No projects on this page.</p>}
          {listing.files.map(item => <button className="drive-item" key={item.id}
            disabled={busy || Number(item.size) > maxBytes} onClick={() => run(async signal =>
              inspect(await downloadProject(grant, item.id, maxBytes, signal), signal))}>
            {item.name} · {new Date(item.modifiedTime).toLocaleString()}
          </button>)}
          {listing.nextPageToken && <button disabled={busy} onClick={() => run(async signal =>
            list(await listProjects(grant, signal, listing.nextPageToken)))}>More Drive projects</button>}
        </>}
      </>}
    </details>
    {prepared && grant && <section className="project-preview">
      <h3>New Drive copy · {prepared.name}</h3>
      <Contents project={prepared.project} />
      <p>Review supplier, cost and source information before uploading. {prepared.project.calibration &&
        "The calibration reference includes instrument, laboratory and traceability metadata. "}{prepared.project.grid &&
        "The VTK link includes field details and a checksum. The grid stays local. "}{prepared.project.probes &&
        "The full OpenFOAM file includes all probe coordinates and temperature histories. "}{prepared.project.capture &&
        "The capture includes raw lines, including invalid ones. Check them for private data."}</p>
      <button className="primary" onClick={() => run(async signal => {
        notify("Uploading a new file and checking its contents…");
        const id = await uploadProject(grant, prepared.name, prepared.text, signal);
        locate(id); list(undefined); notify("Drive copy verified · " + prepared.name);
      }, true)}>Save new copy to Drive</button>
    </section>}
    {busy && !message && <p>Checking project…</p>}
    {message && <p role="status">{message}</p>}
    {problem && <p role="alert">{problem}</p>}
    {saved && <a target="_blank" rel="noreferrer" href={"https://drive.google.com/open?id=" + saved}>View saved file in Drive</a>}
    {preview && <section className="project-preview">
      <h3>{preview.source}</h3>
      <Contents project={preview.project} />
      {preview.warnings.map(w => <p key={w}>{w}</p>)}
      <p>{preview.project.design ? "Replace the workspace. Missing radio, mission, capture, calibration, probe and grid sections will be cleared." :
        "Replace only the listed sections."} Save unsaved work first. Any active capture will stop. Saved calculations and approvals are ignored.</p>
      <div className="project-buttons">
        <button className="primary" onClick={() => apply(preview.project)}>Apply to workspace</button>
        <button onClick={reset}>Cancel preview</button>
      </div>
    </section>}
  </div>;
}
