"""Build unsigned launcher archives from a committed source tree, without publishing."""

import argparse
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
VERSION = "v0.1.0-alpha.1"
TARGETS = {
    "windows-x64": ("windows", "amd64"),
    "linux-x64": ("linux", "amd64"),
    "macos-intel": ("darwin", "amd64"),
    "macos-apple-silicon": ("darwin", "arm64"),
}
PATHS = [
    "LICENSE", "README.md", "SECURITY.md", ".dockerignore", "compose.yaml",
    "Cargo.toml", "Cargo.lock", "lakefile.toml", "lake-manifest.json", "lean-toolchain",
    "crates", "verification", "tools", "services/api", "apps/web", "docs",
]


def put(archive, path, data, executable=False):
    info = zipfile.ZipInfo(path)
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build(output, targets):
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    tree = subprocess.check_output(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", commit, *PATHS], cwd=ROOT)
    goroot = Path(subprocess.check_output(["go", "env", "GOROOT"], text=True).strip())
    output.mkdir(parents=True, exist_ok=True)
    sums = []
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "workbench"
        with tarfile.open(fileobj=io.BytesIO(tree)) as tar:
            tar.extractall(source, filter="data")
        files = sorted(p for p in source.rglob("*") if p.is_file())
        for target in targets:
            system, arch = TARGETS[target]
            exe = Path(tmp) / ("mechspc.exe" if system == "windows" else "mechspc")
            subprocess.run([
                "go", "build", "-trimpath", "-buildvcs=false",
                "-ldflags", f"-s -w -X main.version={VERSION} -X main.revision={commit}",
                "-o", str(exe), ".",
            ], cwd=source / "tools/launcher", check=True,
                env=dict(os.environ, GOOS=system, GOARCH=arch, CGO_ENABLED="0"))
            name = f"mechspc-{VERSION}-{target}"
            path = output / (name + ".zip")
            with zipfile.ZipFile(path, "w") as archive:
                put(archive, name + "/" + exe.name, exe.read_bytes(), True)
                put(archive, name + "/START-HERE.md", (source / "tools/launcher/START-HERE.md").read_bytes())
                put(archive, name + "/GO-LICENSE.txt", (goroot / "LICENSE").read_bytes())
                put(archive, name + "/SOURCE.txt", (commit + "\n").encode())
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
