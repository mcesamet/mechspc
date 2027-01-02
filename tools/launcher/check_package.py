"""Verify a newly built development archive and rehearse extraction on its target."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import zipfile

from package import ROOT, TARGETS


def require(valid, message):
    if not valid:
        raise ValueError(message)


def inspect(archive, commit, output=None):
    name = archive.stem
    prefix = f"mechspc-dev-{commit[:12]}-"
    require(name.startswith(prefix) and name[len(prefix):] in TARGETS, "Unexpected archive")
    platform = TARGETS[name[len(prefix):]]
    executable = "mechspc.exe" if platform[0] == "windows" else "mechspc"
    expected = sha256(archive.read_bytes()).hexdigest() + "  " + archive.name
    require(expected in (archive.parent / "SHA256SUMS.txt").read_text().splitlines(), "Archive checksum")
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        require(len(names) == len({n.casefold() for n in names}), "Archive collisions")
        for member in z.infolist():
            path = PurePosixPath(member.filename)
            require(path.parts[0] == name and ".." not in path.parts and str(path) == member.filename
                    and "\\" not in member.filename and ":" not in member.filename
                    and member.external_attr >> 16 in (0o100644, 0o100755), "Unexpected archive entry")
        files = [n for n in names if "/workbench/" in n]
        require(files and files == sorted(files, key=PurePosixPath), "Unstable source order")
        manifest = json.loads(z.read(name + "/MANIFEST.json"))
        require(manifest["format"] == "mechspc.launcher/1" and manifest["revision"] == commit and
                manifest["platform"] == "/".join(platform), "Wrong candidate")
        require(z.read(name + "/SOURCE.txt") == (commit + "\n").encode(), "Wrong revision")
        hashes = manifest["files"]
        require(set(names) == {name + "/" + item for item in [*hashes, "MANIFEST.json", executable]},
                "File inventory mismatch")
        for path, digest in hashes.items():
            require(sha256(z.read(name + "/" + path)).hexdigest() == digest, "Member checksum")
        print("Verified", archive.name, len(hashes), "files")
        if output is None:
            return
        directory = output / name
        directory.mkdir()
        for member in z.infolist():
            dest = directory.joinpath(*PurePosixPath(member.filename).parts[1:])
            dest.parent.mkdir(exist_ok=True, parents=True)
            with dest.open("xb") as f:
                f.write(z.read(member))
    exe = (directory / executable).resolve()
    exe.chmod(0o755)
    require(commit in subprocess.check_output([exe, "--version"], text=True), "Mismatched executable")
    subprocess.run([exe, "verify"], check=True)
    compose = directory / "workbench/compose.yaml"
    original = compose.read_bytes()
    compose.write_bytes(original + b"\n")
    try:
        result = subprocess.run([exe, "verify"], capture_output=True)
        require(result.returncode != 0 and b"bytes changed" in result.stderr, "Changed installation accepted")
    finally:
        compose.write_bytes(original)
    subprocess.run([exe, "verify"], check=True)
    print("Fresh extract, modification rejection and byte restoration passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--extract", type=Path, help="Existing parent for a new target directory")
    args = parser.parse_args()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    require(revision == os.getenv("GITHUB_SHA", revision), "Unexpected checkout")
    inspect(args.archive, revision, args.extract)
