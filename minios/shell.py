"""Interactive and batch REPL shell for MiniOS Lab."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Callable

from minios import banker, bench, memory, pcb, probe, scheduler, sync_lab

PROMPT = "minios> "

CommandHandler = Callable[[list[str]], str]


def _handle_help(args: list[str]) -> str:
    """Return help text for all supported MiniOS commands."""
    if args:
        cmd = args[0]
        if cmd in COMMANDS:
            return f"{cmd}: {COMMAND_DESCRIPTIONS.get(cmd, 'No description available.')}"
        return f"ERR UNKNOWN_CMD: Unknown command '{cmd}'."

    lines = ["Available commands:"]
    for name in sorted(COMMANDS):
        desc = COMMAND_DESCRIPTIONS.get(name, "")
        lines.append(f"  {name:<12} {desc}")
    return "\n".join(lines)


def _handle_exit(args: list[str]) -> str:
    """Exit the MiniOS shell."""
    return "Exiting MiniOS."


COMMAND_DESCRIPTIONS: dict[str, str] = {
    "help": "Show this help message or help for a specific command.",
    "exit": "Exit the MiniOS shell.",
    "load": "Load processes from a workload CSV file.",
    "ps": "Display the current process table.",
    "spawn": "Spawn a new process.",
    "kill": "Terminate a process by PID.",
    "reset": "Reset simulator state.",
    "sched": "Run CPU scheduling simulation.",
    "sync": "Run synchronization lab experiments.",
    "bankers": "Run Banker's algorithm safety check.",
    "request": "Simulate a resource request via Banker's algorithm.",
    "mem": "Inspect or configure memory state.",
    "malloc": "Allocate a memory block.",
    "free": "Free an allocated memory block.",
    "pagesize": "Get or set the virtual memory page size.",
    "pagetable": "Display the page table.",
    "translate": "Translate a virtual address to a physical address.",
    "probe": "Probe host OS metrics from /proc.",
    "bench": "Run benchmarks and export results.",
}

COMMANDS: dict[str, CommandHandler] = {
    "help": _handle_help,
    "exit": _handle_exit,
    "load": pcb.handle_load,
    "ps": pcb.handle_ps,
    "spawn": pcb.handle_spawn,
    "kill": pcb.handle_kill,
    "reset": pcb.handle_reset,
    "sched": scheduler.handle_sched,
    "sync": sync_lab.handle_sync,
    "bankers": banker.handle_bankers,
    "request": banker.handle_request,
    "mem": memory.handle_mem,
    "malloc": memory.handle_malloc,
    "free": memory.handle_free,
    "pagesize": memory.handle_pagesize,
    "pagetable": memory.handle_pagetable,
    "translate": memory.handle_translate,
    "probe": probe.handle_probe,
    "bench": bench.handle_bench,
}


def execute_line(line: str) -> tuple[str | None, bool]:
    """Parse and execute a single command line.

    Returns a tuple of (output_text, should_exit).
    """
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None, False

    try:
        tokens = shlex.split(stripped)
    except ValueError as exc:
        return f"ERR SYNTAX: {exc}", False

    if not tokens:
        return None, False

    cmd, args = tokens[0], tokens[1:]
    handler = COMMANDS.get(cmd)
    if handler is None:
        return f"ERR UNKNOWN_CMD: Unknown command '{cmd}'. Type 'help' for a list of commands.", False

    try:
        output = handler(args)
    except ValueError as exc:
        return f"ERR ARGS: {exc}", False
    except Exception as exc:  # noqa: BLE001 - REPL must never crash on command errors
        return f"ERR RUNTIME: {exc}", False

    return output, cmd == "exit"


def run_repl() -> int:
    """Run the interactive MiniOS REPL loop."""
    while True:
        try:
            line = input(PROMPT)
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            continue

        output, should_exit = execute_line(line)
        if output:
            print(output)
        if should_exit:
            break

    return 0


def run_script(script_path: Path) -> int:
    """Execute commands non-interactively from a script file."""
    if not script_path.is_file():
        print(f"ERR IO: Script file not found: {script_path}")
        return 1

    try:
        lines = script_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        print(f"ERR IO: Failed to read script file '{script_path}': {exc}")
        return 1

    for line in lines:
        output, should_exit = execute_line(line)
        if output:
            print(output)
        if should_exit:
            break

    return 0
