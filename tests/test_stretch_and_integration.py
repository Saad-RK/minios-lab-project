"""Comprehensive tests for Stage 8 Stretch features, Bonus, Web UI, and Core regression."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from urllib.request import Request, urlopen

from minios.memory import reset_state as reset_mem
from minios.pcb import PCB, reset_process_table
from minios.scheduler import run_schedule
from minios.shell import execute_line
from minios.tui import format_guide, render_app_workspace, render_startup_screen, run_app
from minios.webui import start_web_background

_REPO_ROOT = Path(__file__).resolve().parents[1]


class TestStretchAndIntegration(unittest.TestCase):
    """Verify all Stretch items, Core regressions, Little's formula, and Web UI."""

    def setUp(self) -> None:
        execute_line("reset")

    def test_m0_stretch_fork_tree_and_log(self) -> None:
        execute_line("spawn init 0 4 1")
        out_fork, _ = execute_line("fork 1")
        self.assertIn("Forked child PID 2", out_fork)

        tree_out, _ = execute_line("ps --tree")
        self.assertIn("PID 1 (init)", tree_out)
        self.assertIn("PID 2 (init_c2)", tree_out)

        log_out, _ = execute_line("log")
        self.assertIn("forked from PID 1", log_out)

    def test_m1_core_regression_plus_mlfq_aging_and_animate(self) -> None:
        sample = _REPO_ROOT / "workloads" / "sample.csv"
        execute_line(f"load {sample}")
        self.assertIn("AVG_WT=5.75", execute_line("sched fcfs")[0])
        self.assertIn("AVG_WT=9.25", execute_line("sched rr 4")[0])

        mlfq_out, _ = execute_line("sched mlfq --fairness")
        self.assertIn("GANTT:", mlfq_out)
        self.assertIn("JAINS_FAIRNESS=", mlfq_out)

        # Starvation + aging fix demo: Hi1..Hi8 keep priority=1 busy from t=0 while Low waits from t=0.
        starve_procs = [PCB(pid=1, name="Hi0", arrival=0, burst=4, priority=1)] + [
            PCB(pid=i + 2, name=f"Hi{i}", arrival=i * 2, burst=4, priority=1) for i in range(1, 9)
        ] + [PCB(pid=99, name="Low", arrival=0, burst=2, priority=5)]
        no_aging = run_schedule(starve_procs, "priority")
        with_aging = run_schedule(starve_procs, "priority", aging=True, aging_interval=2)
        low_wt_no_aging = next(m.waiting for m in no_aging.metrics if m.name == "Low")
        low_wt_aging = next(m.waiting for m in with_aging.metrics if m.name == "Low")
        self.assertGreater(low_wt_no_aging, low_wt_aging)

        # Bonus --animate prints LIVE GANTT
        buf = io.StringIO()
        with redirect_stdout(buf):
            execute_line("sched fcfs --animate")
        self.assertIn("LIVE GANTT:", buf.getvalue())

    def test_littles_formula_on_schedule(self) -> None:
        # Little's Law: average jobs in system L = throughput * avg_tat
        sample = _REPO_ROOT / "workloads" / "sample.csv"
        execute_line(f"load {sample}")
        from minios.pcb import get_process_table

        res = run_schedule(get_process_table(), "fcfs")
        total_time = res.segments[-1].end
        avg_in_system_direct = sum(m.turnaround for m in res.metrics) / total_time
        littles_rhs = res.throughput * res.avg_tat
        self.assertAlmostEqual(avg_in_system_direct, littles_rhs, places=4)

    def test_m2_stretch_readers_writers_and_deadlock_watchdog(self) -> None:
        rw_out, _ = execute_line("sync readers-writers 5 0.3")
        self.assertIn("SYNC readers-writers (writer priority) complete", rw_out)

        dl_out, _ = execute_line("sync philosophers 5 0.4 --deadlock")
        self.assertIn("DEADLOCK DETECTED: wait-for cycle", dl_out)

    def test_m3_stretch_deadlock_detect(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            dl_file = Path(tmpdir) / "deadlock.txt"
            dl_file.write_text(
                "available 0 0 0\n"
                "allocation\n1 0 0\n0 1 0\n0 0 1\n"
                "max\n1 1 0\n0 1 1\n1 0 1\n",
                encoding="utf-8",
            )
            out, _ = execute_line(f"detect {dl_file}")
            self.assertIn("DEADLOCKED: P0, P1, P2", out)
            self.assertIn("Wait-For Graph:", out)

    def test_m4_stretch_tlb_eat_and_beladys_anomaly(self) -> None:
        reset_mem()
        execute_line("pagesize 4096")
        execute_line("pagetable 1 5 2 7 1")
        # Core check still exact
        self.assertEqual(execute_line("translate 1 9000")[0], "PAGE=2 OFFSET=808 FRAME=7 PHYSICAL=29480")
        # Repeat access hits TLB
        execute_line("translate 1 9000")
        tlb_out, _ = execute_line("tlb")
        self.assertIn("hits=1 misses=1", tlb_out)
        self.assertIn("hit_ratio=50.00%", tlb_out)
        self.assertIn("EAT=160.00 ns", tlb_out)

        # Belady's anomaly with FIFO on 1 2 3 4 1 2 5 1 2 3 4 5: 3 frames=9 faults, 4 frames=10 faults
        f3 = execute_line("pagerep fifo 3 1 2 3 4 1 2 5 1 2 3 4 5")[0]
        f4 = execute_line("pagerep fifo 4 1 2 3 4 1 2 5 1 2 3 4 5")[0]
        self.assertIn("faults=9", f3)
        self.assertIn("faults=10", f4)

    def test_terminal_startup_guide_visual_mem_and_tui(self) -> None:
        startup = render_startup_screen(use_color=False)
        self.assertIn("by Saad, Javeria & Ezzah", startup)
        self.assertIn("▄██▄  ▄██▄", startup)
        self.assertIn("╭", startup)

        workspace = render_app_workspace(use_color=False)
        self.assertIn("Main Operating System Workspace", workspace)
        self.assertIn("[1] Process Manager (M0)", workspace)

        guide = format_guide()
        self.assertIn("Step-by-Step User Guide", guide)
        self.assertIn("sched rr 4 --animate", guide)

        execute_line("mem init 100")
        execute_line("malloc 1 40 first")
        vis_out, _ = execute_line("mem --visual")
        self.assertIn("RAM Bar:", vis_out)
        self.assertIn("P1:40K", vis_out)
        self.assertIn("FREE:60K", vis_out)

        # Simulate separate app lifecycle: splash -> workspace -> M0 wizard + tui refresh + direct command -> quit
        inputs = iter(["1", "a", "workloads/sample.csv", "tui", "sched fcfs", "q"])
        captured: list[str] = []
        rc = run_app(
            show_startup=True,
            use_alt_screen=False,
            input_fn=lambda _: next(inputs),
            output_fn=captured.append,
        )
        self.assertEqual(rc, 0)
        joined = "\n".join(captured)
        self.assertIn("by Saad, Javeria & Ezzah", joined)
        self.assertIn("Main Operating System Workspace", joined)
        self.assertIn("Loaded 4 processes", joined)
        self.assertIn("AVG_WT=5.75", joined)

    def test_web_ui_silver_splash_and_exec_api(self) -> None:
        server, port = start_web_background(port=0)
        try:
            with urlopen(f"http://127.0.0.1:{port}/", timeout=2) as resp:
                html = resp.read().decode("utf-8")
                self.assertIn("silver-logo", html)
                self.assertIn("by Saad, Javeria &amp; Ezzah", html)
                self.assertIn("M6 · Bench &amp; Plots", html)
                self.assertIn("plotModal", html)
                self.assertIn("m6SummaryBox", html)

            with urlopen(f"http://127.0.0.1:{port}/api/plots", timeout=2) as resp:
                plots_data = json.loads(resp.read().decode("utf-8"))
                self.assertIsInstance(plots_data.get("plots"), list)

            with urlopen(f"http://127.0.0.1:{port}/api/state", timeout=2) as resp:
                state = json.loads(resp.read().decode("utf-8"))
                self.assertIn("processes", state)
                self.assertIn("page_size", state)

            with urlopen(f"http://127.0.0.1:{port}/api/m5-results", timeout=2) as resp:
                m5_data = json.loads(resp.read().decode("utf-8"))
                self.assertIn("output", m5_data)

            for cmd, expected in (
                ("load workloads/sample.csv", "Loaded 4 processes"),
                ("sched fcfs --detail", "Calculation Breakdown:"),
                ("tui", "disabled inside Web UI"),
            ):
                req = Request(
                    f"http://127.0.0.1:{port}/api/exec",
                    data=json.dumps({"command": cmd}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req, timeout=2) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    self.assertIn(expected, payload["output"])

            with urlopen(f"http://127.0.0.1:{port}/api/last-schedule", timeout=2) as resp:
                sched_json = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(sched_json["available"])
                self.assertEqual(sched_json["rows"][0]["arrival"], 0)
                self.assertEqual(sched_json["rows"][1]["arrival"], 1)
                self.assertAlmostEqual(sched_json["avg_wt"], 5.75)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()

