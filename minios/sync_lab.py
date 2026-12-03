"""Multithreaded synchronization lab using real OS threads and locks/semaphores (M2)."""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time

SUPPORTED_PROBLEMS = ("bounded-buffer", "race", "philosophers")
RACE_ITERATIONS = 1_000_000


@dataclass
class RaceResult:
    """Results from the unlocked vs. locked shared-counter experiment."""

    threads: int
    iterations_per_thread: int
    expected_total: int
    unlocked_total: int
    lost_updates: int
    locked_total: int


def _emit(line: str, lock: threading.Lock, live: bool, log: list[str]) -> None:
    """Record a log line and optionally stream it live to stdout."""
    with lock:
        log.append(line)
        if live:
            print(line, flush=True)


def run_race(threads: int = 2, live: bool = True) -> RaceResult:
    """Run an unlocked then locked shared-counter race across real OS threads."""
    # Lecture concept (Lecture 8-9, Ch. 5): Race condition & mutual exclusion using a mutex lock
    if threads < 2:
        raise ValueError("race requires at least 2 threads.")

    log_lock = threading.Lock()
    log: list[str] = []
    expected = threads * RACE_ITERATIONS

    # Phase 1: Unprotected read-modify-write across threads (exposes lost updates).
    barrier1 = threading.Barrier(threads)
    unlocked_counter = 0

    def unsafe_worker() -> None:
        nonlocal unlocked_counter
        barrier1.wait()
        for i in range(RACE_ITERATIONS):
            tmp = unlocked_counter
            if (i & 4095) == 0:
                time.sleep(0)  # Yield between load and store to model OS preemption
            unlocked_counter = tmp + 1

    workers = [threading.Thread(target=unsafe_worker) for _ in range(threads)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()

    lost = expected - unlocked_counter
    _emit(
        f"[race] WITHOUT LOCK: total={unlocked_counter:,} expected={expected:,} lost_updates={lost:,}",
        log_lock,
        live,
        log,
    )

    # Phase 2: Identical read-modify-write protected by a real threading.Lock mutex.
    mutex = threading.Lock()
    barrier2 = threading.Barrier(threads)
    locked_counter = 0

    def safe_worker() -> None:
        nonlocal locked_counter
        barrier2.wait()
        for i in range(RACE_ITERATIONS):
            with mutex:
                tmp = locked_counter
                if (i & 4095) == 0:
                    time.sleep(0)
                locked_counter = tmp + 1

    safe_workers = [threading.Thread(target=safe_worker) for _ in range(threads)]
    for w in safe_workers:
        w.start()
    for w in safe_workers:
        w.join()

    _emit(
        f"[race] WITH LOCK:    total={locked_counter:,} expected={expected:,} lost_updates={expected - locked_counter}",
        log_lock,
        live,
        log,
    )

    return RaceResult(
        threads=threads,
        iterations_per_thread=RACE_ITERATIONS,
        expected_total=expected,
        unlocked_total=unlocked_counter,
        lost_updates=lost,
        locked_total=locked_counter,
    )


def _parse_int(raw: str, name: str, min_value: int) -> int:
    """Parse an integer argument with a minimum bound."""
    try:
        val = int(raw)
    except ValueError as exc:
        raise ValueError(f"'{name}' must be an integer, got '{raw}'.") from exc
    if val < min_value:
        raise ValueError(f"'{name}' must be >= {min_value}, got {val}.")
    return val


def _parse_float(raw: str, name: str, min_value: float) -> float:
    """Parse a float argument with a strict lower bound."""
    try:
        val = float(raw)
    except ValueError as exc:
        raise ValueError(f"'{name}' must be a number, got '{raw}'.") from exc
    if val <= min_value:
        raise ValueError(f"'{name}' must be > {min_value}, got {val}.")
    return val


def handle_sync(args: list[str], *, live: bool = True) -> str:
    """Dispatch `sync <problem> [threads] [seconds]` synchronization experiments."""
    # Lecture concept (Lecture 8-9, Ch. 5): Multithreaded concurrency lab command handler
    if not args or len(args) > 3:
        return "ERR ARGS: Usage: sync <bounded-buffer|race|philosophers> [threads] [seconds]"

    problem = args[0].lower()
    if problem not in SUPPORTED_PROBLEMS:
        return (
            f"ERR ARGS: Unknown sync problem '{args[0]}'. "
            f"Choose: {', '.join(SUPPORTED_PROBLEMS)}."
        )

    try:
        if problem == "race":
            threads = _parse_int(args[1], "threads", 2) if len(args) >= 2 else 2
            if len(args) == 3:
                _parse_float(args[2], "seconds", 0.0)
            res = run_race(threads=threads, live=live)
            return (
                f"SYNC race complete: threads={res.threads}, "
                f"unlocked={res.unlocked_total:,} (lost={res.lost_updates:,}), "
                f"locked={res.locked_total:,}/{res.expected_total:,}."
            )

        if problem == "bounded-buffer":
            return "STUB sync bounded-buffer: not yet implemented."

        return "STUB sync philosophers: not yet implemented."
    except ValueError as exc:
        return f"ERR ARGS: {exc}"
