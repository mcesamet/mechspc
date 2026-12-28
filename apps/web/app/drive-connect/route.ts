// Keep the provider script out of the workbench document and away from its forms.
// The popup sends one result over a fresh, origin-scoped, unguessable channel.
export function GET(request: Request) {
  const configured = process.env.GOOGLE_DRIVE_CLIENT_ID ?? "";
  const pattern = /^[A-Za-z0-9_-]{1,200}\.apps\.googleusercontent\.com$/;
  if (new URL(request.url).searchParams.has("config")) {
    return Response.json({ clientId: pattern.test(configured) ? configured : "" },
      { headers: { "Cache-Control": "no-store" } });
  }
  const nonce = crypto.randomUUID().replaceAll("-", "");
  return new Response(`<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Connect Google Drive · MECHSPC</title>
<style nonce="${nonce}">
body{font:16px/1.6 system-ui,sans-serif;color:#112a3f;background:#f5f8fb;margin:8%}
main{max-width:460px;margin:auto}strong{letter-spacing:.1em;color:#087769}h1{font-size:24px}
button{border:0;border-radius:8px;color:white;background:#1757a8;padding:12px 20px;font:inherit;cursor:pointer}
button:disabled{opacity:.55}p{overflow-wrap:anywhere}
</style></head>
<body><main><strong>MECHSPC</strong>
<h1>Connect Google Drive</h1>
<p>Select the account for this session. MECHSPC requests access to files it creates or you explicitly open with it. You choose which project to upload after connecting.</p>
<button disabled>Continue with Google</button>
<p role="status">Loading Google Identity Services…</p></main>
<script nonce="${nonce}">
window.opener = null;
const params = new URLSearchParams(location.hash.slice(1));
history.replaceState(null, "", location.pathname);
const id = params.get("client"), channel = params.get("channel");
const statusText = document.querySelector("[role=status]"), button = document.querySelector("button");
if (!${pattern}.test(id) || !/^[a-f0-9-]{36}$/.test(channel)) {
  statusText.textContent = "Start from Project files in the workbench.";
} else {
  const result = new BroadcastChannel(channel);
  function finish(data) {
    result.postMessage(data);
    result.close();
    statusText.textContent = "Return to the workbench. You may close this window.";
    window.close();
  }
  const script = document.createElement("script");
  script.src = "https://accounts.google.com/gsi/client";
  script.onerror = () => finish({error:"load"});
  script.onload = () => {
    try {
      const scope = "https://www.googleapis.com/auth/drive.file";
      const client = google.accounts.oauth2.initTokenClient({
        client_id: id, scope, include_granted_scopes: false,
        callback: data => {
          if (data.error || !data.access_token || !(data.scope || "").split(" ").includes(scope)) {
            finish({error:"denied"});
            return;
          }
          finish({token:data.access_token, seconds:Number(data.expires_in)});
        },
        error_callback: () => finish({error:"cancelled"})
      });
      button.disabled = false;
      statusText.textContent = "Check the app name in Google's consent screen before granting access.";
      button.onclick = () => {
        button.disabled = true;
        statusText.textContent = "Waiting for the selected account…";
        try { client.requestAccessToken({prompt:"select_account"}); }
        catch { finish({error:"cancelled"}); }
      };
    } catch { finish({error:"load"}); }
  };
  document.head.appendChild(script);
}
</script></body></html>`, { headers: {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Opener-Policy": "same-origin-allow-popups",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; " +
      "script-src 'nonce-" + nonce + "' https://accounts.google.com/gsi/client; " +
      "style-src 'nonce-" + nonce + "' https://accounts.google.com/gsi/style; " +
      "connect-src https://accounts.google.com/gsi/; frame-src https://accounts.google.com/gsi/;",
  } });
}
