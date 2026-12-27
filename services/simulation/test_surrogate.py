import unittest
from surrogate import fit


class SurrogateTests(unittest.TestCase):
    def test_rejects_invalid_profiles(self):
        for values in [
            [],
            [0] * 65,
            [0, 1] * 32 + [0],
            [-1] * 65,
            [float("nan")] * 65,
            [float("inf")] * 65,
        ]:
            with self.assertRaises(ValueError):
                fit(dict(model="fixed-ends-1", rise_k=values))
        with self.assertRaises(ValueError):
            fit(dict(model="other"))

    def test_unavailable_device(self):
        with self.assertRaises(ValueError):
            fit(dict(model="fixed-ends-1", rise_k=[1] * 65), "unknown")

    def test_bad_interpolation(self):
        # A sharp unresolved jump at every held-out point must fail the gate.
        with self.assertRaises(ArithmeticError):
            fit(dict(model="fixed-ends-1", rise_k=[1, 0] * 32 + [1]))


if __name__ == "__main__":
    unittest.main()
