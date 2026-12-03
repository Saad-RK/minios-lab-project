"""Tick-driven CPU scheduling simulator (M1: FCFS, SJF, SRTF, RR, Priority)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from minios.pcb import PCB, get_process_table

SUPPORTED_ALGOS = ("fcfs", "sjf", "srtf", "rr", "priority")


@dataclass
class GanttSegment:
    """A contiguous execution or idle interval [start, end) on the CPU."""

    start: int
    end: int
    label: str


@dataclass
class ProcessMetrics:
    """Computed scheduling metrics for one completed process."""

    pid: int
    name: str
    completion: int
    turnaround: int
    waiting: int
    response: int


@dataclass
class ScheduleResult:
    """Complete simulation output for a scheduling run."""

    algo: str
    quantum: int | None
    segments: list[GanttSegment]
    metrics: list[ProcessMetrics]
    avg_wt: float
    avg_tat: float
    avg_rt: float
    cpu_util: float
    throughput: float
    switches: int


def _clone_runnable(processes: list[PCB]) -> list[PCB]:
    """Return fresh READY clones of all non-terminated processes."""
    return [
        PCB(
            pid=p.pid,
            name=p.name,
            state="READY",
            arrival=p.arrival,
            burst=p.burst,
            remaining=p.burst,
            priority=p.priority,
        )
        for p in processes
        if p.state != "TERMINATED"
    ]


def _pick_next_index(algo: str, ready: deque[PCB]) -> int:
    """Select the next ready process index according to the scheduling policy."""
    if algo == "fcfs":
        return min(range(len(ready)), key=lambda i: (ready[i].arrival, ready[i].pid))
    if algo in ("sjf", "srtf"):
        return min(range(len(ready)), key=lambda i: (ready[i].remaining or 0, ready[i].arrival, ready[i].pid))
    if algo == "priority":
        return min(range(len(ready)), key=lambda i: (ready[i].priority, ready[i].arrival, ready[i].pid))
    return 0


def _should_preempt(algo: str, running: PCB, ready: deque[PCB], slice_used: int, quantum: int | None) -> bool:
    """Check whether the currently running process should yield at the current tick."""
    if algo == "rr" and quantum is not None and slice_used >= quantum:
        return True
    if algo == "srtf" and ready:
        best_rem = min(p.remaining or 0 for p in ready)
        if best_rem < (running.remaining or 0):
            return True
    return False


def _record_tick(segments: list[GanttSegment], tick: int, label: str) -> None:
    """Append a 1-tick interval [tick, tick + 1) to the Gantt timeline."""
    if segments and segments[-1].label == label and segments[-1].end == tick:
        segments[-1].end = tick + 1
    else:
        segments.append(GanttSegment(start=tick, end=tick + 1, label=label))


def _summarize(
    algo: str,
    quantum: int | None,
    segments: list[GanttSegment],
    completed: list[PCB],
    total_time: int,
    busy_time: int,
    switches: int,
) -> ScheduleResult:
    """Compute per-process CT/TAT/WT/RT and overall averages."""
    # Lecture concept (Lecture 7, Ch. 6): CPU scheduling performance metrics (TAT, WT, RT, utilization)
    rows: list[ProcessMetrics] = []
    for proc in sorted(completed, key=lambda p: p.pid):
        ct = proc.finish if proc.finish is not None else 0
        tat = ct - proc.arrival
        wt = tat - proc.burst
        rt = (proc.first_run if proc.first_run is not None else 0) - proc.arrival
        rows.append(
            ProcessMetrics(
                pid=proc.pid,
                name=proc.name,
                completion=ct,
                turnaround=tat,
                waiting=wt,
                response=rt,
            )
        )

    n = len(rows)
    avg_wt = sum(r.waiting for r in rows) / n
    avg_tat = sum(r.turnaround for r in rows) / n
    avg_rt = sum(r.response for r in rows) / n
    cpu_util = (busy_time / total_time * 100.0) if total_time > 0 else 0.0
    throughput = (n / total_time) if total_time > 0 else 0.0

    return ScheduleResult(
        algo=algo,
        quantum=quantum,
        segments=segments,
        metrics=rows,
        avg_wt=avg_wt,
        avg_tat=avg_tat,
        avg_rt=avg_rt,
        cpu_util=cpu_util,
        throughput=throughput,
        switches=switches,
    )


def run_schedule(processes: list[PCB], algo: str, quantum: int | None = None) -> ScheduleResult:
    """Run a discrete integer-tick CPU scheduling simulation on the given PCBs."""
    # Lecture concept (Lecture 7, Ch. 6): Tick-driven discrete CPU scheduling & ready-queue dispatch
    algo = algo.lower()
    if algo not in SUPPORTED_ALGOS:
        raise ValueError(f"Unknown scheduling algorithm '{algo}'.")
    if algo == "rr" and (quantum is None or quantum < 1):
        raise ValueError("Round Robin requires a positive integer quantum.")

    pool = _clone_runnable(processes)
    if not pool:
        raise ValueError("No runnable processes available.")

    pending = sorted(pool, key=lambda p: (p.arrival, p.pid))
    next_idx = 0
    ready: deque[PCB] = deque()
    completed: list[PCB] = []
    segments: list[GanttSegment] = []

    running: PCB | None = None
    slice_used = 0
    last_pid: int | None = None
    switches = 0
    busy_time = 0
    tick = 0

    while len(completed) < len(pool):
        # 1. Check completion from the tick that just ended; hold RR/SRTF preemption until arrivals enqueue (C5).
        preempted: PCB | None = None
        if running is not None:
            if (running.remaining or 0) <= 0:
                running.state = "TERMINATED"
                running.finish = tick
                completed.append(running)
                running = None
                slice_used = 0
            elif _should_preempt(algo, running, ready, slice_used, quantum):
                running.state = "READY"
                preempted = running
                running = None
                slice_used = 0

        # 2. Enqueue processes arriving at `tick` ordered by PID before any preempted process (C5).
        while next_idx < len(pending) and pending[next_idx].arrival <= tick:
            arriving = pending[next_idx]
            arriving.state = "READY"
            ready.append(arriving)
            next_idx += 1

        if preempted is not None:
            ready.append(preempted)

        # 3. Re-check SRTF in case a newly arrived process at `tick` is shorter than `running`.
        if running is not None and algo == "srtf" and ready:
            best_rem = min(p.remaining or 0 for p in ready)
            if best_rem < (running.remaining or 0):
                running.state = "READY"
                ready.append(running)
                running = None
                slice_used = 0

        # 4. Dispatch if CPU is idle and ready queue is non-empty.
        if running is None and ready:
            chosen_idx = _pick_next_index(algo, ready)
            if chosen_idx != 0:
                ready.rotate(-chosen_idx)
            running = ready.popleft()
            running.state = "RUNNING"
            if running.first_run is None:
                running.first_run = tick
            if last_pid is not None and last_pid != running.pid:
                switches += 1
            last_pid = running.pid
            slice_used = 0

        if len(completed) == len(pool):
            break

        # 5. Advance simulation by 1 integer tick (C2: no time.sleep).
        if running is not None:
            _record_tick(segments, tick, running.name)
            running.remaining = (running.remaining or 0) - 1
            slice_used += 1
            busy_time += 1
        else:
            _record_tick(segments, tick, "IDLE")

        tick += 1

    return _summarize(algo, quantum, segments, completed, tick, busy_time, switches)


def format_schedule(result: ScheduleResult) -> str:
    """Format ScheduleResult into the exact CLI output specified in the manual."""
    # Lecture concept (Lecture 7, Ch. 6): Gantt chart & per-process scheduling table formatting
    gantt = " ".join(f"[{seg.start}-{seg.label}-{seg.end}]" for seg in result.segments)
    lines = [f"GANTT: {gantt}", "PID CT TAT WT RT"]
    for row in result.metrics:
        lines.append(f"{row.name} {row.completion} {row.turnaround} {row.waiting} {row.response}")
    lines.append(
        f"AVG_WT={result.avg_wt:.2f} "
        f"AVG_TAT={result.avg_tat:.2f} "
        f"AVG_RT={result.avg_rt:.2f} "
        f"CPU_UTIL={result.cpu_util:.2f}% "
        f"THROUGHPUT={result.throughput:.2f} "
        f"SWITCHES={result.switches}"
    )
    return "\n".join(lines)


def handle_sched(args: list[str]) -> str:
    """Run CPU scheduling simulation on the current process table."""
    # Lecture concept (Lecture 7, Ch. 6): Dispatcher shell interface for CPU scheduling policies
    if not args:
        return "ERR ARGS: Usage: sched <fcfs|sjf|srtf|rr|priority> [quantum]"

    algo = args[0].lower()
    if algo not in SUPPORTED_ALGOS:
        return (
            f"ERR ARGS: Unknown algorithm '{args[0]}'. "
            f"Supported: {', '.join(SUPPORTED_ALGOS)}."
        )

    quantum: int | None = None
    if algo == "rr":
        if len(args) != 2:
            return "ERR ARGS: Usage: sched rr <quantum>"
        try:
            quantum = int(args[1])
        except ValueError:
            return f"ERR ARGS: Quantum must be a positive integer, got '{args[1]}'."
        if quantum < 1:
            return f"ERR ARGS: Quantum must be >= 1, got {quantum}."
    elif len(args) != 1:
        return f"ERR ARGS: Usage: sched {algo}"

    processes = get_process_table()
    if not any(p.state != "TERMINATED" for p in processes):
        return "ERR STATE: No runnable processes loaded. Use 'load <file>' or 'spawn ...' first."

    result = run_schedule(processes, algo, quantum=quantum)
    return format_schedule(result)
