"""Fault-injected recorder tests. No devices, live drivers or actual disk exhaustion."""
from io import BytesIO
import errno
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from tools.industrial.archive import RunWriter
from tools.industrial.audit import audit, recover_to
from tools.industrial.capture import Capture, write_all
from tools.industrial.mapping import configuration

DATA = json.loads((Path(__file__).resolve().parents[1] / "docs/examples/industrial.json").read_bytes())
DATA["sources"] = DATA["sources"][:1]
MAP = json.dumps(DATA).encode()
SOURCES = configuration(MAP)


class ShortSink:
    def __init__(self, file):
        self.file = file
        self.left = None

    def write(self, data):
        if self.left is None:
            return self.file.write(data[:31])
        if self.left == 0:
            raise OSError(errno.ENOSPC, "Synthetic write failure")
        n = self.file.write(data[:self.left])
        self.left -= n
        return n

    def __getattr__(self, name):
        return getattr(self.file, name)


def block(file):
    sink = ShortSink(file)
    writer = RunWriter(sink, MAP, 2, False, 1)
    source = Capture(SOURCES, archive=writer)
    source.receive("Drive", {"registers": [12, 65000]}, elapsed_ms=0, received_us=1700000000000000)
    writer.flush()
    source.receive("Drive", {"registers": [13, 65000]}, elapsed_ms=1, received_us=1700000000001000)
    return sink, writer


class Recovery(unittest.TestCase):
    def test_short_writes_and_stalls(self):
        with TemporaryDirectory() as tmp, (Path(tmp) / "run").open("x+b") as f:
            sink, writer = block(f)
            writer.finish("offline")
            self.assertEqual(audit(f, MAP, SOURCES)["frames"], 2)
        for outcome in [None, 0, -1, True, 12]:
            with self.assertRaises(OSError):
                write_all(type("Stall", (), {"write": lambda self, data: outcome})(), b"x")

    def test_no_retry_when_only_a_prefix_fits(self):
        for limit in (0, 15, 400):
            with self.subTest(limit=limit), TemporaryDirectory() as tmp:
                path, copy = Path(tmp) / "original", Path(tmp) / "copy"
                with path.open("x+b") as f:
                    sink, writer = block(f)
                    committed = f.tell()
                    sink.left = limit
                    with self.assertRaises(OSError) as err:
                        writer.finish("offline")
                    self.assertEqual(err.exception.errno, errno.ENOSPC)
                    with self.assertRaises(ValueError):
                        writer.flush()
                    writer.finish("error")
                before = path.read_bytes()
                self.assertEqual(len(before), committed + limit)
                with path.open("rb") as f:
                    report = recover_to(f, copy, MAP, SOURCES)
                    self.assertEqual(report["copy"]["end"], "interrupted")
                    self.assertEqual(report["copy"]["frames"], 1)
                    self.assertEqual(report["source"]["ignored_bytes"], limit)
                    with self.assertRaises(FileExistsError):
                        recover_to(f, copy, MAP, SOURCES)
                self.assertEqual(before, path.read_bytes())
                self.assertEqual(before[:committed], copy.read_bytes())
                with self.assertRaisesRegex(ValueError, "--recover"):
                    audit(BytesIO(copy.read_bytes()), MAP, SOURCES)

    def test_cli_and_corruption_refusal(self):
        with TemporaryDirectory() as tmp:
            path, copy, mapping = [Path(tmp) / s for s in ("run", "copy", "mapping")]
            mapping.write_bytes(MAP)
            with path.open("xb") as f:
                _, writer = block(f)
                writer.finish("offline")
            full = path.read_bytes()
            cmd = [sys.executable, "-m", "tools.industrial", str(mapping),
                   "--verify-archive", str(path), "--recover-to", str(copy)]
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            cmd.append("--recover")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            path.write_bytes(full.replace(b"65000", b"65001")[:-6])
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertFalse(copy.exists())
            path.write_bytes(full[:-6])
            result = subprocess.run(cmd, capture_output=True, check=True)
            self.assertEqual(json.loads(result.stdout)["copy"]["frames"], 2)


if __name__ == "__main__":
    unittest.main()
