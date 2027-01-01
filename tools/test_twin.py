"""Cross-language plan, clock and verification tests on the portable synthetic event."""
import copy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from run_twin import replay, schedule
from twins.contract import decode, digest


def node(mode, path):
    return subprocess.run(["node", "tools/twin_plan.mjs",
                           "docs/examples/synthetic-event.mechspc", "docs/examples/synthetic-binding.json",
                           "docs/examples/synthetic-document.txt", mode, str(path)],
                          capture_output=True, text=True, timeout=15)


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            output = node("--write", path)
            if output.returncode:
                raise RuntimeError(output.stderr)
            cls.raw = path.read_bytes()
            cls.plan = decode(cls.raw)
            cls.identity = output.stdout.strip()

    def test_preview(self):
        self.assertEqual(self.identity, digest(self.raw))
        view = replay(self.raw)
        self.assertFalse(view["executed"])
        self.assertEqual(view["interval_seq"], [1, 1, 2, 2])
        self.assertEqual(view["input_values"], [-0.25, -0.25, 0.75, 0.75])
        # A shorter first interval must move the discontinuity to the correct edge.
        plan = copy.deepcopy(self.plan)
        for row in plan["samples"][1:]:
            row["t_us"] -= 500
        self.assertEqual(schedule(plan)[1], [1, 2, 2])

    @patch("run_twin.execute")
    def test_no_implicit_execution(self, execute):
        for raw, model, sha in [(self.raw + b" ", "model", self.identity),
                                (self.raw, None, self.identity), (self.raw, "model", None)]:
            with self.assertRaises(ValueError):
                replay(raw, model, sha)
        execute.assert_not_called()

    def test_readback(self):
        fixture = Path("docs/examples/synthetic-replay.json")
        ok = node("--verify", fixture)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(json.loads(ok.stdout)["observations"], 5)
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.json"
            for path, edit in [(("interval_seq", 1), 99), (("run", "observed", 2), 1.875),
                               (("run", "times_us", 2), 1001), (("run", "request", "integer"), True),
                               (("physical_validation",), True), (("run", "binary_sha256"), "b"*64)]:
                report = json.loads(fixture.read_bytes())
                obj = report
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = edit
                output.write_text(json.dumps(report))
                self.assertNotEqual(node("--verify", output).returncode, 0)

    def test_rejects_gaps_and_edits(self):
        for edits in [dict(policy="nearest"), dict(step_us=True), dict(event_utc_us=2**53),
                      dict(model="edited"), dict(guid="foreign"), dict(scale_K=True),
                      dict(synthetic=1), dict(path="extra"), dict(archive_sha256="a"*64)]:
            with self.assertRaises(ValueError):
                schedule(dict(self.plan, **edits))
        for edits in [dict(seq=3), dict(radius_us=3), dict(t_us=1500), dict(t_us=0),
                      dict(t_us=999), dict(corrected_K=None), dict(measurement_u_K=-1)]:
            p = copy.deepcopy(self.plan)
            p["samples"][1].update(edits)
            with self.assertRaises(ValueError):
                schedule(p)
        for raw in [b'{"a":1,"a":2}', b'{"x":NaN}', b'{"x":1e400}']:
            with self.assertRaises(ValueError):
                decode(raw)


if __name__ == "__main__":
    unittest.main()
