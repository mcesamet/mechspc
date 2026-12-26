import { Design, Row } from "./design";
export type Context = { design: Design; apply: (d: Design) => void };
type AuditRow = Row & { margins: (number | null)[]; dominated_by: number[] };
export type Audit = {
  design: Design;
  result: { solver: string; rows: AuditRow[] };
};
export function fmt(v: number | null) {
  if (v == null) return "—";
  return Number(v.toPrecision(5)).toString();
}
export async function post<T>(
  path: string,
  data: unknown,
  signal?: AbortSignal,
  token?: string,
): Promise<T> {
  const response = await fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}) },
    body: JSON.stringify(data),
    signal,
  });
  if (!response.ok) {
    const problem = (await response.json().catch(() => null))?.detail;
    if (typeof problem === "string") throw Error(problem);
    const detail = problem?.[0];
    throw Error(
      detail
        ? detail.loc.slice(1).join(".") +
            " " +
            detail.msg.replace("Value error, ", "")
        : "Service unavailable (" + response.status + ")",
    );
  }
  return response.json();
}
export function file(name: string, text: string, type: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
