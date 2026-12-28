"""Isolated test stack only. Record and withdraw a synthetic arithmetic review."""

import os
from pathlib import Path
import shutil
from playwright.sync_api import expect, sync_playwright

sample = Path(__file__).resolve().parents[2] / "docs/examples/clock-study.json"
port = int(os.getenv("MECHSPC_TEST_PORT", "3000"))
token = os.environ["MECHSPC_TEST_TOKEN"]

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    page = browser.new_page(viewport=dict(width=390, height=844))
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{port}")
    expect(page.locator(".results")).to_contain_text("13.74")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Instruments")
    page.get_by_label("Replay capture").set_input_files(sample)
    click("Check timing with Lean")
    review = page.locator(".calculation-review")
    expect(review).to_contain_text("Arithmetic review · Pending")
    secret = review.get_by_label("Reviewer token")

    def decide(label, reason):
        review.get_by_label("Review reason").fill(reason)
        secret.fill(token)
        click(label)
        expect(secret).to_have_value("")

    decide("Approve checked arithmetic", "Synthetic review exercise")
    expect(review).to_contain_text("Approved by TestReviewer")
    click("Refresh review")
    expect(review).to_contain_text("Arithmetic review · Approved")
    expect(review).not_to_contain_text("TestReviewer")
    secret.fill(token)
    click("View reviewer notes")
    expect(review).to_contain_text("Synthetic review exercise")
    expect(secret).to_have_value("")
    decide("Withdraw approval", "End of synthetic exercise")
    expect(review).to_contain_text("Withdrawn by TestReviewer")
    page.get_by_label("Alignment tolerance").select_option("100")
    click("Check timing with Lean")
    expect(review).to_contain_text("Approval requires")
    expect(review.get_by_text("Approve checked arithmetic")).to_have_count(0)
    assert token not in page.evaluate("JSON.stringify([localStorage, sessionStorage, document.cookie])")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors, errors
    browser.close()
    print("Synthetic review, private notes, withdrawal and out-of-tolerance gate passed")
