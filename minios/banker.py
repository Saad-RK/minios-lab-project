"""Banker's algorithm deadlock avoidance module."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class BankerState:
    """Represents the resource allocation state for Banker's algorithm."""

    available: list[int]
    allocation: list[list[int]]
    maximum: list[list[int]]

    @property
    def num_processes(self) -> int:
        return len(self.allocation)

    @property
    def num_resources(self) -> int:
        return len(self.available)

    @property
    def need(self) -> list[list[int]]:
        """Compute the Need matrix (Max - Allocation)."""
        return [
            [self.maximum[i][j] - self.allocation[i][j] for j in range(self.num_resources)]
            for i in range(self.num_processes)
        ]

    def is_safe(self) -> tuple[bool, list[int]]:
        """Run Banker's safety algorithm and return (is_safe, safe_sequence)."""
        # Lecture concept (Lecture 10-11, Ch. 7): Banker's safety algorithm (Work/Finish vectors)
        work = list(self.available)
        finish = [False] * self.num_processes
        need = self.need
        sequence: list[int] = []

        while len(sequence) < self.num_processes:
            progressed = False
            for i in range(self.num_processes):
                if finish[i]:
                    continue
                if all(need[i][j] <= work[j] for j in range(self.num_resources)):
                    for j in range(self.num_resources):
                        work[j] += self.allocation[i][j]
                    finish[i] = True
                    sequence.append(i)
                    progressed = True
            if not progressed:
                return False, []

        return True, sequence


_STATE: BankerState | None = None


def load_banker_state(path: Path) -> BankerState:
    """Parse a Banker's algorithm state file (e.g., workloads/bankers.txt)."""
    # Lecture concept (Lecture 10-11, Ch. 7): Resource-allocation matrices (Available, Allocation, Max)
    if not path.is_file():
        raise FileNotFoundError(f"Banker's state file not found: {path}")

    available: list[int] | None = None
    allocation: list[list[int]] = []
    maximum: list[list[int]] = []
    section: str | None = None

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        head = tokens[0].lower()

        if head == "available":
            available = [int(x) for x in tokens[1:]]
            section = None
        elif head == "allocation":
            section = "allocation"
        elif head == "max":
            section = "max"
        elif section == "allocation":
            allocation.append([int(x) for x in tokens])
        elif section == "max":
            maximum.append([int(x) for x in tokens])
        else:
            raise ValueError(f"Unexpected line in {path}: {raw_line}")

    if available is None or not allocation or len(allocation) != len(maximum):
        raise ValueError("Invalid Banker's file: missing available, allocation, or matching max rows.")

    num_res = len(available)
    for row in allocation + maximum:
        if len(row) != num_res:
            raise ValueError("Resource vector length mismatch in Banker's file.")

    return BankerState(available=available, allocation=allocation, maximum=maximum)


def format_state(state: BankerState) -> str:
    """Format Available, Allocation, Max, Need matrices, and SAFE/UNSAFE status."""
    # Lecture concept (Lecture 10-11, Ch. 7): Need matrix display & safe sequence reporting
    safe, seq = state.is_safe()
    lines = [f"Available: {' '.join(map(str, state.available))}"]
    lines.append("PID  Allocation      Max             Need")
    need = state.need
    for i in range(state.num_processes):
        alloc_s = " ".join(map(str, state.allocation[i]))
        max_s = " ".join(map(str, state.maximum[i]))
        need_s = " ".join(map(str, need[i]))
        lines.append(f"P{i:<3} {alloc_s:<15} {max_s:<15} {need_s}")

    if safe:
        seq_str = ",".join(f"P{pid}" for pid in seq)
        lines.append(f"SAFE: {seq_str}")
    else:
        lines.append("UNSAFE")
    return "\n".join(lines)


def handle_bankers(args: list[str]) -> str:
    """Load or inspect Banker's algorithm state and run the safety check."""
    # Lecture concept (Lecture 10-11, Ch. 7): Deadlock avoidance safety-check CLI command
    global _STATE
    if not args:
        if _STATE is None:
            return "ERR ARGS: Usage: bankers <file>"
        return format_state(_STATE)

    if len(args) != 1:
        return "ERR ARGS: Usage: bankers <file>"

    path = Path(args[0])
    try:
        _STATE = load_banker_state(path)
    except FileNotFoundError as exc:
        return f"ERR IO: {exc}"
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    return format_state(_STATE)


def handle_request(args: list[str]) -> str:
    """Simulate a resource request using Banker's algorithm (stub)."""
    return "STUB request: not yet implemented."
