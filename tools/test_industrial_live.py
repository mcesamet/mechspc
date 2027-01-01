"""Real client libraries against disposable loopback peers and an in-memory CAN bus."""

import asyncio
from contextlib import suppress
from datetime import UTC, datetime
import ipaddress
import json
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.industrial import live
from tools.industrial.capture import Capture
from tools.industrial.mapping import configuration
from tools.industrial.profiles import connections
from tools.test_industrial import MAP


def certificates(folder, server_uri):
    # Disposable credentials for the two local peers. Nothing is checked in.
    from asyncua.crypto import cert_gen
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import ExtendedKeyUsageOID as Usage

    for name, uri, usage in [
        ("client", "urn:mechspc:test", Usage.CLIENT_AUTH),
        ("server", server_uri, Usage.SERVER_AUTH),
    ]:
        key = cert_gen.generate_private_key()
        cert = cert_gen.generate_self_signed_app_certificate(
            key, name, {}, [
                x509.UniformResourceIdentifier(uri), x509.DNSName(socket.gethostname()),
                x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
            ], [usage],
        )
        (folder / f"{name}-key.pem").write_bytes(cert_gen.dump_private_key_as_pem(key))
        (folder / f"{name}.pem").write_bytes(cert.public_bytes(Encoding.PEM))
        (folder / f"{name}.der").write_bytes(cert.public_bytes(Encoding.DER))


def profile(folder, source, settings):
    path = folder / "connections.json"
    path.write_text(json.dumps({"format": "mechspc.profiles/1", "profiles": {"TEST": settings}}))
    return connections({source["device"]: source}, path)[source["device"]]


class Clients(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        if sys.platform == "win32":
            # Match the gateway's Windows selector loop for aiomqtt.
            cls.addClassCleanup(asyncio.set_event_loop_policy, asyncio.get_event_loop_policy())
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    def setUp(self):
        self.sources = configuration(MAP.read_text(encoding="utf-8"))

    async def peer(self, handle, tls=None):
        done = asyncio.get_running_loop().create_future()

        async def serve(reader, writer):
            try:
                await asyncio.wait_for(handle(reader, writer), 12)
                done.set_result(None)
            except Exception as exc:
                done.set_exception(exc)
            finally:
                writer.close()
                with suppress(ConnectionResetError):
                    await writer.wait_closed()

        server = await asyncio.start_server(serve, "127.0.0.1", 0, ssl=tls)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)
        return server.sockets[0].getsockname()[1], done

    async def sample(self, source, **options):
        event = asyncio.Event()
        cap = Capture({source["device"]: source})

        def emit(frame):
            cap.receive(source["device"], frame)
            event.set()

        driver = live.DRIVERS[source["protocol"]][1]
        task = asyncio.create_task(driver(source, emit, **options))
        ready = asyncio.create_task(event.wait())
        try:
            await asyncio.wait([task, ready], timeout=8, return_when=asyncio.FIRST_COMPLETED)
            if task.done():
                await task
            self.assertTrue(event.is_set(), "No sample arrived")
            await asyncio.sleep(0.25)
        finally:
            task.cancel()
            ready.cancel()
            await asyncio.gather(ready, return_exceptions=True)
            with self.assertRaises(asyncio.CancelledError):
                await task
        return [json.loads(p["raw"]) for p in cap.packets]

    async def test_modbus_cli_and_only_configured_reads(self):
        for function in (3, 4):
            replies = []
            async def serve(reader, writer):
                while True:
                    try:
                        prefix = await reader.read(1)
                    except ConnectionResetError:
                        # A duration-limited client can reset between complete exchanges on macOS.
                        if not replies:
                            raise
                        return
                    if not prefix:
                        return
                    request = prefix + await reader.readexactly(11)
                    self.assertEqual(request[2:], struct.pack(">HHBBHH", 0, 6, 1, function, 20, 2))
                    writer.write(request[:2] + struct.pack(">HHBBBHH", 0, 7, 1, function, 4, 2300, 65500))
                    await writer.drain()
                    replies.append(request[:2])

            port, done = await self.peer(serve)
            source = self.sources["Drive"] | {"port": port, "function": function}
            with tempfile.TemporaryDirectory() as folder:
                cfg, stream, out = (Path(folder) / f for f in ("map.json", "run.ndjson", "run.json"))
                cfg.write_text(json.dumps({"format": "mechspc.industrial/1", "sources": [source]}))
                process = await asyncio.to_thread(
                    subprocess.run, [
                        sys.executable, "-m", "tools.industrial", cfg, "--live", "--seconds", "2",
                        "--output" if function == 3 else "--archive", out, "--stream", stream,
                    ], capture_output=True, timeout=20,
                )
                self.assertEqual(process.returncode, 0, process.stderr)
                await asyncio.wait_for(done, 3)
                header, *packets, end = map(json.loads, stream.read_bytes().splitlines())
                self.assertGreaterEqual(len(packets), 2)
                self.assertIn(2 * len(replies) - len(packets), (0, 2))
                self.assertEqual(header["format"], "mechspc.stream/1")
                self.assertEqual(end, {"end": "duration", "packets": len(packets)})
                if function == 3:
                    self.assertEqual(packets, json.loads(out.read_bytes())["packets"])
                else:
                    rows = list(map(json.loads, out.read_bytes().splitlines()))
                    self.assertEqual(rows[0][0]["run"], header["run"])
                    self.assertEqual(rows[0][0]["mode"], "live")
                    self.assertEqual(rows[-1][0]["end"], "duration")
                    frames = [r for r in rows if isinstance(r, dict)]
                    self.assertEqual(packets, [p for r in frames for p in r["packets"]])
                    for row in frames:
                        self.assertEqual(json.loads(row["event"])["frame"], {"registers": [2300, 65500]})
                self.assertEqual([json.loads(p["raw"])["value"] for p in packets[:2]], [2300, -0.36])

    async def test_mqtt_exact_subscription_no_publish_or_retained_snapshot(self):
        async def serve(reader, writer):
            async def packet():
                kind, size = await reader.readexactly(2)
                self.assertLess(size, 128)
                return kind, await reader.readexactly(size)

            kind, connect = await packet()
            self.assertEqual(kind, 0x10)
            self.assertTrue(connect.startswith(b"\x00\x04MQTT\x04\x02"))
            writer.write(b"\x20\x02\x00\x00")
            kind, subscribe = await packet()
            self.assertEqual(kind, 0x82)
            topic = b"\x00\x0cbench/supply"
            self.assertEqual(subscribe[2:], topic + b"\x00")
            writer.write(b"\x90\x03" + subscribe[:2] + b"\x00")
            for kind, payload in [(0x31, b"obsolete"), (0x30, b'{"volts":24,"amps":3,"seq":8,"t_us":550}')]:
                writer.write(bytes([kind, len(topic + payload)]) + topic + payload)
            await writer.drain()
            self.assertEqual(await packet(), (0xe0, b""))

        port, done = await self.peer(serve)
        got = await self.sample(self.sources["Supply"] | {"port": port})
        await asyncio.wait_for(done, 3)
        self.assertEqual([(p["value"], p["seq"], p["t_us"]) for p in got], [(24, 8, 550), (3, 8, 550)])

    async def test_mqtt_mutual_tls_and_device_scoped_options(self):
        async def serve(reader, writer):
            self.assertTrue(writer.get_extra_info("peercert"))
            kind, size = await reader.readexactly(2)
            self.assertEqual(kind, 0x10)
            await reader.readexactly(size)
            writer.write(b"\x20\x02\x00\x00")
            kind, size = await reader.readexactly(2)
            self.assertEqual(kind, 0x82)
            request = await reader.readexactly(size)
            writer.write(b"\x90\x03" + request[:2] + b"\x00")
            body = b'\x00\x0cbench/supply{"volts":23,"amps":2,"seq":5,"t_us":100}'
            writer.write(bytes([0x30, len(body)]) + body)
            await writer.drain()
            self.assertEqual(await reader.readexactly(2), b"\xe0\x00")

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            certificates(folder, "urn:mechspc:broker")
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(folder / "server.pem", folder / "server-key.pem")
            tls.load_verify_locations(cafile=folder / "client.pem")
            tls.verify_mode = ssl.CERT_REQUIRED
            port, done = await self.peer(serve, tls)
            source = self.sources["Supply"] | {"port": port, "tls": True, "profile": "TEST"}
            options = profile(folder, source, {
                "host": "127.0.0.1", "port": port, "ca": "server.pem",
                "client_certificate": "client.pem", "client_key": "client-key.pem",
            })
            self.assertTrue(options["tls_context"].check_hostname)
            got = await self.sample(source, **options)
            await asyncio.wait_for(done, 3)
            self.assertEqual([p["value"] for p in got], [23, 2])

    async def test_opcua_signed_encrypted_channel_and_pinned_peer(self):
        from asyncua import Server, ua

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            endpoint = f"opc.tcp://127.0.0.1:{sock.getsockname()[1]}/secure/"
        server = Server()
        await server.init()
        server.set_endpoint(endpoint)
        server.set_security_policy([ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt])
        ns = await server.register_namespace("urn:mechspc:fixture")
        variable = await server.nodes.objects.add_variable(ns, "Temperature", 39.25)
        await variable.write_value(39.25)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            certificates(folder, server.get_application_uri())
            await server.load_certificate(folder / "server.der")
            await server.load_private_key(folder / "server-key.pem")
            source = self.sources["Bearing"] | {
                "node": variable.nodeid.to_string(), "endpoint": endpoint, "profile": "TEST",
            }
            settings = {
                "endpoint": endpoint, "application_uri": "urn:mechspc:test",
                "client_certificate": "client.der", "client_key": "client-key.pem",
                "server_certificate": "server.der",
            }
            async with server:
                got = await self.sample(source, **profile(folder, source, settings))
                self.assertEqual([p["value"] for p in got], [39.25])
                wrong = profile(folder, source, settings | {"server_certificate": "client.der"})
                sources = {"Bearing": source}
                cap = Capture(sources)
                # A deliberate mismatch makes the isolated server reject the handshake.
                with self.assertRaisesRegex(ValueError, "opcua source stopped"):
                    await live.collect(sources, cap, 8, {"Bearing": wrong})
                self.assertFalse(cap.packets)

    async def test_opcua_preserves_source_time_and_ignores_cached_polls(self):
        from asyncua import Server, ua

        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            endpoint = f"opc.tcp://127.0.0.1:{sock.getsockname()[1]}/bench/"
        server = Server()
        await server.init()
        server.set_endpoint(endpoint)
        server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
        ns = await server.register_namespace("urn:mechspc:fixture")
        variable = await server.nodes.objects.add_variable(ns, "Temperature", 36.5)
        stamp = datetime(2024, 1, 1, 0, 0, 0, 123456, tzinfo=UTC)
        await variable.write_data_value(ua.DataValue.from_python(36.5, source_timestamp=stamp))
        async with server:
            got = await self.sample(self.sources["Bearing"] | {
                "node": variable.nodeid.to_string(), "endpoint": endpoint, "period_ms": 100,
            })
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]["value"], got[0]["t_us"]), (36.5, 1704067200123456))
        self.assertNotIn("offset_us", got[0])

    async def test_can_standard_and_extended_filters_and_cancellation(self):
        import can

        factory = can.Bus
        for extended in (False, True):
            source = self.sources["Encoder"] | {"extended": extended}
            with factory(interface="virtual", channel="fixture", ignore_config=True) as sender:
                def virtual(**settings):
                    self.assertEqual(settings.pop("interface"), "socketcan")
                    self.assertEqual(settings.pop("channel"), "vcan0")
                    self.assertFalse(settings["receive_own_messages"])
                    bus = factory(interface="virtual", channel="fixture", **settings)
                    for ident, ext in [(386, extended), (385, not extended), (385, extended)]:
                        sender.send(can.Message(arbitration_id=ident, is_extended_id=ext, data=[0x84, 3]))
                    return bus

                with patch.object(can, "Bus", virtual):
                    got = await self.sample(source)
            self.assertEqual([p["value"] for p in got], [90])
            self.assertEqual(got[0]["clock"], "CAN interface receipt")

    async def test_concurrent_sources_keep_batch_times_and_stop_at_the_boundary(self):
        observed = set()
        closed = set()

        async def generate(s, emit):
            frames = {
                "modbus": {"registers": [2000, 44]},
                "mqtt": {"topic": "bench/supply", "retained": False,
                         "payload": '{"t_us":400,"seq":3,"volts":22,"amps":3}'},
                "opcua": {"node": "ns=2;s=Temperature", "status": 0, "value": 42, "source_us": 400},
                "can": {"extended": False, "frame_id": 385, "timestamp_us": 400, "data": "0700"},
            }
            kind = s["protocol"]
            try:
                observed.add(kind)
                while True:
                    emit(frames[kind])
                    await asyncio.sleep(0)
            finally:
                closed.add(kind)

        drivers = {k: ("", generate) for k in live.DRIVERS}
        with patch.dict(live.DRIVERS, drivers):
            cap = Capture(self.sources)
            cap.size = 4_000_000 - 3000
            self.assertEqual(await live.collect(self.sources, cap, 2), "limit")
            self.assertEqual(observed, set(drivers))
            self.assertEqual(closed, observed)
            self.assertLessEqual(cap.size, 4_000_000)
            packets = json.loads(cap.finish())["packets"]
            for i, packet in enumerate(packets):
                reading = json.loads(packet["raw"])
                if reading["channel"] in ("Speed", "Voltage"):
                    self.assertEqual(packet["received_us"], packets[i+1]["received_us"])
                    self.assertEqual(packet["elapsed_ms"], packets[i+1]["elapsed_ms"])
                    self.assertEqual(reading["device"], json.loads(packets[i+1]["raw"])["device"])

    async def test_disconnect_stops_other_sources_without_leaking_payload(self):
        closed = asyncio.Event()

        async def wait(_, emit):
            try:
                await asyncio.Future()
            finally:
                closed.set()

        async def disconnect(_, emit):
            await asyncio.sleep(0)
            raise OSError("private data")

        sources = {k: self.sources[k] for k in ("Drive", "Supply")}
        with patch.dict(live.DRIVERS, {"modbus": ("", wait), "mqtt": ("", disconnect)}):
            with self.assertRaisesRegex(ValueError, r"^mqtt source stopped \(OSError\)$"):
                await live.collect(sources, Capture(sources), 3)
        self.assertTrue(closed.is_set())
