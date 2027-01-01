// Local, single-header solver tables. No inferred clocks or SI conversions from names alone.
export const maxHistoryBytes = 2_000_000;
const axes = ["Inner_Iter", "Outer_Iter", "Time_Iter", "Iteration", "Time [s]", "Time (s)", "Time [ms]"];
const quantities = ["rms[T]", "rms[P]", "rms[Rho]", "Temperature [K]", "Temperature [degC]", "T (K)", "T (degC)"];
const decimal = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/;
const encoder = new TextEncoder();

function cells(line: string) {
  // Accept padded SU2 fields and doubly quoted embedded quotes, never multiline records.
  const values: string[] = [];
  let i = 0;
  while (i <= line.length) {
    if (values.length === 64) throw Error("Too many history columns");
    while (line[i] === " " || line[i] === "\t") i++;
    let value = "";
    if (line[i] === '"') {
      i++;
      for (;;) {
        if (i >= line.length) throw Error("Unclosed CSV quote");
        const c = line[i++];
        if (c !== '"') value += c;
        else if (line[i] === '"') { value += c; i++; }
        else break;
      }
      while (line[i] === " " || line[i] === "\t") i++;
      if (i < line.length && line[i] !== ",") throw Error("Unexpected text after a CSV quote");
    } else {
      while (i < line.length && line[i] !== ",") {
        if (line[i] === '"') throw Error("Unexpected quote in field");
        value += line[i++];
      }
    }
    values.push(value.trim());
    i++;
  }
  return values;
}

function scalar(text: string, row: number) {
  const n = Number(text);
  if (text.length > 64 || !decimal.test(text) || !Number.isFinite(n) || Math.abs(n) > 1e30 ||
      (n === 0 && /[1-9]/.test(text.split(/[eE]/)[0]))) throw Error("Invalid number at row " + row);
  return n;
}

export function parseHistory(text: string) {
  if (text.length > maxHistoryBytes || encoder.encode(text).length > maxHistoryBytes)
    throw Error("History exceeds 2 MB");
  const lines = text.replace(/^\uFEFF/, "").replace(/\r\n/g, "\n").replace(/\n$/, "").split("\n", 10002);
  if (lines.length < 3 || lines.length > 10001 ||
      lines.some(l => !l || l.length > 8192 || /[\p{Cc}\p{Cf}]/u.test(l.replaceAll("\t", ""))))
    throw Error("Expected a header and 2–10,000 complete rows");
  const names = cells(lines[0]);
  if (new Set(names).size !== names.length || names.some(n => !n || n.length > 80))
    throw Error("Duplicate or invalid header");
  const horizontal = axes.filter(k => names.includes(k)), vertical = quantities.filter(k => names.includes(k));
  if (!horizontal.length || !vertical.length) throw Error("No supported axis and quantity pair. Check column names and units.");
  if ((lines.length - 1) * names.length > 200000) throw Error("More than 200,000 data fields");
  const data = lines.slice(1).map((line, i) => {
    const row = cells(line);
    if (row.length !== names.length) throw Error("Invalid column count at row " + (i + 2));
    return row;
  });
  return { names, horizontal, vertical, data };
}

export type HistoryTable = ReturnType<typeof parseHistory>;

export function mapHistory(table: HistoryTable, axis: string, quantity: string) {
  if (!table.horizontal.includes(axis) || !table.vertical.includes(quantity)) throw Error("Unknown history mapping");
  const ix = table.names.indexOf(axis), iy = table.names.indexOf(quantity);
  const time = axis.startsWith("Time "), ms = axis === "Time [ms]";
  const residual = quantity.startsWith("rms["), celsius = quantity.includes("degC");
  const sourceUnit = residual ? "solver scale" : celsius ? "°C" : "K";
  let missing = 0;
  const rows = table.data.map((cells, i) => {
    const line = i + 2;
    const rawAxis = scalar(cells[ix], line);
    if (!time && (!Number.isSafeInteger(rawAxis) || rawAxis < 0)) throw Error("Expected a nonnegative iteration index");
    const position = ms ? rawAxis / 1000 : rawAxis;
    if (rawAxis && !position) throw Error("Time below supported resolution");
    const raw = cells[iy] === "" ? null : scalar(cells[iy], line);
    const value = raw === null ? null : celsius ? raw + 273.15 : raw;
    if (value === null) missing++;
    else if (!residual && value < 0) throw Error("Temperature below absolute zero at row " + line);
    return { line, rawAxis, position, raw, value };
  });
  if (rows.some((r, i) => i && r.position <= rows[i-1].position))
    throw Error("Axis repeats or reverses. Select a different axis or export one monotone segment.");
  if (missing === rows.length) throw Error("No readings for this column");
  return { format: "mechspc.solver-history/1", axis, axisUnit: time ? "s" : "iteration",
    quantity, sourceUnit, unit: residual ? sourceUnit : "K", missing,
    omitted: table.names.filter(n => n !== axis && n !== quantity), rows };
}
