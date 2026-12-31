import unittest
from unittest.mock import patch

import transport_reference as model


class TransportTests(unittest.TestCase):
    def test_refinement_and_balances(self):
        result = model.study()
        for forward, reverse in zip(result["pipe"], result["reverse"]):
            self.assertAlmostEqual(forward["reference_drop_Pa"], 40.74366543152521, places=11)
            self.assertAlmostEqual(forward["drop_Pa"], -reverse["drop_Pa"])
            self.assertLess(forward["reynolds"], 640)
        for row in result["solid"]:
            self.assertAlmostEqual(row["reference_peak_K"], 0.09824379203203418, places=10)
            self.assertAlmostEqual(row["left_W"], 0.5, places=10)
            self.assertAlmostEqual(row["right_W"], 0.5, places=10)
        self.assertLess(result["pipe"][-1]["max_velocity_error_m_s"], 1e-5)
        self.assertLess(result["solid"][-1]["max_temperature_error_K"], 1e-5)

    def test_scaling(self):
        self.assertAlmostEqual(model.pipe(16, 1e-5)["drop_Pa"], 2*model.pipe(16, 5e-6)["drop_Pa"])
        self.assertAlmostEqual(model.solid(16, 3)["mean_rise_K"], 3*model.solid(16)["mean_rise_K"])

    def test_reject_inapplicable_inputs(self):
        for flow in [0, float("nan"), 0.1]:
            with self.assertRaises(ValueError):
                model.pipe(8, flow)
        with self.assertRaises(ValueError):
            model.solid(8, -1)
        with self.assertRaises(ValueError):
            model.solve([0, 0, 2], [1, 1])

    def test_boundary_factor_mutation_is_detected(self):
        solve = model.solve

        def wrong(faces, rhs):
            faces[-1] *= 0.5
            return solve(faces, rhs)

        with patch.object(model, "solve", wrong), self.assertRaises(ArithmeticError):
            model.study()


if __name__ == "__main__":
    unittest.main()
