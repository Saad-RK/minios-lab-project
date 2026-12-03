"""Multithreaded synchronization lab using real OS threads and locks/semaphores (M2)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import sys
import threading
import time
from typing import Callable

SUPPORTED_PROBLEMS = ("bounded-buffer", "race", "philosophers")
BUFFER_CAPACITY = 5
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


@dataclass
class BoundedBufferResult:
    """Summary metrics from the bounded-buffer producer/consumer run."""

    producers: int
    consumers: int
    produced: int
    consumed: int
    remaining_in_buffer: int
    max_observed_size: int
    min_observed_size: int


@dataclass
class PhilosophersResult:
    """Summary metrics from the deadlock-free dining philosophers run."""

    count: int
    eat_counts: list[int]
    elapsed_seconds: float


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


def run_bounded_buffer(threads: int = 4, seconds: float = 1.5, live: bool = True) -> BoundedBufferResult:
    """Run producers and consumers over a 5-slot buffer using a mutex and two semaphores."""
    # Lecture concept (Lecture 8-9, Ch. 5): Bounded-buffer problem with mutex + empty/full semaphores
    if threads < 2:
        raise ValueError("bounded-buffer requires at least 2 threads (at least 1 producer and 1 consumer).")
    if seconds <= 0:
        raise ValueError("seconds must be > 0.")

    n_prod = max(1, threads // 2)
    n_cons = threads - n_prod

    buffer: deque[int] = deque()
    mutex = threading.Lock()
    empty = threading.Semaphore(BUFFER_CAPACITY)
    full = threading.Semaphore(0)
    stop_event = threading.Event()

    log_lock = threading.Lock()
    log: list[str] = []
    start_ts = time.perf_counter()

    produced_count = 0
    consumed_count = 0
    next_item_id = 1
    max_obs = 0
    min_obs = 0

    def producer(pid: int) -> None:
        nonlocal produced_count, next_item_id, max_obs
        while not stop_event.is_set():
            if not empty.acquire(timeout=0.05):
                continue
            with mutex:
                if len(buffer) >= BUFFER_CAPACITY:
                    empty.release()
                    continue
                item = next_item_id
                next_item_id += 1
                buffer.append(item)
                produced_count += 1
                size_now = len(buffer)
                max_obs = max(max_obs, size_now)
            full.release()
            elapsed = time.perf_counter() - start_ts
            _emit(
                f"[{elapsed:5.2f}s] Producer-{pid} produced item #{item} (buffer={size_now}/{BUFFER_CAPACITY})",
                log_lock,
                live,
                log,
            )
            time.sleep(0.03)

    def consumer(cid: int) -> None:
        nonlocal consumed_count, min_obs
        while not stop_event.is_set():
            if not full.acquire(timeout=0.05):
                continue
            with mutex:
                item = buffer.popleft()
                consumed_count += 1
                size_now = len(buffer)
                min_obs = min(min_obs, size_now)
            empty.release()
            elapsed = time.perf_counter() - start_ts
            _emit(
                f"[{elapsed:5.2f}s] Consumer-{cid} consumed item #{item} (buffer={size_now}/{BUFFER_CAPACITY})",
                log_lock,
                live,
                log,
            )
            time.sleep(0.04)

    prod_threads = [threading.Thread(target=producer, args=(i + 1,)) for i in range(n_prod)]
    cons_threads = [threading.Thread(target=consumer, args=(i + 1,)) for i in range(n_cons)]
    for t in prod_threads + cons_threads:
        t.start()

    time.sleep(seconds)
    stop_event.set()

    for t in prod_threads + cons_threads:
        t.join()

    return BoundedBufferResult(
        producers=n_prod,
        consumers=n_cons,
        produced=produced_count,
        consumed=consumed_count,
        remaining_in_buffer=len(buffer),
        max_observed_size=max_obs,
        min_observed_size=min_obs,
    )


def run_philosophers(count: int = 5, seconds: float = 1.0, live: bool = True) -> PhilosophersResult:
    """Run deadlock-free dining philosophers using asymmetric lock ordering."""
    # Lecture concept (Lecture 8-9, Ch. 5): Dining philosophers deadlock prevention via resource ordering
    if count < 2:
        raise ValueError("philosophers requires at least 2 philosophers.")
    if seconds <= 0:
        raise ValueError("seconds must be > 0.")

    forks = [threading.Lock() for _ in range(count)]
    eat_counts = [0] * count
    count_lock = threading.Lock()
    stop_event = threading.Event()
    log_lock = threading.Lock()
    log: list[str] = []
    start_ts = time.perf_counter()

    def philosopher(idx: int) -> None:
        left = idx
        right = (idx + 1) % count
        # Resource hierarchy: always acquire lower-numbered fork first to break circular wait.
        first, second = (left, right) if left < right else (right, left)

        while not stop_event.is_set():
            elapsed = time.perf_counter() - start_ts
            _emit(f"[{elapsed:5.2f}s] Philosopher-{idx} is THINKING", log_lock, live, log)
            time.sleep(0.01)

            with forks[first]:
                with forks[second]:
                    with count_lock:
                        eat_counts[idx] += 1
                        meals = eat_counts[idx]
                    elapsed = time.perf_counter() - start_ts
                    _emit(
                        f"[{elapsed:5.2f}s] Philosopher-{idx} picked forks ({first},{second}) -> EATING (meal #{meals})",
                        log_lock,
                        live,
                        log,
                    )
                    time.sleep(0.015)

    threads = [threading.Thread(target=philosopher, args=(i,)) for i in range(count)]
    for t in threads:
        t.start()

    deadline = start_ts + seconds
    max_wait = start_ts + max(seconds, 5.0)
    while time.perf_counter() < max_wait:
        with count_lock:
            everyone_ate = all(c >= 1 for c in eat_counts)
        if time.perf_counter() >= deadline and everyone_ate:
            break
        time.sleep(0.02)

    stop_event.set()
    for t in threads:
        t.join()

    return PhilosophersResult(
        count=count,
        eat_counts=eat_counts,
        elapsed_seconds=time.perf_counter() - start_ts,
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
            threads = _parse_int(args[1], "threads", 2) if len(args) >= 2 else 4
            seconds = _parse_float(args[2], "seconds", 0.0) if len(args) == 3 else 1.5
            res = run_bounded_buffer(threads=threads, seconds=seconds, live=live)
            return (
                f"SYNC bounded-buffer complete: capacity={BUFFER_CAPACITY}, "
                f"producers={res.producers}, consumers={res.consumers}, "
                f"produced={res.produced}, consumed={res.consumed}, "
                f"remaining={res.remaining_in_buffer}."
            )

        count = _parse_int(args[1], "threads", 2) if len(args) >= 2 else 5
        seconds = _parse_float(args[2], "seconds", 0.0) if len(args) == 3 else 1.0
        res = run_philosophers(count=count, seconds=seconds, live=live)
        meals = " ".join(f"P{i}={c}" for i, c in enumerate(res.eat_counts))
        return (
            f"SYNC philosophers complete ({res.count} philosophers, deadlock-free): "
            f"{meals}."
        )
    except ValueError as exc:
        return f"ERR ARGS: {exc}"
