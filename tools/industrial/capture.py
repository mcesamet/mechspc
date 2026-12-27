"""Keep a replayable prefix in the same bounds as the web Capture class."""

import json
import secrets
import time

from .mapping import fields, integer, parse, require
from .translate import translate


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class Full(Exception):
    """A complete next frame will not fit."""


class Capture:
    def __init__(self, sources, stream=None):
        self.sources = sources
        self.counts = dict.fromkeys(sources, 0)
        self.expected = sum(len(s["channels"]) for s in sources.values())
        self.packets = []
        self.size = 0
        self.full = False
        self.stream = stream
        self.started = time.monotonic_ns()
        if stream:
            self.write({"format": "mechspc.stream/1", "run": secrets.token_hex(16),
                        "expected_channels": self.expected})

    def write(self, item):
        self.stream.write((encode(item) + "\n").encode())
        self.stream.flush()

    def receive(self, device, frame, *, elapsed_ms=None, received_us=None):
        if self.full:
            raise Full("Capture limit exceeded")
        if elapsed_ms is None and received_us is None:
            elapsed_ms = (time.monotonic_ns() - self.started) // 1_000_000
            received_us = time.time_ns() // 1000
        require(isinstance(device, str) and device in self.sources, "Unmapped device")
        integer(elapsed_ms, self.packets[-1]["elapsed_ms"] if self.packets else 0, 86_400_000)
        integer(received_us)
        readings = translate(self.sources[device], frame, self.counts[device], received_us)
        batch = [{"raw": encode(r), "received_us": received_us, "elapsed_ms": elapsed_ms} for r in readings]
        size = sum(len(encode(p).encode()) + 1 for p in batch)
        if len(self.packets) + len(batch) > 5000 or self.size + size > 4_000_000:
            self.full = True
            raise Full("Capture limit exceeded")
        self.counts[device] += 1
        self.packets.extend(batch)
        self.size += size
        if self.stream:
            for packet in batch:
                self.write(packet)

    def offline(self, file):
        line = 0
        while raw := file.readline(32_769):
            line += 1
            try:
                require(len(raw) <= 32_768, "Oversized event")
                event = parse(raw.decode("utf-8"))
                fields(event, "device frame received_us elapsed_ms")
                # Nulls must never select the live clock fallback.
                integer(event["elapsed_ms"])
                integer(event["received_us"])
                self.receive(**event)
            except (ValueError, Full) as exc:
                raise ValueError(f"Event {line}: {exc}") from exc

    def finish(self):
        missing = sum(count == 0 for count in self.counts.values())
        require(not missing, f"No usable measurements from {missing} source(s)")
        return encode({"format": "mechspc.capture/1", "origin": "gateway",
                       "expected_channels": self.expected, "packets": self.packets})
