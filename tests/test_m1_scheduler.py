"""Unit tests for M1 CPU scheduling algorithms and exact output formatting."""

from __future__ import annotations

import unittest
from pathlib import Path

from minios.pcb import PCB, reset_process_table
from minios.scheduler import run_schedule
from minios.shell import execute_line

_REPO_ROOT = Path(__file__).resolve().parents[1]


class TestM1Scheduler(unittest.TestCase):
    """Verify M1 scheduling algorithms against manual self-check & edge cases."""

    def setUp(self) -> None:
        reset_process_table()

    def test_sample_workload_matches_manual_self_check(self) -> None:
        sample = _REPO_ROOT / "workloads" / "sample.csv"
        out, _ = execute_line(f"load {sample}")
        self.assertEqual(out, f"Loaded 4 processes from {sample}.")

        expected = {
            "fcfs": ("AVG_WT=5.75", "AVG_TAT=11.25", "AVG_RT=5.75", "SWITCHES=3"),
            "sjf": ("AVG_WT=5.25", "AVG_TAT=10.75", "AVG_RT=5.25", "SWITCHES=3"),
            "srtf": ("AVG_WT=5.00", "AVG_TAT=10.50", "AVG_RT=4.25", "SWITCHES=4"),
            "rr 4": ("AVG_WT=9.25", "AVG_TAT=14.75", "AVG_RT=4.00", "SWITCHES=6"),
        }

        for cmd, tokens in expected.items():
            sched_out, _ = execute_line(f"sched {cmd}")
            self.assertIsNotNone(sched_out)
            self.assertTrue(sched_out.startswith("GANTT:"), msg=sched_out)
            self.assertIn("PID CT TAT WT RT", sched_out)
            for token in tokens:
                self.assertIn(token, sched_out, msg=f"sched {cmd} ->\n{sched_out}")

    def test_priority_non_preemptive(self) -> None:
        sample = _REPO_ROOT / "workloads" / "sample.csv"
        execute_line(f"load {sample}")
        out, _ = execute_line("sched priority")
        self.assertIsNotNone(out)
        # P1 arrives at 0 (runs 0..5), then P2(prio=1), P4(prio=3), P3(prio=4)
        self.assertTrue(
            out.startswith("GANTT: [0-P1-5] [5-P2-8] [8-P4-14] [14-P3-22]"),
            msg=out,
        )
        self.assertIn("SWITCHES=3", out)

    def test_idle_gap_and_cpu_util(self) -> None:
        procs = [
            PCB(pid=1, name="A", arrival=2, burst=4, priority=1),
            PCB(pid=2, name="B", arrival=8, burst=2, priority=1),
        ]
        res = run_schedule(procs, "fcfs")
        gantt = [(s.start, s.label, s.end) for s in res.segments]
        self.assertEqual(gantt, [(0, "IDLE", 2), (2, "A", 6), (6, "IDLE", 8), (8, "B", 10)])
        self.assertAlmostEqual(res.cpu_util, 60.0)
        self.assertEqual(res.switches, 1)

    def test_c5_arrival_before_quantum_preempt_and_pid_tiebreak(self) -> None:
        # P1 runs [0..2], P2 arrives at t=2 (same tick P1's quantum=2 ends) -> P2 must run before P1 resumes.
        procs = [
            PCB(pid=2, name="P2", arrival=2, burst=2, priority=1),
            PCB(pid=1, name="P1", arrival=0, burst=4, priority=1),
        ]
        res = run_schedule(procs, "rr", quantum=2)
        gantt = [(s.start, s.label, s.end) for s in res.segments]
        self.assertEqual(gantt, [(0, "P1", 2), (2, "P2", 4), (4, "P1", 6)])

        # Same arrival -> lower PID wins
        tie_procs = [
            PCB(pid=5, name="P5", arrival=0, burst=2, priority=1),
            PCB(pid=2, name="P2", arrival=0, burst=2, priority=1),
        ]
        res_fcfs = run_schedule(tie_procs, "fcfs")
        self.assertEqual([(s.label, s.start, s.end) for s in res_fcfs.segments], [("P2", 0, 2), ("P5", 2, 4)])

    def test_sched_error_cases(self) -> None:
        out, _ = execute_line("sched fcfs")
        self.assertTrue(out.startswith("ERR STATE:"))

        execute_line("spawn job 0 3 1")
        for bad in ("sched", "sched bogus", "sched rr", "sched rr 0", "sched rr abc", "sched fcfs 4"):
            err, _ = execute_line(bad)
            self.assertIsNotNone(err)
            self.assertTrue(err.startswith("ERR ARGS:"), msg=f"{bad} -> {err}")

    def test_sched_detail_breakdown_and_ps_timestamps(self) -> None:
        sample = _REPO_ROOT / "workloads" / "sample.csv"
        execute_line(f"load {sample}")
        out, _ = execute_line("sched fcfs --detail")
        self.assertIn("Calculation Breakdown:", out)
        self.assertIn("5-0=5", out)
        self.assertIn("5-5=0", out)

        ps_out, _ = execute_line("ps")
        self.assertIn("22", ps_out)


if __name__ == "__main__":
    unittest.main()

