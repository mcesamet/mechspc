"""Small bounded JSON contracts shared by offline evidence tools."""
import hashlib
import json
import math
from pathlib import Path
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(obj, keys):
    require(isinstance(obj, dict) and set(obj) == set(keys.split()), "Missing or unexpected fields")


def number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def integer(value, low=0, high=2**53 - 1):
    return type(value) is int and low <= value <= high


def is_hash(value):
    return type(value) is str and bool(re.fullmatch("[a-f0-9]{64}", value))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_bytes(path, limit):
    path = Path(path)
    require(path.is_file(), "Expected a regular file")
    with path.open("rb") as src:
        raw = src.read(limit + 1)
    require(0 < len(raw) <= limit, "Invalid input length")
    return raw


def decode(raw):
    def obj(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "Duplicate field")
        return result

    def finite(s):
        value = float(s)
        require(math.isfinite(value), "Nonfinite number")
        return value

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=obj, parse_constant=finite, parse_float=finite)
    except RecursionError as exc:
        raise ValueError("Too deeply nested") from exc
