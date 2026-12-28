"""Transport-independent frame decoders. Host arrival never supplies a UTC bound."""

import re
import struct

from .clock import validate
from .mapping import TYPES, fields, integer, parse, require, scalar


def binary(channel, data):
    code = TYPES[channel["type"]]
    start = channel["byte"]
    raw = data[start:start + struct.calcsize(">" + code)]
    if channel["order"] == "word-swap":
        raw = raw[2:] + raw[:2]
    order = "<" if channel["order"] == "little" else ">"
    return struct.unpack(order + code, raw)[0]


def modbus(s, frame, receipt):
    fields(frame, "registers")
    words = frame["registers"]
    require(isinstance(words, list) and len(words) == s["count"], "Unexpected register count")
    data = b"".join(integer(word, 0, 65535).to_bytes(2, "big") for word in words)
    return [binary(c, data) for c in s["channels"]], {"clock": "Modbus gateway receipt", "t_us": receipt}


def can(s, frame, _receipt):
    fields(frame, "frame_id extended data timestamp_us")
    require(integer(frame["frame_id"]) == s["frame_id"] and frame["extended"] is s["extended"],
            "Unexpected CAN identifier")
    raw = frame["data"]
    require(isinstance(raw, str) and len(raw) == s["length"] * 2 and re.fullmatch("[a-fA-F0-9]+", raw),
            "Unexpected CAN frame data")
    data = bytes.fromhex(raw)
    return [binary(c, data) for c in s["channels"]], {
        "clock": "CAN interface receipt", "t_us": integer(frame["timestamp_us"])
    }


def opcua(s, frame, _receipt):
    fields(frame, "node status source_us value")
    require(frame["node"] == s["node"] and integer(frame["status"]) == 0, "Expected OPC UA Good (0)")
    meta = {"clock": "OPC UA source", "t_us": integer(frame["source_us"])}
    if "sync" in s:
        meta["sync"] = validate(s["sync"], meta["t_us"])
    return [frame["value"]], meta


def mqtt(s, frame, receipt):
    fields(frame, "topic retained payload")
    require(frame["topic"] == s["topic"] and frame["retained"] is False, "Unexpected or retained MQTT message")
    raw = frame["payload"]
    require(isinstance(raw, str) and len(raw.encode()) <= 4096, "Invalid MQTT payload size")
    obj = parse(raw)
    require(isinstance(obj, dict), "Expected a JSON object on the MQTT topic")
    meta = {"clock": "MQTT gateway receipt", "t_us": receipt}
    if s["source_time"]:
        require("seq" in obj and "t_us" in obj, "Missing MQTT seq or t_us")
        meta = {"clock": "MQTT source", "t_us": integer(obj["t_us"]), "seq": integer(obj["seq"])}
        if "sync" in obj:
            require(not {"offset_us", "uncertainty_us"}.intersection(obj), "Ambiguous MQTT clock metadata")
            meta["sync"] = validate(obj["sync"], meta["t_us"])
        elif "offset_us" in obj or "uncertainty_us" in obj:
            bound = integer(obj.get("uncertainty_us"))
            offset = integer(obj.get("offset_us"), -(2**53 - 1))
            utc = meta["t_us"] + offset
            integer(utc - bound)
            integer(utc + bound)
            meta.update(offset_us=offset, uncertainty_us=bound)
    else:
        require(not {"seq", "t_us", "offset_us", "uncertainty_us", "sync"}.intersection(obj),
                "Enable source_time to use MQTT clock metadata")
    return [obj.get(c["field"]) for c in s["channels"]], meta


DECODERS = {"modbus": modbus, "mqtt": mqtt, "opcua": opcua, "can": can}


def translate(source, frame, seq, received_us):
    values, meta = DECODERS[source["protocol"]](source, frame, received_us)
    readings = []
    for c, raw in zip(source["channels"], values, strict=True):
        value = scalar(raw) * c.get("scale", 1) + c.get("bias", 0)
        readings.append({
            "v": 1, "device": source["device"], "channel": c["channel"], "unit": c["unit"],
            "value": scalar(value), "seq": seq, **meta,
            **{k: c[k] for k in ("calibration", "u") if k in c},
        })
    return readings
