"""Host-side refusal paths. No external archive is needed for these tests."""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from run_fmu import compare, execute, plan
from twins.sandbox import invoke


def ports():
    return {"guid": "fixture", "variables": [
        dict(name=key, valueReference=i, type="Real", causality=role)
        for i, (key, role) in enumerate([("u", "input"), ("y", "output"), ("k", "parameter")])
    ]}


class Runtime(unittest.TestCase):
    def test_renamed_bytes_do_not_execute(self):
        with TemporaryDirectory() as tmp, patch("run_fmu.invoke") as launch:
            path = Path(tmp, "Gain.fmu")
            path.write_bytes(b"untrusted")
            with self.assertRaisesRegex(ValueError, "allowlist"):
                execute(path)
            launch.assert_not_called()

    def test_signal(self):
        request, expected, _ = plan("Gain.fmu", ports(), [-1, 0, 2], 2000)
        self.assertEqual(request["count"], 3)
        self.assertEqual(expected, [-2.5, -2.5, 0, 5])
        for values in ([True], [], [0, None], [float("inf")], [float("nan")], [1000001], [0] * 1001):
            with self.subTest(values=str(values)[:40]), self.assertRaises(ValueError):
                plan("Gain.fmu", ports(), values)
        for dt in (True, 0, -1, 0.01, 100001, 20001):
            with self.assertRaises(ValueError):
                plan("Gain.fmu", ports(), [1] * 50, dt)
        with self.assertRaises(ValueError):
            plan("Stair.fmu", ports(), [1])
        bad = ports()
        bad["variables"][0]["causality"] = "local"
        with self.assertRaises(ValueError):
            plan("Gain.fmu", bad)

    def test_report_integrity(self):
        self.assertEqual(compare([[1], [1]], [1], 0), 0)
        for traces in ([[1]], [[1], [2]], [[2], [2]], [[1, 2], [1, 2]], [[None], [None]],
                       [[True], [True]], [[float("inf")]] * 2, [[float("nan")]] * 2):
            with self.subTest(traces=traces), self.assertRaises(ValueError):
                compare(traces, [1], 0)

    @patch("twins.sandbox.command", return_value=["/not-used"])
    @patch("twins.sandbox.subprocess.run")
    def test_no_fallback(self, run, command):
        run.side_effect = subprocess.TimeoutExpired(["worker"], 10)
        with self.assertRaisesRegex(RuntimeError, "deadline"):
            invoke(b"", {})
        run.assert_called_once()
        self.assertEqual(run.call_args.kwargs["env"], {})
        run.side_effect = None
        run.return_value.returncode = 1
        with self.assertRaisesRegex(RuntimeError, "worker failed"):
            invoke(b"", {})
        self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
