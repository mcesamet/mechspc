"""Build the exact review packet, or check private evidence for this checkout."""
import argparse
from pathlib import Path
import subprocess
import sys
import time

from tools.equations import ROOT
from .templates import prepare
from .packet import clean_source, encode, engineering
from .records import EvidenceError, assess


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("packet", "prepare", "check"))
    parser.add_argument("--out", type=Path, help="New private directory for unsigned templates")
    parser.add_argument("--reviews", type=Path, help="Private review directory outside the source tree")
    parser.add_argument("--authority-sha256", help="Independently approved authority digest")
    args = parser.parse_args(argv)
    if (args.action == "prepare") != (args.out is not None):
        parser.error("Use --out with prepare only")
    if (args.reviews is None) != (args.authority_sha256 is None) or (args.action != "check" and args.reviews):
        parser.error("Use both --reviews and --authority-sha256 with check only")
    try:
        packet = engineering(clean_source())
        if args.action == "prepare":
            output = prepare(packet, args.out, ROOT)
        elif args.action == "packet":
            output = packet
        else:
            output = assess(packet, args.reviews, args.authority_sha256, now=int(time.time()))
    except EvidenceError as error:
        print(f"Review blocked. {error}.", file=sys.stderr)
        return 1
    except (OSError, ImportError, ValueError, TypeError, RecursionError, AssertionError, KeyError,
            subprocess.CalledProcessError) as error:
        print(f"Review unavailable ({type(error).__name__}). Check the checkout, dependencies, authority and evidence.",
              file=sys.stderr)
        return 1
    sys.stdout.buffer.write(encode(output))
    return 2 if output.get("status") == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
