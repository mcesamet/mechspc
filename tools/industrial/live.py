"""Optional clients. Each coroutine owns and closes one explicit source."""

import asyncio
from datetime import UTC, datetime, timedelta
from importlib import import_module
import ssl
from urllib.parse import urlsplit

from .capture import Full
from .mapping import require


async def modbus(s, emit):
    from pymodbus.client import AsyncModbusTcpClient

    client = AsyncModbusTcpClient(s["host"], port=s["port"], retries=0, timeout=3, reconnect_delay=0)
    try:
        require(await client.connect(), "Modbus connection failed")
        read = {3: client.read_holding_registers, 4: client.read_input_registers}[s["function"]]
        while True:
            response = await read(s["address"], count=s["count"], device_id=s["unit_id"])
            require(not response.isError() and response.function_code == s["function"]
                    and response.dev_id == s["unit_id"], "Unexpected Modbus response")
            emit({"registers": response.registers})
            await asyncio.sleep(s["period_ms"] / 1000)
    finally:
        client.close()


async def mqtt(s, emit):
    import aiomqtt

    tls = ssl.create_default_context() if s["tls"] else None
    async with aiomqtt.Client(
        s["host"], s["port"], protocol=aiomqtt.ProtocolVersion.V311, clean_session=True,
        tls_context=tls, timeout=4, max_queued_incoming_messages=128,
    ) as client:
        codes = await client.subscribe(s["topic"], qos=0)
        require(len(codes) == 1 and codes[0] == 0, "Broker denied MQTT subscription")
        async for message in client.messages:
            if message.retain:
                continue  # A broker's initial retained snapshot is not a new sample.
            require(len(message.payload) <= 4096, "Excessive MQTT payload")
            emit({"topic": str(message.topic), "retained": False, "payload": message.payload.decode("utf-8")})


async def opcua(s, emit):
    from asyncua import Client, ua

    node_id = ua.NodeId.from_string(s["node"])
    async with Client(s["endpoint"], timeout=4) as client:
        node = client.get_node(node_id)
        previous = None
        while True:
            sample = await node.read_data_value()
            stamp = sample.SourceTimestamp
            require(sample.StatusCode is not None and sample.StatusCode.value == 0
                    and stamp is not None and stamp.tzinfo is not None, "Missing OPC UA time or quality")
            source_us = (stamp - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)
            frame = {"node": s["node"], "status": 0, "source_us": source_us, "value": sample.to_python()}
            if frame != previous:
                emit(frame)
                previous = frame
            await asyncio.sleep(s["period_ms"] / 1000)


async def can(s, emit):
    import can as bus_api

    filters = [{"can_id": s["frame_id"], "extended": s["extended"],
                "can_mask": 0x1fffffff if s["extended"] else 0x7ff}]
    with bus_api.Bus(interface="socketcan", channel=s["interface"], can_filters=filters,
                     ignore_config=True, receive_own_messages=False, fd=False) as bus:
        while True:
            # Let the bounded read finish before closing the socket on cancellation.
            read = asyncio.create_task(asyncio.to_thread(bus.recv, 0.1))
            try:
                message = await asyncio.shield(read)
            except asyncio.CancelledError:
                await read
                raise
            if message is None or message.is_remote_frame or message.is_error_frame or message.is_fd:
                continue
            require(message.dlc == len(message.data), "CAN length mismatch")
            emit({"frame_id": message.arbitration_id, "extended": message.is_extended_id,
                  "data": message.data.hex(), "timestamp_us": round(message.timestamp * 1_000_000)})


DRIVERS = {
    "modbus": ("pymodbus.client", modbus),
    "mqtt": ("aiomqtt", mqtt),
    "opcua": ("asyncua", opcua),
    "can": ("can", can),
}


def prepare(sources, allow_plaintext):
    for s in sources.values():
        protocol = s["protocol"]
        if protocol == "can" or (protocol == "mqtt" and s["tls"]):
            continue
        host = urlsplit(s["endpoint"]).hostname if protocol == "opcua" else s["host"]
        require(allow_plaintext or host == "127.0.0.1",
                "Use a local proxy or explicitly allow plaintext on an isolated measurement network")
    for protocol in {s["protocol"] for s in sources.values()}:
        try:
            import_module(DRIVERS[protocol][0])
        except ImportError as exc:
            raise ValueError(f"Install the optional {protocol} client from requirements-live.txt") from exc


async def collect(sources, capture, seconds):
    async def run(s):
        def receive(frame):
            capture.receive(s["device"], frame)

        try:
            await DRIVERS[s["protocol"]][1](s, receive)
            raise ValueError("Unexpected disconnect")
        except Full:
            return "limit"
        except Exception as exc:
            # Do not pass through endpoint URLs, remote error text or payloads.
            raise ValueError(f'{s["protocol"]} source stopped ({type(exc).__name__})') from exc

    tasks = [asyncio.create_task(run(s)) for s in sources.values()]
    try:
        await asyncio.wait(tasks, timeout=seconds, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
    for result in results:
        if isinstance(result, Exception):
            raise result
    return "limit" if "limit" in results else "duration"
