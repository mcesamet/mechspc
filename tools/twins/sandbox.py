"""Linux x86-64 isolation for reviewed co-simulation examples. No fallback."""
import json
import os
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryFile

LIMIT = 256 * 1024
WORKER = Path(__file__).with_name("worker.py")


def command(fd):
    if platform.system() != "Linux" or platform.machine() != "x86_64" or os.getuid() == 0:
        raise RuntimeError("Use an unprivileged x86-64 Linux account with bubblewrap")
    python = Path("/usr/bin/python3").resolve(strict=True)
    if not python.name.startswith("python3."):
        raise RuntimeError("Expected a versioned system Python")
    lib = "/usr/lib/x86_64-linux-gnu"
    loader = "/lib64/ld-linux-x86-64.so.2"
    args = [
        "/usr/bin/bwrap", "--unshare-user", "--disable-userns", "--unshare-pid",
        "--unshare-net", "--unshare-ipc", "--unshare-uts", "--hostname", "fmi",
        "--die-with-parent", "--new-session", "--clearenv", "--cap-drop", "ALL",
        "--ro-bind", str(python), str(python), "--ro-bind", loader, loader,
        "--symlink", "usr/lib", "/lib", "--dir", "/resources",
        "--ro-bind", str(WORKER), "/worker.py", "--ro-bind-data", str(fd), "/model.so",
    ]
    stdlib = "/usr/lib/" + python.name
    args.extend(["--ro-bind", stdlib, stdlib])
    for name in ("m.so.6", "c.so.6", "z.so.1", "expat.so.1", "ffi.so.8", "seccomp.so.2",
                 "gcc_s.so.1", "pthread.so.0", "stdc++.so.6", "dl.so.2", "rt.so.1"):
        path = lib + "/lib" + name
        args.extend(["--ro-bind", path, path])
    return args + ["--chdir", "/", "--remount-ro", "/", "--", str(python), "-I", "-S", "-B", "/worker.py"]


def invoke(binary, request):
    # Pass a copy of the already checked bytes. Never mount the source archive or workspace.
    with TemporaryFile() as lib, TemporaryFile() as out, TemporaryFile() as err:
        lib.write(binary)
        lib.seek(0)
        try:
            proc = subprocess.run(command(lib.fileno()), input=json.dumps(request, allow_nan=False).encode(),
                                  env={}, cwd="/", pass_fds=(lib.fileno(),), timeout=10, stdout=out, stderr=err)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("FMU wall deadline exceeded") from exc
        if proc.returncode:
            err.seek(0)
            reason = ascii(err.read(1024).decode(errors="replace"))
            raise RuntimeError(f"Isolated worker failed ({proc.returncode}): {reason}")
        out.seek(0)
        data = out.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise RuntimeError("Oversized worker response")
        return json.loads(data)
