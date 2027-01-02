"""Ephemeral local keys and synthetic data. No signature becomes release evidence."""
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tools import equations
from .packet import digest, encode, engineering
from .records import assess, parse
from .templates import prepare


class Trial:
    def __init__(self, root, packet):
        self.root, self.packet = root, packet
        self.folder = root / "reviews"
        self.subject = next(iter(packet["subjects"]))
        prepare(packet, root, equations.ROOT)
        self.authority = parse((root / "authority.template.json").read_bytes())
        self.authority.update(from_s=100, until_s=300)
        self.keys = {}
        for entry in self.authority["principals"]:
            key = Ed25519PrivateKey.generate()
            role = entry["role"]
            self.keys[role] = key
            entry.update(id=role, name="Fixture " + role, subjects=list(packet["subjects"]),
                         public_key=key.public_key().public_bytes_raw().hex())
        self.reissue()

    def reissue(self):
        raw = encode(self.authority)
        (self.root / "authority.json").write_bytes(raw)
        self.pin = digest(raw)

    def blob(self, raw):
        checksum = digest(raw)
        (self.root / "evidence" / checksum).write_bytes(raw)
        return checksum

    def record(self, subject=None, **changes):
        subject = subject or self.subject
        body = parse((self.root / "templates" / (subject + ".json")).read_bytes())
        body.update(authority_sha256=self.pin, owner="owner", reviewer="reviewer", decision="accept", reviewed_s=150)
        body["evidence"] = {k: self.blob(b"test only " + k.encode()) for k in body["evidence"]}
        body.update(changes)
        raw = encode(body)
        (self.folder / f"{subject}.json").write_bytes(raw)
        for role, key in self.keys.items():
            (self.folder / f"{subject}.{role}.sig").write_bytes(key.sign(raw))
        return body

    def report(self):
        return assess(self.packet, self.root, self.pin, now=200)


class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = engineering(dict(commit="a"*40, tree="b"*40))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.case = Trial(Path(tmp.name) / "private", self.packet)

    def test_real_register_and_absent_reviews(self):
        report = assess(self.packet, now=200)
        self.assertEqual((report["status"], report["accepted"], report["expected"]), ("blocked", 0, 23))
        self.assertEqual(report, self.case.report())
        self.assertEqual(len(list((self.case.root / "templates").iterdir())), 23)
        self.assertEqual(self.packet["subjects"]["physics.wave"]["column"], 15)
        with patch.object(equations, "revision", return_value="stale"):
            with self.assertRaisesRegex(ValueError, "Stale"):
                engineering({})
        with self.assertRaises(FileExistsError):
            prepare(self.packet, self.case.root, equations.ROOT)
        with self.assertRaises(ValueError):
            prepare(self.packet, equations.ROOT / "private", equations.ROOT)

    def test_complete_pairing_and_withdrawal(self):
        t = self.case
        for name in t.packet["subjects"]:
            t.record(name)
        self.assertEqual(t.report()["status"], "complete")
        for decision in ("withdraw", "dispute"):
            t.record(decision=decision)
            report = t.report()
            self.assertEqual((report["status"], report["accepted"]), ("blocked", 22))
        issue = dict(id="case-1", finding=t.blob(b"observation"), resolution=None)
        t.record(issues=[issue])
        self.assertEqual(t.report()["subjects"][t.subject]["status"], "unresolved")
        issue.update(resolution=t.blob(b"documented resolution"))
        t.record(issues=[issue])
        self.assertEqual(t.report()["status"], "complete")
        t.record(issues=[issue, issue])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            t.report()

    def test_authority_and_binding(self):
        t = self.case
        t.record()
        for now in (99, 300):
            with self.assertRaises(ValueError):
                assess(t.packet, t.root, t.pin, now=now)
        with self.assertRaisesRegex(ValueError, "authority"):
            assess(t.packet, t.root, "0"*64, now=200)
        with self.assertRaisesRegex(ValueError, "packet"):
            assess(dict(t.packet, source={"commit": "d"*40}), t.root, t.pin, now=200)
        original = copy.deepcopy(t.authority)
        for field in ("name", "public_key", "id"):
            t.authority = copy.deepcopy(original)
            first, second = t.authority["principals"]
            second[field] = first[field]
            t.reissue()
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                t.report()
        t.authority = copy.deepcopy(original)
        t.authority["principals"][1]["subjects"].remove(t.subject)
        t.reissue()
        t.record()
        with self.assertRaisesRegex(ValueError, "Unassigned"):
            t.report()

    def test_wrong_role_date_or_attachments(self):
        t = self.case
        for change in (dict(owner="reviewer"), dict(reviewer="owner"), dict(unknown=0),
                       dict(packet_sha256="0"*64), dict(authority_sha256="a"*64),
                       dict(reviewed_s=201), dict(reviewed_s=True), dict(evidence={}), dict(decision="ok")):
            t.record(**change)
            with self.assertRaises(ValueError):
                t.report()
        body = t.record()
        item = t.root / "evidence" / body["evidence"]["source_edition"]
        item.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "digest"):
            t.report()
        item.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            t.report()

    def test_exact_bytes_only(self):
        t = self.case
        t.record()
        body = t.folder / f"{t.subject}.json"
        body.write_bytes(body.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "signature"):
            t.report()
        t.record()
        sig = t.folder / f"{t.subject}.reviewer.sig"
        sig.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            t.report()
        sig.unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            t.report()
        t.record()
        (t.folder / "extra.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            t.report()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            parse(b'{"owner":"x","owner":"y"}')
