import json
import unittest
from pathlib import Path
from thermal import simulate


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
