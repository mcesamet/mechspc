"""Append-only long recordings. Each commit ends after a complete source frame."""

from hashlib import sha256
import os
import secrets

from .capture import encode, Full, write_all
from .mapping import integer, require


CHUNK_BYTES = 524_288
CHUNK_FRAMES = 256
MAX_CHUNKS = 16_384
LINE_BYTES = 1024


class RunWriter:
    """Write compact JSON metadata and byte-counted blocks to a new binary file."""

    def __init__(self, target, mapping, expected, live, limit_mib):
        self.target = target
        self.limit = integer(limit_mib, 1, 1024) * 1024 * 1024
        self.run = secrets.token_hex(16)
        self.previous = ""
        self.frames = self.packets = self.chunks = 0
        self.pending = bytearray()
        self.count = self.readings = 0
        self.failed = self.closed = False
        self.record({
            "format": "mechspc.run/1", "run": self.run, "mode": "live" if live else "offline",
            "expected_channels": expected, "limit_bytes": self.limit,
            "mapping_sha256": sha256(mapping).hexdigest(),
        })

    def record(self, meta, payload=b""):
        # Metadata contains integers and ASCII strings only. The checksum of
        # each record covers the preceding index digest and this block's digest.
        if self.previous:
            meta["previous"] = self.previous
        checksum = sha256(encode(meta).encode()).hexdigest()
        line = (encode([meta, checksum]) + "\n").encode()
        require(len(line) <= LINE_BYTES, "Oversized index record")
        self.failed = True
        write_all(self.target, line)
        write_all(self.target, payload)
        self.target.flush()
        os.fsync(self.target.fileno())
        self.previous = checksum
        self.failed = False

    def flush(self):
        require(not self.closed and not self.failed, "Archive is closed")
        if not self.count:
            return
        self.record({
            "chunk": self.chunks, "first_ms": self.first, "last_ms": self.last,
            "frames": self.count, "packets": self.readings, "bytes": len(self.pending),
            "sha256": sha256(self.pending).hexdigest(),
        }, self.pending)
        self.frames += self.count
        self.packets += self.readings
        self.chunks += 1
        self.pending.clear()
        self.count = self.readings = 0

    def append(self, event, packets):
        require(not self.closed and not self.failed, "Archive is closed")
        stamp = packets[0]["elapsed_ms"]
        line = (encode({"event": event, "packets": packets}) + "\n").encode()
        require(len(line) <= CHUNK_BYTES, "Oversized archive frame")
        if self.count and (stamp - self.first >= 1000 or len(self.pending) + len(line) > CHUNK_BYTES):
            self.flush()
        # Reserve room for both the pending index entry and the final record.
        if (self.chunks >= MAX_CHUNKS or
                self.target.tell() + len(self.pending) + len(line) + 2 * LINE_BYTES > self.limit):
            raise Full("Archive capacity reached")
        if not self.count:
            self.first = stamp
        self.last = stamp
        self.pending.extend(line)
        self.count += 1
        self.readings += len(packets)
        if self.count == CHUNK_FRAMES:
            self.flush()

    def finish(self, reason):
        if self.failed or self.closed:
            return
        self.flush()
        self.record({"end": reason, "frames": self.frames, "packets": self.packets, "chunks": self.chunks})
        self.closed = True
