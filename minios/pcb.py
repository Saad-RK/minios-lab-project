"""Process Control Block (PCB), process table, fork tree, and state log (M0 Core + Stretch)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

VALID_STATES = ("NEW", "READY", "RUNNING", "WAITING", "TERMINATED")
REQUIRED_CSV_COLUMNS = ("pid", "name", "arrival", "burst", "priority")


@dataclass
class PCB:
    """Process Control Block representing a single simulated process."""

    pid: int
    name: str
    state: str = "READY"
    arrival: int = 0
    burst: int = 1
    remaining: int | None = None
    priority: int = 0
    first_run: int | None = None
    finish: int | None = None
    ppid: int | None = None

    def __post_init__(self) -> None:
        if self.remaining is None:
            self.remaining = self.burst
        if self.state not in VALID_STATES:
            raise ValueError(f"Invalid PCB state '{self.state}'.")


_PROCESS_TABLE: dict[int, PCB] = {}
_NEXT_PID: int = 1
_TRANSITION_LOG: list[str] = []


def record_transition(pid: int, name: str, old_state: str, new_state: str, note: str = "") -> None:
    """Append a state transition entry to the process transition log."""
    suffix = f" ({note})" if note else ""
    _TRANSITION_LOG.append(f"PID {pid} ({name}): {old_state} -> {new_state}{suffix}")


def get_transition_log() -> list[str]:
    """Return a copy of the state-transition log."""
    return list(_TRANSITION_LOG)


def get_process_table() -> list[PCB]:
    """Return all PCBs ordered by PID."""
    return [_PROCESS_TABLE[pid] for pid in sorted(_PROCESS_TABLE)]


def reset_process_table() -> None:
    """Clear all PCBs, transition log, and reset the PID allocator."""
    global _NEXT_PID
    _PROCESS_TABLE.clear()
    _TRANSITION_LOG.clear()
    _NEXT_PID = 1


def _parse_nonneg_int(raw: str, field: str, *, min_value: int = 0) -> int:
    """Parse an integer argument and enforce a lower bound."""
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"'{field}' must be an integer, got '{raw}'.") from exc
    if value < min_value:
        raise ValueError(f"'{field}' must be >= {min_value}, got {value}.")
    return value


def _iter_workload_rows(raw_lines: list[str]) -> list[tuple[int, dict[str, str]]]:
    """Parse non-comment workload lines from either CSV (comma) or TXT (whitespace) format."""
    # Lecture concept (Lecture 4, Ch. 3): Multi-format workload ingestion (.csv and .txt)
    header_line = raw_lines[0]
    if "," in header_line:
        reader = csv.DictReader(raw_lines)
        if not reader.fieldnames:
            raise ValueError("Workload file is missing a header row.")
        headers = [col.strip() for col in reader.fieldnames if col]
        missing = [col for col in REQUIRED_CSV_COLUMNS if col not in set(headers)]
        if missing:
            raise ValueError(
                f"Header missing required columns ({', '.join(missing)}). "
                f"Expected: {','.join(REQUIRED_CSV_COLUMNS)}"
            )
        rows: list[tuple[int, dict[str, str]]] = []
        for row_num, raw_row in enumerate(reader, start=2):
            row = {k.strip(): (v.strip() if v is not None else "") for k, v in raw_row.items() if k}
            if any(row.values()):
                rows.append((row_num, row))
        return rows

    headers = [col.strip() for col in header_line.split() if col.strip()]
    missing = [col for col in REQUIRED_CSV_COLUMNS if col not in set(headers)]
    if missing:
        raise ValueError(
            f"Header missing required columns ({', '.join(missing)}). "
            f"Expected: {','.join(REQUIRED_CSV_COLUMNS)}"
        )
    rows = []
    for row_num, line in enumerate(raw_lines[1:], start=2):
        cols = line.split()
        if len(cols) != len(headers):
            raise ValueError(f"Row {row_num} expected {len(headers)} columns, got {len(cols)}.")
        rows.append((row_num, dict(zip(headers, cols))))
    return rows


def load_workload_csv(path: Path) -> list[PCB]:
    """Parse a workload .csv (comma) or .txt (whitespace/comma) file into validated PCBs."""
    # Lecture concept (Lecture 4, Ch. 3): Process Control Block (PCB) creation from job workload
    if not path.is_file():
        raise FileNotFoundError(f"Workload file not found: {path}")

    raw_lines = [
        ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")
    ]
    if not raw_lines:
        raise ValueError("Workload file is missing a header row.")

    loaded: dict[int, PCB] = {}
    for row_num, row in _iter_workload_rows(raw_lines):
        pid = _parse_nonneg_int(row["pid"], f"pid (row {row_num})", min_value=1)
        if pid in loaded:
            raise ValueError(f"Duplicate PID {pid} at row {row_num}.")

        name = row["name"]
        if not name:
            raise ValueError(f"Process name cannot be empty at row {row_num}.")

        arrival = _parse_nonneg_int(row["arrival"], f"arrival (row {row_num})", min_value=0)
        burst = _parse_nonneg_int(row["burst"], f"burst (row {row_num})", min_value=1)
        priority = _parse_nonneg_int(row["priority"], f"priority (row {row_num})", min_value=0)

        loaded[pid] = PCB(
            pid=pid,
            name=name,
            state="READY",
            arrival=arrival,
            burst=burst,
            remaining=burst,
            priority=priority,
        )

    if not loaded:
        raise ValueError(f"Workload file '{path}' contains no process rows.")

    return [loaded[pid] for pid in sorted(loaded)]


def format_process_table(processes: list[PCB]) -> str:
    """Format the PCB list into an aligned CLI table."""
    # Lecture concept (Lecture 4, Ch. 3): Process table inspection (ps)
    if not processes:
        return "Process table is empty. Use 'load <file>' or 'spawn <name> <arrival> <burst> <priority>'."

    header = (
        f"{'PID':<4} {'NAME':<10} {'STATE':<11} {'ARR':>4} "
        f"{'BURST':>5} {'REM':>4} {'PRIO':>4} {'FIRST':>5} {'FINISH':>6}"
    )
    divider = "-" * len(header)
    lines = [header, divider]

    for proc in processes:
        first_str = "-" if proc.first_run is None else str(proc.first_run)
        finish_str = "-" if proc.finish is None else str(proc.finish)
        lines.append(
            f"{proc.pid:<4} {proc.name:<10} {proc.state:<11} {proc.arrival:>4} "
            f"{proc.burst:>5} {proc.remaining:>4} {proc.priority:>4} "
            f"{first_str:>5} {finish_str:>6}"
        )

    return "\n".join(lines)


def format_process_tree(processes: list[PCB]) -> str:
    """Format processes as an indented parent-child hierarchy tree."""
    # Lecture concept (Lecture 4, Ch. 3): Process hierarchy tree created by fork()
    if not processes:
        return "Process table is empty."

    by_pid = {p.pid: p for p in processes}
    children: dict[int | None, list[PCB]] = {}
    for proc in processes:
        parent_key = proc.ppid if proc.ppid in by_pid else None
        children.setdefault(parent_key, []).append(proc)

    lines = ["Process Tree:"]

    def walk(node: PCB, prefix: str, is_last: bool) -> None:
        branch = "`-- " if is_last else "|-- "
        lines.append(f"{prefix}{branch}PID {node.pid} ({node.name}) [{node.state}, prio={node.priority}]")
        kids = sorted(children.get(node.pid, []), key=lambda p: p.pid)
        child_prefix = prefix + ("    " if is_last else "|   ")
        for idx, kid in enumerate(kids):
            walk(kid, child_prefix, idx == len(kids) - 1)

    roots = sorted(children.get(None, []), key=lambda p: p.pid)
    for idx, root in enumerate(roots):
        walk(root, "", idx == len(roots) - 1)
    return "\n".join(lines)


def handle_load(args: list[str]) -> str:
    """Load processes from a workload CSV file into the process table."""
    # Lecture concept (Lecture 4, Ch. 3): Admitting batch jobs into the process table
    global _NEXT_PID
    if len(args) != 1:
        return "ERR ARGS: Usage: load <file>"

    path = Path(args[0])
    try:
        processes = load_workload_csv(path)
    except FileNotFoundError as exc:
        return f"ERR IO: {exc}"
    except (OSError, csv.Error) as exc:
        return f"ERR IO: Failed to read '{path}': {exc}"
    except ValueError as exc:
        return f"ERR FORMAT: {exc}"

    _PROCESS_TABLE.clear()
    _TRANSITION_LOG.clear()
    for proc in processes:
        _PROCESS_TABLE[proc.pid] = proc
        record_transition(proc.pid, proc.name, "NEW", "READY", f"loaded from {path.name}")
    _NEXT_PID = max(_PROCESS_TABLE) + 1

    return f"Loaded {len(processes)} processes from {path}."


def handle_ps(args: list[str]) -> str:
    """Display the current process table or tree (`ps [--tree]`)."""
    if not args:
        return format_process_table(get_process_table())
    if args == ["--tree"]:
        return format_process_tree(get_process_table())
    return "ERR ARGS: Usage: ps [--tree]"


def handle_spawn(args: list[str]) -> str:
    """Spawn a new process into the process table."""
    # Lecture concept (Lecture 4, Ch. 3): Dynamic process creation & PID assignment
    global _NEXT_PID
    if len(args) != 4:
        return "ERR ARGS: Usage: spawn <name> <arrival> <burst> <priority>"

    name = args[0].strip()
    if not name:
        return "ERR ARGS: Process name cannot be empty."

    try:
        arrival = _parse_nonneg_int(args[1], "arrival", min_value=0)
        burst = _parse_nonneg_int(args[2], "burst", min_value=1)
        priority = _parse_nonneg_int(args[3], "priority", min_value=0)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    pid = _NEXT_PID
    _NEXT_PID += 1
    _PROCESS_TABLE[pid] = PCB(
        pid=pid,
        name=name,
        state="READY",
        arrival=arrival,
        burst=burst,
        remaining=burst,
        priority=priority,
    )
    record_transition(pid, name, "NEW", "READY", "spawned")
    return f"Spawned PID {pid} (name={name}, arrival={arrival}, burst={burst}, priority={priority})."


def handle_fork(args: list[str]) -> str:
    """Create a child process duplicating an existing parent PCB (`fork <pid>`)."""
    # Lecture concept (Lecture 4, Ch. 3): UNIX fork() parent-child process creation
    global _NEXT_PID
    if len(args) != 1:
        return "ERR ARGS: Usage: fork <pid>"

    try:
        ppid = _parse_nonneg_int(args[0], "pid", min_value=1)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    parent = _PROCESS_TABLE.get(ppid)
    if parent is None:
        return f"ERR NOT_FOUND: Parent PID {ppid} not found."
    if parent.state == "TERMINATED":
        return f"ERR STATE: Cannot fork from TERMINATED PID {ppid}."

    child_pid = _NEXT_PID
    _NEXT_PID += 1
    child = PCB(
        pid=child_pid,
        name=f"{parent.name}_c{child_pid}",
        state="READY",
        arrival=parent.arrival,
        burst=parent.burst,
        remaining=parent.burst,
        priority=parent.priority,
        ppid=ppid,
    )
    _PROCESS_TABLE[child_pid] = child
    record_transition(child_pid, child.name, "NEW", "READY", f"forked from PID {ppid}")
    return f"Forked child PID {child_pid} ({child.name}) from parent PID {ppid}."


def handle_kill(args: list[str]) -> str:
    """Terminate a process by PID."""
    # Lecture concept (Lecture 4, Ch. 3): Process termination & state transition to TERMINATED
    if len(args) != 1:
        return "ERR ARGS: Usage: kill <pid>"

    try:
        pid = _parse_nonneg_int(args[0], "pid", min_value=1)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    proc = _PROCESS_TABLE.get(pid)
    if proc is None:
        return f"ERR NOT_FOUND: No process with PID {pid}."
    if proc.state == "TERMINATED":
        return f"ERR STATE: Process {pid} ({proc.name}) is already TERMINATED."

    old_state = proc.state
    proc.state = "TERMINATED"
    record_transition(pid, proc.name, old_state, "TERMINATED", "killed")
    return f"Terminated PID {pid} ({proc.name})."


def handle_log(args: list[str]) -> str:
    """Display recorded process state transitions (`log`)."""
    if args:
        return "ERR ARGS: Usage: log"
    if not _TRANSITION_LOG:
        return "State-transition log is empty."
    return "\n".join(_TRANSITION_LOG)


def handle_reset(args: list[str]) -> str:
    """Reset the simulator state and process table."""
    if args:
        return "ERR ARGS: Usage: reset"
    reset_process_table()
    return "Simulator state reset."

