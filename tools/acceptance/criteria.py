"""Cross-check machine-readable release evidence against a single source tree."""
from datetime import datetime
import subprocess
import zipfile

from tools.equations import ROOT
from .packet import digest, encode
from .records import fields, hex_string, parse, read, require

TARGETS = {
    "linux-x64": ("ubuntu-24.04", "linux/amd64"),
    "windows-x64": ("windows-2025", "windows/amd64"),
    "macos-apple-silicon": ("macos-15", "darwin/arm64"),
    "macos-intel": ("macos-15-intel", "darwin/amd64"),
}
CI_JOBS = ({"equations", "materials", "cad", "web", "browser", "coupled", "fmi", "optics", "tdms"}
           | {f"Analyze ({lang})" for lang in ("go", "rust", "actions", "python", "javascript-typescript")}
           | {f"industrial ({host})" for host, _ in TARGETS.values()}
           | {f"package ({host}, {target})" for target, (host, _) in TARGETS.items()})

AREAS = {
    "engineering": ("equation_decisions", "supported_scope", "unsupported_outputs", "discrepancy_index"),
    "measurements": ("bench_plan", "dated_plan", "observation", "project", "binding", "certificate",
                     "setup", "convergence", "uncertainty", "demonstrator", "cad_and_lab",
                     "materials", "camera", "radio", "power", "thermal", "timing", "sensors"),
    "protection": ("isolation", "identity_and_revocation", "drive_authorization", "provider_handling",
                   "advisories", "audit_retention", "watchdogs_and_interlocks"),
    "recovery": ("workload", "physical_interruption", "backup_manifest", "restored_rows",
                 "schema_upgrade", "rollback", "recording_and_project_recovery"),
    "distribution": ("check_runs", "platform_tests", "signing", "notarization", *TARGETS),
}


def areas_packet(engineering):
    return dict(format="mechspc.release-areas/1", source=engineering["source"],
                engineering_packet_sha256=digest(encode(engineering)),
                required_jobs=sorted(CI_JOBS), subjects={k: dict(checks=list(v)) for k, v in AREAS.items()})


def workflow_results(results, commit):
    runs = results["check_runs"]
    require(isinstance(runs, list) and len(runs) == results["total_count"] and
            len({r["id"] for r in runs}) == len(runs), "Incomplete or repeated workflow results")
    require(all(r["head_sha"] == commit and r["status"] == "completed" and r["conclusion"] == "success"
                for r in runs), "Wrong revision or nonpassing check")
    names = {r["name"] for r in runs if r["app"]["slug"] == "github-actions"}
    require(CI_JOBS <= names, "Required workflows missing")


def measurements(paths, reviewed_s):
    plan = parse(read(paths["bench_plan"], 16384))
    require(plan["origin"] in ("serial", "gateway"), "Physical acquisition record required")
    require(paths["certificate"].name != digest((ROOT / "docs/examples/synthetic-document.txt").read_bytes()),
            "Example calibration bytes")
    dated = parse(read(paths["dated_plan"]))
    fields(dated, "format plan_sha256 declared_s acquired_s")
    require(dated["format"] == "mechspc.dated-plan/1" and dated["plan_sha256"] == paths["bench_plan"].name
            and type(dated["declared_s"]) is type(dated["acquired_s"]) is int
            and 0 <= dated["declared_s"] < dated["acquired_s"] <= reviewed_s, "Invalid measurement chronology")
    # Recompute the bounded comparison. No solver, instrument or document interpreter runs here.
    arguments = [paths["bench_plan"], dated["plan_sha256"], paths["observation"], paths["project"],
                 paths["binding"], paths["certificate"]]
    run = subprocess.run(["node", "--experimental-strip-types", "tools/bench.mjs", *arguments],
                         cwd=ROOT, capture_output=True, timeout=60)
    require(run.returncode == 0, "Failed bench comparison")
    result = parse(run.stdout)
    require(result["format"] == "mechspc.bench-review/1" and result["outcome"] == "inside"
            and result["plan_sha256"] == dated["plan_sha256"] and not result["blockers"]
            and result["comparison"]["synthetic"] is False, "Unexpected comparison scope")
    start_us = result["comparison"]["rows"][0]["utc_us"]
    require(start_us // 1000000 == dated["acquired_s"], "Different acquisition start")


def restore_results(backup, receipt, source, backup_hash):
    fields(backup, "format launcher_revision created_utc postgres_major bytes dump_sha256 rows_sha256")
    require(backup["format"] == "mechspc.postgres/1" and backup["postgres_major"] == 17
            and backup["launcher_revision"] == source["commit"]
            and type(backup["bytes"]) is int and backup["bytes"] > 0, "Unexpected backup")
    stamp = datetime.fromisoformat(backup["created_utc"])
    require(stamp.tzinfo is not None, "Missing backup time zone")
    hex_string(backup["dump_sha256"])
    fields(receipt, "format source backup_sha256 restored_rows_sha256 deployment")
    require(receipt["format"] == "mechspc.restored-rows/1" and receipt["source"] == source
            and receipt["backup_sha256"] == backup_hash and receipt["deployment"] == "isolated-copy"
            and receipt["restored_rows_sha256"] == hex_string(backup["rows_sha256"]), "Recovery scope differs")


def governance(data, source, reviewed_s, now):
    fields(data, "format source checked_s valid_until_s open_blockers dispositions")
    require(data["format"] == "mechspc.advisories/1" and data["source"] == source
            and type(data["checked_s"]) is type(data["valid_until_s"]) is int
            and 0 <= data["checked_s"] <= reviewed_s <= now < data["valid_until_s"]
            and data["open_blockers"] == [], "Unresolved or stale advisory review")
    reports = data["dispositions"]
    require(isinstance(reports, list) and 1 <= len(reports) <= 256, "Advisory inventory required")
    ids = set()
    for report in reports:
        fields(report, "id disposition rationale")
        key, reason = report["id"], report["rationale"]
        require(isinstance(key, str) and 1 <= len(key) <= 100 and key.casefold() not in ids
                and report["disposition"] in ("fixed", "not-applicable", "mitigated")
                and isinstance(reason, str) and 1 <= len(reason.strip()) <= 2000, "Invalid advisory disposition")
        ids.add(key.casefold())
    require("ghsa-rr9w-vmjp-9cg9" in ids, "Pillow advisory omitted")


def package(path, platform, commit):
    # Inspection only. No extraction, no execution and no larger than the installed manifest limit.
    with zipfile.ZipFile(path) as z:
        entries = z.infolist()
        require(4 <= len(entries) <= 20000 and len({i.filename.casefold() for i in entries}) == len(entries),
                "Unexpected package contents")
        prefix = entries[0].filename.split("/")[0] + "/"
        require(all(i.filename.startswith(prefix) and ".." not in i.filename.split("/")
                    and "\\" not in i.filename and ":" not in i.filename for i in entries), "Invalid member name")
        for name in ("SOURCE.txt", "MANIFEST.json"):
            require(z.getinfo(prefix + name).file_size <= 1048576, "Oversized package metadata")
        manifest = parse(z.read(prefix + "MANIFEST.json"))
        require(manifest["format"] == "mechspc.launcher/1" and manifest["revision"] == commit
                and manifest["platform"] == platform and z.read(prefix + "SOURCE.txt") == (commit + "\n").encode(),
                "Different distribution candidate")
        exe = "mechspc.exe" if platform.startswith("windows/") else "mechspc"
        files = manifest["files"]
        require({"workbench/compose.yaml", "workbench/compose.access.yaml", "workbench/tools/launcher/recovery.yaml",
                 "GO-LICENSE.txt", "START-HERE.md", "SOURCE.txt"} <= files.keys(), "Incomplete package")
        require(set(z.namelist()) == {prefix + p for p in (*files, "MANIFEST.json", exe)}
                and sum(i.file_size for i in entries) <= 268435456 and z.getinfo(prefix + exe).file_size > 0,
                "Unexpected package inventory")
        for member, sha in files.items():
            require(digest(z.read(prefix + member)) == sha, "Different member digest")


def inspect_areas(packet, report, engineering_report, root, now):
    source = packet["source"]
    for subject, row in report["subjects"].items():
        if row["status"] != "accept":
            continue
        raw = read(root / "reviews" / f"{subject}.json")
        require(digest(raw) == row["review_sha256"], "Review changed")
        record = parse(raw)
        paths = {k: root / "evidence" / h for k, h in record["evidence"].items()}
        if subject == "engineering":
            require(engineering_report["status"] == "complete" and paths["equation_decisions"].name ==
                    digest(encode(engineering_report)), "Different or incomplete equation decisions")
        elif subject == "measurements":
            measurements(paths, record["reviewed_s"])
        elif subject == "protection":
            governance(parse(read(paths["advisories"])), source, record["reviewed_s"], now)
        elif subject == "recovery":
            restore_results(parse(read(paths["backup_manifest"])), parse(read(paths["restored_rows"])),
                            source, paths["backup_manifest"].name)
        elif subject == "distribution":
            workflow_results(parse(read(paths["check_runs"], 16777216)), source["commit"])
            for target, (_, platform) in TARGETS.items():
                package(paths[target], platform, source["commit"])
