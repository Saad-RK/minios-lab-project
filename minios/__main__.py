"""Entry point for MiniOS Lab (`python3 -m minios`)."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from minios.shell import run_repl, run_script


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser for MiniOS."""
    parser = argparse.ArgumentParser(
        prog="minios",
        description="MiniOS Lab — CS 225 Operating Systems Simulator",
    )
    parser.add_argument(
        "--script",
        type=Path,
        metavar="FILE",
        help="Execute commands non-interactively from a script file.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        metavar="N",
        help="Optional random seed for deterministic runs.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and launch either batch script mode or the REPL."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.seed is not None:
        random.seed(args.seed)

    if args.script is not None:
        return run_script(args.script)

    return run_repl()


if __name__ == "__main__":
    sys.exit(main())
