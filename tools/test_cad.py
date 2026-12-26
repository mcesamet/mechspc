import json
import tempfile
import unittest
from pathlib import Path
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from cad import convert, inspect_shape, dimensions


class CADTests(unittest.TestCase):
    def test_legacy_spacer(self):
        self.assertEqual(dimensions(dict(outer_mm=30,inner_mm=24,length_mm=20)),(30,24,20))

    def test_round_trip(self):
        for inner in (0, 24.25):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                design = dict(shape="window" if not inner else "spacer", inner_mm=inner,
                              outer_mm=30.75, length_mm=2.5)
                source = folder/"design.json"
                source.write_text(json.dumps({"design":design}))
                part = folder/"part.step"
                output = folder/"patch.json"
                convert(source, part)
                convert(part, output)
                patch = json.loads(output.read_text())
                self.assertEqual(patch["format"],"mechspc.patch/1")
                for k,v in design.items():
                    self.assertEqual(patch["changes"][k],v)
                with self.assertRaises(ValueError):
                    convert(source, part)

    def test_no_bounding_box_approximation(self):
        with self.assertRaises(ValueError):
            inspect_shape(BRepPrimAPI_MakeBox(10., 10., 5.).Shape())


if __name__ == "__main__":
    unittest.main()
