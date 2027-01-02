"""Private release review checks, with short-lived test keys and temporary files."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from tools.equations import ROOT
from .criteria import (AREAS, CI_JOBS, areas_packet, governance, measurements, package,
                       restore_results, workflow_results)
from .packet import digest, encode, engineering
from .release import decision_packet, evaluate, prepare_areas
from .test_reviews import Trial


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = dict(commit="b"*40, tree="a"*40)
        cls.packet = engineering(cls.source)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_empty_and_partial(self):
        report = evaluate(self.packet, now=200)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["areas"]["expected"], 5)
        self.assertEqual(report["engineering"]["accepted"], 0)
        self.assertFalse(report["published"])
        generated = prepare_areas(self.packet, self.root / "requests")
        self.assertEqual(generated["areas"]["templates"], 5)
        with self.assertRaises(ValueError):
            evaluate(self.packet, self.root, now=200, draft=True)
        t = Trial(self.root / "areas", areas_packet(self.packet))
        t.record("engineering")
        with self.assertRaisesRegex(ValueError, "incomplete equation"):
            evaluate(self.packet, self.root, now=200, areas_pin=t.pin)
        t.record("engineering", decision="dispute")
        report = evaluate(self.packet, self.root, now=200, areas_pin=t.pin)
        self.assertEqual(report["areas"]["subjects"]["engineering"]["status"], "dispute")
        self.assertEqual(report["status"], "blocked")

    def test_aggregate_signature_binds_decisions_and_requires_an_independent_reviewer(self):
        # Isolate the signature layer. No real-world data is simulated as a passing physical result.
        eq = Trial(self.root / "engineering", self.packet)
        for name in self.packet["subjects"]:
            eq.record(name)
        areas = Trial(self.root / "areas", areas_packet(self.packet))
        for name in AREAS:
            areas.record(name)
        signed = decision_packet(self.source, eq.report(), areas.report())
        final = Trial(self.root / "decision", signed)
        final.record()
        options = dict(now=200, engineering_pin=eq.pin, areas_pin=areas.pin)
        with patch("tools.acceptance.release.inspect_areas") as inspect_inputs:
            result = evaluate(self.packet, self.root, **options)
            self.assertEqual(result["blockers"], ["independent-release-decision"])
            result = evaluate(self.packet, self.root, decision_pin=final.pin, **options)
            self.assertTrue(inspect_inputs.called)
            self.assertEqual(result["status"], "review-complete")
            self.assertFalse(result["published"])
            final.authority["principals"][1]["public_key"] = eq.authority["principals"][0]["public_key"]
            final.keys["reviewer"] = eq.keys["owner"]
            final.reissue()
            final.record()
            with self.assertRaisesRegex(ValueError, "also an owner"):
                evaluate(self.packet, self.root, decision_pin=final.pin, **options)
            areas.record("recovery", decision="withdraw")
            with self.assertRaisesRegex(ValueError, "incomplete"):
                evaluate(self.packet, self.root, decision_pin=final.pin, **options)

    def test_required_jobs(self):
        commit = self.source["commit"]
        runs = [dict(id=i, name=name, status="completed", conclusion="success", head_sha=commit,
                     app=dict(slug="github-actions")) for i, name in enumerate(sorted(CI_JOBS))]
        results = dict(total_count=len(runs), check_runs=runs)
        workflow_results(results, commit)
        for changes in (dict(status="in_progress"), dict(head_sha="d"*40), dict(conclusion="skipped"),
                        dict(conclusion="failure"), dict(app=dict(slug="unrelated")), dict(id=1)):
            bad = deepcopy(results)
            bad["check_runs"][0].update(changes)
            with self.assertRaises(ValueError):
                workflow_results(bad, commit)
        with self.assertRaises(ValueError):
            workflow_results(dict(results, total_count=len(runs)+1), commit)
        with self.assertRaises(ValueError):
            workflow_results(dict(total_count=len(runs)-1, check_runs=runs[1:]), commit)

    def test_synthetic_data_cannot_satisfy_measurement_gate(self):
        t = Trial(self.root / "areas", areas_packet(self.packet))
        paths = {}
        for key, name in dict(bench_plan="bench-plan.json", observation="bench-observation.json",
                              project="synthetic-event.mechspc", binding="synthetic-binding.json",
                              certificate="synthetic-document.txt").items():
            paths[key] = t.root / "evidence" / t.blob((ROOT / "docs/examples" / name).read_bytes())
        with self.assertRaisesRegex(ValueError, "Physical"):
            measurements(paths, 200)
        plan = paths["bench_plan"].read_bytes().replace(b"simulated", b"serial")
        paths["bench_plan"] = t.root / "evidence" / t.blob(plan)
        with self.assertRaisesRegex(ValueError, "Example"):
            measurements(paths, 200)
        paths["certificate"] = t.root / "evidence" / t.blob(b"other document")
        for stamp in (130, 99):
            receipt = dict(format="mechspc.dated-plan/1", plan_sha256=paths["bench_plan"].name,
                           declared_s=stamp, acquired_s=110)
            paths["dated_plan"] = t.root / "evidence" / t.blob(encode(receipt))
            with self.assertRaisesRegex(ValueError, "chronology" if stamp == 130 else "bench comparison"):
                measurements(paths, 200)

    def test_governance_and_recovery(self):
        finding = dict(id="GHSA-rr9w-vmjp-9cg9", disposition="mitigated", rationale="Fixture only")
        audit = dict(format="mechspc.advisories/1", source=self.source, checked_s=100, valid_until_s=250,
                     open_blockers=[], dispositions=[finding])
        governance(audit, self.source, 160, 200)
        for change in (dict(checked_s=161), dict(valid_until_s=200), dict(dispositions=[]),
                       dict(open_blockers=["unreviewed"]), dict(dispositions=[dict(finding, id="different")])):
            with self.assertRaises(ValueError):
                governance(dict(audit, **change), self.source, 160, 200)
        backup = dict(format="mechspc.postgres/1", launcher_revision=self.source["commit"], created_utc="2026-12-01T00:00:00Z",
                      postgres_major=17, bytes=32, dump_sha256="1"*64, rows_sha256="a"*64)
        pin = digest(encode(backup))
        receipt = dict(format="mechspc.restored-rows/1", source=self.source, backup_sha256=pin,
                       restored_rows_sha256="a"*64, deployment="isolated-copy")
        restore_results(backup, receipt, self.source, pin)
        for change in (dict(source={}), dict(backup_sha256="9"*64), dict(restored_rows_sha256="0"*64)):
            with self.assertRaises(ValueError):
                restore_results(backup, dict(receipt, **change), self.source, pin)

    def test_mismatched_platform_revision_or_member(self):
        commit = self.source["commit"]
        path = self.root / "fixture.zip"
        files = {f: b"test" for f in ("workbench/compose.yaml", "workbench/compose.access.yaml",
                                     "workbench/tools/launcher/recovery.yaml", "GO-LICENSE.txt", "START-HERE.md")}
        files["SOURCE.txt"] = (commit + "\n").encode()
        metadata = dict(format="mechspc.launcher/1", revision=commit, platform="linux/amd64",
                        files={k: digest(v) for k, v in files.items()})
        for changed in (False, True):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("test/MANIFEST.json", encode(metadata))
                z.writestr("test/mechspc", b"fixture")
                for key, value in files.items():
                    z.writestr("test/" + key, b"changed" if changed and key == "START-HERE.md" else value)
            if changed:
                with self.assertRaisesRegex(ValueError, "member"):
                    package(path, "linux/amd64", commit)
            else:
                package(path, "linux/amd64", commit)
                with self.assertRaises(ValueError):
                    package(path, "darwin/arm64", commit)
                with self.assertRaises(ValueError):
                    package(path, "linux/amd64", "c"*40)
