import { memo, useMemo, useState } from "react";
import { fmt } from "../studyTools";
import type { Channel } from "./acquisition";
import { trace, type Axis } from "./reduction";

export function interval(us: number) {
  if (us < 1000) return us + " µs";
  return us < 1_000_000 ? fmt(us / 1000) + " ms" : fmt(us / 1_000_000) + " s";
}

const x = (position: number) => (4 + 292 * position).toFixed(2);
const y = (position: number) => (6 + 66 * position).toFixed(2);

type Position = { x: number; y: number };

export function SeriesPlot({ plot, label, cursor }: {
  plot: { vertices: (Position & { move: boolean })[]; count: number; gaps: number[] };
  label: string;
  cursor: Position | null;
}) {
  const { vertices, count, gaps } = plot;
  const path = vertices.map((v) =>
    // A zero-length round stroke leaves a dot for an isolated observation.
    (v.move ? "M" : "L") + x(v.x) + " " + y(v.y) + (v.move ? "h0" : "")
  ).join(" ");
  const last = vertices.at(-1)!;
  return (
    <svg viewBox="0 0 300 78" role="img"
      aria-label={label}
      data-samples={count} data-vertices={vertices.length}>
      <path className="trace-grid" d="M4 6H296 M4 39H296 M4 72H296 M77 6V72 M150 6V72 M223 6V72" />
      {gaps.length > 0 && <path className="trace-gaps"
        d={gaps.map((t) => "M" + x(t) + " 2V76").join(" ")} />}
      <path className="trace-line" d={path} strokeLinecap="round" strokeLinejoin="round" />
      <circle cx={x(last.x)} cy={y(last.y)} r="3" fill="currentColor" />
      {cursor && <g className="trace-cursor">
        <path d={"M" + x(cursor.x) + " 0V78"} />
        <circle cx={x(cursor.x)} cy={y(cursor.y)} r="4" />
      </g>}
    </svg>
  );
}

export const Trace = memo(function Trace({ channel, shared, durationUs, frozen }: {
  channel: Channel;
  shared: Axis | null;
  durationUs: number;
  frozen: boolean;
}) {
  const { latest, history } = channel;
  const [index, select] = useState<number | null>(null);
  const plot = useMemo(() => trace(history, shared, durationUs), [history, shared, durationUs]);
  if (!plot) return <p className="trace-empty">No samples in this window</p>;
  const { lo, hi, start, end, vertices, count } = plot;
  const cursor = frozen && index !== null && index >= plot.first && index < history.length
    ? plot.locate(index) : null;
  const span = interval(end - start);
  const limits = lo === hi ? fmt(lo) : fmt(lo) + " to " + fmt(hi);
  return (
    <figure className="instrument-trace">
      <SeriesPlot plot={plot} cursor={cursor} label={latest.channel +
        " trend by " + (shared ? "corrected" : "source") +
        " time, " + span + ", " + limits + " " + latest.unit} />
      <figcaption>
        <span>{end === start ? "One timestamp" : "−" + span + " to 0"}</span>
        <span>{limits} {latest.unit}</span>
      </figcaption>
      <div className="trace-count">
        {count === vertices.length
          ? count + (count === 1 ? " sample" : " samples")
          : vertices.length + " plotted from " + count + " samples"}
        {frozen && <button aria-expanded={!!cursor}
          onClick={() => select(cursor ? null : history.length - 1)}>
          {cursor ? "Close inspector" : "Inspect samples"}
        </button>}
      </div>
      {cursor && <div className="trace-inspector">
        <strong>#{cursor.point.seq} · {cursor.point.value} {cursor.point.unit}</strong>
        <div>Source {cursor.point.t_us} µs</div>
        <div>{cursor.point.utc_us === null ? "No UTC correction"
          : cursor.point.utc_us + " ± " + cursor.point.uncertainty_us + " µs UTC"}</div>
        {count > 1 && <>
          <input type="range" min={plot.first} max={history.length - 1} value={index!}
            aria-label={"Sample for " + latest.channel + " · " + latest.device}
            aria-valuetext={"#" + cursor.point.seq + ", " + cursor.point.value + " " + latest.unit}
            onChange={(event) => select(Number(event.target.value))} />
          <div className="dev-actions">
            <button onClick={() => select(plot.minIndex)}>Minimum</button>
            <button onClick={() => select(plot.maxIndex)}>Maximum</button>
            <button onClick={() => select(history.length - 1)}>Latest</button>
          </div>
        </>}
      </div>}
    </figure>
  );
});
