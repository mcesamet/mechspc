// Keep the external file out of the project. No path, URL or automatic lookup.
export const gridLimit = 8_000_000;
export type Association = "CellData" | "PointData";
export type GridReference = {
  format: "vtk.vtu/1";
  sha256: string;
  bytes: number;
  producer: string;
  region: string;
  lengthUnit: "m" | "mm" | "cm";
  time: number | null;
  timeUnit: "s" | "ms" | null;
  association: Association;
  name: string;
  unit: string;
};

const label = (v: unknown) => typeof v === "string" && v.trim() === v && v.length > 0 &&
  v.length <= 80 && !/[\x00-\x1f\x7f]/.test(v);

// Names also appear in generated XML, so use a deliberately small alphabet.
export function fieldName(name: unknown): name is string {
  return label(name) && typeof name === "string" && /^[\w .:()+/-]+$/.test(name);
}

export function checkGridReference(g: GridReference) {
  if (!g || Object.keys(g).length !== 11 || g.format !== "vtk.vtu/1" ||
      typeof g.sha256 !== "string" || !/^[a-f0-9]{64}$/.test(g.sha256) ||
      !Number.isSafeInteger(g.bytes) || g.bytes < 1 || g.bytes > gridLimit ||
      !label(g.producer) || !label(g.region) || !label(g.unit) || !fieldName(g.name) ||
      (g.lengthUnit !== "m" && g.lengthUnit !== "mm" && g.lengthUnit !== "cm") ||
      (g.association !== "CellData" && g.association !== "PointData") ||
      (g.time === null ? g.timeUnit !== null :
        !Number.isFinite(g.time) || Math.abs(g.time) > 1e12 || (g.timeUnit !== "s" && g.timeUnit !== "ms")))
    throw Error("Invalid VTK reference. Check the file digest, field, region and units.");
  return g;
}
