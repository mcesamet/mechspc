"""Disposable Linux CI stack only. No access to a user's installation."""
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise AssertionError("Unexpected redirect")


def client(token):
    opener = build_opener(ProxyHandler({}), LocalOnly)

    def call(route, data=None):
        body = None if data is None else json.dumps(data).encode()
        req = Request("http://127.0.0.1:3810/api/" + route, data=body,
                      headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
        with opener.open(req, timeout=30) as result:
            return result.read().decode() if route == "radio/health" else json.load(result)

    return call


def seed(call, root):
    def example(name):
        return json.loads((root / "docs/examples" / name).read_bytes())

    mission = example("mission.json")
    window = example("synthetic-window.mechspc")["payload"]["design"]
    polymer = example("polymer.json")["design"]["stocks"][0]
    call("missions", mission)
    call("revisions", window)
    call("materials", dict(stock=mission["design"]["stocks"][0]))
    call("catalog/review", dict(stock=polymer, decision=dict(
        author="Fixture", reviewer="Reviewer", decision="accepted", notes="CI test only")))
    proof = call("verify", window)
    call("calculation-reviews", dict(subject=window, evidence_id=proof["evidence_id"], previous=0,
                                     decision="approve", reason="Synthetic CI fixture only"))

    def readback():
        values = [
            call("missions"), call("revisions"), call("materials")["items"],
            call("catalog/reviews", polymer), call("calculation-reviews/" + proof["evidence_id"])["events"],
        ]
        if not all(values):
            raise AssertionError("Empty snapshot table")
        return values
    return readback, mission


def main():
    if os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("RUNNER_OS") != "Linux":
        raise SystemExit("Requires a disposable GitHub-hosted Linux runner")
    root = Path("prior-source").resolve()
    exe, = Path("dist").resolve().glob("mechspc-*/mechspc")
    token = secrets.token_hex(32)
    env = dict(os.environ, PORT="3810", MECHSPC_REVIEWERS=json.dumps({"Reviewer": sha256(token.encode()).hexdigest()}))
    old = ["docker", "compose", "--project-name", "mechspc-development", "-f", "compose.yaml",
           "-f", "tools/launcher/platform.yaml"]

    def previous(*args):
        subprocess.run([*old, *args], cwd=root, env=env, check=True)

    def launcher(*args, volume=None, output=False):
        local = dict(env)
        if volume:
            local["MECHSPC_RESTORED_VOLUME"] = volume
        cmd = [exe, *args]
        if output:
            return subprocess.check_output(cmd, env=local, text=True).strip().splitlines()[-1].split()[-1]
        subprocess.run(cmd, env=local, check=True)

    call = client(token)
    launcher("check")
    with TemporaryDirectory() as tmp:
        backup = Path(tmp) / "snapshot"
        previous("up", "-d", "--build", "--wait")
        readback, mission = seed(call, root)
        baseline = readback()
        pin = launcher("backup", backup, output=True)
        launcher("verify-backup", backup, pin)
        receipt = json.loads(subprocess.check_output([exe, "restore-check", backup, pin], env=env))
        assert receipt["source"]["commit"] == os.environ["GITHUB_SHA"]
        assert receipt["source"]["tree"] == subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
        assert receipt["backup_sha256"] == pin
        assert receipt["restored_rows_sha256"] == json.loads((backup / "backup.json").read_bytes())["rows_sha256"]
        previous("stop")
        launcher("start")
        launcher("status")
        assert call("health")["engine"] == "rust" and call("radio/health") == "ready"
        assert readback() == baseline
        call("missions", dict(mission, name="After upgrade"))
        after = readback()
        assert len(after[0]) == len(baseline[0]) + 1
        launcher("stop")
        volume = launcher("restore-copy", backup, pin, output=True)
        assert volume.startswith("mechspc-recovery-")
        launcher("start", volume=volume)
        assert readback() == baseline
        launcher("stop", volume=volume)
        previous("up", "-d", "--build", "--wait")
        assert readback() == after
        previous("stop")
    print("Upgrade, isolated restore, separate recovery volume, rollback and original volume retention passed")


if __name__ == "__main__":
    main()
