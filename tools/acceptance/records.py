"""Verify independently provisioned authority and paired, detached decisions."""
from hashlib import sha256
import json
import re

from .packet import digest, encode


class EvidenceError(ValueError):
    """A fixed diagnostic which never includes paths, records or private attachments."""


def require(ok, error):
    if not ok:
        raise EvidenceError(error)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON field")
    return result


def fields(value, keys):
    require(type(value) is dict and value.keys() == set(keys.split()), "Unexpected record fields")


def directory(path):
    require(path.is_dir() and not path.is_symlink() and not path.is_junction(), "Expected a local review directory")


def regular(path):
    require(path.is_file() and not path.is_symlink(), "Missing or indirect file")


def read(path, limit=131072):
    regular(path)
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    require(0 < len(data) <= limit, "Record size outside limits")
    return data


def parse(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique)


def hex_string(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value), "Expected 64 lowercase hex digits")
    return value


def identifier(value):
    require(isinstance(value, str) and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value),
            "Invalid identifier")
    return value


def authority(raw, pin, packet_hash, scope, now):
    require(digest(raw) == hex_string(pin), "Untrusted authority file")
    obj = parse(raw)
    fields(obj, "format packet_sha256 from_s until_s principals")
    require(obj["format"] == "mechspc.authority/1" and obj["packet_sha256"] == packet_hash,
            "Wrong review packet")
    start, end = obj["from_s"], obj["until_s"]
    require(type(start) is type(end) is int and 0 <= start <= now < end <= 253402300799,
            "Inactive authority")
    principals = obj["principals"]
    require(isinstance(principals, list) and 2 <= len(principals) <= 256, "Expected a review board")
    people, names, keys = {}, set(), set()
    for principal in principals:
        fields(principal, "id name public_key role subjects")
        key = hex_string(principal["public_key"])
        person, name = identifier(principal["id"]), principal["name"]
        require(isinstance(name, str) and 1 <= len(name) <= 120 and name.isprintable()
                and name == " ".join(name.split()), "Missing or ambiguous name")
        require(person.casefold() not in people and name.casefold() not in names and key not in keys,
                "Duplicate principal or key")
        require(principal["role"] in ("owner", "reviewer"), "Unknown authority role")
        assigned = principal["subjects"]
        require(isinstance(assigned, list) and 0 < len(assigned) <= len(scope)
                and all(isinstance(s, str) and s in scope for s in assigned)
                and len(set(assigned)) == len(assigned), "Invalid subject scope")
        people[person.casefold()] = principal
        keys.add(key)
        names.add(name.casefold())
    return people, start


class Evidence:
    """Only hash regular digest-named blobs. Never parse external attachments."""
    def __init__(self, root):
        self.root = root
        self.verified = set()
        self.remaining = 2**30

    def check(self, checksum):
        key = hex_string(checksum)
        if key in self.verified:
            return
        directory(self.root)
        path = self.root / key
        regular(path)
        size = path.stat().st_size
        require(0 < size <= min(268435456, self.remaining), "Attachment size outside limits")
        self.remaining -= size
        result = sha256()
        with path.open("rb") as handle:
            remaining = size
            while remaining:
                chunk = handle.read(min(remaining, 1048576))
                require(chunk, "Short attachment")
                result.update(chunk)
                remaining -= len(chunk)
            require(not handle.read(1) and result.hexdigest() == key, "Attachment digest mismatch")
        self.verified.add(key)


def signature(person, role, subject, people, body, path):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    grant = people.get(identifier(person).casefold())
    require(grant and grant["id"] == person and grant["role"] == role and subject in grant["subjects"],
            "Unassigned signer or role")
    public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(grant["public_key"]))
    raw = read(path, 64)
    require(len(raw) == 64, "Invalid signature length")
    try:
        public.verify(raw, body)
    except InvalidSignature:
        raise EvidenceError("Invalid signature") from None


def review(subject, checks, folder, people, start, now, packet_hash, pin, evidence):
    body = read(folder / f"{subject}.json")
    record = parse(body)
    fields(record, "format packet_sha256 authority_sha256 subject owner reviewer reviewed_s decision evidence issues")
    require(record["format"] == "mechspc.review/1" and record["subject"] == subject and
            record["packet_sha256"] == packet_hash and record["authority_sha256"] == pin,
            "Mismatched review")
    require(type(record["reviewed_s"]) is int and start <= record["reviewed_s"] <= now, "Invalid review date")
    require(record["decision"] in ("accept", "dispute", "withdraw"), "Unknown disposition")
    for role in ("owner", "reviewer"):
        signature(record[role], role, subject, people, body, folder / f"{subject}.{role}.sig")
    fields(record["evidence"], " ".join(checks))
    for checksum in record["evidence"].values():
        evidence.check(checksum)
    issues = record["issues"]
    require(isinstance(issues, list) and len(issues) <= 128, "Expected discrepancy list")
    seen = set()
    outstanding = 0
    for issue in issues:
        fields(issue, "id finding resolution")
        issue_id = identifier(issue["id"]).casefold()
        require(issue_id not in seen, "Duplicate discrepancy")
        seen.add(issue_id)
        evidence.check(issue["finding"])
        if issue["resolution"] is None:
            outstanding += 1
        else:
            require(issue["resolution"] != issue["finding"], "Separate resolution required")
            evidence.check(issue["resolution"])
    return dict(status="unresolved" if outstanding else record["decision"],
                open_issues=outstanding, review_sha256=digest(body))


def assess(packet, folder=None, pin=None, *, now):
    packet_hash = digest(encode(packet))
    scope = packet["subjects"]
    rows = {name: dict(status="missing") for name in sorted(scope)}
    if folder is not None:
        directory(folder)
        people, start = authority(read(folder / "authority.json"), pin, packet_hash, scope, now)
        records = folder / "reviews"
        directory(records)
        files = {p.name for p in records.iterdir()}
        evidence = Evidence(folder / "evidence")
        for subject in rows:
            required = {subject + ending for ending in (".json", ".owner.sig", ".reviewer.sig")}
            if files & required:
                require(required <= files, "Incomplete signature set")
                rows[subject] = review(subject, scope[subject]["checks"], records, people,
                                       start, now, packet_hash, pin, evidence)
                files.difference_update(required)
        require(not files, "Unexpected review entry")
    else:
        require(pin is None, "Missing review directory")
    count = sum(r["status"] == "accept" for r in rows.values())
    return dict(format="mechspc.review-status/1", packet_sha256=packet_hash,
                status="complete" if count == len(rows) and rows else "blocked",
                accepted=count, expected=len(rows), subjects=rows)
