"""Entry point for MiniOS Lab (`python3 -m minios`)."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from minios.shell import execute_tokens, run_repl, run_script


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser for MiniOS."""
    # Lecture concept (Lecture 4, Ch. 3): Command-line OS shell invocation & batch execution
    parser = argparse.ArgumentParser(
        prog="minios",
        description="MiniOS Lab — CS 225 Operating Systems Simulator",
    )
    parser.add_argument(
        "command",
        nargs="*",
        help="Optional single command to execute directly (e.g., 'probe').",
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
    parser.add_argument(
        "--tui",
        action="store_true",
        help="Launch the terminal-only instruction-driven interactive app (no web server).",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="Launch the standalone Web UI server (opens in browser).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Port for the Web UI server (default: 8765).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and launch script mode, Web UI, TUI, direct command, or default hybrid mode."""
    # Lecture concept (Lecture 4, Ch. 3): Process entry point & execution modes
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.seed is not None:
        random.seed(args.seed)

    if args.web:
        from minios.webui import serve_ui

        return serve_ui(port=args.port)

    if args.tui:
        from minios.tui import run_tui

        return run_tui(show_startup=True)

    if args.script is not None and args.command:
        print("ERR ARGS: Cannot combine --script with a direct command.")
        return 1

    if args.script is not None:
        return run_script(args.script)

    if args.command:
        output, _ = execute_tokens(args.command)
        if output:
            print(output)
        return 1 if (output and output.startswith("ERR ")) else 0

    return run_repl(web_port=args.port)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nExiting MiniOS.")
        sys.exit(0)

