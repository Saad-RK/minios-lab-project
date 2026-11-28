"""Process Control Block (PCB) and process table management stubs."""

from __future__ import annotations


def handle_load(args: list[str]) -> str:
    """Load processes from a workload CSV file (stub)."""
    return "STUB load: not yet implemented."


def handle_ps(args: list[str]) -> str:
    """Display the current process table (stub)."""
    return "STUB ps: not yet implemented."


def handle_spawn(args: list[str]) -> str:
    """Spawn a new process into the process table (stub)."""
    return "STUB spawn: not yet implemented."


def handle_kill(args: list[str]) -> str:
    """Terminate a process by PID (stub)."""
    return "STUB kill: not yet implemented."


def handle_reset(args: list[str]) -> str:
    """Reset the simulator state and process table (stub)."""
    return "STUB reset: not yet implemented."
