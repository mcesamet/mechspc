import { useMemo, useState } from "react";
import { sha256 } from "../archive";
import { file } from "../studyTools";
import type { Attachment } from "./acquisition";
import {
  bindCalibration, certificate, documentLimit, documentMatches, referenceLimit, review,
  type Calibration,
} from "./calibration";

type Props = { capture: Attachment; linked?: Calibration; onLink: (link?: Calibration) => void };

export function CalibrationPanel({ capture, linked, onLink }: Props) {
  // Never carry a successful document check over to a new attachment.
  const [previous, remember] = useState(capture);
  const [generation, reset] = useState(0);
  if (previous !== capture) {
    remember(capture);
    reset(generation + 1);
  }
  return <Review key={generation} capture={capture} linked={linked} onLink={onLink} />;
}

function Review({ capture, linked, onLink }: Props) {
  const [draft, stage] = useState<Calibration>();
  const [document, mark] = useState<"unchecked" | "matched" | "mismatch">("unchecked");
  const [index, select] = useState(0);
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  const link = draft ?? linked;
  const c = useMemo(() => link && certificate(link.source), [link]);
  const report = useMemo(() => c && review(capture, c, document), [capture, c, document]);
  const row = report?.rows[index];
  const result = row?.result;

  function clear() {
    stage(undefined);
    mark("unchecked");
    select(0);
    warn("");
  }

  async function load(input: HTMLInputElement, reference: boolean) {
    const chosen = input.files?.[0];
    input.value = "";
    if (!chosen) return;
    lock(true);
    warn("");
    mark("unchecked");
    if (reference) clear();
    try {
      if (!chosen.size || chosen.size > (reference ? referenceLimit : documentLimit))
        throw Error(reference ? "Select a reference up to 16 KiB" : "Select a document up to 16 MB");
      const data = await chosen.arrayBuffer();
      if (reference) {
        const source = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(data);
        stage(await bindCalibration(source, capture, sha256));
      } else if (c) mark(await documentMatches(c, data) ? "matched" : "mismatch");
    } catch (e) {
      warn(e instanceof Error ? e.message : "Could not read calibration file");
    } finally { lock(false); }
  }

  return <details className="panel calibration">
    <summary>Calibration · {draft ? "preview" : linked ? "attached reference" : "no reference"}</summary>
    <p>Frozen project attachment only · {capture.recording.origin} · {capture.recording.packets.length} packets.
      The live display and replay can differ. Only the reference is saved. Check the document again after opening.</p>
    <div className="instrument-controls calibration-sources">
      <label>Calibration reference (JSON)
        <input type="file" aria-label="Calibration reference (JSON)" disabled={busy} accept=".json"
          onChange={e => void load(e.target, true)} />
        <span>{link ? "Replace reference" : "Choose reference"}</span>
        <small>{link ? "SHA-256 " + link.source_sha256.slice(0, 16) + "…" : "Local JSON · up to 16 KiB"}</small>
      </label>
      {c && <label>Original calibration document
        <input type="file" aria-label="Original calibration document" disabled={busy}
          onChange={e => void load(e.target, false)} />
        <span>{document === "matched" ? "Recheck document" : "Choose document"}</span>
        <small>Expected SHA-256 {c.document_sha256.slice(0, 16)}…</small>
      </label>}
    </div>
    {busy && <p aria-live="polite">Checking local bytes…</p>}
    {error && <p role="alert">{error}</p>}
    {c && link && report && <>
      <h3>{c.device} / {c.channel} · {c.id}</h3>
      <p>{c.laboratory} · {c.traceability}<br />
        <strong aria-live="polite">Document {document} · {report.evaluated} of {report.rows.length} readings evaluated.</strong><br />
        A digest match checks bytes only. Lab claims and uncertainty inputs require independent review.</p>
      {!!report.issues.length && <p role="alert">Correction withheld · {report.issues.join(" · ")}</p>}
      {row && <>
        <label>Accepted observation {index + 1} of {report.rows.length}
          <input type="range" min={0} max={report.rows.length - 1} value={index}
            onChange={e => select(Number(e.target.value))} />
        </label>
        <p>Sequence {row.seq} · {row.status === "applicable" && !result ? "withheld" : row.status} · {row.utc_us === null ? "UTC unknown" :
          row.utc_us + " ± " + row.uncertainty_us + " µs UTC"}</p>
        <dl>
          <div><dt>Reported</dt><dd>{row.reported} {row.unit}</dd></div>
          <div><dt>Signed correction</dt><dd>{c.model === "additive" ? c.correction + " K" : result && "correction" in result ? result.correction + " K" : "Withheld"}</dd></div>
          <div><dt>Corrected</dt><dd>{result ? result.corrected + " K" : "Withheld"}</dd></div>
          <div><dt>Combined standard uncertainty</dt><dd>{result ? Number(result.combined_u.toPrecision(4)) + " K" : "Withheld"}</dd></div>
        </dl>
        <p>Reading u {row.reading_u ?? "unknown"} {row.unit} · {c.model === "additive"
          ? <>{c.kind} uncertainty {c.uncertainty} K · k = {c.k} · correlation {c.correlation}</>
          : <>Linear segments · {c.knots.length} knots · knot correlation {c.knot_correlation}
            {result && "slope" in result && <> · slope {result.slope}</>}</>} · {c.correlation_basis}</p>
      </>}
      <details><summary>Reference, digests and selected inputs</summary>
        <pre>{JSON.stringify({ reference: c, source_sha256: link.source_sha256,
          capture_sha256: link.capture_sha256, observation: row }, null, 2)}</pre>
      </details>
      <div className="dev-actions">
        {draft ? <>
          <button disabled={busy || !report.evaluated} onClick={() => { onLink(draft); stage(undefined); }}>
            {linked ? "Replace calibration reference" : "Attach calibration reference"}
          </button>
          <button disabled={busy} onClick={clear}>Discard preview</button>
        </> : <button disabled={busy} onClick={() => { clear(); onLink(undefined); }}>Detach calibration reference</button>}
        <button disabled={busy} onClick={() => file("calibration-review.json", JSON.stringify({
          reference: c, source_sha256: link.source_sha256, capture_sha256: link.capture_sha256,
          traceability_verified: false, ...report,
        }, null, 2), "application/json")}>Download calibration review</button>
      </div>
    </>}
  </details>;
}
