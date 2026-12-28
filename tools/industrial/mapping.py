"""Validate the complete allowlist before opening any instrument connection."""

import json
import re
import struct
from urllib.parse import urlsplit

MAX_INTEGER = (1 << 53) - 1
TYPES = {"u8": "B", "i8": "b", "u16": "H", "i16": "h", "u32": "I", "i32": "i", "f32": "f", "f64": "d"}
OPTIONS = {
    "modbus": "host port unit_id function address count period_ms",
    "mqtt": "host port topic tls source_time",
    "opcua": "endpoint node period_ms",
    "can": "interface frame_id extended length",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parse(text):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "Duplicate JSON key")
        return result

    def invalid(_):
        raise ValueError("Nonfinite JSON number")

    return json.loads(text, object_pairs_hook=unique, parse_constant=invalid)


def fields(obj, required, optional=""):
    keys = set(required.split())
    require(isinstance(obj, dict) and keys <= obj.keys() <= keys | set(optional.split()),
            "Expected fields: " + required + (" (optional " + optional + ")" if optional else ""))


def integer(n, lo=0, hi=MAX_INTEGER):
    require(type(n) is int and lo <= n <= hi, f"Expected an integer in [{lo}, {hi}]")
    return n


def scalar(n):
    require(type(n) in (float, int) and abs(n) <= 1e30, "Expected a finite measurement within ±1e30")
    return n


def label(s, limit=80):
    require(isinstance(s, str) and s.strip() == s and s and s.strip("\ufeff") == s
            and len(s.encode("utf-16-le")) <= 2 * limit and s.isprintable(), "Invalid label")
    return s


def host(name):
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", label(name, 253)), "Expected a DNS name or IPv4 address")


def validate_source(s):
    require(isinstance(s, dict) and isinstance(s.get("protocol"), str)
            and s["protocol"] in OPTIONS, "Unsupported protocol")
    protocol = s["protocol"]
    fields(s, "device protocol channels " + OPTIONS[protocol],
           {"mqtt": "profile", "opcua": "profile sync"}.get(protocol, ""))
    if "profile" in s:
        require(re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}", label(s["profile"])), "Invalid connection profile")
        require(protocol != "mqtt" or s["tls"] is True, "MQTT profiles require TLS")
    label(s["device"])
    if protocol in ("modbus", "mqtt"):
        host(s["host"])
        integer(s["port"], 1, 65535)
    if protocol in ("modbus", "opcua"):
        integer(s["period_ms"], 100, 60_000)

    if protocol == "modbus":
        integer(s["unit_id"], 1, 247)
        integer(s["function"], 3, 4)
        count = integer(s["count"], 1, 125)
        integer(s["address"], 0, 65536 - count)
        length = count * 2
    elif protocol == "mqtt":
        topic = label(s["topic"], 256)
        require(not any(c in topic for c in "+#") and not topic.startswith("$share/"),
                "Only literal MQTT topics are supported")
        require(type(s["tls"]) is bool and type(s["source_time"]) is bool, "Expected MQTT flags")
    elif protocol == "opcua":
        if "sync" in s:
            # Local import avoids a cycle with the shared validation helpers.
            from .clock import validate
            validate(s["sync"])
            require(s["sync"]["method"] != "trigger", "OPC UA polling cannot establish a trigger event")
        url = urlsplit(label(s["endpoint"], 512))
        require(url.scheme == "opc.tcp" and url.hostname and url.port and "@" not in url.netloc
                and not url.query and not url.fragment, "Expected an OPC TCP endpoint without credentials")
        host(url.hostname)
        node = re.fullmatch(r"ns=([0-9]+);(?:s=.+|i=([0-9]+))", label(s["node"], 256))
        require(node and int(node[1]) <= 65535 and (not node[2] or int(node[2]) <= 0xffffffff),
                "Expected a numeric or string NodeId")
    elif protocol == "can":
        require(re.fullmatch(r"[a-zA-Z0-9_.-]{1,15}", label(s["interface"])), "Invalid SocketCAN interface")
        require(type(s["extended"]) is bool, "Expected CAN extended flag")
        integer(s["frame_id"], 0, 0x1fffffff if s["extended"] else 0x7ff)
        length = integer(s["length"], 1, 8)

    channels = s["channels"]
    require(isinstance(channels, list) and 1 <= len(channels) <= 64, "Expected 1–64 channels")
    if protocol == "opcua":
        require(len(channels) == 1, "One scalar channel per OPC UA node")
    names = set()
    for channel in channels:
        extra = {"mqtt": "field", "opcua": ""}.get(protocol, "byte type order")
        fields(channel, "channel unit " + extra, "scale bias calibration u")
        name = label(channel["channel"])
        require(name not in names, "Duplicate channel name")
        names.add(name)
        label(channel["unit"])
        require(scalar(channel.get("scale", 1)) != 0, "Scale cannot be zero")
        scalar(channel.get("bias", 0))
        if "calibration" in channel:
            label(channel["calibration"])
        if "u" in channel:
            require(scalar(channel["u"]) >= 0, "Negative standard uncertainty")
        if protocol in ("modbus", "can"):
            kind = label(channel["type"])
            require(kind in TYPES, "Unsupported binary type")
            width = struct.calcsize(">" + TYPES[kind])
            integer(channel["byte"], 0, length - width)
            orders = ("big", "little", "word-swap") if width == 4 else ("big", "little")
            require(channel["order"] in orders, "Invalid byte order")
        if protocol == "mqtt":
            require(label(channel["field"]) not in ("seq", "t_us", "offset_us", "uncertainty_us", "sync"),
                    "Reserved MQTT metadata field")


def configuration(text):
    doc = parse(text)
    fields(doc, "format sources")
    require(doc["format"] == "mechspc.industrial/1", "Unsupported mapping version")
    sources = doc["sources"]
    require(isinstance(sources, list) and 1 <= len(sources) <= 16, "Expected 1–16 sources")
    by_device = {}
    for i, source in enumerate(sources, 1):
        try:
            validate_source(source)
            require(source["device"] not in by_device, "Duplicate device name")
        except ValueError as exc:
            raise ValueError(f"Source {i}: {exc}") from exc
        by_device[source["device"]] = source
    require(sum(len(s["channels"]) for s in sources) <= 64, "Too many channels")
    return by_device
