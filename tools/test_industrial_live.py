"""Real client libraries against disposable loopback peers and an in-memory CAN bus."""

import asyncio
from datetime import UTC, datetime
import json
from pathlib import Path
import socket
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.industrial import live
from tools.industrial.capture import Capture
from tools.industrial.mapping import configuration
from tools.test_industrial import MAP


class Clients(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.sources = configuration(MAP.read_text(encoding="utf-8"))

    async def peer(self, handle):
        done = asyncio.get_running_loop().create_future()

        async def serve(reader, writer):
            try:
                await asyncio.wait_for(handle(reader, writer), 12)
                done.set_result(None)
            except Exception as exc:
                done.set_exception(exc)
            finally:
                writer.close()
                await writer.wait_closed()

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)
        return server.sockets[0].getsockname()[1], done

    async def sample(self, source):
        event = asyncio.Event()
        cap = Capture({source["device"]: source})

        def emit(frame):
            cap.receive(source["device"], frame)
            event.set()

        driver = live.DRIVERS[source["protocol"]][1]
        task = asyncio.create_task(driver(source, emit))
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
            async def serve(reader, writer):
                while prefix := await reader.read(1):
                    request = prefix + await reader.readexactly(11)
                    self.assertEqual(request[2:], struct.pack(">HHBBHH", 0, 6, 1, function, 20, 2))
                    writer.write(request[:2] + struct.pack(">HHBBBHH", 0, 7, 1, function, 4, 2300, 65500))
                    await writer.drain()

            port, done = await self.peer(serve)
            source = self.sources["Drive"] | {"port": port, "function": function}
            with tempfile.TemporaryDirectory() as folder:
                cfg, stream, out = (Path(folder) / f for f in ("map.json", "run.ndjson", "run.json"))
                cfg.write_text(json.dumps({"format": "mechspc.industrial/1", "sources": [source]}))
                process = await asyncio.create_subprocess_exec(
                    sys.executable, "-m", "tools.industrial", cfg, "--live", "--seconds", "1",
                    "--output", out, "--stream", stream, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                output = await asyncio.wait_for(process.communicate(), 12)
                self.assertEqual(process.returncode, 0, output)
                await asyncio.wait_for(done, 3)
                header, *packets, end = map(json.loads, stream.read_bytes().splitlines())
                self.assertEqual(header["format"], "mechspc.stream/1")
                self.assertEqual(end, {"end": "duration", "packets": len(packets)})
                self.assertEqual(packets, json.loads(out.read_bytes())["packets"])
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
