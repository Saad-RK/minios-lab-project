"""Tick-driven CPU scheduler (Core + MLFQ, preemptive priority, aging, fairness, --animate)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import sys
import time

from minios.pcb import PCB, get_process_table, record_transition

CORE_ALGOS = ("fcfs", "sjf", "srtf", "rr", "priority")
SUPPORTED_ALGOS = (*CORE_ALGOS, "mlfq")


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
    arrival: int = 0
    burst: int = 0
    priority: int = 0
    first_run: int = 0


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
    max_wt: int = 0
    jains_fairness: float = 1.0


_LAST_SCHEDULE: ScheduleResult | None = None


def get_last_schedule() -> ScheduleResult | None:
    """Return the most recent ScheduleResult produced via `handle_sched`."""
    return _LAST_SCHEDULE


def reset_state() -> None:
    """Clear the cached last schedule result."""
    global _LAST_SCHEDULE
    _LAST_SCHEDULE = None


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


def _jains_index(values: list[float]) -> float:
    """Compute Jain's fairness index in [0, 1] for non-negative waiting times."""
    if not values:
        return 1.0
    # Shift by +1 so zero waiting times remain well-defined and equal waiting times yield 1.0.
    shifted = [v + 1.0 for v in values]
    total = sum(shifted)
    sq_sum = sum(x * x for x in shifted)
    return (total * total) / (len(shifted) * sq_sum) if sq_sum > 0 else 1.0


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
    """Compute per-process CT/TAT/WT/RT, averages, and fairness metrics."""
    # Lecture concept (Lecture 7, Ch. 6): CPU scheduling performance & fairness metrics
    rows: list[ProcessMetrics] = []
    for proc in sorted(completed, key=lambda p: p.pid):
        ct = proc.finish if proc.finish is not None else 0
        fr = proc.first_run if proc.first_run is not None else 0
        tat = ct - proc.arrival
        wt = tat - proc.burst
        rt = fr - proc.arrival
        rows.append(
            ProcessMetrics(
                pid=proc.pid,
                name=proc.name,
                completion=ct,
                turnaround=tat,
                waiting=wt,
                response=rt,
                arrival=proc.arrival,
                burst=proc.burst,
                priority=proc.priority,
                first_run=fr,
            )
        )

    n = len(rows)
    wts = [float(r.waiting) for r in rows]
    avg_wt = sum(wts) / n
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
        max_wt=max(r.waiting for r in rows),
        jains_fairness=_jains_index(wts),
    )


def _run_mlfq(pool: list[PCB]) -> ScheduleResult:
    """Run a 3-queue Multilevel Feedback Queue (quanta 4, 8, FCFS) with demotion."""
    # Lecture concept (Lecture 7, Ch. 6): Multilevel Feedback Queue (MLFQ) scheduling with demotion
    pending = sorted(pool, key=lambda p: (p.arrival, p.pid))
    next_idx = 0
    queues: list[deque[PCB]] = [deque(), deque(), deque()]
    quanta = (4, 8, None)
    level_of: dict[int, int] = {p.pid: 0 for p in pool}
    completed: list[PCB] = []
    segments: list[GanttSegment] = []

    running: PCB | None = None
    running_lvl = 0
    slice_used = 0
    last_pid: int | None = None
    switches = 0
    busy_time = 0
    tick = 0

    while len(completed) < len(pool):
        demoted: tuple[PCB, int] | None = None
        if running is not None:
            if (running.remaining or 0) <= 0:
                running.finish = tick
                completed.append(running)
                running = None
                slice_used = 0
            else:
                q_limit = quanta[running_lvl]
                if q_limit is not None and slice_used >= q_limit:
                    next_lvl = min(2, running_lvl + 1)
                    level_of[running.pid] = next_lvl
                    demoted = (running, next_lvl)
                    running = None
                    slice_used = 0

        while next_idx < len(pending) and pending[next_idx].arrival <= tick:
            arriving = pending[next_idx]
            level_of[arriving.pid] = 0
            queues[0].append(arriving)
            next_idx += 1

        if demoted is not None:
            queues[demoted[1]].append(demoted[0])

        # Preempt lower-level running job if a higher-priority queue became non-empty.
        if running is not None:
            higher = next((lvl for lvl in range(running_lvl) if queues[lvl]), None)
            if higher is not None:
                queues[running_lvl].append(running)
                running = None
                slice_used = 0

        if running is None:
            for lvl in range(3):
                if queues[lvl]:
                    running = queues[lvl].popleft()
                    running_lvl = lvl
                    if running.first_run is None:
                        running.first_run = tick
                    if last_pid is not None and last_pid != running.pid:
                        switches += 1
                    last_pid = running.pid
                    slice_used = 0
                    break

        if len(completed) == len(pool):
            break

        if running is not None:
            _record_tick(segments, tick, running.name)
            running.remaining = (running.remaining or 0) - 1
            slice_used += 1
            busy_time += 1
        else:
            _record_tick(segments, tick, "IDLE")
        tick += 1

    return _summarize("mlfq", None, segments, completed, tick, busy_time, switches)


def run_schedule(
    processes: list[PCB],
    algo: str,
    quantum: int | None = None,
    *,
    preempt: bool = False,
    aging: bool = False,
    aging_interval: int = 5,
) -> ScheduleResult:
    """Run a discrete integer-tick CPU scheduling simulation on the given PCBs."""
    # Lecture concept (Lecture 7, Ch. 6): Tick-driven CPU scheduling, preemption & aging
    algo = algo.lower()
    if algo not in SUPPORTED_ALGOS:
        raise ValueError(f"Unknown scheduling algorithm '{algo}'.")
    if algo == "rr" and (quantum is None or quantum < 1):
        raise ValueError("Round Robin requires a positive integer quantum.")

    pool = _clone_runnable(processes)
    if not pool:
        raise ValueError("No runnable processes available.")

    if algo == "mlfq":
        return _run_mlfq(pool)

    pending = sorted(pool, key=lambda p: (p.arrival, p.pid))
    next_idx = 0
    ready: deque[PCB] = deque()
    wait_ticks: dict[int, int] = {p.pid: 0 for p in pool}
    completed: list[PCB] = []
    segments: list[GanttSegment] = []

    running: PCB | None = None
    slice_used = 0
    last_pid: int | None = None
    switches = 0
    busy_time = 0
    tick = 0

    while len(completed) < len(pool):
        preempted: PCB | None = None
        if running is not None:
            if (running.remaining or 0) <= 0:
                running.state = "TERMINATED"
                running.finish = tick
                completed.append(running)
                running = None
                slice_used = 0
            elif algo == "rr" and quantum is not None and slice_used >= quantum:
                running.state = "READY"
                preempted = running
                running = None
                slice_used = 0

        while next_idx < len(pending) and pending[next_idx].arrival <= tick:
            arriving = pending[next_idx]
            arriving.state = "READY"
            ready.append(arriving)
            next_idx += 1

        if preempted is not None:
            ready.append(preempted)

        # Aging for priority scheduling: boost priority of starving ready jobs every `aging_interval` ticks.
        if algo == "priority" and aging and ready:
            for proc in ready:
                if wait_ticks[proc.pid] > 0 and wait_ticks[proc.pid] % aging_interval == 0:
                    proc.priority = max(0, proc.priority - 1)

        if running is not None and ready:
            if algo == "srtf" and min(p.remaining or 0 for p in ready) < (running.remaining or 0):
                running.state = "READY"
                ready.append(running)
                running = None
                slice_used = 0
            elif algo == "priority" and preempt and min(p.priority for p in ready) < running.priority:
                running.state = "READY"
                ready.append(running)
                running = None
                slice_used = 0

        if running is None and ready:
            if algo == "fcfs":
                chosen_idx = min(range(len(ready)), key=lambda i: (ready[i].arrival, ready[i].pid))
            elif algo in ("sjf", "srtf"):
                chosen_idx = min(
                    range(len(ready)),
                    key=lambda i: (ready[i].remaining or 0, ready[i].arrival, ready[i].pid),
                )
            elif algo == "priority":
                chosen_idx = min(
                    range(len(ready)),
                    key=lambda i: (ready[i].priority, ready[i].arrival, ready[i].pid),
                )
            else:
                chosen_idx = 0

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

        for proc in ready:
            wait_ticks[proc.pid] += 1

        if running is not None:
            _record_tick(segments, tick, running.name)
            running.remaining = (running.remaining or 0) - 1
            slice_used += 1
            busy_time += 1
        else:
            _record_tick(segments, tick, "IDLE")

        tick += 1

    return _summarize(algo, quantum, segments, completed, tick, busy_time, switches)


def format_schedule(
    result: ScheduleResult,
    *,
    include_fairness: bool = False,
    include_detail: bool = False,
) -> str:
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
    if include_fairness:
        lines.append(f"MAX_WT={result.max_wt} JAINS_FAIRNESS={result.jains_fairness:.4f}")
    if include_detail:
        lines.append("")
        lines.append("Calculation Breakdown:")
        lines.append(
            f"{'PID':<6} {'ARR':>4} {'BURST':>5} {'PRIO':>4} {'FIRST':>5} {'CT':>4} "
            f"{'TAT (CT-ARR)':>15} {'WT (TAT-BURST)':>16} {'RT (FIRST-ARR)':>16}"
        )
        lines.append("-" * 84)
        for row in result.metrics:
            tat_expr = f"{row.completion}-{row.arrival}={row.turnaround}"
            wt_expr = f"{row.turnaround}-{row.burst}={row.waiting}"
            rt_expr = f"{row.first_run}-{row.arrival}={row.response}"
            lines.append(
                f"{row.name:<6} {row.arrival:>4} {row.burst:>5} {row.priority:>4} "
                f"{row.first_run:>5} {row.completion:>4} "
                f"{tat_expr:>15} {wt_expr:>16} {rt_expr:>16}"
            )
    return "\n".join(lines)


def _animate_gantt(result: ScheduleResult, delay: float = 0.06) -> None:
    """Draw the Gantt chart live in the terminal tick-by-tick (Bonus)."""
    # Lecture concept (Lecture 7, Ch. 6): Live terminal visualization of CPU scheduling timeline
    total_ticks = result.segments[-1].end if result.segments else 0
    if total_ticks <= 0:
        return

    is_tty = sys.stdout.isatty()
    colors = ("\033[96m", "\033[92m", "\033[93m", "\033[95m", "\033[94m", "\033[91m")
    reset = "\033[0m"
    bar_width = min(44, max(20, total_ticks))

    # Build per-tick label array so the bar grows smoothly at every discrete tick.
    timeline: list[str] = []
    for seg in result.segments:
        timeline.extend([seg.label] * (seg.end - seg.start))

    if not is_tty:
        tokens = " ".join(f"[{s.start}-{s.label}-{s.end}]" for s in result.segments)
        print(f"LIVE GANTT: {tokens}", flush=True)
        return

    for cur_tick in range(1, total_ticks + 1):
        filled = max(1, round(cur_tick / total_ticks * bar_width))
        chunks: list[str] = []
        for pos in range(filled):
            tick_idx = min(total_ticks - 1, int(pos * total_ticks / bar_width))
            lbl = timeline[tick_idx]
            if lbl == "IDLE":
                chunks.append("\033[90m░\033[0m")
            else:
                col = colors[sum(ord(ch) for ch in lbl) % len(colors)]
                chunks.append(f"{col}█{reset}")
        bar = "".join(chunks) + ("·" * (bar_width - filled))
        active = timeline[cur_tick - 1]
        print(f"\rLIVE GANTT [{bar}] t={cur_tick:>2}/{total_ticks} CPU={active:<6}", end="", flush=True)
        time.sleep(delay)
    print(flush=True)


def handle_sched(args: list[str]) -> str:
    """Run CPU scheduling simulation (`sched <algo> [quantum] [--preempt] [--aging] [--fairness] [--animate] [--detail]`)."""
    # Lecture concept (Lecture 7, Ch. 6): Scheduler command parser supporting core & stretch flags
    global _LAST_SCHEDULE
    if not args:
        return "ERR ARGS: Usage: sched <fcfs|sjf|srtf|rr|priority|mlfq> [quantum] [--preempt] [--aging] [--fairness] [--animate] [--detail]"

    flags = {tok.lower() for tok in args if tok.startswith("--")}
    valid_flags = {"--preempt", "--aging", "--fairness", "--animate", "--detail"}
    unknown_flags = flags - valid_flags
    if unknown_flags:
        return f"ERR ARGS: Unknown flag(s): {', '.join(sorted(unknown_flags))}."

    positional = [tok for tok in args if not tok.startswith("--")]
    if not positional:
        return "ERR ARGS: Missing algorithm name."

    algo = positional[0].lower()
    if algo not in SUPPORTED_ALGOS:
        return f"ERR ARGS: Unknown algorithm '{positional[0]}'. Supported: {', '.join(SUPPORTED_ALGOS)}."

    quantum: int | None = None
    if algo == "rr":
        if len(positional) != 2:
            return "ERR ARGS: Usage: sched rr <quantum>"
        try:
            quantum = int(positional[1])
        except ValueError:
            return f"ERR ARGS: Quantum must be a positive integer, got '{positional[1]}'."
        if quantum < 1:
            return f"ERR ARGS: Quantum must be >= 1, got {quantum}."
    elif len(positional) != 1:
        return f"ERR ARGS: Usage: sched {algo}"

    processes = get_process_table()
    runnable = [p for p in processes if p.state != "TERMINATED"]
    if not runnable:
        return "ERR STATE: No runnable processes loaded. Use 'load <file>' or 'spawn ...' first."

    result = run_schedule(
        processes,
        algo,
        quantum=quantum,
        preempt="--preempt" in flags,
        aging="--aging" in flags,
    )
    _LAST_SCHEDULE = result
    metrics_by_pid = {m.pid: m for m in result.metrics}
    for proc in runnable:
        if proc.pid in metrics_by_pid:
            proc.first_run = metrics_by_pid[proc.pid].first_run
            proc.finish = metrics_by_pid[proc.pid].completion

    record_transition(runnable[0].pid, runnable[0].name, "READY", "TERMINATED", f"scheduled via {algo}")
    if "--animate" in flags:
        _animate_gantt(result)
    return format_schedule(
        result,
        include_fairness="--fairness" in flags,
        include_detail="--detail" in flags,
    )

