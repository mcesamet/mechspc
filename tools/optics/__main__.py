"""Print a surface table or check its exact bytes in two optional tracers."""
import argparse
from pathlib import Path
import sys

from .transfer import encoded, read, require, transfer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--check", type=Path, help="Reviewed, unchanged surface table")
    args = parser.parse_args()
    table, expected = transfer(read(args.project))
    if args.check:
        require(encoded(table) == read(args.check), "Surface transfer changed")
        from .comparison import compare
        table = compare(table, expected)
    sys.stdout.buffer.write(encoded(table))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, ImportError, OSError, RecursionError, KeyError) as error:
        sys.exit(f"Cannot evaluate optical transfer ({type(error).__name__}). Check design, dependencies and surface bytes.")
