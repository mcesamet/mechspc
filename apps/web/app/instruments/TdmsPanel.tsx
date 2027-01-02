import { memo, useMemo, useState } from "react";
import { file } from "../studyTools";
import { SeriesPlot } from "./Trace";
import { reduceSeries } from "./reduction";
import { inspectTdms, maxTdmsBytes, type Waveform } from "./tdms";

type Report = Awaited<ReturnType<typeof inspectTdms>>;

function utc(us: number) {
  const ms = Math.floor(us / 1000);
  return new Date(ms).toISOString().slice(0, -1) + String(us - ms * 1000).padStart(3, "0") + "Z";
}

function series(channel: Waveform) {
  let missing = 0, seq = 0;
  const points = channel.segments.flatMap((block, segment) => {
    missing += block.gap_before;
    if (block.gap_before) seq++;
    return block.values.map((value, i) => ({
      value, seq: seq++, gap: i ? 0 : block.gap_before, segment: segment + 1,
      us: block.start_us + i * channel.interval_us,
    }));
  });
  const plot = reduceSeries(points, p => p.us, { start: points[0].us, end: points.at(-1)!.us })!;
  return { plot, missing };
}

function WaveformPlot({ channel }: { channel: Waveform }) {
  const [index, select] = useState(0);
  const { plot, missing } = useMemo(() => series(channel), [channel]);
  const cursor = plot.locate(index);
  const p = cursor.point;
  return <div className="probe-preview">
    <figure className="instrument-trace">
      <SeriesPlot plot={plot} cursor={cursor} label={channel.path + " against file time"} />
      <figcaption>
        <span>{channel.interval_us} µs interval</span>
        <span>{plot.lo} to {plot.hi} {channel.unit}</span>
      </figcaption>
    </figure>
    <div className="trace-inspector">
      <strong>{p.value} {channel.unit} · segment {p.segment}</strong>
      <div>{utc(p.us)}</div>
      <input aria-label="TDMS sample" type="range" min={0} max={plot.count - 1}
        value={index} onChange={e => select(Number(e.target.value))} />
      <div>{plot.count} samples · {missing} missing intervals</div>
    </div>
  </div>;
}

function Channels({ report }: { report: Report }) {
  const [index, select] = useState(0);
  const channel = report.channels[index];
  return <>
    <p>{report.segments} segments · {report.channels.length} channels · {report.samples} samples · SHA-256 {report.source_sha256.slice(0, 12)}…</p>
    <label>TDMS group and channel
      <select value={index} onChange={e => select(Number(e.target.value))}>
        {report.channels.map((c, i) => <option key={c.path} value={i}>{c.path} · {c.unit}</option>)}
      </select>
    </label>
    <WaveformPlot key={channel.path} channel={channel} />
    <button onClick={() => file("tdms-waveforms.json", JSON.stringify(report), "application/json")}>
      Download all waveforms</button>
  </>;
}

export const TdmsPanel = memo(function TdmsPanel({ running }: { running: boolean }) {
  const [report, show] = useState<Report>();
  const [busy, load] = useState(false);
  const [error, warn] = useState("");
  async function read(input: File) {
    show(undefined);
    warn("");
    load(true);
    try {
      if (input.size > maxTdmsBytes) throw Error("TDMS exceeds 8 MB");
      show(await inspectTdms(await input.arrayBuffer()));
    } catch (e) {
      warn(e instanceof TypeError ? "Invalid TDMS encoding" : e instanceof Error ? e.message : "Cannot read TDMS");
    } finally { load(false); }
  }
  return <details className="tdms-study">
    <summary>TDMS waveforms</summary>
    <p>Inspect numeric channels in complete, contiguous TDMS segments. Times use the file’s UTC origin
      rounded to microseconds. Clock accuracy and calibration are unverified. Files stay in this tab.</p>
    <fieldset disabled={busy || running}>
      <label>TDMS file · up to 8 MB
        <input type="file" accept=".tdms" onChange={e => {
          const next = e.target.files?.[0];
          e.target.value = "";
          if (next) void read(next);
        }} />
      </label>
      {error && <p role="alert">{error}</p>}
      {report && <>
        <Channels key={report.source_sha256} report={report} />
        <button onClick={() => show(undefined)}>Close waveforms</button>
      </>}
    </fieldset>
  </details>;
});
