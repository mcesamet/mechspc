"""Offline protocol, file and command-line contracts. No external packages needed."""

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.industrial.archive import RunWriter
from tools.industrial.audit import audit
from tools.industrial.capture import Capture, Full
from tools.industrial.live import prepare
from tools.industrial.mapping import configuration, parse
from tools.industrial.profiles import connections
from tools.industrial.translate import translate

EXAMPLES = Path(__file__).resolve().parents[1] / "docs/examples"
MAP = EXAMPLES / "industrial.json"
EVENTS = EXAMPLES / "industrial.ndjson"


class Industrial(unittest.TestCase):
    def setUp(self):
        self.sources = configuration(MAP.read_text(encoding="utf-8"))
        self.frames = [parse(line)["frame"] for line in EVENTS.read_text().splitlines()][:4]

    def test_offline_matches_browser_fixture(self):
        cap = Capture(self.sources)
        with EVENTS.open("rb") as f:
            cap.offline(f)
        got = parse(cap.finish())
        want = parse((EXAMPLES / "industrial-capture.json").read_text(encoding="utf-8"))
        for doc in (got, want):
            for packet in doc["packets"]:
                packet["raw"] = parse(packet["raw"])
        self.assertEqual(got, want)
        self.assertEqual(len(got["packets"]), 18)
        self.assertEqual([p["raw"]["value"] for p in got["packets"][-6:]], [2250, -0.27, 24, 3.5, 38.2, 270])

    def test_config_rejects_writes_ambiguity_and_surprises(self):
        for index, change in [
            (0, {"function": 6}), (0, {"function": 16}), (0, {"address": 65535}),
            (0, {"count": 126}), (0, {"unit_id": 0}), (0, {"value": 42}),
            (0, {"period_ms": 0}), (0, {"host": "user:pass@host"}),
            (1, {"topic": "bench/+"}), (1, {"topic": "#"}), (1, {"tls": 0}),
            (1, {"password": "forbidden"}), (1, {"device": "Drive"}),
            (2, {"endpoint": "opc.tcp://name@localhost:4840"}), (2, {"node": "ns=2;i=-1"}),
            (3, {"frame_id": 2048}), (3, {"length": 9}), (3, {"interface": ""}),
            (3, {"length": True}), (3, {"protocol": "shell"}),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                cfg = parse(MAP.read_text(encoding="utf-8"))
                cfg["sources"][index].update(change)
                configuration(json.dumps(cfg))
        for change in [{"byte": -1}, {"byte": 3}, {"type": "f64"}, {"order": "invalid"},
                       {"scale": 0}, {"bias": True}, {"u": -1}, {"unit": " V"}, {"channel": "Torque"}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                cfg = parse(MAP.read_text(encoding="utf-8"))
                cfg["sources"][0]["channels"][0].update(change)
                configuration(json.dumps(cfg))
        with self.assertRaises(ValueError):
            parse('{"field":1,"field":2}')

    def test_no_plaintext_network_by_default(self):
        for key in ("Drive", "Supply", "Bearing"):
            source = deepcopy(self.sources[key])
            if key == "Bearing":
                source["endpoint"] = "opc.tcp://lab.example:4840"
            else:
                source["host"] = "lab.example"
            with patch("tools.industrial.live.import_module") as client:
                with self.assertRaises(ValueError):
                    prepare({key: source}, False)
                client.assert_not_called()
                prepare({key: source}, True)
                client.assert_called_once()

    def test_connection_profiles_are_explicit_scoped_and_separate(self):
        raw = parse(MAP.read_text(encoding="utf-8"))
        raw["sources"][1]["profile"] = "TEST"
        with self.assertRaises(ValueError):
            configuration(json.dumps(raw))  # No credentials on cleartext MQTT.
        raw["sources"][1]["tls"] = True
        sources = configuration(json.dumps(raw))
        with self.assertRaises(ValueError):
            connections(sources, None)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "connection.json"

            def load(options):
                path.write_text(json.dumps({"format": "mechspc.profiles/1", "profiles": {"TEST": options}}))
                return connections(sources, path)

            broker = {"host": "127.0.0.1", "port": 1883, "username": "reader"}
            for opts in [broker, broker | {"host": "another.example"}, broker | {"port": 1884},
                         broker | {"password": "forbidden"}, broker | {"ca": "../unknown"}]:
                with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
                    load(opts)
            with patch.dict(os.environ, {"MECHSPC_TEST_MQTT_PASSWORD": "test-only"}):
                options = load(broker)
                self.assertEqual(options["Supply"]["password"], "test-only")
                self.assertEqual(list(options), ["Supply"])
                for changes in [{"host": "other.example"}, {"port": 8883}, {"password": "forbidden"}]:
                    with self.assertRaises(ValueError):
                        load(broker | changes)
            cap = Capture(sources)
            with EVENTS.open("rb") as f:
                cap.offline(f)
            self.assertNotIn("test-only", cap.finish())
            self.assertNotIn("reader", cap.finish())

    def test_binary_order_calibration_and_nonfinite(self):
        s = self.sources["Drive"]
        s["channels"] = [dict(s["channels"][0], type="f32", order="word-swap", scale=2,
                              bias=-1, u=0.02, calibration="TEST")]
        r, = translate(s, {"registers": [0, 0x3fc0]}, 7, 543)
        self.assertEqual((r["value"], r["u"], r["calibration"], r["t_us"]), (2, 0.02, "TEST", 543))
        self.assertNotIn("uncertainty_us", r)
        with self.assertRaises(ValueError):
            translate(s, {"registers": [0, 0x7fc0]}, 7, 543)
        s["channels"][0].update(type="i32", order="little")
        r, = translate(s, {"registers": [0xfeff, 0xffff]}, 7, 543)
        self.assertEqual(r["value"], -5)

    def test_malformed_frames_never_leave_half_a_batch(self):
        cap = Capture(self.sources)
        for index, change in [
            (0, {"registers": [1]}), (0, {"registers": [1, 65536]}),
            (1, {"topic": "elsewhere"}), (1, {"retained": True}),
            (2, {"node": "ns=1;i=100"}), (2, {"source_us": -1}), (2, {"status": 0x40000000}),
            (2, {"value": [1]}), (2, {"status": False}), (3, {"data": "ffaa00"}),
            (3, {"data": "ffgg"}), (3, {"extended": True}), (3, {"frame_id": 384}),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                cap.receive(list(self.sources)[index], self.frames[index] | change)
        for payload in ['{}', '{"volts":1,"volts":2}', '{"amps":NaN}', 'x' * 4097]:
            with self.assertRaises(ValueError):
                cap.receive("Supply", self.frames[1] | {"payload": payload})
        self.assertFalse(cap.packets)
        with self.assertRaises(ValueError):
            cap.finish()

    def test_mqtt_source_clock_requires_complete_safe_bounds(self):
        source = self.sources["Supply"]
        payload = {"volts": 24, "amps": 2.1, "t_us": 40, "seq": 7}
        for change in [{"seq": True}, {"t_us": 2**53}, {"offset_us": 0},
                       {"uncertainty_us": 0}, {"uncertainty_us": 41, "offset_us": 0},
                       {"volts": 1e31}, {"amps": None}, {"amps": "2.1"}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                translate(source, self.frames[1] | {"payload": json.dumps(payload | change)}, 0, 100)
        source["source_time"] = False
        with self.assertRaises(ValueError):
            translate(source, self.frames[1], 0, 100)
        a, b = translate(source, self.frames[1] | {"payload": '{"volts":10,"amps":1}'}, 3, 200)
        self.assertEqual((a["clock"], a["t_us"], b["seq"]), ("MQTT gateway receipt", 200, 3))
        self.assertNotIn("offset_us", a)

    def test_offline_never_fabricates_receipt_or_elapsed_time(self):
        for changes in [{"elapsed_ms": None}, {"received_us": None},
                        {"elapsed_ms": None, "received_us": None}, {"received_us": False}]:
            cap = Capture(self.sources)
            event = parse(EVENTS.read_bytes().splitlines()[0]) | changes
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "Event 1"):
                cap.offline(BytesIO(json.dumps(event).encode()))
            self.assertFalse(cap.packets)

    def test_stream_envelope_and_capacity(self):
        stream = BytesIO()
        cap = Capture({"Drive": self.sources["Drive"]}, stream)
        cap.receive("Drive", self.frames[0], received_us=100, elapsed_ms=4)
        header, *packets = map(parse, stream.getvalue().splitlines())
        self.assertEqual(header["format"], "mechspc.stream/1")
        self.assertEqual(header["expected_channels"], 2)
        self.assertRegex(header["run"], "^[a-f0-9]{32}$")
        self.assertEqual(packets, parse(cap.finish())["packets"])
        with self.assertRaises(ValueError):
            cap.receive("Drive", self.frames[0], received_us=101, elapsed_ms=3)
        for _ in range(2499):
            cap.receive("Drive", self.frames[0], received_us=105, elapsed_ms=5)
        with self.assertRaises(Full):
            cap.receive("Drive", self.frames[0], received_us=106, elapsed_ms=6)
        self.assertEqual(len(cap.packets), 5000)
        self.assertEqual(cap.counts["Drive"], 2500)

    def test_cli_exclusive_output_and_mode_guards(self):
        def run(*args):
            return subprocess.run([sys.executable, "-m", "tools.industrial", MAP, *args],
                                  capture_output=True, timeout=10)

        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run.json"
            self.assertEqual(run("--check").returncode, 0)
            self.assertNotEqual(run("--events", EVENTS, "--stream", out, "--output", out).returncode, 0)
            self.assertNotEqual(run("--live", "--seconds", "0", "--output", out).returncode, 0)
            self.assertNotEqual(run("--events", MAP, "--output", out).returncode, 0)
            self.assertFalse(out.exists())
            self.assertEqual(run("--events", EVENTS, "--output", out).returncode, 0)
            self.assertEqual(len(parse(out.read_bytes())["packets"]), 18)
            out.write_bytes(b"keep me")
            self.assertNotEqual(run("--events", EVENTS, "--output", out).returncode, 0)
            self.assertEqual(out.read_bytes(), b"keep me")

    def test_archive_preserves_source_bytes_and_requires_new_files(self):
        with tempfile.TemporaryDirectory() as folder:
            events = Path(folder) / "source.ndjson"
            target = Path(folder) / "run.mechspc-run"
            # A file from Windows, including an unterminated final line.
            raw = b"\r\n".join(EVENTS.read_bytes().splitlines())
            events.write_bytes(raw)
            cmd = [sys.executable, "-m", "tools.industrial", MAP, "--events", events, "--archive", target]
            for args in (["--limit-mib", "0"], ["--limit-mib", "1025"], ["--output", target]):
                self.assertNotEqual(subprocess.run(cmd + args, capture_output=True).returncode, 0)
                self.assertFalse(target.exists())
            subprocess.run(cmd, capture_output=True, check=True)
            saved = target.read_bytes()
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(saved, target.read_bytes())
            if os.name != "nt":
                self.assertEqual(target.stat().st_mode & 0o077, 0)
            first, second, *rows, last = saved.splitlines(keepends=True)
            previous = None
            for item in (first, second, last):
                record, digest = parse(item)
                self.assertEqual(record.get("previous"), previous)
                self.assertEqual(digest, sha256(item[1:item.rindex(b',"')]).hexdigest())
                previous = digest
            self.assertEqual(parse(first)[0]["mapping_sha256"], sha256(MAP.read_bytes()).hexdigest())
            self.assertEqual(parse(second)[0]["sha256"], sha256(b"".join(rows)).hexdigest())
            self.assertEqual(parse(last)[0]["end"], "offline")
            self.assertEqual(parse(last)[0]["packets"], 18)
            self.assertEqual("".join(parse(row)["event"] for row in rows).encode(), raw)
            verified = subprocess.run([sys.executable, "-m", "tools.industrial", MAP, "--verify-archive",
                                       target], capture_output=True, check=True)
            self.assertEqual(parse(verified.stdout)["index_sha256"], previous)
            with self.assertRaisesRegex(ValueError, "Mapping checksum"):
                audit(BytesIO(saved), MAP.read_bytes() + b" ", self.sources)
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                audit(BytesIO(saved[:-10]), MAP.read_bytes(), self.sources)
            prefix = audit(BytesIO(saved[:-10]), MAP.read_bytes(), self.sources, recover=True)
            self.assertEqual((prefix["end"], prefix["packets"]), ("interrupted", 18))
            self.assertEqual(prefix["ignored_bytes"], len(last) - 10)
            corrupt = saved.replace(b"2150", b"2000", 1)
            with self.assertRaisesRegex(ValueError, "Block checksum"):
                audit(BytesIO(corrupt), MAP.read_bytes(), self.sources, recover=True)

    def test_retranslate_detects_a_wrong_value_even_when_hashes_are_consistent(self):
        with tempfile.TemporaryFile("w+b") as target:
            class Changed(RunWriter):
                def append(self, event, packets):
                    packets[0]["raw"] = packets[0]["raw"].replace("2150", "2000")
                    super().append(event, packets)

            writer = Changed(target, MAP.read_bytes(), 6, False, 1)
            capture = Capture(self.sources, archive=writer)
            capture.offline(BytesIO(EVENTS.read_bytes()))
            writer.finish("offline")
            with self.assertRaisesRegex(ValueError, "Translation mismatch at frame 1"):
                audit(target, MAP.read_bytes(), self.sources, recover=True)

    def test_archive_continues_past_stream_and_commits_whole_frames(self):
        with tempfile.TemporaryFile("w+b") as target:
            stream = BytesIO()
            writer = RunWriter(target, b"map", 2, True, 2)
            cap = Capture({"Drive": self.sources["Drive"]}, stream, writer)
            for i in range(2800):
                cap.receive("Drive", self.frames[0], elapsed_ms=i, received_us=i * 1000)
            writer.finish("duration")
            self.assertEqual((writer.frames, writer.packets, cap.total), (2800, 5600, 5600))
            self.assertEqual(len(cap.packets), 5000)
            self.assertIsNone(cap.stream)
            lines = stream.getvalue().splitlines()
            self.assertEqual(len(lines), 5002)
            self.assertEqual(parse(lines[0])["run"], writer.run)
            self.assertEqual(parse(lines[-1]), {"end": "limit", "packets": 5000})
            target.seek(0)
            target.readline()
            frames = 0
            while True:
                record, _ = parse(target.readline())
                if "end" in record:
                    self.assertEqual(record["end"], "duration")
                    break
                data = target.read(record["bytes"])
                self.assertEqual(record["sha256"], sha256(data).hexdigest())
                for line in data.splitlines():
                    row = parse(line)
                    self.assertEqual(parse(row["event"])["frame"], self.frames[0])
                    self.assertEqual([parse(p["raw"])["seq"] for p in row["packets"]], [frames, frames])
                    frames += 1
            self.assertEqual(frames, 2800)

    def test_archive_retention_limit_and_error_footer(self):
        with tempfile.TemporaryFile("w+b") as target:
            writer = RunWriter(target, b"map", 2, False, 1)
            cap = Capture({"Drive": self.sources["Drive"]}, archive=writer)
            event = EVENTS.read_bytes().splitlines()[0] + b"\n"
            self.assertEqual(cap.offline(BytesIO(event * 3000)), "limit")
            self.assertFalse(cap.packets)
            writer.finish("limit")
            self.assertLessEqual(target.tell(), 1024 ** 2)
            self.assertGreater(target.tell(), 1000000)
            self.assertEqual(writer.packets, cap.total)
            self.assertEqual(writer.frames * 2, cap.total)
            target.seek(0)
            self.assertEqual(parse(target.readlines()[-1])[0]["end"], "limit")
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "failure.mechspc-run"
            events = Path(folder) / "bad.ndjson"
            events.write_bytes(EVENTS.read_bytes().rstrip() + b"\n{}\n")
            bad = subprocess.run([sys.executable, "-m", "tools.industrial", MAP, "--events", events,
                                  "--archive", target], capture_output=True)
            self.assertNotEqual(bad.returncode, 0)
            footer = parse(target.read_bytes().splitlines()[-1])[0]
            self.assertEqual((footer["end"], footer["packets"]), ("error", 18))

    def test_failed_sync_does_not_append_a_success_marker(self):
        with tempfile.TemporaryFile("w+b") as target:
            writer = RunWriter(target, b"map", 2, True, 1)
            cap = Capture({"Drive": self.sources["Drive"]}, archive=writer)
            cap.receive("Drive", self.frames[0])
            with patch("tools.industrial.archive.os.fsync", side_effect=OSError), self.assertRaises(OSError):
                writer.flush()
            writer.finish("error")
            target.seek(0)
            self.assertNotIn(b'"end":', target.read())

    def test_clock_exchanges_and_hardware_trigger(self):
        from tools.industrial.clock import reference, validate

        cases = {"ntp": (2120, 1800000000000110, 81), "ptp": (1100, 1800000000000104, 21)}
        study = parse((EXAMPLES / "clock-study.json").read_bytes())
        for method, result in cases.items():
            data = parse((EXAMPLES / (method + ".json")).read_bytes())
            sync = reference(data)
            self.assertEqual((sync["anchor_us"], sync["utc_us"], sync["uncertainty_us"]), result)
            self.assertIn(sync, [parse(p["raw"])["sync"] for p in study["packets"]])
            run = subprocess.run([sys.executable, "-m", "tools.industrial.clock"],
                                 input=json.dumps(data), text=True, capture_output=True, check=True)
            self.assertEqual(parse(run.stdout), sync)
            for change in [{"t1": -1}, {"t2": data["t3"] + 1}, {"t3": 0}, {"method": "gps"},
                           {"t1": 1, "t2": 2, "t3": 10, "t4": 3},
                           {"rate_ppb": 1000001}, {"residual_ppb": -1},
                           {"valid_for_us": 86400000001}, {"uncertainty_us": 1.2}]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    reference(dict(data, **change))
            for change in [{"event": "extra"}, {"method": "trigger"}, {"method": "n/a"},
                           {"anchor_us": -1}, {"utc_us": 0}, {"reference": " no"}]:
                with self.assertRaises(ValueError):
                    validate(dict(sync, **change))
            with self.assertRaises(ValueError):
                validate(sync, sync["anchor_us"] - 1)
        event = dict(sync, method="trigger", event="rising-3")
        self.assertEqual(reference(event), event)
        bad = subprocess.run([sys.executable, "-m", "tools.industrial.clock"],
                             input=b" " * 4097, capture_output=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn(b"4096", bad.stderr)

    def test_only_source_clock_metadata_is_accepted(self):
        from tools.industrial.clock import reference

        sync = reference(parse((EXAMPLES / "ptp.json").read_bytes()))
        source = self.sources["Supply"]
        frame = self.frames[1]
        payload = dict(parse(frame["payload"]), seq=1, t_us=1200, sync=sync)
        for key in ("offset_us", "uncertainty_us"):
            payload.pop(key, None)

        def receive(src, **changes):
            return translate(src, dict(frame, payload=json.dumps(dict(payload, **changes))), 0, 0)

        for reading in receive(source):
            self.assertEqual(reading["sync"], sync)
            self.assertNotIn("offset_us", reading)
        self.assertEqual(receive(source, t_us=4000000000)[0]["sync"], sync)
        for change in [{"offset_us": 0}, {"uncertainty_us": 0}, {"sync": None}, {"t_us": 1}]:
            with self.assertRaises(ValueError):
                receive(source, **change)
        with self.assertRaises(ValueError):
            receive(dict(source, source_time=False))
        doc = parse(MAP.read_bytes())
        node = doc["sources"][2]
        node["sync"] = sync
        opc = configuration(json.dumps(doc))["Bearing"]
        self.assertEqual(translate(opc, dict(self.frames[2], source_us=1200), 0, 0)[0]["sync"], sync)
        node["sync"] = dict(sync, method="trigger", event="edge")
        with self.assertRaises(ValueError):
            configuration(json.dumps(doc))
        del node["sync"]
        doc["sources"][1]["channels"][0]["field"] = "sync"
        with self.assertRaises(ValueError):
            configuration(json.dumps(doc))
