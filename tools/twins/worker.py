"""Private FMI 2.0 Co-Simulation ABI subset. Copied into a disposable namespace."""
import ctypes as c
import errno
import json
import math
import os
import resource
import sys

P, D, I, U, S, N = c.c_void_p, c.c_double, c.c_int, c.c_uint, c.c_char_p, c.c_size_t
LOGGER = c.CFUNCTYPE(None, P, S, I, S, S)


class Callbacks(c.Structure):
    _fields_ = [("logger", LOGGER), ("allocateMemory", P), ("freeMemory", P),
                ("stepFinished", P), ("componentEnvironment", P)]


def limits():
    if not (sys.flags.isolated and sys.flags.no_site and os.getuid() != 0
            and __file__ == "/worker.py" and os.uname().nodename == "fmi"
            and os.statvfs("/").f_flag & os.ST_RDONLY and not os.path.exists("/proc")):
        raise RuntimeError("Missing runtime isolation")
    for key, value in [(resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 256 * 1024),
                       (resource.RLIMIT_AS, 256 * 1024**2), (resource.RLIMIT_CPU, 4),
                       (resource.RLIMIT_NPROC, 0), (resource.RLIMIT_NOFILE, 32)]:
        resource.setrlimit(key, (value, value))


def restrict():
    # Install before dlopen (including constructors). No network, process creation or exec.
    sc = c.CDLL("libseccomp.so.2")
    sc.seccomp_init.restype = P
    sc.seccomp_init.argtypes = [U]
    sc.seccomp_syscall_resolve_name.argtypes = [S]
    sc.seccomp_rule_add.argtypes = [P, U, I, U]
    sc.seccomp_load.argtypes = [P]
    sc.seccomp_release.argtypes = [P]
    ctx = sc.seccomp_init(0x00050000 | errno.EPERM)  # SCMP_ACT_ERRNO
    if not ctx:
        raise RuntimeError("seccomp unavailable")
    try:
        for name in (b"read write close openat newfstatat fstat statx lseek pread64 readlink readlinkat "
                     b"access faccessat getcwd getdents64 fcntl mmap mprotect munmap brk mremap madvise "
                     b"clock_gettime gettimeofday time getrandom futex getpid gettid rt_sigaction "
                     b"rt_sigprocmask rt_sigreturn sigaltstack exit exit_group").split():
            number = sc.seccomp_syscall_resolve_name(name)
            if number < 0 or sc.seccomp_rule_add(ctx, 0x7fff0000, number, 0):  # SCMP_ACT_ALLOW
                raise RuntimeError("seccomp rule unavailable")
        if sc.seccomp_load(ctx):
            raise RuntimeError("seccomp installation failed")
    finally:
        sc.seccomp_release(ctx)


def simulate(q):
    libc = c.CDLL(None)
    # C variadic diagnostics are ignored on this x86-64 ABI. No model log is a result.
    callbacks = Callbacks(LOGGER(lambda *_: None), c.cast(libc.calloc, P), c.cast(libc.free, P), None, None)
    restrict()
    try:
        os.uname()
    except PermissionError:
        pass
    else:
        raise RuntimeError("Syscall filter did not engage")
    lib = c.CDLL("/model.so")

    def symbol(name, result, *args):
        f = getattr(lib, "fmi2" + name)
        f.restype, f.argtypes = result, args
        return f

    if symbol("GetVersion", S)() != b"2.0":
        raise RuntimeError("Unexpected FMI version")
    instantiate = symbol("Instantiate", P, S, I, S, S, c.POINTER(Callbacks), I, I)
    instance = instantiate(b"review", 1, q["guid"].encode(), b"file:///resources/", c.byref(callbacks), 0, 0)
    if not instance:
        raise RuntimeError("FMI instantiation failed")

    def call(name, types=(), *args):
        status = symbol(name, I, P, *types)(instance, *args)
        if status != 0:
            raise RuntimeError(f"fmi2{name} returned {status}")

    integer = q["integer"]
    scalar = I if integer else D
    output = U(q["output"])
    step = q["step_us"] / 1_000_000

    def set_real(ref, value):
        call("SetReal", (c.POINTER(U), N, c.POINTER(D)), c.byref(U(ref)), 1, c.byref(D(value)))

    def read():
        value = scalar()
        call("GetInteger" if integer else "GetReal", (c.POINTER(U), N, c.POINTER(scalar)),
             c.byref(output), 1, c.byref(value))
        if not math.isfinite(value.value):
            raise RuntimeError("Nonfinite FMI output")
        return value.value

    def run():
        call("SetupExperiment", (I, D, D, I, D), 0, 0, 0, 1, q["count"] * q["step_us"] / 1_000_000)
        for ref, value in q["parameters"]:
            set_real(ref, value)
        call("EnterInitializationMode")
        if q["input"] is not None:
            set_real(q["input"], q["values"][0])
        call("ExitInitializationMode")
        values = [read()]
        for i in range(q["count"]):
            if q["input"] is not None:
                set_real(q["input"], q["values"][i])
            call("DoStep", (D, D, I), i * q["step_us"] / 1_000_000, step, 1)
            values.append(read())
        call("Terminate")
        return values

    first = run()
    call("Reset")
    replay = run()
    symbol("FreeInstance", None, P)(instance)
    return [first, replay]


if __name__ == "__main__":
    limits()
    data = json.loads(sys.stdin.buffer.read(65536))
    print(json.dumps(simulate(data), allow_nan=False))
