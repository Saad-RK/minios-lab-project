"""Linux /proc validation experiment comparing CPU-bound and I/O-bound processes (M5)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import tempfile
import time

NICE_LEVELS = (0, 5, 10)
CPU_WORK_ITERS = 6_000_000
IO_WORK_ROUNDS = 45

_CPU_WORKER_CODE = """
import os, sys
os.nice(int(sys.argv[1]))
policy = sys.argv[3] if len(sys.argv) > 3 else "other"
if policy == "batch" and hasattr(os, "SCHED_BATCH"):
    try:
        os.sched_setscheduler(0, os.SCHED_BATCH, os.sched_param(0))
    except PermissionError:
        pass
elif policy == "rr" and hasattr(os, "SCHED_RR"):
    try:
        os.sched_setscheduler(0, os.SCHED_RR, os.sched_param(1))
    except PermissionError:
        pass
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
policy = sys.argv[3] if len(sys.argv) > 3 else "other"
if policy == "batch" and hasattr(os, "SCHED_BATCH"):
    try:
        os.sched_setscheduler(0, os.SCHED_BATCH, os.sched_param(0))
    except PermissionError:
        pass
elif policy == "rr" and hasattr(os, "SCHED_RR"):
    try:
        os.sched_setscheduler(0, os.SCHED_RR, os.sched_param(1))
    except PermissionError:
        pass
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


def _capture_system_snapshot(out_path: Path) -> None:
    """Capture uname -r, ps, and pstree -p output into results/system.txt."""
    # Lecture concept (Lecture 3, 4, 7): Inspecting live Linux kernel process states and priorities
    sections: list[str] = []
    commands = [
        ("uname -r", ["uname", "-r"]),
        ("ps -eo pid,ni,pri,stat,comm", ["ps", "-eo", "pid,ni,pri,stat,comm"]),
        ("pstree -p", ["pstree", "-p", str(os.getpid())]),
    ]
    for title, cmd in commands:
        sections.append(f"=== {title} ===")
        if shutil.which(cmd[0]) is None:
            sections.append(f"(command '{cmd[0]}' not installed)")
            continue
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        output = res.stdout.strip() or res.stderr.strip()
        sections.append(output)

    out_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")


def _spawn_worker(
    group: str,
    nice_val: int,
    use_taskset: bool,
    sched_policy: str = "other",
) -> tuple[subprocess.Popen[str], float]:
    """Launch a single CPU-bound or I/O-bound child optionally pinned to core 0."""
    # Lecture concept (Lecture 3, 4, 7): Child process creation with CPU affinity (taskset), nice & sched policy
    code = _CPU_WORKER_CODE if group == "cpu" else _IO_WORKER_CODE
    iters = str(CPU_WORK_ITERS if group == "cpu" else IO_WORK_ROUNDS)
    cmd = [sys.executable, "-c", code, str(nice_val), iters, sched_policy]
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


def _format_probe_table(records: list[ProbeRecord], csv_path: Path, sys_path: Path) -> str:
    """Format probe results into an aligned CLI summary table."""
    # Lecture concept (Lecture 4, 7): Comparing CPU-bound vs. I/O-bound scheduling & context switches
    header = (
        f"{'PID':<7} {'GROUP':<6} {'NICE':>4} {'WALL(s)':>8} "
        f"{'USER(s)':>8} {'SYS(s)':>7} {'VOL_CSW':>9} {'NONVOL_CSW':>11}"
    )
    lines = [header, "-" * len(header)]
    for r in records:
        lines.append(
            f"{r.pid:<7} {r.group:<6} {r.nice:>4} {r.wall_time_s:>8.3f} "
            f"{r.user_cpu_s:>8.3f} {r.sys_cpu_s:>7.3f} "
            f"{r.voluntary_ctxt_switches:>9} {r.nonvoluntary_ctxt_switches:>11}"
        )
    lines.append(f"Saved CSV: {csv_path}")
    lines.append(f"Saved system snapshot: {sys_path}")
    return "\n".join(lines)


def run_probe(
    results_dir: Path | None = None,
    *,
    all_cores: bool = False,
    sched_policy: str = "other",
) -> tuple[list[ProbeRecord], Path, Path]:
    """Execute the 6-process Linux validation experiment and write probe outputs."""
    # Lecture concept (Lecture 3, 4, 7): Real kernel validation via taskset, nice, sched_setscheduler & /proc
    if sys.platform != "linux" or not Path("/proc").is_dir():
        raise OSError("Linux /proc filesystem is required for probe.")
    if sched_policy not in ("other", "batch", "rr"):
        raise ValueError(f"Unsupported sched policy '{sched_policy}'. Choose other, batch, or rr.")

    out_dir = results_dir if results_dir is not None else Path("results")
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_name = "probe_all_cores.csv" if all_cores else "probe.csv"
    csv_path = out_dir / csv_name
    sys_path = out_dir / "system.txt"

    use_taskset = (not all_cores) and (shutil.which("taskset") is not None)
    children: list[tuple[str, int, subprocess.Popen[str], float]] = []

    for group in ("cpu", "io"):
        for nice_val in NICE_LEVELS:
            proc, start_ts = _spawn_worker(group, nice_val, use_taskset, sched_policy=sched_policy)
            children.append((group, nice_val, proc, start_ts))

    # Allow children to enter active CPU/IO execution before capturing ps and pstree snapshot.
    time.sleep(0.15)
    _capture_system_snapshot(sys_path)

    records: list[ProbeRecord] = []
    sel = selectors.DefaultSelector()
    pending: dict[int, tuple[int, str, int, subprocess.Popen[str], float]] = {}

    for idx, (group, nice_val, proc, start_ts) in enumerate(children):
        assert proc.stdout is not None
        sel.register(proc.stdout, selectors.EVENT_READ, data=idx)
        pending[idx] = (idx, group, nice_val, proc, start_ts)

    ordered_results: list[tuple[int, ProbeRecord]] = []
    try:
        while pending:
            for key, _ in sel.select():
                idx = key.data
                _, group, nice_val, proc, start_ts = pending.pop(idx)
                sel.unregister(key.fileobj)
                assert proc.stdout is not None and proc.stdin is not None and proc.stderr is not None
                line = proc.stdout.readline().strip()
                wall_time = time.perf_counter() - start_ts

                if not line.startswith("DONE"):
                    stderr_text = proc.stderr.read()
                    proc.kill()
                    proc.stdout.close()
                    proc.stderr.close()
                    proc.stdin.close()
                    proc.wait()
                    raise RuntimeError(f"Probe worker ({group}, nice={nice_val}) failed: {stderr_text}")

                vol_csw, nonvol_csw = read_proc_status(proc.pid)
                user_s, sys_s = read_proc_stat(proc.pid)

                proc.stdin.write("q")
                proc.stdin.flush()
                proc.stdin.close()
                proc.stdout.close()
                proc.stderr.close()
                proc.wait(timeout=5)

                ordered_results.append(
                    (
                        idx,
                        ProbeRecord(
                            pid=proc.pid,
                            group=group,
                            nice=nice_val,
                            wall_time_s=wall_time,
                            user_cpu_s=user_s,
                            sys_cpu_s=sys_s,
                            voluntary_ctxt_switches=vol_csw,
                            nonvoluntary_ctxt_switches=nonvol_csw,
                        ),
                    )
                )
    finally:
        sel.close()

    records = [rec for _, rec in sorted(ordered_results, key=lambda pair: pair[0])]

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "pid",
                "group",
                "nice",
                "wall_time_s",
                "user_cpu_s",
                "sys_cpu_s",
                "voluntary_ctxt_switches",
                "nonvoluntary_ctxt_switches",
            ]
        )
        for rec in records:
            writer.writerow(
                [
                    rec.pid,
                    rec.group,
                    rec.nice,
                    f"{rec.wall_time_s:.4f}",
                    f"{rec.user_cpu_s:.4f}",
                    f"{rec.sys_cpu_s:.4f}",
                    rec.voluntary_ctxt_switches,
                    rec.nonvoluntary_ctxt_switches,
                ]
            )

    return records, csv_path, sys_path


def handle_probe(args: list[str], *, results_dir: Path | None = None) -> str:
    """Run the Ubuntu kernel validation experiment (`probe [--all-cores] [--sched <other|batch|rr>]`)."""
    # Lecture concept (Lecture 3, 4, 7): Host OS kernel probe CLI command
    all_cores = False
    sched_policy = "other"
    idx = 0
    while idx < len(args):
        tok = args[idx].lower()
        if tok == "--all-cores":
            all_cores = True
            idx += 1
        elif tok == "--sched":
            if idx + 1 >= len(args):
                return "ERR ARGS: Usage: probe [--all-cores] [--sched <other|batch|rr>]"
            sched_policy = args[idx + 1].lower()
            if sched_policy not in ("other", "batch", "rr"):
                return f"ERR ARGS: Unknown sched policy '{args[idx + 1]}'. Choose other, batch, or rr."
            idx += 2
        else:
            return "ERR ARGS: Usage: probe [--all-cores] [--sched <other|batch|rr>]"

    try:
        records, csv_path, sys_path = run_probe(
            results_dir=results_dir,
            all_cores=all_cores,
            sched_policy=sched_policy,
        )
    except OSError as exc:
        return f"ERR IO: {exc}"
    except (RuntimeError, ValueError) as exc:
        return f"ERR RUNTIME: {exc}"

    mode = "all-cores" if all_cores else "1-core (taskset -c 0)"
    return f"Probe mode={mode} sched={sched_policy}\n" + _format_probe_table(records, csv_path, sys_path)

