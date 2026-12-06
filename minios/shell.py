"""Interactive and batch REPL shell for MiniOS Lab (Core + Stretch)."""

from __future__ import annotations

import shlex
import sys
import threading
from pathlib import Path
from typing import Callable

from minios import banker, bench, memory, pcb, probe, scheduler, sync_lab

EXEC_LOCK = threading.RLock()
PROMPT = "minios> "
BANNER = (
    "MiniOS Lab v0.1.0 — CS 225 Operating Systems Simulator\n"
    "Type 'help' for commands, 'help <cmd>' for usage, or 'exit' to quit."
)

CommandHandler = Callable[[list[str]], str]


def _optional_handler(mod: object, attr: str, stub_msg: str) -> CommandHandler:
    """Resolve a module command handler dynamically if present, else return a stub."""

    def _dispatch(args: list[str]) -> str:
        fn = getattr(mod, attr, None)
        if callable(fn):
            return fn(args)
        return stub_msg

    return _dispatch


def _handle_help(args: list[str]) -> str:
    """Return help text for all supported MiniOS commands."""
    # Lecture concept (Lecture 4, Ch. 3): Interactive command interpreter (shell)
    if len(args) > 1:
        return "ERR ARGS: Usage: help [command]"

    if args:
        cmd = args[0]
        if cmd in COMMANDS:
            usage = COMMAND_USAGE.get(cmd, cmd)
            desc = COMMAND_DESCRIPTIONS.get(cmd, "No description available.")
            return f"{cmd}: {desc}\nUsage: {usage}"
        return f"ERR UNKNOWN_CMD: Unknown command '{cmd}'."

    lines = ["Available commands:"]
    for name in sorted(COMMANDS):
        usage = COMMAND_USAGE.get(name, name)
        desc = COMMAND_DESCRIPTIONS.get(name, "")
        lines.append(f"  {usage:<48} {desc}")
    return "\n".join(lines)


def _handle_reset(args: list[str]) -> str:
    """Reset simulator state across modules."""
    if args:
        return "ERR ARGS: Usage: reset"

    result = pcb.handle_reset([])
    for mod in (banker, memory, scheduler):
        reset_fn = getattr(mod, "reset_state", None)
        if callable(reset_fn):
            reset_fn()
    return result


def _handle_tui(args: list[str]) -> str:
    """Launch the instruction-driven interactive terminal menu (`tui`)."""
    from minios.tui import run_tui

    if args:
        return "ERR ARGS: Usage: tui"
    run_tui(show_startup=False)
    return "Returned from MiniOS TUI."


def _handle_guide(args: list[str]) -> str:
    """Show step-by-step instructions for every MiniOS module (`guide`)."""
    from minios.tui import format_guide

    if args:
        return "ERR ARGS: Usage: guide"
    return format_guide()


def _handle_web(args: list[str]) -> str:
    """Launch the local stdlib Web UI server (`web [port]`)."""
    from minios.webui import serve_ui

    port = 8765
    if len(args) > 1:
        return "ERR ARGS: Usage: web [port]"
    if args:
        try:
            port = int(args[0])
        except ValueError:
            return f"ERR ARGS: Port must be an integer, got '{args[0]}'."
    serve_ui(port=port)
    return "Web UI closed."


def _handle_exit(args: list[str]) -> str:
    """Exit the MiniOS shell."""
    if args:
        return "ERR ARGS: Usage: exit"
    return "Exiting MiniOS."


COMMAND_DESCRIPTIONS: dict[str, str] = {
    "help": "Show command summary or usage for one command.",
    "exit": "Exit the MiniOS shell.",
    "load": "Load processes from a workload CSV file.",
    "ps": "Display process table or parent-child tree.",
    "spawn": "Spawn a new process into the process table.",
    "fork": "Fork a child process from an existing PID.",
    "kill": "Terminate a process by PID.",
    "log": "Show the process state-transition log.",
    "reset": "Reset simulator state.",
    "sched": "Run CPU scheduling simulation.",
    "sync": "Run synchronization lab experiments.",
    "bankers": "Run Banker's algorithm safety check.",
    "request": "Simulate a resource request via Banker's algorithm.",
    "detect": "Detect deadlocked processes and build wait-for graph.",
    "mem": "Inspect or configure memory state.",
    "malloc": "Allocate a contiguous memory block.",
    "free": "Free an allocated memory block.",
    "pagesize": "Get or set the virtual memory page size.",
    "pagetable": "Define or display a process page table.",
    "translate": "Translate a logical address to physical.",
    "tlb": "Inspect 4-entry LRU TLB hit ratio and EAT.",
    "pagerep": "Simulate page replacement (FIFO, LRU, OPT).",
    "probe": "Probe host OS metrics from /proc.",
    "bench": "Run benchmarks and export results/bench.csv.",
    "guide": "Show step-by-step instructions for all modules.",
    "tui": "Open the interactive instruction-driven terminal menu.",
    "web": "Open the local stdlib Web UI server.",
}

COMMAND_USAGE: dict[str, str] = {
    "help": "help [command]",
    "exit": "exit",
    "load": "load <file>",
    "ps": "ps [--tree]",
    "spawn": "spawn <name> <arrival> <burst> <priority>",
    "fork": "fork <pid>",
    "kill": "kill <pid>",
    "log": "log",
    "reset": "reset",
    "sched": "sched <algo> [quantum] [--preempt] [--aging] [--animate] [--detail]",
    "sync": "sync <problem> [threads] [seconds] [--deadlock]",
    "bankers": "bankers <file>",
    "request": "request <pid> <r1 r2 ...>",
    "detect": "detect [file]",
    "mem": "mem [--visual | init <KB>]",
    "malloc": "malloc <pid> <KB> <first|best|worst>",
    "free": "free <pid>",
    "pagesize": "pagesize [bytes]",
    "pagetable": "pagetable <pid> <f0 f1 ...>",
    "translate": "translate <pid> <logical>",
    "tlb": "tlb [reset]",
    "pagerep": "pagerep <fifo|lru|opt> <frames> <r0 r1 ...>",
    "probe": "probe [--all-cores] [--sched <other|batch|rr>]",
    "bench": "bench [num_seeds]",
    "guide": "guide",
    "tui": "tui",
    "web": "web [port]",
}

COMMANDS: dict[str, CommandHandler] = {
    "help": _handle_help,
    "exit": _handle_exit,
    "load": pcb.handle_load,
    "ps": pcb.handle_ps,
    "spawn": pcb.handle_spawn,
    "fork": pcb.handle_fork,
    "kill": pcb.handle_kill,
    "log": pcb.handle_log,
    "reset": _handle_reset,
    "sched": scheduler.handle_sched,
    "sync": sync_lab.handle_sync,
    "bankers": banker.handle_bankers,
    "request": banker.handle_request,
    "detect": banker.handle_detect,
    "mem": memory.handle_mem,
    "malloc": memory.handle_malloc,
    "free": memory.handle_free,
    "pagesize": memory.handle_pagesize,
    "pagetable": memory.handle_pagetable,
    "translate": memory.handle_translate,
    "tlb": _optional_handler(memory, "handle_tlb", "STUB tlb: not yet implemented."),
    "pagerep": _optional_handler(memory, "handle_pagerep", "STUB pagerep: not yet implemented."),
    "probe": probe.handle_probe,
    "bench": bench.handle_bench,
    "guide": _handle_guide,
    "tui": _handle_tui,
    "web": _handle_web,
}


def execute_tokens(tokens: list[str]) -> tuple[str | None, bool]:
    """Dispatch an already-tokenized command and guard against crashes."""
    # Lecture concept (Lecture 4, Ch. 3): System call / command dispatch & error isolation
    if not tokens:
        return None, False

    cmd, args = tokens[0], tokens[1:]
    handler = COMMANDS.get(cmd)
    if handler is None:
        return (
            f"ERR UNKNOWN_CMD: Unknown command '{cmd}'. Type 'help' for a list of commands.",
            False,
        )

    try:
        output = handler(args)
    except ValueError as exc:
        return f"ERR ARGS: {exc}", False
    except Exception as exc:  # noqa: BLE001 - REPL must never crash on command errors
        return f"ERR RUNTIME: {exc}", False

    return output, cmd == "exit"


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

    return execute_tokens(tokens)


def run_repl(*, show_banner: bool = True, with_web: bool = True, web_port: int = 8765) -> int:
    """Run MiniOS interactively (Web UI + silver terminal app on TTY, plain REPL otherwise)."""
    # Lecture concept (Lecture 4, Ch. 3): Interactive shell read-eval-print loop
    if sys.stdin.isatty() and sys.stdout.isatty() and show_banner:
        from minios.tui import run_app

        return run_app(show_startup=True, with_web=with_web, web_port=web_port)

    if sys.stdin.isatty():
        try:
            import readline  # noqa: F401
        except ImportError:
            pass
        if show_banner:
            print(BANNER)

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
    # Lecture concept (Lecture 4, Ch. 3): Non-interactive batch script interpreter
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

