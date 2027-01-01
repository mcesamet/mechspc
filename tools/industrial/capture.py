"""Translate whole frames for a bounded capture or an optional durable run."""

import json
import secrets
import time

from .mapping import fields, integer, parse, require
from .translate import translate


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def write_all(target, data):
    """Short blocking writes can succeed without consuming a full frame."""
    pending = memoryview(data)
    while pending:
        n = target.write(pending)
        if type(n) is not int or not 0 < n <= len(pending):
            raise OSError("Incomplete output")
        pending = pending[n:]


class Full(Exception):
    """A complete next frame will not fit."""


class Capture:
    def __init__(self, sources, stream=None, archive=None):
        self.sources = sources
        self.counts = dict.fromkeys(sources, 0)
        self.expected = sum(len(s["channels"]) for s in sources.values())
        self.packets = []
        self.size = self.total = self.previous = 0
        self.archive = archive
        self.full = False
        self.stream = stream
        self.started = time.monotonic_ns()
        if stream:
            self.write({"format": "mechspc.stream/1", "run": archive.run if archive else secrets.token_hex(16),
                        "expected_channels": self.expected})

    def write(self, item):
        try:
            write_all(self.stream, (encode(item) + "\n").encode())
            self.stream.flush()
        except OSError:
            self.stream = None
            raise

    def receive(self, device, frame, *, elapsed_ms=None, received_us=None, original=None):
        if self.full:
            raise Full("Capture limit exceeded")
        if elapsed_ms is None and received_us is None:
            elapsed_ms = (time.monotonic_ns() - self.started) // 1_000_000
            received_us = time.time_ns() // 1000
        require(isinstance(device, str) and device in self.sources, "Unmapped device")
        integer(elapsed_ms, self.previous, 86_400_000)
        integer(received_us)
        readings = translate(self.sources[device], frame, self.counts[device], received_us)
        batch = [{"raw": encode(r), "received_us": received_us, "elapsed_ms": elapsed_ms} for r in readings]
        size = sum(len(encode(p).encode()) + 1 for p in batch)
        fits = len(self.packets) + len(batch) <= 5000 and self.size + size <= 4_000_000
        if self.archive:
            event = original if original is not None else encode({
                "device": device, "frame": frame, "elapsed_ms": elapsed_ms, "received_us": received_us,
            }) + "\n"
            try:
                self.archive.append(event, batch)
            except Full:
                self.full = True
                raise
            if self.stream and not fits:
                self.write({"end": "limit", "packets": len(self.packets)})
                self.stream = None
        elif not fits:
            self.full = True
            raise Full("Capture limit exceeded")
        self.previous = elapsed_ms
        self.total += len(batch)
        self.counts[device] += 1
        if not self.archive or self.stream:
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
                original = raw.decode("utf-8")
                event = parse(original)
                fields(event, "device frame received_us elapsed_ms")
                # Nulls must never select the live clock fallback.
                integer(event["elapsed_ms"])
                integer(event["received_us"])
                self.receive(**event, original=original)
            except (ValueError, Full) as exc:
                if self.archive and isinstance(exc, Full):
                    return "limit"
                raise ValueError(f"Event {line}: {exc}") from exc

        return "offline"

    def validate_sources(self):
        missing = sum(count == 0 for count in self.counts.values())
        require(not missing, f"No usable measurements from {missing} source(s)")

    def finish(self):
        require(not self.archive, "Use the archive to extract a replay")
        self.validate_sources()
        return encode({"format": "mechspc.capture/1", "origin": "gateway",
                       "expected_channels": self.expected, "packets": self.packets})
