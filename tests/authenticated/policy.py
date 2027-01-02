"""Docker CI rehearsal using a disposable private parent directory and loopback API."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

directory = Path(os.environ["MECHSPC_ACCESS_DIR"])
token = os.environ["MECHSPC_TEST_TOKEN"]
start = int(time.time())
member = dict(name="Fixture", scopes=["calculations.review"], token_sha256=sha256(token.encode()).hexdigest(),
              from_s=start - 30, until_s=start + 900)
policy = dict(format="mechspc.access/1", members=[member], readers=[])


def install(data):
    tmp = directory / "staging"
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.chmod(0o644)  # The API uses UID 10001. The parent on the host is a private temporary directory.
    tmp.replace(directory / "access.json")


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise AssertionError("Unexpected redirect")


def check(status, enabled=None):
    url = "http://127.0.0.1:3000/api/calculation-reviews/" + "0" * 64
    request = Request(url, headers={"Authorization": "Bearer " + token, "Cache-Control": "no-store"})
    try:
        with build_opener(ProxyHandler({}), LocalOnly).open(request, timeout=5) as r:
            assert r.status == status and json.load(r)["enabled"] is enabled
    except HTTPError as e:
        assert e.code == status, e.code


if sys.argv[1:] == ["prepare"]:
    directory.mkdir()
    directory.chmod(0o755)
    install(policy)
else:
    check(200, True)
    install(dict(policy, members=[dict(member, scopes=["missions.read"])]))
    check(403)
    install(dict(policy, members=[]))
    check(401)
    install({})
    check(503)
    install(policy)
    check(200, True)
    print("Read-only mount observed scope change, revocation, invalid policy and recovery")
