"""Command line entry point: ``python -m pipeline``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import config
from .pipeline import run
from .validation import DataValidationError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m pipeline",
        description="Clean the raw Zamalek SC extracts and build the star schema tables.",
    )
    parser.add_argument(
        "--raw",
        type=Path,
        default=config.RAW_DIR,
        help=f"directory holding the raw CSVs (default: {config.RAW_DIR})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=config.PROCESSED_DIR,
        help=f"directory to write the tables to (default: {config.PROCESSED_DIR})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate and build in memory without writing any files",
    )
    parser.add_argument("--quiet", action="store_true", help="only print the headline numbers")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        result = run(raw_dir=args.raw, out_dir=args.out, write=not args.dry_run)
    except DataValidationError as error:
        print("pipeline stopped: the raw data failed validation", file=sys.stderr)
        print(error.report.error_summary(), file=sys.stderr)
        return 1

    counts = result.row_counts()
    headline = result.headline()

    if not args.quiet:
        print("tables written to", args.out)
        for name, rows in counts.items():
            print(f"  {name:<20} {rows:>6} rows")
        print()
        print(result.report.summary())
        print()

    print("headline numbers")
    for key, value in headline.items():
        print(f"  {key:<15} {value}")

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
