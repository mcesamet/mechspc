"""Negative controls for register checks. Run with python3 tools/test_equations.py."""

import json
import unittest
from unittest.mock import patch

from equations import REGISTER, revision, validate


class RegisterTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(REGISTER.read_text())

    def test_incomplete_review(self):
        self.data["equations"][0]["reviewer"] = "Reviewer"
        with self.assertRaises(AssertionError):
            validate(self.data)

    def test_stale_metadata(self):
        self.data["equations"][0]["version"] += 1
        self.assertNotEqual(revision(self.data), self.data["revision"])

    def test_stale_implementation(self):
        original = type(REGISTER).read_bytes

        def changed(path):
            return original(path) + (b" " if path.name == "radio.rs" else b"")

        with patch.object(type(REGISTER), "read_bytes", changed):
            self.assertNotEqual(revision(self.data), self.data["revision"])

    def test_bad_scale(self):
        self.data["variables"]["f"]["to_si"] = "1000"
        with self.assertRaises(AssertionError):
            validate(self.data)

    def test_bad_dimension(self):
        self.data["variables"]["f"]["si"] = "s"
        with self.assertRaises(AssertionError):
            validate(self.data)

    def test_heat_sign(self):
        heat = next(e for e in self.data["equations"] if e["definition"] == "trapezoid")
        heat["expression_si"] = "-(" + heat["expression_si"] + ")"
        with self.assertRaises(AssertionError):
            validate(self.data)

    def test_duplicate_thermal_column(self):
        self.data["equations"][-1]["fixture_column"] = 15
        with self.assertRaises(AssertionError):
            validate(self.data)

    def test_missing_proof(self):
        self.data["equations"][0]["theorem"] = "nonexistent"
        with self.assertRaises(AssertionError):
            validate(self.data)

    def test_bad_expression(self):
        self.data["equations"][0]["expression_si"] = "f()"
        with self.assertRaises(ValueError):
            validate(self.data)


if __name__ == "__main__":
    unittest.main()
