import unittest
from unittest.mock import patch

import transient_reference as model


class Decay(unittest.TestCase):
    def test_separate_orders(self):
        study = model.study()
        self.assertAlmostEqual(study["space"][-1]["order"], 2, places=4)
        self.assertAlmostEqual(study["time"][-1]["order"], 1, places=2)
        for row in study["space"] + study["time"]:
            self.assertLess(abs(row["energy_imbalance_J"]), 1e-8)
            self.assertGreater(row["heat_lost_J"], 0)
            self.assertLess(row["max_scheme_error_K"], 1e-9)
        self.assertGreater(study["space"][-1]["max_total_error_K"], 0.02)

    def test_missing_storage_or_wrong_face_distance(self):
        solve = model.solve
        for error in ("storage", "boundary"):
            def wrong(faces, source, *, storage):
                if error == "storage":
                    storage *= 1.01
                else:
                    faces = [faces[0] / 2] + faces[1:]
                return solve(faces, source, storage=storage)
            with patch.object(model, "solve", wrong), self.assertRaises(ArithmeticError):
                model.decay(32, 16)

    def test_inputs(self):
        for n, steps in [(3, 32), (16, True), (16, 0), (1024, 2048)]:
            with self.assertRaises(ValueError):
                model.decay(n, steps)
        for term in [-1, float("nan")]:
            with self.assertRaises(ValueError):
                model.solve([1, 1, 1], [1, 1], storage=term)


if __name__ == "__main__":
    unittest.main()
