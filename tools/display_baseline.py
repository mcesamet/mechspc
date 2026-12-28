"""Measure a local workbench's synthetic serial stream through to the DOM.

Requires Playwright and Chromium. No hardware, uploaded files or account access.
The browser is an isolated test context. No data leaves the local workbench.
"""
import argparse
import json
import math
import shutil

from playwright.sync_api import expect, sync_playwright


# The source emits newline-delimited readings on an ideal timeline. Real delays
# are measured separately, using one monotonic browser clock for both endpoints.
SOURCE = r"""
({rates, limit, delay}) => {
  const sent = [], frames = [], raw = [];
  let timer, finished = false;
  window.stats = { sent, frames, raw };
  const summary = () => document.querySelector(".instrument-summary > p");
  new MutationObserver(() => {
    const count = parseInt(summary()?.textContent || "0", 10);
    if (!count || count === frames.at(-1)?.count) return;
    const at = performance.now();
    const values = [...document.querySelectorAll(".instrument-value")].map(
      el => parseInt(el.textContent, 10)
    );
    frames.push({count, at, values});
  }).observe(document.querySelector(".instruments"), {
    characterData:true, childList:true, subtree:true
  });
  const encoder = new TextEncoder();
  function close() { finished = true; clearTimeout(timer); }
  function start(stream) {
    const epoch = performance.now() + delay;
    const next = rates.map(() => 0);
    const sequence = rates.map(() => 0);
    function emit() {
      if (finished) return;
      const tick = Math.min(...next);
      const now = performance.now();
      if (now < epoch + tick) {
        timer = setTimeout(emit, Math.max(1,epoch + tick - now));
        return;
      }
      let block = "";
      const prior = raw.length;
      for (let c = 0; c < rates.length && raw.length < limit; c++) {
        if (next[c] !== tick) continue;
        const seq = sequence[c]++;
        const line = JSON.stringify({
          v:1, device:"Synthetic", channel:"C" + c, unit:"count", seq,
          t_us: 1800000000000000 + tick*1000, clock:"synthetic",
          offset_us:0, uncertainty_us:10, value:seq
        });
        raw.push(line);
        block += line + "\n";
        next[c] += 1000/rates[c];
      }
      const bytes = encoder.encode(block);
      const at = performance.now();
      for (let i = prior; i < raw.length; i++) sent.push(at);
      stream.enqueue(bytes);
      if (raw.length < limit) timer = setTimeout(emit, Math.max(1,epoch + Math.min(...next) - performance.now()));
    }
    timer = setTimeout(emit, Math.max(1,delay));
  }
  Object.defineProperty(navigator, "serial", {value:{
    requestPort: async () => ({
      open: async () => {}, close:async () => close(),
      readable: new ReadableStream({start, cancel:close})
    })
  }});
}
"""


def distribution(samples):
    ordered = sorted(samples)
    if not ordered or ordered[0] < 0 or not all(map(math.isfinite, ordered)):
        raise ValueError("Invalid monotonic interval")
    return {label: round(ordered[math.ceil(p * len(ordered)) - 1], 2)
            for label, p in (("p50", .5), ("p95", .95), ("p99", .99), ("max", 1))}


def measure(browser, url, rates, packets, delay):
    page = browser.new_page(viewport={"width": 1360, "height": 940})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        expect(page.locator(".results")).to_contain_text("13.74", timeout=20000)
        page.get_by_role("button", name="Instruments", exact=True).click()
        page.evaluate(SOURCE, {"rates": rates, "limit": packets, "delay": delay})
        page.get_by_role("button", name="Connect serial").click()
        count = min(packets, 5000)
        page.wait_for_function("n => window.stats.frames.at(-1)?.count === n", arg=count,
                               timeout=int(1000 * packets / sum(rates)) + 25000)
        if packets > count:
            expect(page.locator(".instruments [role=status]")).to_have_text("Capture full · stopped")
        else:
            page.get_by_role("button", name="Stop", exact=True).click()
        expect(page.locator(".instrument-summary")).to_contain_text(
            f"{count} packets · 0 invalid · 0 late or duplicate · 0 sequence gaps")
        with page.expect_download() as event:
            page.get_by_role("button", name="Export capture").click()
        exported = json.loads(event.value.path().read_bytes())["packets"]
        result = page.evaluate("window.stats")
        raw, sent, frames = result["raw"], result["sent"], result["frames"]
        if errors or len(raw) != packets or [p["raw"] for p in exported] != raw[:count]:
            raise ValueError(f"Capture differed from the injected serial lines or browser errors occurred: {errors}")
        counter_delay, value_age, changes = [], [], []
        previous, latest, prior = 0, {}, {}
        for frame in frames:
            total, stamp = frame["count"], frame["at"]
            if total <= previous or total > count:
                raise ValueError("Unexpected packet counter change")
            for index in range(previous, total):
                reading = json.loads(raw[index])
                counter_delay.append(stamp - sent[index])
                latest[reading["channel"]] = (reading["seq"], index)
            if [seq for seq, _ in latest.values()] != frame["values"]:
                raise ValueError("Displayed readings differed from the latest counted samples")
            for key, (seq, index) in latest.items():
                if seq != prior.get(key):
                    value_age.append(stamp - sent[index])
                    prior[key] = seq
            changes.append(stamp)
            previous = total
        if previous != count:
            raise ValueError("Final packet count mismatch")
        return dict(rates_hz=rates, injected=packets, exported=count, full_stop=packets > count,
                    elapsed_s=round((sent[-1] - sent[0]) / 1000, 3),
                    counter_updates=len(frames), observed_value_changes=len(value_age),
                    counter_delay_ms=distribution(counter_delay), latest_value_delay_ms=distribution(value_age),
                    update_interval_ms=distribution([b - a for a, b in zip(changes, changes[1:])]))
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--start-delay-ms", type=int, default=0,
                        help="Change the stream phase relative to the 100 ms display refresh (0–99 ms)")
    args = parser.parse_args()
    if not 0 <= args.start_delay_ms < 100:
        parser.error("Start delay must be between 0 and 99 ms")
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
        try:
            cases = [measure(browser, f"http://127.0.0.1:{args.port}", rates, packets, args.start_delay_ms)
                     for rates, packets in (([20, 10], 900), ([100, 50, 20, 10], 5001), ([10] * 64, 5001))]
            print(json.dumps(dict(
                browser=browser.version, start_delay_ms=args.start_delay_ms,
                scope="Synthetic serial delivery to the browser DOM. Excludes hardware, cable, paint and physical display.",
                method="Nearest-rank milliseconds from stream enqueue to a changed counter or newly displayed reading.",
                cases=cases,
            ), indent=2, allow_nan=False))
        finally:
            browser.close()


if __name__ == "__main__":
    main()
