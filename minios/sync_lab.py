"""Multithreaded synchronization lab (M2 Core + Readers-Writers & Deadlock Detection Stretch)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import threading
import time

SUPPORTED_PROBLEMS = ("bounded-buffer", "race", "philosophers", "readers-writers")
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
    """Summary metrics from the dining philosophers run."""

    count: int
    eat_counts: list[int]
    elapsed_seconds: float
    deadlock_detected: bool = False
    wait_for_cycle: list[str] | None = None


@dataclass
class ReadersWritersResult:
    """Summary metrics from writer-priority readers-writers synchronization."""

    readers: int
    writers: int
    reads: int
    writes: int
    max_concurrent_readers: int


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

    barrier1 = threading.Barrier(threads)
    unlocked_counter = 0

    def unsafe_worker() -> None:
        nonlocal unlocked_counter
        barrier1.wait()
        for i in range(RACE_ITERATIONS):
            tmp = unlocked_counter
            if (i & 4095) == 0:
                time.sleep(0)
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
        raise ValueError("bounded-buffer requires at least 2 threads.")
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
        # Lecture concept (Lecture 8-9, Ch. 5): Producer thread acquiring empty slot & mutex before buffering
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
        # Lecture concept (Lecture 8-9, Ch. 5): Consumer thread acquiring full slot & mutex before unbuffering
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


def _find_wait_for_cycle(waiting_for: dict[int, int], holder_of: dict[int, int], n: int) -> list[str]:
    """Trace a cycle in the philosopher -> fork -> holder wait-for graph."""
    # Lecture concept (Lecture 10-11, Ch. 7): Wait-for graph cycle detection for deadlock identification
    visited: dict[int, int] = {}
    for start in range(n):
        if start not in waiting_for:
            continue
        path: list[int] = []
        pos: dict[int, int] = {}
        curr: int | None = start
        while curr is not None and curr not in visited:
            if curr in pos:
                cycle = path[pos[curr] :] + [curr]
                return [f"P{p}" for p in cycle]
            pos[curr] = len(path)
            path.append(curr)
            fork_needed = waiting_for.get(curr)
            curr = holder_of.get(fork_needed) if fork_needed is not None else None
        for node in path:
            visited[node] = 1
    return []


def run_philosophers(
    count: int = 5,
    seconds: float = 1.0,
    live: bool = True,
    *,
    deadlock: bool = False,
) -> PhilosophersResult:
    """Run dining philosophers (deadlock-free by default, or --deadlock with watchdog)."""
    # Lecture concept (Lecture 8-9, Ch. 5): Dining philosophers deadlock prevention vs. cycle detection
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

    if deadlock:
        barrier = threading.Barrier(count)
        holder_of: dict[int, int] = {}
        waiting_for: dict[int, int] = {}
        graph_lock = threading.Lock()

        def deadlocking_philosopher(idx: int) -> None:
            # Lecture concept (Lecture 8-9, Ch. 5/7): Circular-wait deadlock triggered by left-then-right fork acquisition
            left = idx
            right = (idx + 1) % count
            forks[left].acquire()
            with graph_lock:
                holder_of[left] = idx
            _emit(f"[deadlock-demo] Philosopher-{idx} acquired left fork {left}", log_lock, live, log)
            barrier.wait()
            with graph_lock:
                waiting_for[idx] = right
            _emit(f"[deadlock-demo] Philosopher-{idx} waiting for right fork {right}...", log_lock, live, log)
            # Watchdog releases deadlock safely after timeout via timed acquire loop.
            while not stop_event.is_set():
                if forks[right].acquire(timeout=0.05):
                    forks[right].release()
                    break
            forks[left].release()

        threads = [threading.Thread(target=deadlocking_philosopher, args=(i,)) for i in range(count)]
        for t in threads:
            t.start()

        # Timeout watchdog checks whether all philosophers are stuck in a wait-for cycle.
        cycle: list[str] = []
        deadline = time.perf_counter() + min(seconds, 0.5)
        while time.perf_counter() < deadline:
            with graph_lock:
                if len(waiting_for) == count:
                    cycle = _find_wait_for_cycle(waiting_for, holder_of, count)
                    if cycle:
                        break
            time.sleep(0.02)

        stop_event.set()
        for t in threads:
            t.join()

        if cycle:
            _emit(f"[WATCHDOG] Deadlock cycle detected: {' -> '.join(cycle)}", log_lock, live, log)
        return PhilosophersResult(
            count=count,
            eat_counts=eat_counts,
            elapsed_seconds=time.perf_counter() - start_ts,
            deadlock_detected=bool(cycle),
            wait_for_cycle=cycle,
        )

    def philosopher(idx: int) -> None:
        # Lecture concept (Lecture 8-9, Ch. 5): Deadlock-free dining philosopher using ordered fork locks
        left = idx
        right = (idx + 1) % count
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

    return PhilosophersResult(count=count, eat_counts=eat_counts, elapsed_seconds=time.perf_counter() - start_ts)


def run_readers_writers(threads: int = 5, seconds: float = 0.8, live: bool = True) -> ReadersWritersResult:
    """Run Readers-Writers with writer priority using Locks and Semaphores (Stretch)."""
    # Lecture concept (Lecture 8-9, Ch. 5): Second Readers-Writers problem (writer priority)
    if threads < 2:
        raise ValueError("readers-writers requires at least 2 threads.")
    if seconds <= 0:
        raise ValueError("seconds must be > 0.")

    n_writers = max(1, threads // 3)
    n_readers = threads - n_writers

    read_try = threading.Semaphore(1)
    resource = threading.Semaphore(1)
    rmutex = threading.Lock()
    wmutex = threading.Lock()
    read_count = 0
    write_count = 0
    active_readers = 0
    max_readers = 0
    total_reads = 0
    total_writes = 0
    shared_value = 0

    stop_event = threading.Event()
    log_lock = threading.Lock()
    log: list[str] = []
    start_ts = time.perf_counter()

    def reader(rid: int) -> None:
        # Lecture concept (Lecture 8-9, Ch. 5): Reader thread sharing read access while yielding to waiting writers
        nonlocal read_count, active_readers, max_readers, total_reads
        while not stop_event.is_set():
            read_try.acquire()
            with rmutex:
                read_count += 1
                if read_count == 1:
                    resource.acquire()
                active_readers += 1
                max_readers = max(max_readers, active_readers)
            read_try.release()

            val = shared_value
            total_reads += 1
            elapsed = time.perf_counter() - start_ts
            _emit(f"[{elapsed:5.2f}s] Reader-{rid} read value={val}", log_lock, live, log)
            time.sleep(0.02)

            with rmutex:
                active_readers -= 1
                read_count -= 1
                if read_count == 0:
                    resource.release()
            time.sleep(0.02)

    def writer(wid: int) -> None:
        # Lecture concept (Lecture 8-9, Ch. 5): Writer thread blocking new readers via read_try semaphore for priority
        nonlocal write_count, shared_value, total_writes
        while not stop_event.is_set():
            with wmutex:
                write_count += 1
                if write_count == 1:
                    read_try.acquire()
            resource.acquire()
            shared_value += 1
            total_writes += 1
            elapsed = time.perf_counter() - start_ts
            _emit(f"[{elapsed:5.2f}s] Writer-{wid} wrote value={shared_value}", log_lock, live, log)
            time.sleep(0.025)
            resource.release()
            with wmutex:
                write_count -= 1
                if write_count == 0:
                    read_try.release()
            time.sleep(0.03)

    all_threads = [threading.Thread(target=reader, args=(i + 1,)) for i in range(n_readers)] + [
        threading.Thread(target=writer, args=(i + 1,)) for i in range(n_writers)
    ]
    for t in all_threads:
        t.start()
    time.sleep(seconds)
    stop_event.set()
    for t in all_threads:
        t.join()

    return ReadersWritersResult(
        readers=n_readers,
        writers=n_writers,
        reads=total_reads,
        writes=total_writes,
        max_concurrent_readers=max_readers,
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
    """Dispatch `sync <problem> [threads] [seconds] [--deadlock]` experiments."""
    # Lecture concept (Lecture 8-9, Ch. 5): Multithreaded concurrency lab command handler
    deadlock_flag = "--deadlock" in [a.lower() for a in args]
    positional = [a for a in args if a.lower() != "--deadlock"]
    if not positional or len(positional) > 3:
        return "ERR ARGS: Usage: sync <bounded-buffer|race|philosophers|readers-writers> [threads] [seconds] [--deadlock]"

    problem = positional[0].lower()
    if problem not in SUPPORTED_PROBLEMS:
        return f"ERR ARGS: Unknown sync problem '{positional[0]}'. Choose: {', '.join(SUPPORTED_PROBLEMS)}."

    try:
        if problem == "race":
            threads = _parse_int(positional[1], "threads", 2) if len(positional) >= 2 else 2
            if len(positional) == 3:
                _parse_float(positional[2], "seconds", 0.0)
            res = run_race(threads=threads, live=live)
            return (
                f"SYNC race complete: threads={res.threads}, "
                f"unlocked={res.unlocked_total:,} (lost={res.lost_updates:,}), "
                f"locked={res.locked_total:,}/{res.expected_total:,}."
            )

        if problem == "bounded-buffer":
            threads = _parse_int(positional[1], "threads", 2) if len(positional) >= 2 else 4
            seconds = _parse_float(positional[2], "seconds", 0.0) if len(positional) == 3 else 1.5
            res = run_bounded_buffer(threads=threads, seconds=seconds, live=live)
            return (
                f"SYNC bounded-buffer complete: capacity={BUFFER_CAPACITY}, "
                f"producers={res.producers}, consumers={res.consumers}, "
                f"produced={res.produced}, consumed={res.consumed}, "
                f"remaining={res.remaining_in_buffer}."
            )

        if problem == "readers-writers":
            threads = _parse_int(positional[1], "threads", 2) if len(positional) >= 2 else 5
            seconds = _parse_float(positional[2], "seconds", 0.0) if len(positional) == 3 else 0.8
            res = run_readers_writers(threads=threads, seconds=seconds, live=live)
            return (
                f"SYNC readers-writers (writer priority) complete: "
                f"readers={res.readers}, writers={res.writers}, "
                f"reads={res.reads}, writes={res.writes}."
            )

        count = _parse_int(positional[1], "threads", 2) if len(positional) >= 2 else 5
        seconds = _parse_float(positional[2], "seconds", 0.0) if len(positional) == 3 else 1.0
        res = run_philosophers(count=count, seconds=seconds, live=live, deadlock=deadlock_flag)
        if deadlock_flag:
            cycle_str = " -> ".join(res.wait_for_cycle or [])
            return f"DEADLOCK DETECTED: wait-for cycle {cycle_str}"
        meals = " ".join(f"P{i}={c}" for i, c in enumerate(res.eat_counts))
        return f"SYNC philosophers complete ({res.count} philosophers, deadlock-free): {meals}."
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

