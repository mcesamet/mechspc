"""Run from the repository root with python -m tools.industrial --help."""

import argparse
import asyncio
from contextlib import ExitStack
import logging
import os
from pathlib import Path
import sys

from .capture import Capture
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
    mode.add_argument("--events", type=Path, help="offline JSON Lines input")
    mode.add_argument("--live", action="store_true", help="connect to all mapped sources")
    parser.add_argument("--profiles", type=Path, help="local connection profiles for --live")
    parser.add_argument("--output", type=Path, help="new capture JSON file")
    parser.add_argument("--stream", type=Path, help="new local live stream for Follow gateway")
    parser.add_argument("--seconds", type=int, help="live duration in seconds (1–3600, default 30)")
    parser.add_argument("--allow-plaintext", action="store_true", help="allow non-loopback unencrypted connections")
    args = parser.parse_args()
    if not args.live and (args.profiles or args.stream or args.seconds is not None or args.allow_plaintext):
        parser.error("--profiles, --stream, --seconds and --allow-plaintext require --live")
    if args.check == bool(args.output):
        parser.error("supply --output only for --events or --live")
    seconds = integer(30 if args.seconds is None else args.seconds, 1, 3600)
    with args.mapping.open("rb") as f:
        data = f.read(65_537)
        require(len(data) <= 65_536, "Mapping exceeds 64 KiB")
        sources = configuration(data.decode("utf-8"))
    if args.check:
        print(f"Valid mapping for {len(sources)} source(s). No connections opened.")
        return
    require(not args.output.exists() and not args.output.is_symlink(), "Choose a new output path")
    require(args.output.parent.is_dir() and os.access(args.output.parent, os.W_OK),
            "Choose a writable output directory")
    if args.live:
        require(not args.stream or args.output.resolve() != args.stream.resolve(), "Choose distinct output paths")
        options = connections(sources, args.profiles)
        prepare(sources, args.allow_plaintext)
    with ExitStack() as stack:
        stream = stack.enter_context(create(args.stream)) if args.stream else None
        capture = Capture(sources, stream)
        reason = "offline"
        try:
            if args.live:
                # aiomqtt requires add_reader on Windows too.
                with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                    reason = runner.run(collect(sources, capture, seconds, options))
            else:
                with args.events.open("rb") as f:
                    capture.offline(f)
            document = capture.finish()
            with create(args.output) as f:
                f.write(document.encode())
        except BaseException:
            if stream:
                capture.write({"end": "error", "packets": len(capture.packets)})
            raise
        if stream:
            capture.write({"end": reason, "packets": len(capture.packets)})
        print(f"Saved {len(capture.packets)} packets from {len(sources)} source(s) ({reason}).")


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
