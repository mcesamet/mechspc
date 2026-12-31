"""Real workbench windows, simulated Google sign-in and Drive. No external requests."""

import json
import os
from pathlib import Path
import shutil
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import expect, sync_playwright

url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")
token = "test-drive-access-in-memory"
scope = "https://www.googleapis.com/auth/drive.file"
google = "https://accounts.google.com/gsi/client"
client = "123-test.apps.googleusercontent.com"
state = {"mode": "ok", "script": 0, "uploads": 0, "downloads": 0, "next": False}
failures = []


def signin(route):
    state["script"] += 1
    if state["mode"] == "block":
        return route.abort()
    # Test the contract at the edge of the Google library, not our project UI.
    response = {"access_token": token, "expires_in": 3600, "scope": scope}
    if state["mode"] == "deny":
        response = {"error": "access_denied"}
    if state["mode"] == "other":
        response["scope"] = "openid"
    if state["mode"] == "expired":
        response["expires_in"] = 2
    route.fulfill(content_type="application/javascript", body="""
      window.google = {accounts:{oauth2:{initTokenClient: config => {
        if (config.scope !== "%s" || config.client_id !== "%s" || config.include_granted_scopes !== false)
          throw Error("Wrong OAuth request");
        // Google's consent callback is asynchronous. A synchronous mock closes
        // the popup while the browser is still dispatching its click event.
        return {requestAccessToken: opts => setTimeout(() => opts.prompt === "select_account"
          ? config.callback(%s) : config.error_callback(), 100)};
      }}}};
    """ % (scope, client, json.dumps(response)))


def drive(route):
    req = route.request
    u = urlparse(req.url)
    params = parse_qs(u.query)
    headers = {"access-control-allow-origin": "*"}
    assert req.headers.get("authorization") == "Bearer " + token
    assert token not in req.url
    if state["mode"] == "unauthorized":
        return route.fulfill(status=401, headers=headers)
    if state["mode"] == "forbidden":
        return route.fulfill(status=403, headers=headers)
    if req.method == "POST":
        assert u.path == "/upload/drive/v3/files" and params["uploadType"] == ["multipart"]
        boundary = req.headers["content-type"].split("boundary=")[1]
        parts = req.post_data.split("--" + boundary)
        metadata = json.loads(parts[1].split("\r\n\r\n")[1])
        expected_name = "Synthetic event arithmetic" if state.get("calibration") else "Camera spacer"
        assert metadata == {"name": expected_name + ".mechspc", "mimeType": "application/json",
                            "appProperties": {"mechspc": "project"}}
        state["body"] = parts[2].split("\r\n\r\n")[1].removesuffix("\r\n")
        project = json.loads(state["body"])
        if state.get("calibration"):
            assert project["format"] == "mechspc.project/5"
            assert project["payload"]["calibration"] == state["calibration"]
            assert "SYNTHETIC TEST BYTES" not in state["body"]
        elif state.get("grid"):
            assert project["format"] == "mechspc.project/4"
            assert project["payload"]["grid"] == state["grid"]
            assert "<VTKFile" not in state["body"] and "housing.vtu" not in state["body"]
        elif state.get("probes"):
            assert project["format"] == "mechspc.project/3"
            assert project["payload"]["probes"]["source"] == state["probes"]
        else:
            assert project["format"] == "mechspc.project/2" and "probes" not in project["payload"]
        assert token not in state["body"] and client not in state["body"]
        state["uploads"] += 1
        return route.fulfill(json={"id": "File_123"}, headers=headers)
    assert req.method == "GET"
    if u.path == "/drive/v3/files":
        assert "appProperties" in params["q"][0] and "trashed = false" in params["q"][0]
        if "pageToken" in params:
            assert params["pageToken"] == ["abc/λ+"]
            state["next"] = True
            return route.fulfill(json={"files": []}, headers=headers)
        return route.fulfill(json={"files": [{"id": "File_123", "name": "Saved example.mechspc",
                                                "size": str(len(state["body"].encode())), "modifiedTime": "2026-12-20T00:00:00Z"}],
                                   "nextPageToken": "abc/λ+"}, headers=headers)
    assert u.path == "/drive/v3/files/File_123" and params == {"alt": ["media"]}
    state["downloads"] += 1
    body = state["body"]
    if state["mode"] == "corrupt":
        body = body.replace("Camera spacer", "Camera defect")
    return route.fulfill(body=body, content_type="application/json", headers=headers)


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    context = browser.new_context(viewport={"width": 390, "height": 840})
    context.route(google + "*", signin)
    context.route("https://www.googleapis.com/**", drive)

    def check_outbound(req):
        if req.url.startswith(url):
            if token in str(req.headers) + req.url + (req.post_data or ""):
                failures.append("Drive token sent to local service")
        elif not req.url.startswith((google, "https://www.googleapis.com/", "blob:", "data:")):
            failures.append("Unexpected request " + urlparse(req.url).netloc)

    context.on("request", check_outbound)
    page = context.new_page()
    page.set_default_timeout(10000)
    page.on("pageerror", lambda e: failures.append(str(e)))
    page.goto(url)
    expect(page.locator(".results")).to_contain_text("13.74")
    dialog = page.locator("dialog")
    status = dialog.get_by_role("status")
    alert = dialog.get_by_role("alert")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def sign(mode):
        state["mode"] = mode
        with page.expect_popup() as event:
            click("Connect Google Drive")
        popup = event.value
        if mode != "block":
            popup.get_by_role("button", name="Continue with Google").click(timeout=7500)
        if mode == "ok":
            expect(status).to_contain_text("Connected")
        else:
            expect(alert).to_contain_text("could not load" if mode == "block" else "not granted")

    click("Project files")
    dialog.locator(".drive summary").click()
    field = dialog.get_by_label("Google OAuth web client ID")
    field.fill("bad-id")
    click("Connect Google Drive")
    expect(alert).to_contain_text("web client ID")
    assert state["script"] == 0
    field.fill(client)
    for mode in ("block", "deny", "other", "expired", "ok"):
        sign(mode)
    click("Review upload")
    expect(dialog).to_contain_text("New Drive copy")
    assert state["uploads"] == 0
    click("Save new copy to Drive")
    expect(status).to_contain_text("Drive copy verified")
    assert state["uploads"] == state["downloads"] == 1
    assert dialog.get_by_text("View saved file in Drive").get_attribute("href").endswith("id=File_123")
    click("List Drive projects")
    click("More Drive projects")
    expect(dialog).to_contain_text("No projects on this page")
    assert state["next"]
    click("List Drive projects")
    dialog.locator(".drive-item").click()
    expect(dialog).to_contain_text("checksum verified")
    assert state["downloads"] == 2
    click("Cancel preview")
    state["mode"] = "corrupt"
    click("Review upload")
    click("Save new copy to Drive")
    expect(alert).to_contain_text("Save unconfirmed")
    expect(dialog.get_by_text("View saved file in Drive")).to_have_count(0)
    state["mode"] = "forbidden"
    click("List Drive projects")
    expect(alert).to_contain_text("Drive denied")
    state["mode"] = "unauthorized"
    click("List Drive projects")
    expect(alert).to_contain_text("expired")
    expect(field).to_be_visible()
    sign("ok")
    click("Disconnect")
    expect(field).to_be_visible()
    sign("ok")
    click("List Drive projects")
    dialog.locator(".drive-item").click()
    click("Apply to workspace")
    click("Project files")
    expect(dialog.get_by_text("Review upload")).to_have_count(0)
    assert token not in page.evaluate("JSON.stringify([sessionStorage,localStorage,document.cookie])")
    assert state["uploads"] == 2 and state["downloads"] == 4
    # A version 3 upload must disclose all probe locations before sending.
    dialog.get_by_title("Close").click()
    click("Instruments")
    panel = page.locator(".probe-study")
    panel.locator("summary").click()
    sample = Path(__file__).resolve().parents[1] / "docs/examples/openfoam/T"
    state["probes"] = sample.read_text()
    panel.get_by_label("OpenFOAM T file").set_input_files(sample)
    panel.get_by_label("Producer and version").fill("OpenCFD v2312")
    panel.get_by_label("Case region").fill("housing")
    panel.get_by_label("Simulation time unit").select_option("s")
    panel.get_by_label("Coordinate unit").select_option("m")
    panel.get_by_label("Temperature unit").select_option("K")
    click("Preview temperatures")
    click("Attach probes to project")
    click("Project files")
    dialog.locator(".drive summary").click()
    field.fill(client)
    sign("ok")
    click("Review upload")
    expect(dialog).to_contain_text("all probe coordinates and temperature histories")
    assert state["uploads"] == 2
    dialog.get_by_label("Include attached OpenFOAM source").uncheck()
    expect(dialog.get_by_text("Save new copy to Drive")).to_have_count(0)
    dialog.get_by_label("Include attached OpenFOAM source").check()
    click("Review upload")
    click("Save new copy to Drive")
    expect(status).to_contain_text("Drive copy verified")
    click("List Drive projects")
    dialog.locator(".drive-item").click()
    expect(dialog).to_contain_text("project and probe checksums verified")
    click("Apply to workspace")
    expect(panel).to_contain_text("OpenCFD v2312 · housing")
    assert state["uploads"] == 3 and state["downloads"] == 6
    # The v4 project can travel independently of the original mesh.
    linked = sample.parents[1] / "linked-fields.mechspc"
    state["grid"] = json.loads(linked.read_bytes())["payload"]["grid"]
    click("Project files")
    dialog.get_by_label("Open a project").set_input_files(linked)
    click("Apply to workspace")
    click("Project files")
    dialog.locator(".drive summary").click()
    field.fill(client)
    sign("ok")
    click("Review upload")
    expect(dialog).to_contain_text("The grid stays local")
    click("Save new copy to Drive")
    expect(status).to_contain_text("Drive copy verified")
    click("List Drive projects")
    dialog.locator(".drive-item").click()
    expect(dialog).to_contain_text("external grid needed")
    click("Apply to workspace")
    grid = page.locator(".field-study")
    expect(grid).to_contain_text("file needed")
    grid.get_by_label("VTK grid").set_input_files(sample.with_name("housing.vtu"))
    expect(grid).to_contain_text("Original grid matched")
    expect(grid).to_contain_text("304.35 K")
    assert state["uploads"] == 4 and state["downloads"] == 8
    calibrated = sample.parents[1] / "synthetic-event.mechspc"
    state["calibration"] = json.loads(calibrated.read_bytes())["payload"]["calibration"]
    click("Project files")
    dialog.get_by_label("Open a project").set_input_files(calibrated)
    click("Apply to workspace")
    panel = page.locator(".calibration")
    panel.locator("summary").first.click()
    panel.get_by_label("Original calibration document").set_input_files(calibrated.with_name("synthetic-document.txt"))
    expect(panel).to_contain_text("3 of 3 readings evaluated")
    click("Project files")
    dialog.locator(".drive summary").click()
    field.fill(client)
    sign("ok")
    click("Review upload")
    expect(dialog).to_contain_text("laboratory and traceability metadata")
    click("Save new copy to Drive")
    expect(status).to_contain_text("Drive copy verified")
    click("List Drive projects")
    dialog.locator(".drive-item").click()
    expect(dialog).to_contain_text("Version 5")
    click("Apply to workspace")
    panel.locator("summary").first.click()
    expect(panel).to_contain_text("unverified-document")
    assert state["uploads"] == 5 and state["downloads"] == 10
    assert not failures, failures
    browser.close()
    print("Drive permission, pop-up, read-back, re-import, paging, denial, expiry and disconnect passed")
