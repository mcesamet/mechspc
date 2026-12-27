"""Mission study, shared revisions, recovery and stale results at mobile width."""

import json
import os
from pathlib import Path
import shutil
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=shutil.which("chromium"), args=["--disable-webgl"]
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    expect(page.locator(".results")).to_contain_text("13.74")
    page.get_by_role("button", name="Radio & power").click()
    pane = page.locator(".mission")
    result = pane.locator(".mission-results")
    pane.locator("summary").first.click()

    def click(name):
        pane.get_by_role("button", name=name, exact=True).click()

    def inconsistent(route):
        response = route.fetch()
        data = response.json()
        data["result"]["link"]["bus_w"] += 1
        route.fulfill(response=response, json=data)

    page.route("**/api/missions/preview", inconsistent)
    click("Preview mission")
    expect(pane.get_by_role("status")).to_contain_text("calculations disagree")
    expect(result).to_have_count(0)
    page.unroute("**/api/missions/preview")
    click("Preview mission")
    expect(result).to_contain_text("Exposure evidence missing")
    page.get_by_label("Slant range", exact=True).fill("1210")
    expect(result).to_have_count(0)
    pane.get_by_label("Open mission JSON").set_input_files(
        Path(__file__).resolve().parents[1] / "docs/examples/mission.json"
    )
    expect(result).to_contain_text("Transmission exceeds ideal overhead pass")
    click("Replace workbench and link")
    expect(page.get_by_label("Slant range", exact=True)).to_have_value("1200")
    name = "Recovery " + uuid4().hex[:8]
    pane.get_by_label("Mission name").fill(name)
    click("Preview mission")
    expect(result).to_contain_text("5.3251")
    expect(result).not_to_contain_text("Exposure evidence missing")
    with page.expect_download() as event:
        click("Export mission")
    data = json.loads(event.value.path().read_text())
    assert data["mission"]["name"] == name
    assert data["result"]["payload"]["bench"]["status"] == "compared"
    click("Save shared mission")
    expect(pane).to_contain_text("Mission saved")
    pane.get_by_label("Orbit altitude").fill("1000")
    expect(result).to_have_count(0)
    click("List mission revisions")
    pane.get_by_role("button", name=name).click()
    expect(result).to_contain_text("5.3251")
    expect(result).not_to_contain_text("Inputs differ")
    click("Replace workbench and link")
    expect(pane.get_by_label("Orbit altitude")).to_have_value("550")
    pane.get_by_label("Load schedule").fill("[]")
    click("Preview mission")
    expect(pane.get_by_role("status")).to_contain_text("schedule")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert not errors, errors
    browser.close()
    print("Mobile mission import, shared revision recovery and stale results passed")
