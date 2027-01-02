"""Recompute the published host table from a single archived Actions run."""
import json
import math
from statistics import median

from .compatibility import PROJECTS, ROOT, require


def table(bundle):
    require(bundle["format"] == "mechspc.platform-observations/1" and type(bundle["run"]) is int, "Wrong report")
    hosts = {"ubuntu-24.04": ("Linux", "x86_64"), "windows-2025": ("Windows", "AMD64"),
             "macos-15": ("Darwin", "arm64"), "macos-15-intel": ("Darwin", "x86_64")}
    observations = bundle["observations"]
    require(len(observations) == len(hosts) == len({r["job"] for r in observations}), "Wrong job count")
    require({r["host"] for r in observations} == hosts.keys(), "Missing or duplicate platform")
    rows = []
    baseline = None
    for record in sorted(observations, key=lambda r: r["host"]):
        host, job, report = record["host"], record["job"], record["report"]
        require(type(job) is int and report["format"] == "mechspc.compatibility/1" and
                report["tracked_changes"] is False and report["physical_validation"] is False
                and all(report[k] is None for k in ("browser", "device", "firmware")), "Wrong scope")
        identity = {k: report[k] for k in ("source", "clients", "mapping_sha256", "project_readback", "su2_readback")}
        if baseline is None:
            baseline = identity
        require(identity == baseline, "Different inputs or versions across hosts")
        require(report["project_readback"]["payloads"] == {f"mechspc.project/{v}": h for _, v, h in PROJECTS}
                and report["project_readback"]["rejected_changed_document"] is True
                and report["su2_readback"]["meets_fixture_limits"] is True, "Transfer checks missing")
        trials = report["trials"]
        require(len(trials) == 3 and len({trial["python"] for trial in trials}) == 1, "Wrong sample")
        for t in trials:
            require((t["system"], t["arch"]) == hosts[host] and t["readers_agree"] is True and
                    t["synthetic"] is True and (t["frames"], t["packets"], t["blocks"]) == (20000, 40000, 100)
                    and t["bytes"] == 11800453, "Unexpected workload or platform")
            require(0 < t["wall_s"] < math.inf and math.isclose(40000 / t["wall_s"], t["packets_per_s"],
                                                                 rel_tol=1e-12), "Inconsistent rate")
            latencies = [t["block_write_and_sync_ms"][str(k)] for k in (50, 95, 99, 100)]
            require(latencies == sorted(latencies) and 0 <= min(latencies) <= max(latencies) <= t["wall_s"] * 1000,
                    "Inconsistent latency")
        rates = [t["packets_per_s"] for t in trials]
        worst = max(t["block_write_and_sync_ms"]["99"] for t in trials)
        url = f'https://github.com/mcesamet/mechspc/actions/runs/{bundle["run"]}/job/{job}'
        rows.append(f'| [{host}]({url}) | {trials[0]["python"]} | {report["node"]} | '
                    f'{min(rates):,.0f}–{max(rates):,.0f} | {median(rates):,.0f} | {worst:.3f} |')
    return "\n".join(rows)


if __name__ == "__main__":
    data = json.loads((ROOT / "docs/examples/compatibility-a20c9d4.json").read_bytes())
    rows = table(data)
    require(data["observations"][0]["report"]["source"] == "a20c9d4ba1a0e0e4f97b3ed5f74cc1ec4408f9d7",
            "Mismatched historical observation")
    require(rows in (ROOT / "docs/COMPATIBILITY.md").read_text(encoding="utf-8"), "Published table differs")
    print(rows)
