"""Build unsigned launcher archives from a committed source tree, without publishing."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
TARGETS = {
    "windows-x64": ("windows", "amd64"),
    "linux-x64": ("linux", "amd64"),
    "macos-intel": ("darwin", "amd64"),
    "macos-apple-silicon": ("darwin", "arm64"),
}
PATHS = [
    "LICENSE", "README.md", "SECURITY.md", ".dockerignore", "compose.yaml",
    "Cargo.toml", "Cargo.lock", "lakefile.toml", "lake-manifest.json", "lean-toolchain",
    "compose.ca.yaml", "compose.access.yaml", "compose.simulation.yaml", "crates", "verification",
    "tools", "services/api", "services/bridge", "services/scientific",
    "services/simulation", "apps/web", "docs",
]


def put(archive, path, data, executable=False):
    info = zipfile.ZipInfo(path)
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build(output, targets):
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    source_tree = subprocess.check_output(["git", "rev-parse", commit + "^{tree}"], cwd=ROOT, text=True).strip()
    version = "dev-" + commit[:12]
    tree = subprocess.check_output(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", commit, *PATHS], cwd=ROOT)
    goroot = Path(subprocess.check_output(["go", "env", "GOROOT"], text=True).strip())
    output.mkdir(parents=True, exist_ok=True)
    sums = []
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "workbench"
        with tarfile.open(fileobj=io.BytesIO(tree)) as tar:
            tar.extractall(source, filter="data")
        for component in ("services/bridge/bridge.py", "services/simulation/axisymmetric.py",
                          "services/scientific/worker.py", "docs/examples/mission.json",
                          "tools/mission_study.py", "apps/web/app/Mission.tsx", "compose.access.yaml",
                          "tools/launcher/recovery.yaml", "tools/acceptance/packet.py"):
            if not (source / component).is_file():
                raise ValueError(f"Incomplete workbench source: {component}")
        # Native WindowsPath sorting folds case. Use the same component order on every host.
        files = sorted((p for p in source.rglob("*") if p.is_file()),
                       key=lambda p: PurePosixPath(p.relative_to(source).as_posix()))
        documents = {
            "START-HERE.md": (source / "tools/launcher/START-HERE.md").read_bytes(),
            "GO-LICENSE.txt": (goroot / "LICENSE").read_bytes(),
            "SOURCE.txt": (commit + "\n").encode(),
        }
        hashes = {k: hashlib.sha256(v).hexdigest() for k, v in documents.items()}
        for item in files:
            hashes["workbench/" + item.relative_to(source).as_posix()] = hashlib.sha256(item.read_bytes()).hexdigest()
        if len({name.casefold() for name in hashes}) != len(hashes):
            raise ValueError("Ambiguous workbench paths")
        for target in targets:
            system, arch = TARGETS[target]
            manifest = json.dumps(dict(format="mechspc.launcher/1", revision=commit,
                                       platform=system + "/" + arch, files=hashes),
                                  sort_keys=True, separators=(",", ":")).encode()
            manifest_digest = hashlib.sha256(manifest).hexdigest()
            exe = Path(tmp) / ("mechspc.exe" if system == "windows" else "mechspc")
            subprocess.run([
                "go", "build", "-trimpath", "-buildvcs=false",
                "-ldflags", f"-s -w -X main.version={version} -X main.revision={commit} "
                            f"-X main.sourceTree={source_tree} -X main.manifestSHA256={manifest_digest}",
                "-o", str(exe), ".",
            ], cwd=source / "tools/launcher", check=True,
                env=dict(os.environ, GOOS=system, GOARCH=arch, CGO_ENABLED="0"))
            name = f"mechspc-{version}-{target}"
            path = output / (name + ".zip")
            with zipfile.ZipFile(path, "w") as archive:
                put(archive, name + "/" + exe.name, exe.read_bytes(), True)
                put(archive, name + "/MANIFEST.json", manifest)
                for doc, content in documents.items():
                    put(archive, name + "/" + doc, content)
                for item in files:
                    rel = item.relative_to(source).as_posix()
                    put(archive, name + "/workbench/" + rel, item.read_bytes(), rel.endswith(".sh"))
            sums.append(hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name)
            print(sums[-1], flush=True)
    (output / "SHA256SUMS.txt").write_bytes(("\n".join(sums) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--target", choices=TARGETS)
    args = parser.parse_args()
    build(args.output.resolve(), [args.target] if args.target else TARGETS)
