"""Workload generator and scheduling benchmark suite (M6)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
import random

from minios.pcb import PCB
from minios.scheduler import run_schedule

WORKLOAD_NAMES = ("cpu-heavy", "interactive", "mixed")
PROCESSES_PER_WORKLOAD = 50
DEFAULT_SEEDS = tuple(range(1, 11))
RR_QUANTA = (1, 2, 4, 8, 16)
NON_RR_ALGOS = ("fcfs", "sjf", "srtf", "priority")


@dataclass
class BenchRow:
    """One benchmark measurement row exported to results/bench.csv."""

    workload: str
    seed: int
    algo: str
    quantum: int | str
    avg_wt: float
    avg_tat: float
    avg_rt: float
    cpu_util: float
    throughput: float
    switches: int


def generate_workload(workload: str, seed: int, count: int = PROCESSES_PER_WORKLOAD) -> list[PCB]:
    """Generate a deterministic seeded list of PCBs for a workload profile."""
    # Lecture concept (Lecture 7, Ch. 6 / CLO 3): Synthetic CPU-heavy, interactive & mixed workloads
    rng = random.Random(seed)
    kind = workload.lower()
    if kind not in WORKLOAD_NAMES:
        raise ValueError(f"Unknown workload '{workload}'. Expected one of {WORKLOAD_NAMES}.")

    if kind == "cpu-heavy":
        bursts = [rng.randint(20, 50) for _ in range(count)]
        max_arrival = 100
    elif kind == "interactive":
        bursts = [rng.randint(1, 5) for _ in range(count)]
        max_arrival = 60
    else:
        short_count = int(round(count * 0.8))
        long_count = count - short_count
        bursts = [rng.randint(1, 5) for _ in range(short_count)] + [
            rng.randint(20, 50) for _ in range(long_count)
        ]
        rng.shuffle(bursts)
        max_arrival = 80

    processes: list[PCB] = []
    for idx in range(count):
        pid = idx + 1
        arrival = 0 if idx == 0 else rng.randint(0, max_arrival)
        priority = rng.randint(1, 5)
        processes.append(
            PCB(
                pid=pid,
                name=f"P{pid}",
                state="READY",
                arrival=arrival,
                burst=bursts[idx],
                remaining=bursts[idx],
                priority=priority,
            )
        )
    return processes


def run_benchmark(
    seeds: tuple[int, ...] | list[int] = DEFAULT_SEEDS,
    results_dir: Path | None = None,
) -> tuple[list[BenchRow], Path]:
    """Run all policies across 3 workloads and N seeds, saving results/bench.csv."""
    # Lecture concept (Lecture 7, Ch. 6 / CLO 3): Comparative CPU scheduling experiment & quantum sweep
    if len(seeds) < 1:
        raise ValueError("At least 1 seed is required.")

    out_dir = results_dir if results_dir is not None else Path("results")
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "bench.csv"

    rows: list[BenchRow] = []
    configs: list[tuple[str, int | None]] = [(algo, None) for algo in NON_RR_ALGOS] + [
        ("rr", q) for q in RR_QUANTA
    ]

    for workload in WORKLOAD_NAMES:
        for seed in seeds:
            procs = generate_workload(workload, seed)
            for algo, quantum in configs:
                res = run_schedule(procs, algo, quantum=quantum)
                rows.append(
                    BenchRow(
                        workload=workload,
                        seed=seed,
                        algo=algo,
                        quantum="" if quantum is None else quantum,
                        avg_wt=res.avg_wt,
                        avg_tat=res.avg_tat,
                        avg_rt=res.avg_rt,
                        cpu_util=res.cpu_util,
                        throughput=res.throughput,
                        switches=res.switches,
                    )
                )

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "workload",
                "seed",
                "algo",
                "quantum",
                "avg_wt",
                "avg_tat",
                "avg_rt",
                "cpu_util",
                "throughput",
                "switches",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row.workload,
                    row.seed,
                    row.algo,
                    row.quantum,
                    f"{row.avg_wt:.4f}",
                    f"{row.avg_tat:.4f}",
                    f"{row.avg_rt:.4f}",
                    f"{row.cpu_util:.4f}",
                    f"{row.throughput:.4f}",
                    row.switches,
                ]
            )

    return rows, csv_path


def _format_bench_summary(rows: list[BenchRow], csv_path: Path, num_seeds: int) -> str:
    """Format mean benchmark metrics per workload and algorithm/quantum."""
    # Lecture concept (CLO 3): Summarizing scheduling policy trade-offs across workloads
    grouped: dict[tuple[str, str], list[BenchRow]] = {}
    for row in rows:
        label = row.algo.upper() if row.quantum == "" else f"RR(q={row.quantum})"
        grouped.setdefault((row.workload, label), []).append(row)

    header = f"{'WORKLOAD':<12} {'POLICY':<10} {'AVG_WT':>8} {'AVG_TAT':>8} {'AVG_RT':>8} {'SWITCHES':>9}"
    lines = [
        f"Benchmark complete: {len(rows)} runs ({len(WORKLOAD_NAMES)} workloads x {num_seeds} seeds).",
        header,
        "-" * len(header),
    ]
    for (workload, policy), items in grouped.items():
        n = len(items)
        wt = sum(r.avg_wt for r in items) / n
        tat = sum(r.avg_tat for r in items) / n
        rt = sum(r.avg_rt for r in items) / n
        sw = sum(r.switches for r in items) / n
        lines.append(f"{workload:<12} {policy:<10} {wt:>8.2f} {tat:>8.2f} {rt:>8.2f} {sw:>9.1f}")
    lines.append(f"Saved CSV: {csv_path}")
    return "\n".join(lines)


def handle_bench(args: list[str], *, results_dir: Path | None = None) -> str:
    """Run the M6 scheduling benchmark (`bench [num_seeds]`)."""
    # Lecture concept (CLO 3): CLI handler for multi-seed scheduling benchmark
    if len(args) > 1:
        return "ERR ARGS: Usage: bench [num_seeds]"

    num_seeds = 10
    if args:
        try:
            num_seeds = int(args[0])
        except ValueError:
            return f"ERR ARGS: num_seeds must be an integer, got '{args[0]}'."
        if num_seeds < 10:
            return f"ERR ARGS: num_seeds must be >= 10 per project spec, got {num_seeds}."

    seeds = tuple(range(1, num_seeds + 1))
    rows, csv_path = run_benchmark(seeds=seeds, results_dir=results_dir)
    return _format_bench_summary(rows, csv_path, num_seeds)

