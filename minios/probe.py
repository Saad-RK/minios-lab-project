"""Linux /proc parsers and probe workers for M5 validation experiment."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys
import time

NICE_LEVELS = (0, 5, 10)
CPU_WORK_ITERS = 6_000_000
IO_WORK_ROUNDS = 45

_CPU_WORKER_CODE = """
import os, sys
os.nice(int(sys.argv[1]))
iters = int(sys.argv[2])
acc = 0
for i in range(iters):
    acc = (acc + (i * 2654435761)) & 0xFFFFFFFF
sys.stdout.write(f"DONE {acc}\\n")
sys.stdout.flush()
sys.stdin.read(1)
"""

_IO_WORKER_CODE = """
import os, sys, tempfile, time
os.nice(int(sys.argv[1]))
rounds = int(sys.argv[2])
with tempfile.NamedTemporaryFile(mode="w+b", delete=True) as f:
    payload = b"minios-io-probe-" * 64
    for _ in range(rounds):
        f.seek(0)
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
        time.sleep(0.015)
sys.stdout.write("DONE 0\\n")
sys.stdout.flush()
sys.stdin.read(1)
"""


@dataclass
class ProbeRecord:
    """Measured Linux kernel metrics for a single child process."""

    pid: int
    group: str
    nice: int
    wall_time_s: float
    user_cpu_s: float
    sys_cpu_s: float
    voluntary_ctxt_switches: int
    nonvoluntary_ctxt_switches: int


def read_proc_status(pid: int) -> tuple[int, int]:
    """Read voluntary and nonvoluntary context switches from /proc/<pid>/status."""
    status_path = Path(f"/proc/{pid}/status")
    voluntary = 0
    nonvoluntary = 0
    for line in status_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("voluntary_ctxt_switches:"):
            voluntary = int(line.split(":", 1)[1].strip())
        elif line.startswith("nonvoluntary_ctxt_switches:"):
            nonvoluntary = int(line.split(":", 1)[1].strip())
    return voluntary, nonvoluntary


def read_proc_stat(pid: int) -> tuple[float, float]:
    """Read user and system CPU time (seconds) from /proc/<pid>/stat."""
    stat_text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    rparen = stat_text.rfind(")")
    if rparen == -1:
        raise ValueError(f"Malformed /proc/{pid}/stat content.")
    fields = stat_text[rparen + 2 :].split()
    clk_tck = os.sysconf("SC_CLK_TCK")
    utime_ticks = int(fields[11])
    stime_ticks = int(fields[12])
    return utime_ticks / clk_tck, stime_ticks / clk_tck


def _spawn_worker(group: str, nice_val: int, use_taskset: bool) -> tuple[subprocess.Popen[str], float]:
    """Launch a single CPU-bound or I/O-bound child pinned to core 0."""
    code = _CPU_WORKER_CODE if group == "cpu" else _IO_WORKER_CODE
    iters = str(CPU_WORK_ITERS if group == "cpu" else IO_WORK_ROUNDS)
    cmd = [sys.executable, "-c", code, str(nice_val), iters]
    if use_taskset:
        cmd = ["taskset", "-c", "0", *cmd]

    start_ts = time.perf_counter()
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return proc, start_ts


def handle_probe(args: list[str]) -> str:
    """Probe host OS metrics from /proc (stub)."""
    return "STUB probe: not yet implemented."

