"""Synthetic metadata only. No executable payloads or external files required."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from fmi_inventory import XML_LIMIT, description, inspect, metadata


XML = b"""<fmiModelDescription fmiVersion="2.0" modelName="Synthetic" guid="example">
<CoSimulation modelIdentifier="Synthetic" canHandleVariableCommunicationStepSize="true"/>
<UnitDefinitions><Unit name="K"><BaseUnit K="1"/></Unit></UnitDefinitions>
<TypeDefinitions><SimpleType name="Temperature"><Real unit="K"/></SimpleType></TypeDefinitions>
<DefaultExperiment startTime="0" stopTime="1" stepSize="0.001"/>
<ModelVariables>
<ScalarVariable name="u" valueReference="0" causality="input"><Real start="300"/></ScalarVariable>
<ScalarVariable name="y" valueReference="7" causality="output"><Real declaredType="Temperature"/></ScalarVariable>
</ModelVariables>
<ModelStructure><Outputs><Unknown index="2"/></Outputs></ModelStructure>
</fmiModelDescription>"""


def archive(extra="resources/ignored.txt", xml=XML):
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as z:
        z.writestr("modelDescription.xml", xml)
        z.writestr(extra, "synthetic sentinel")
    return buffer.getvalue()


class InventoryTest(unittest.TestCase):
    def test_only_description_opened(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.fmu"
            raw = archive()
            path.write_bytes(raw)
            opened = []
            original = ZipFile.open

            def record(z, entry):
                opened.append(entry.filename)
                return original(z, entry)

            with patch.object(ZipFile, "open", record):
                result = inspect(path)
            self.assertEqual(opened, ["modelDescription.xml"])
            self.assertEqual(list(path.parent.iterdir()), [path])
            self.assertFalse(result["executed"])
            self.assertEqual(result["archive_sha256"], sha256(raw).hexdigest())
            self.assertEqual(result["xml_sha256"], sha256(XML).hexdigest())
            self.assertEqual(result["outputs"], [2])
            self.assertEqual(result["variables"][1]["valueReference"], 7)
            self.assertEqual(result["variables"][1]["unit"], "K")
            self.assertEqual(result["missingPortUnits"], ["u"])
            self.assertEqual(result["defaultExperiment"]["stepSize"], 0.001)
            self.assertTrue(result["capabilities"]["canHandleVariableCommunicationStepSize"])
            path.write_bytes(archive("resources/different.txt"))
            revised = inspect(path)
            self.assertNotEqual(result["archive_sha256"], revised["archive_sha256"])
            self.assertEqual(result["xml_sha256"], revised["xml_sha256"])

    def test_bad_members(self):
        link = ZipInfo("resources/link")
        link.external_attr = 0o120777 << 16
        for name in ["../outside", "dir//file", "/absolute", "C:/example", "MODELDESCRIPTION.XML", link]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                description(archive(name))
        for raw in (archive("a/b").replace(b"a/b", b"a\\b"), archive()[:-1], archive(xml=b"x" * (XML_LIMIT+1)), b"not a zip"):
            with self.assertRaises(ValueError):
                description(raw)

    def test_xml_limits(self):
        for invalid in [b"<!DOCTYPE x>" + XML, b"<?include file?>" + XML,
                        b"<x>" * 40 + b"</x>" * 40, b"<r>" + b"<x/>"*25000 + b"</r>"]:
            with self.assertRaises(ValueError):
                metadata(invalid)

    def test_inconsistent_contracts(self):
        for old, new in [(b'Version="2.0"', b'Version="3.0"'), (b'CoSimulation', b'ModelExchange'),
                         (b'index="2"', b'index="7"'), (b'unit="K"', b'unit="C"'),
                         (b'name="y"', b'name="u"'), (b'="7"', b'="0"'), (b'="7"', b'="4294967296"'),
                         (b'="true"', b'="maybe"'), (b'="0.001"', b'="1e-999"'),
                         (b'="0.001"', b'="0"'), (b'="0.001"', b'="NaN"'),
                         (b'="0.001"', b'="1e500"'), (b'stopTime="1"', b'stopTime="0"'),
                         (b'declaredType="Temperature"', b'declaredType="Other"')]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                metadata(XML.replace(old, new))


if __name__ == "__main__":
    unittest.main()
