import type { Point } from "./acquisition";

export type Axis = { start: number; end: number };
const columns = 96;
export const vertexLimit = 4 * columns;

export function timeWindow(axis: Axis, durationUs: number): Axis {
  const { start, end } = axis;
  return { start: durationUs ? Math.max(start, end - durationUs) : start, end };
}

// Source clocks are monotone within one channel. A shared UTC axis is only
// supplied when all the histories have compatible clock evidence.
export function trace(history: Point[], shared: Axis | null, durationUs: number) {
  const { start, end } = timeWindow(
    shared ?? { start: history[0].t_us, end: history.at(-1)!.t_us },
    durationUs,
  );
  const time = (p: Point) => shared ? p.utc_us! : p.t_us;
  return reduceSeries(history, time, { start, end });
}

// Keep the horizontal unit with the caller. Simulation series have their
// own time origins and must never acquire synthetic capture or UTC metadata.
export function reduceSeries<T extends { seq: number; value: number; gap: number }>(
  history: T[], time: (p: T) => number, { start, end }: Axis,
) {
  const position = (p: T) => start === end ? 0.5 : (time(p) - start) / (end - start);
  const first = history.findIndex((p) => time(p) >= start);
  if (first === -1) return null;
  const count = history.length - first;
  const selected: number[] = [];
  const gaps: number[] = [];
  let minIndex = first, maxIndex = first;
  let column = -1, lastGap = -1, from = first, low = first, high = first;

  // Keep the first, minimum, maximum and last sample of each time bin
  // in acquisition order. Never average a short excursion out of the plot.
  function flush(last: number) {
    selected.push(from);
    const a = Math.min(low, high), b = Math.max(low, high);
    if (a > from && a < last) selected.push(a);
    if (b !== a && b > from && b < last) selected.push(b);
    if (last > from) selected.push(last);
  }
  for (let i = first; i < history.length; i++) {
    const p = history[i];
    if (p.value < history[minIndex].value) minIndex = i;
    if (p.value > history[maxIndex].value) maxIndex = i;
    const bin = Math.min(columns - 1, Math.floor(position(p) * columns));
    if (p.gap && bin !== lastGap) {
      gaps.push(position(p));
      lastGap = bin;
    }
    if (count <= vertexLimit) {
      selected.push(i);
    } else if (bin !== column) {
      if (column !== -1) flush(i - 1);
      column = bin;
      from = low = high = i;
    } else {
      if (p.value < history[low].value) low = i;
      if (p.value > history[high].value) high = i;
    }
  }
  if (count > vertexLimit) flush(history.length - 1);

  const lo = history[minIndex].value, hi = history[maxIndex].value;
  function locate(i: number) {
    const point = history[i];
    return {
      point,
      x: position(point),
      y: hi === lo ? 0.5 : (hi - point.value) / (hi - lo),
    };
  }
  const vertices = selected.map((i, n) => {
    const prev = selected[n - 1];
    // Sequence numbers increase strictly. A larger step than the number
    // of accepted samples means a gap, even when its marker was reduced.
    const move = n === 0 || history[i].seq - history[prev].seq > i - prev;
    return { ...locate(i), move };
  });
  return { start, end, lo, hi, count, gaps, vertices, first, minIndex, maxIndex, locate };
}
