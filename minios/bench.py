"""Workload generator and scheduling benchmark suite (M6 Part 1)."""

from __future__ import annotations

import random

from minios.pcb import PCB

WORKLOAD_NAMES = ("cpu-heavy", "interactive", "mixed")
PROCESSES_PER_WORKLOAD = 50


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


def handle_bench(args: list[str]) -> str:
    """Run performance benchmarks and export results (stub)."""
    return "STUB bench: not yet implemented."
