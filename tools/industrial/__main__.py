"""Run from the repository root with python -m tools.industrial --help."""

import argparse
import asyncio
from contextlib import ExitStack
import logging
import os
from pathlib import Path
import sys

from .archive import RunWriter
from .audit import audit, recover_to
from .capture import Capture, encode, write_all
from .live import collect, prepare
from .mapping import configuration, integer, require
from .profiles import connections


def create(path):
    # Never follow an existing output or truncate an earlier experiment.
    return open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600))


def main():
    parser = argparse.ArgumentParser(description="Read-only MECHSPC instrument gateway", allow_abbrev=False)
    parser.add_argument("mapping", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="validate only, without connecting")
    mode.add_argument("--verify-archive", type=Path, help="reapply this mapping to a saved archive offline")
    parser.add_argument("--recover", action="store_true", help="allow complete blocks of an interrupted or failed run")
    parser.add_argument("--recover-to", type=Path, help="copy the verified prefix of an interrupted run to a new file")
    mode.add_argument("--events", type=Path, help="offline JSON Lines input")
    mode.add_argument("--live", action="store_true", help="connect to all mapped sources")
    parser.add_argument("--profiles", type=Path, help="local connection profiles for --live")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--output", type=Path, help="new bounded capture JSON file")
    output.add_argument("--archive", type=Path, help="new .mechspc-run file with original frames and indexed readings")
    parser.add_argument("--limit-mib", type=int, help="stop before the archive exceeds 1–1024 MiB (default 64)")
    parser.add_argument("--stream", type=Path, help="new local live stream for Follow gateway")
    parser.add_argument("--seconds", type=int, help="live duration in seconds (1–3600, default 30)")
    parser.add_argument("--allow-plaintext", action="store_true", help="allow non-loopback unencrypted connections")
    args = parser.parse_args()
    if not args.live and (args.profiles or args.stream or args.seconds is not None or args.allow_plaintext):
        parser.error("--profiles, --stream, --seconds and --allow-plaintext require --live")
    destination = args.output or args.archive
    if args.recover_to and not args.recover:
        parser.error("--recover-to requires --recover and --verify-archive")
    if args.recover and not args.verify_archive:
        parser.error("--recover requires --verify-archive")
    if bool(args.check or args.verify_archive) == bool(destination):
        parser.error("use --output or --archive only for --events or --live")
    if args.limit_mib is not None and not args.archive:
        parser.error("--limit-mib requires --archive")
    limit = integer(64 if args.limit_mib is None else args.limit_mib, 1, 1024)
    seconds = integer(30 if args.seconds is None else args.seconds, 1, 3600)
    with args.mapping.open("rb") as f:
        data = f.read(65_537)
        require(len(data) <= 65_536, "Mapping exceeds 64 KiB")
        sources = configuration(data.decode("utf-8"))
    if args.verify_archive:
        with args.verify_archive.open("rb") as f:
            result = recover_to(f, args.recover_to, data, sources) if args.recover_to else audit(f, data, sources, args.recover)
            print(encode(result))
        return
    if args.check:
        print(f"Valid mapping for {len(sources)} source(s). No connections opened.")
        return
    require(not destination.exists() and not destination.is_symlink(), "Choose a new output path")
    require(destination.parent.is_dir() and os.access(destination.parent, os.W_OK),
            "Choose a writable output directory")
    if args.live:
        require(not args.stream or destination.resolve() != args.stream.resolve(), "Choose distinct output paths")
        options = connections(sources, args.profiles)
        prepare(sources, args.allow_plaintext)
    with ExitStack() as stack:
        stream = stack.enter_context(create(args.stream)) if args.stream else None
        archive = None
        if args.archive:
            count = sum(len(s["channels"]) for s in sources.values())
            archive = RunWriter(stack.enter_context(create(destination)), data, count, args.live, limit)
        capture = Capture(sources, stream, archive)
        reason = "offline"
        try:
            if args.live:
                # aiomqtt requires add_reader on Windows too.
                with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                    reason = runner.run(collect(sources, capture, seconds, options))
            else:
                with args.events.open("rb") as f:
                    reason = capture.offline(f)
            if archive:
                capture.validate_sources()
                archive.finish(reason)
            else:
                document = capture.finish()
                with create(destination) as f:
                    write_all(f, document.encode())
        except BaseException:
            if archive:
                archive.finish("error")
            if capture.stream:
                capture.write({"end": "error", "packets": len(capture.packets)})
            raise
        if capture.stream:
            capture.write({"end": reason, "packets": len(capture.packets)})
        print(f"Saved {capture.total} packets from {len(sources)} source(s) ({reason}).")


if __name__ == "__main__":
    # Third-party logs can include endpoint details and device payloads.
    logging.disable(logging.CRITICAL)
    try:
        main()
    except (ValueError, RecursionError) as error:
        sys.exit(f"Acquisition failed: {error}")
    except OSError as error:
        sys.exit(f"File or device unavailable ({type(error).__name__})")
    except KeyboardInterrupt:
        sys.exit("Acquisition interrupted")
