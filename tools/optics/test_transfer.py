"""No GUI, network, production data or fitted glass libraries."""
from copy import deepcopy
import json
import subprocess
import unittest
from unittest.mock import patch

from .comparison import compare, engines
from .transfer import ROOT, encoded, read, transfer

EXAMPLE = ROOT / "docs/examples/camera-stack.json"


class PlaneTests(unittest.TestCase):
    def setUp(self):
        self.raw = read(EXAMPLE)
        self.source = json.loads(self.raw)

    def test_catalog_and_tolerance(self):
        table, workbench = transfer(self.raw)
        self.assertEqual([p["glass"] for p in table["surfaces"]], ["N-BK7", None] * 2)
        self.assertEqual([p["tolerance_mm"] for p in table["surfaces"]], [0.01, 0, 0.02, 0])
        result = compare(table, workbench)
        self.assertEqual(len(result["rows"]), 9)
        self.assertFalse(result["physical_validation"])
        for name in ("rayoptics", "optiland"):
            d, thin, thick = [row[name] for row in result["rows"] if row["line"] == "d"]
            self.assertAlmostEqual(d["paraxial_um"], 1362.8691983122362, places=7)
            self.assertAlmostEqual(d["marginal_um"], 1374.4401901986878, places=7)
            self.assertAlmostEqual(thick["paraxial_um"]-thin["paraxial_um"], 20.44303797468354, places=7)
        print("Two N-BK7 plates, max focus difference (um)", result["max_abs_focus_um"])

    def test_order_and_mixed_materials(self):
        camera = self.source["design"]["camera"]
        camera["additional"].append(dict(glass="N-F2", thickness_mm=1.25, tolerance_mm=0.015))
        table, expected = transfer(encoded(self.source))
        self.assertEqual(table["surfaces"][4]["n_after"]["d"], 1.62005)
        first = compare(table, expected)
        camera["additional"].reverse()
        reversed_table, predicted = transfer(encoded(self.source))
        second = compare(reversed_table, predicted)
        self.assertNotEqual(first["table_sha256"], second["table_sha256"])
        for a, b in zip(first["rows"], second["rows"], strict=True):
            self.assertAlmostEqual(a["rayoptics"]["paraxial_um"], b["optiland"]["paraxial_um"], places=7)
        print("Mixed glass, max focus difference (um)", max(first["max_abs_focus_um"], second["max_abs_focus_um"]))

    def test_failures_are_detected(self):
        for change in (dict(tilt=2), dict(coating="film"), dict(glass="unlisted"),
                       dict(thickness_mm=0.01), dict(tolerance_mm=2)):
            source = deepcopy(self.source)
            source["design"]["camera"]["additional"][0].update(change)
            with self.assertRaises(ValueError):
                transfer(encoded(source))
        with self.assertRaisesRegex(ValueError, "Repeated field"):
            transfer(b'{"format":"a","format":"b"}')
        table, expected = transfer(self.raw)
        original = engines.optiland

        def displaced(*args):
            result = original(*args)
            y, u = result["paraxial"][1]
            result["paraxial"][1] = y + 0.001, u
            return result

        with patch.object(engines, "optiland", side_effect=displaced):
            with self.assertRaisesRegex(ValueError, "comparison limit"):
                compare(table, expected)
        with patch.object(engines, "optiland", side_effect=lambda *a: {
                "paraxial": [(0., 0.)], "marginal": [(0., 0.)]}):
            with self.assertRaisesRegex(ValueError, "Incomplete trace"):
                compare(table, expected)

    def test_portable_checksum(self):
        script = ("import {seal} from './apps/web/app/archive.ts';"
                  "import {readFileSync} from 'node:fs';"
                  "console.log(await seal({design:JSON.parse(readFileSync(process.argv[1])).design}))")
        portable = subprocess.check_output(["node", "--experimental-strip-types", "--input-type=module",
                                            "-e", script, EXAMPLE], cwd=ROOT)
        self.assertEqual(transfer(portable)[1], transfer(self.raw)[1])
        with self.assertRaisesRegex(ValueError, "Invalid portable"):
            transfer(portable.replace(b"Synthetic plate trial", b"Changed plate trial"))
