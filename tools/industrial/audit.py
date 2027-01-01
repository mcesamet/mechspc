"""Reapply the original mapping to every complete block, without live drivers."""

from hashlib import sha256
import os
import re

from .archive import CHUNK_BYTES, CHUNK_FRAMES, MAX_CHUNKS, LINE_BYTES
from .capture import encode, write_all
from .mapping import fields, integer, parse, require
from .translate import translate


def metadata(raw):
    pair = parse(raw.decode("utf-8"))
    require(type(pair) is list and len(pair) == 2 and isinstance(pair[0], dict),
            "Invalid archive index")
    record, checksum = pair
    require(sha256(encode(record).encode()).hexdigest() == checksum
            and (encode(pair) + "\n").encode() == raw, "Archive index checksum mismatch")
    return record, checksum


def recover_to(file, target, mapping, sources):
    """Save the validated prefix of an interrupted run, never a success footer."""
    size = file.seek(0, 2)
    before = os.fstat(file.fileno())
    original = audit(file, mapping, sources, recover=True)
    require(original["end"] == "interrupted", "Expected a truncated run")
    retained = size - original["ignored_bytes"]
    file.seek(0)
    with open(target, "x+b", opener=lambda name, flags: os.open(name, flags, 0o600)) as saved:
        remaining = retained
        while remaining:
            data = file.read(min(remaining, CHUNK_BYTES))
            require(data, "Input shrank during recovery")
            write_all(saved, data)
            remaining -= len(data)
        saved.flush()
        os.fsync(saved.fileno())
        result = audit(saved, mapping, sources, recover=True)
        require(result == {**original, "ignored_bytes": 0}, "Recovered prefix differs")
    after = os.fstat(file.fileno())
    require(after.st_size == size and after.st_mtime_ns == before.st_mtime_ns, "Input changed during recovery")
    return dict(source=original, retained_bytes=retained, copy=result)


def audit(file, mapping, sources, recover=False):
    """Read sequentially and compare each mapped packet exactly, including sequence state."""
    size = file.seek(0, 2)
    file.seek(0)
    header, previous = metadata(file.readline(LINE_BYTES))
    fields(header, "format run mode expected_channels limit_bytes mapping_sha256")
    channels = sum(len(s["channels"]) for s in sources.values())
    require(header["format"] == "mechspc.run/1" and header["mode"] in ("offline", "live")
            and isinstance(header["run"], str) and re.fullmatch("[0-9a-f]{32}", header["run"])
            and integer(header["expected_channels"], 1, 64) == channels
            and size <= integer(header["limit_bytes"], 1024 ** 2, 1024 ** 3), "Invalid run header")
    require(sha256(mapping).hexdigest() == header["mapping_sha256"], "Mapping checksum mismatch")
    counts = dict.fromkeys(sources, 0)
    blocks = frames = packets = elapsed = 0
    terminated = True
    end = "interrupted"
    committed = file.tell()
    while committed < size:
        raw = file.readline(LINE_BYTES)
        if not raw.endswith(b"\n"):
            require(len(raw) < LINE_BYTES and raw.startswith(b"["), "Invalid archive index")
            break
        item, checksum = metadata(raw)
        require(item.get("previous") == previous, "Missing or reordered archive block")
        if "end" in item:
            normal = "offline" if header["mode"] == "offline" else "duration"
            end = item["end"]
            fields(item, "end frames packets chunks previous")
            for key in ("frames", "packets", "chunks"):
                integer(item[key])
            require(end in (normal, "limit", "error") and file.tell() == size
                    and item == dict(end=end, frames=frames, packets=packets, chunks=blocks,
                                     previous=previous), "Invalid final record")
            if end != "error":
                require(all(counts.values()), "Missing source")
            committed, previous = file.tell(), checksum
            break
        fields(item, "chunk first_ms last_ms frames packets bytes sha256 previous")
        require(integer(item["chunk"], 0, MAX_CHUNKS - 1) == blocks, "Unexpected archive block")
        integer(item["first_ms"], elapsed, 86_400_000)
        integer(item["last_ms"], item["first_ms"], 86_400_000)
        integer(item["frames"], 1, CHUNK_FRAMES)
        integer(item["packets"], item["frames"], item["frames"] * channels)
        require(isinstance(item["sha256"], str) and re.fullmatch("[0-9a-f]{64}", item["sha256"]),
                "Invalid block checksum")
        data = file.read(integer(item["bytes"], 1, CHUNK_BYTES))
        if len(data) != item["bytes"]:
            break
        require(sha256(data).hexdigest() == item["sha256"], "Block checksum mismatch")
        require(data.endswith(b"\n") and data.count(b"\n") == item["frames"], "Invalid frame count")
        before = packets
        for index, line in enumerate(data[:-1].split(b"\n")):
            row = parse(line.decode("utf-8"))
            fields(row, "event packets")
            raw = row["event"]
            require(terminated and isinstance(raw, str) and len(raw.encode()) <= 32768 and "\n" not in raw[:-1],
                    "Invalid source event")
            terminated = raw.endswith("\n")
            event = parse(raw)
            fields(event, "device frame received_us elapsed_ms")
            device = event["device"]
            require(isinstance(device, str) and device in sources, "Unmapped device")
            elapsed = integer(event["elapsed_ms"], elapsed, item["last_ms"])
            require(index or elapsed == item["first_ms"], "Inconsistent start time")
            received = integer(event["received_us"])
            readings = translate(sources[device], event["frame"], counts[device], received)
            batch = [dict(raw=encode(r), received_us=received, elapsed_ms=elapsed) for r in readings]
            require(encode(row["packets"]) == encode(batch), f"Translation mismatch at frame {frames + 1}")
            counts[device] += 1
            packets += len(batch)
            frames += 1
        require(elapsed == item["last_ms"] and packets - before == item["packets"],
                "Inconsistent archive block")
        blocks += 1
        committed, previous = file.tell(), checksum

    require(blocks, "No complete recording blocks")
    require(recover or end not in ("interrupted", "error"),
            "Incomplete recording. Use --recover to recheck only the complete blocks")
    require(file.seek(0, 2) == size, "Recording size changed while checking")
    return dict(run=header["run"], mode=header["mode"], end=end, ignored_bytes=size - committed,
                blocks_checked=blocks, frames=frames, packets=packets, index_sha256=previous,
                mapping_sha256=header["mapping_sha256"])
