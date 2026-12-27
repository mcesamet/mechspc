import json
import unittest
from pathlib import Path
from thermal import simulate
import axisymmetric


class ThermalTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("example.json").read_text())[
            "design"
        ]

    def test_scaling(self):
        base = simulate(self.data, 1)
        self.assertAlmostEqual(base["peak_rise_k"], 0.09824379203203419)
        self.assertEqual(len(base["rise_k"]), 65)
        self.assertEqual(base["rise_k"][0], 0.0)
        self.assertEqual(base["rise_k"][-1], 0.0)
        self.assertAlmostEqual(
            simulate(self.data, 2)["peak_rise_k"], base["peak_rise_k"] * 2
        )
        self.data["stocks"][0]["thermal"]["conductivity_w_mk"] = 200
        self.assertAlmostEqual(
            simulate(self.data, 1)["peak_rise_k"], base["peak_rise_k"] / 2
        )

    def test_radial_and_axial(self):
        from math import pi

        for bore in (0, 24):
            data = dict(self.data, inner_mm=bore)
            result = axisymmetric.simulate(data, 1)
            self.assertEqual(len(result["nodes_r_m_z_m_rise_k"]), 65**2)
            # Integrate the outward flux directly over the outer wall and both ends.
            a, b, length = bore / 2000, 0.015, 0.02
            w = b - a
            wall = 2 * pi * b * length * 2 / w * 2 / 3
            ends = 2 * 2 * pi * 4 / length * (a * w * 2 / 3 + w**2 / 4)
            expected = 1 / (100 * (wall + ends))
            self.assertAlmostEqual(result["meshes"][-1]["reference_peak_k"], expected)
            self.assertAlmostEqual(
                result["lab"]["samples"][0]["value"], expected, delta=0.005 * expected
            )
        for kwargs in [dict(inner_mm=30), dict(length_mm=1000), dict(selected=-1)]:
            with self.assertRaises(ValueError):
                axisymmetric.simulate(dict(self.data, **kwargs), 1)

    def test_input_contract(self):
        for power in [0, -1, True, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                simulate(self.data, power)
        for key, value in [
            ("selected", -1),
            ("length_mm", 0),
            ("inner_mm", 30),
            ("outer_mm", 0),
            ("inner_mm", -1),
        ]:
            with self.assertRaises(ValueError):
                simulate({**self.data, key: value}, 1)
        for thermal in [None, {"conductivity_w_mk": 0}]:
            self.data["stocks"][0]["thermal"] = thermal
            with self.assertRaises(ValueError):
                simulate(self.data, 1)


if __name__ == "__main__":
    unittest.main()
