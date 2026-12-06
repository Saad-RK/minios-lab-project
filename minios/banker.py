"""Banker's algorithm deadlock avoidance and deadlock detection module (M3 Core + Stretch)."""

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

    def detect_deadlock(self) -> tuple[list[int], dict[int, list[int]]]:
        """Run deadlock detection and construct a process wait-for graph (Stretch)."""
        # Lecture concept (Lecture 10-11, Ch. 7): Deadlock detection & wait-for graph construction
        work = list(self.available)
        request = self.need
        finish = [all(self.allocation[i][j] == 0 for j in range(self.num_resources)) for i in range(self.num_processes)]

        progressed = True
        while progressed:
            progressed = False
            for i in range(self.num_processes):
                if finish[i]:
                    continue
                if all(request[i][j] <= work[j] for j in range(self.num_resources)):
                    for j in range(self.num_resources):
                        work[j] += self.allocation[i][j]
                    finish[i] = True
                    progressed = True

        deadlocked = [i for i, done in enumerate(finish) if not done]

        # Build wait-for graph: Pi -> Pk if Pi needs > work of resource j held by Pk.
        wait_for: dict[int, list[int]] = {i: [] for i in range(self.num_processes)}
        for i in deadlocked:
            targets: set[int] = set()
            for j in range(self.num_resources):
                if request[i][j] > work[j]:
                    for k in range(self.num_processes):
                        if k != i and self.allocation[k][j] > 0:
                            targets.add(k)
            wait_for[i] = sorted(targets)

        return deadlocked, wait_for

    def request_resources(self, pid: int, req: list[int]) -> tuple[str, BankerState]:
        """Evaluate a resource request using Banker's resource-request algorithm."""
        # Lecture concept (Lecture 10-11, Ch. 7): Banker's resource-request algorithm & safe-state check
        if pid < 0 or pid >= self.num_processes:
            raise ValueError(f"PID must be between 0 and {self.num_processes - 1}, got {pid}.")
        if len(req) != self.num_resources:
            raise ValueError(f"Expected {self.num_resources} resource values, got {len(req)}.")
        if any(val < 0 for val in req):
            raise ValueError("Request amounts must be non-negative integers.")

        need_row = self.need[pid]
        if any(req[j] > need_row[j] for j in range(self.num_resources)):
            return "DENIED (exceeds need)", self
        if any(req[j] > self.available[j] for j in range(self.num_resources)):
            return "DENIED (insufficient available)", self

        new_avail = [self.available[j] - req[j] for j in range(self.num_resources)]
        new_alloc = [list(row) for row in self.allocation]
        for j in range(self.num_resources):
            new_alloc[pid][j] += req[j]

        candidate = BankerState(
            available=new_avail,
            allocation=new_alloc,
            maximum=[list(row) for row in self.maximum],
        )
        safe, _ = candidate.is_safe()
        if not safe:
            return "DENIED (unsafe state)", self

        return "GRANTED", candidate


_STATE: BankerState | None = None


def reset_state() -> None:
    """Clear the currently loaded Banker's state."""
    global _STATE
    _STATE = None


def get_state() -> BankerState | None:
    """Return the currently loaded BankerState, if any."""
    return _STATE


def load_banker_state(path: Path) -> BankerState:
    """Parse a Banker's algorithm state file (.txt whitespace or .csv comma-separated)."""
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
        tokens = [tok for tok in line.replace(",", " ").split() if tok]
        if not tokens:
            continue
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
    if num_res == 0 or any(v < 0 for v in available):
        raise ValueError("Available vector must contain non-negative integers.")

    for idx in range(len(allocation)):
        if len(allocation[idx]) != num_res or len(maximum[idx]) != num_res:
            raise ValueError("Resource vector length mismatch in Banker's file.")
        for j in range(num_res):
            if allocation[idx][j] < 0 or maximum[idx][j] < 0:
                raise ValueError("Allocation and Max entries must be non-negative.")
            if allocation[idx][j] > maximum[idx][j]:
                raise ValueError(f"Allocation exceeds Max at P{idx} resource {j}.")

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


def _parse_pid_token(raw: str) -> int:
    """Parse a PID token such as '1' or 'P1' into an integer index."""
    cleaned = raw.strip().upper()
    if cleaned.startswith("P") and cleaned[1:].isdigit():
        cleaned = cleaned[1:]
    try:
        return int(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid PID '{raw}'.") from exc


def handle_request(args: list[str]) -> str:
    """Simulate a resource request using Banker's algorithm."""
    # Lecture concept (Lecture 10-11, Ch. 7): Dynamic resource-request evaluation (grant vs. deny)
    global _STATE
    if _STATE is None:
        return "ERR STATE: No Banker's state loaded. Run 'bankers <file>' first."

    if len(args) < 2:
        return "ERR ARGS: Usage: request <pid> <r1 r2 ...>"

    try:
        pid = _parse_pid_token(args[0])
        req = [int(tok) for tok in args[1:]]
        verdict, next_state = _STATE.request_resources(pid, req)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    _STATE = next_state
    return verdict


def handle_detect(args: list[str]) -> str:
    """Run deadlock detection and print deadlocked processes plus wait-for graph (Stretch)."""
    # Lecture concept (Lecture 10-11, Ch. 7): Deadlock detection & wait-for graph reporting
    if len(args) > 1:
        return "ERR ARGS: Usage: detect [file]"

    state = _STATE
    if len(args) == 1:
        try:
            state = load_banker_state(Path(args[0]))
        except FileNotFoundError as exc:
            return f"ERR IO: {exc}"
        except ValueError as exc:
            return f"ERR ARGS: {exc}"

    if state is None:
        return "ERR STATE: No Banker's state loaded. Run 'bankers <file>' or 'detect <file>'."

    deadlocked, wait_for = state.detect_deadlock()
    if not deadlocked:
        return "NO DEADLOCK: all processes can finish."

    dl_names = ", ".join(f"P{p}" for p in deadlocked)
    lines = [f"DEADLOCKED: {dl_names}", "Wait-For Graph:"]
    for src in deadlocked:
        targets = ", ".join(f"P{t}" for t in wait_for.get(src, [])) or "(none)"
        lines.append(f"  P{src} -> {targets}")
    return "\n".join(lines)

