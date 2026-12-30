// A single scalar probes file is data. Never read a case directory, follow
// references, evaluate dictionaries or treat simulation time as hardware UTC.
export const maxProbeBytes = 2_000_000;
const maxRows = 5000, maxProbes = 64, maxSegments = 64;
const encoder = new TextEncoder();

export type Probe = { id: number; xyz: number[]; missing: boolean };
type Row = { time: number; values: (number | null)[] };
export type ProbeTable = {
  probes: Probe[];
  segments: Row[][];
  count: number;
  missingValues: number;
};
export type ProbeStudy = {
  field: "T";
  producer: string;
  region: string;
  timeUnit: "s" | "ms";
  lengthUnit: "m" | "mm";
  unit: "K" | "°C";
  probe: number;
  segment: number;
  source: string;
  sha256: string;
};

function number(token: string, line: number) {
  if (token.length <= 64 && /^[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?$/.test(token)) {
    const value = Number(token);
    if (Number.isFinite(value) && (value !== 0 || !/[1-9]/.test(token.split(/[Ee]/)[0])))
      return value;
  }
  throw Error("Expected a finite scalar on line " + line);
}

function id(token: string, line: number) {
  if (!/^(?:0|[1-9]\d?)$/.test(token) || Number(token) >= maxProbes)
    throw Error("Invalid probe identifier on line " + line);
  return Number(token);
}

export function parseProbes(text: string): ProbeTable {
  if (typeof text !== "string" || text.length > maxProbeBytes ||
      encoder.encode(text).length > maxProbeBytes)
    throw Error("Expected a temperature probe file up to 2 MB");
  const probes: Probe[] = [];
  const segments: Row[][] = [[]];
  let columns: number[] | undefined;
  let count = 0, missingValues = 0;
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/);
  if (lines.length > 2 * maxRows + maxProbes + 2) throw Error("Too many lines in probe file");
  for (let i = 0; i < lines.length; i++) {
    const line = i + 1;
    if (lines[i].length > 8192 || /[^\x20-\x7e\t]/.test(lines[i]))
      throw Error("Invalid probe text on line " + line);
    const s = lines[i].trim();
    if (!s) continue;
    if (s.startsWith("#")) {
      if (columns) throw Error("Unexpected header on line " + line + ". Open each export separately.");
      const header = /^#\s*Probe\s+(\d+)\s+\(([^()]*)\)(?:\s+(#\s*Not Found))?$/.exec(s);
      if (header) {
        const index = id(header[1], line);
        const xyz = header[2].trim().split(/\s+/);
        if (index !== probes.length || xyz.length !== 3)
          throw Error("Expected consecutive probe IDs and three coordinates on line " + line);
        const position = xyz.map((token) => number(token, line));
        if (position.some((n) => Math.abs(n) > 1e30)) throw Error("Invalid probe coordinates");
        probes.push({ id: index, xyz: position, missing: !!header[3] });
        continue;
      }
      const heading = /^#\s*Time\s+(.+)$/.exec(s);
      if (!heading || !probes.length) throw Error("Expected # Probe and # Time headers");
      columns = heading[1].split(/\s+/).map((token) => id(token, line));
      const present = new Set(columns);
      if (present.size !== columns.length || columns.some((n) => !probes[n]) ||
          probes.some((p) => !p.missing && !present.has(p.id)))
        throw Error("Missing, duplicate or undeclared probe column");
      continue;
    }
    if (!columns) throw Error("Missing # Time header before data");
    const tokens = s.split(/\s+/);
    if (tokens.length !== columns.length + 1) throw Error("Wrong number of scalar columns on line " + line);
    if (++count > maxRows) throw Error("More than 5,000 probe times");
    const time = number(tokens[0], line);
    if (Math.abs(time) > 1e12) throw Error("Simulation time outside the supported range");
    let segment = segments.at(-1)!;
    if (segment.length && time <= segment.at(-1)!.time) {
      if (segments.length >= maxSegments) throw Error("Too many repeated or restarted times");
      segment = [];
      segments.push(segment);
    }
    const values: Row["values"] = Array(probes.length).fill(null);
    for (let j = 0; j < columns.length; j++) {
      const column = columns[j];
      const v = number(tokens[j + 1], line);
      // OpenCFD can either omit a missing probe or emit the negative
      // out-of-bounds sentinel. Its column index is the header ID.
      if (v === -1e300 || v === -1e37) {
        if (!probes[column].missing) missingValues++;
        continue;
      }
      if (probes[column].missing || v < -273.15 || v > 1e30)
        throw Error("Invalid or unavailable temperature on line " + line);
      values[column] = v;
    }
    segment.push({ time, values });
  }
  if (!count || !probes.some((p) => !p.missing) ||
      segments.every((rows) => rows.every((row) => row.values.every((v) => v === null))))
    throw Error("No usable temperature readings");
  return { probes, segments, count, missingValues };
}

export function series(table: ProbeTable, probe: number, segment: number) {
  if (!Number.isInteger(probe) || !Number.isInteger(segment) ||
    !table.probes[probe] || table.probes[probe].missing || !table.segments[segment])
    throw Error("Choose an available probe and time segment");
  let gap = 0;
  return table.segments[segment].flatMap(({ time, values }, seq) => {
    const value = values[probe];
    if (value === null) {
      gap++;
      return [];
    }
    const sample = { time, seq, value, gap };
    gap = 0;
    return [sample];
  });
}

const label = (v: string) => typeof v === "string" && v.length > 0 && v.length <= 80 &&
  v.trim() === v && !/[\x00-\x1f\x7f]/.test(v);

export function checkStudy(study: ProbeStudy) {
  if (!study || Object.keys(study).length !== 10 || study.field !== "T" ||
      !label(study.producer) || !label(study.region) ||
      (study.timeUnit !== "s" && study.timeUnit !== "ms") ||
      (study.lengthUnit !== "m" && study.lengthUnit !== "mm") ||
      (study.unit !== "K" && study.unit !== "°C") ||
      typeof study.sha256 !== "string" || !/^[a-f0-9]{64}$/.test(study.sha256))
    throw Error("Check the temperature field, producer, region and units");
  const table = parseProbes(study.source);
  if (study.unit === "K" && table.segments.some((rows) =>
      rows.some((row) => row.values.some((v) => v !== null && v < 0))))
    throw Error("A temperature is below absolute zero in kelvin");
  if (!series(table, study.probe, study.segment).length)
    throw Error("No readings for that selection");
  return table;
}
