"""Unsigned work sheets for private review. Templates are outside the checkout."""
from .packet import digest, encode
from .records import require


def prepare(packet, target, root):
    location = target.resolve()
    require(not location.is_relative_to(root.resolve()), "Keep review files outside the repository")
    target.mkdir()
    (target / "packet.json").write_bytes(encode(packet))
    packet_hash = digest(encode(packet))
    roster = dict(format="mechspc.authority/1", packet_sha256=packet_hash, from_s=None, until_s=None,
                  principals=[dict(id="", name="", public_key="", role=role, subjects=[])
                              for role in ("owner", "reviewer")])
    (target / "authority.template.json").write_bytes(encode(roster))
    for folder in ("templates", "reviews", "evidence"):
        (target / folder).mkdir()
    for subject, spec in packet["subjects"].items():
        body = dict(format="mechspc.review/1", subject=subject, packet_sha256=packet_hash,
                    authority_sha256=None, owner="", reviewer="", reviewed_s=None, decision=None,
                    evidence={key: None for key in spec["checks"]}, issues=[])
        (target / "templates" / f"{subject}.json").write_bytes(encode(body))
    return dict(format="mechspc.unsigned-templates/1", packet_sha256=packet_hash, templates=len(packet["subjects"]))
