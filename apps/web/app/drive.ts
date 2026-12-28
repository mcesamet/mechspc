// Only Drive endpoints receive the ephemeral access token. No server relay.
export type Grant = { token: string; expires: number };
export type DriveFile = { id: string; name: string; modifiedTime: string; size: string };
export type Listing = { files: DriveFile[]; nextPageToken?: string };
const api = "https://www.googleapis.com";
const resources = "/drive/v3/files";
const fileId = /^[A-Za-z0-9_-]{1,256}$/;

export class ExpiredGrant extends Error {
  constructor() { super("Google Drive access expired. Reconnect to continue."); }
}

export function connect(client: string, signal: AbortSignal): Promise<Grant> {
  if (!/^[A-Za-z0-9_-]{1,200}\.apps\.googleusercontent\.com$/.test(client))
    throw Error("Enter a Google OAuth web client ID.");
  if (!isSecureContext || typeof BroadcastChannel === "undefined")
    throw Error("Use a recent browser over HTTPS or localhost.");
  const channel = crypto.randomUUID();
  const query = new URLSearchParams({ channel, client });
  const popup = window.open("/drive-connect#" + query, "_blank", "popup,width=510,height=530");
  if (!popup) throw Error("Allow pop-ups for this workbench, then reconnect.");
  return new Promise((resolve, reject) => {
    const result = new BroadcastChannel(channel);
    const timeout = setTimeout(() => cancel(), 180000);
    const poll = setInterval(() => { if (popup.closed) cancel(); }, 1000);
    function clear() {
      clearTimeout(timeout);
      clearInterval(poll);
      signal.removeEventListener("abort", cancel);
      result.close();
      popup?.close();
    }
    function cancel() { clear(); reject(Error("Drive sign-in closed or timed out.")); }
    signal.addEventListener("abort", cancel, { once: true });
    result.onmessage = ({data}) => {
      clear();
      if (data?.error === "load") return reject(Error("Google sign-in could not load. Check network access."));
      if (typeof data?.token !== "string" || !data.token || !Number.isFinite(data.seconds) || data.seconds <= 30)
        return reject(Error("Google Drive access was not granted."));
      resolve({ token: data.token, expires: Date.now() + (Math.min(data.seconds, 3600) - 30) * 1000 });
    };
  });
}

async function drive(grant: Grant, path: string, signal: AbortSignal, init: RequestInit = {}) {
  if (Date.now() >= grant.expires) throw new ExpiredGrant();
  const response = await fetch(api + path, {
    ...init,
    headers: { ...init.headers, Authorization: "Bearer " + grant.token },
    credentials: "omit", cache: "no-store", redirect: "error", referrerPolicy: "no-referrer",
    signal: AbortSignal.any([signal, AbortSignal.timeout(45000)]),
  });
  if (response.status === 401) throw new ExpiredGrant();
  if (!response.ok) {
    if (response.status === 403) throw Error("Drive denied this request. Check permission, storage and API setup.");
    throw Error("Google Drive returned HTTP " + response.status);
  }
  return response;
}

export async function listProjects(grant: Grant, signal: AbortSignal, pageToken?: string): Promise<Listing> {
  const params = new URLSearchParams({
    q: "trashed = false and appProperties has { key='mechspc' and value='project' }",
    fields: "nextPageToken,files(id,name,modifiedTime,size)",
    pageSize: "20", spaces: "drive", orderBy: "modifiedTime desc",
  });
  if (pageToken) params.set("pageToken", pageToken);
  const result: Listing = await (await drive(grant, resources + "?" + params, signal)).json();
  if (!Array.isArray(result.files) || result.files.some(f =>
    typeof f?.id !== "string" || !fileId.test(f.id) || typeof f.name !== "string" || typeof f.modifiedTime !== "string"))
    throw Error("Invalid Drive listing");
  return result;
}

export async function downloadProject(grant: Grant, id: string, limit: number, signal: AbortSignal) {
  if (typeof id !== "string" || !fileId.test(id)) throw Error("Invalid Drive file ID");
  const response = await drive(grant, resources + "/" + id + "?alt=media", signal);
  if (!response.body || Number(response.headers.get("Content-Length")) > limit)
    throw Error("Empty or oversized Drive project");
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true});
  let bytes = 0, text = "";
  try {
    for (;;) {
      const {value, done} = await reader.read();
      if (done) return text + decoder.decode();
      bytes += value.byteLength;
      if (bytes > limit) throw Error("Project exceeds 8 MB");
      text += decoder.decode(value, { stream: true });
    }
  } finally { await reader.cancel(); }
}

export async function uploadProject(grant: Grant, name: string, text: string, signal: AbortSignal) {
  const metadata = JSON.stringify({ name, mimeType: "application/json", appProperties: { mechspc: "project" } });
  const size = new TextEncoder().encode(text).byteLength;
  const path = "/upload" + resources + "?fields=id&uploadType=";
  let reply: Response;
  if (size <= 5_000_000) {
    const boundary = "mechspc-" + crypto.randomUUID();
    const body = ["--" + boundary, "Content-Type: application/json; charset=UTF-8", "", metadata,
      "--" + boundary, "Content-Type: application/json", "", text, "--" + boundary + "--", ""].join("\r\n");
    reply = await drive(grant, path + "multipart", signal, {
      method: "POST", headers: { "Content-Type": "multipart/related; boundary=" + boundary }, body,
    });
  } else {
    const session = await drive(grant, path + "resumable", signal, {
      method: "POST", body: metadata,
      headers: { "Content-Type": "application/json", "X-Upload-Content-Type": "application/json",
        "X-Upload-Content-Length": String(size) },
    });
    const url = new URL(session.headers.get("Location") || "about:blank");
    if (url.origin !== api || url.pathname !== "/upload" + resources || !url.searchParams.get("upload_id"))
      throw Error("Invalid Drive upload destination");
    reply = await drive(grant, url.pathname + url.search, signal, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: text,
    });
  }
  const { id } = await reply.json();
  if (typeof id !== "string" || !fileId.test(id)) throw Error("Missing Drive file ID");
  if (await downloadProject(grant, id, size, signal) !== text)
    throw Error("Drive copy differs from the original");
  return id;
}
