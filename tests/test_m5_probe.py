"""Unit tests for M5 Linux /proc validation experiment."""

from __future__ import annotations

import csv
import os
import tempfile
import unittest
from pathlib import Path

from minios.probe import handle_probe, read_proc_stat, read_proc_status, run_probe


class TestM5Probe(unittest.TestCase):
    """Verify /proc parsing, CSV/system.txt export, and CPU vs I/O probe behavior."""

    def test_read_self_proc_files(self) -> None:
        pid = os.getpid()
        vol, nonvol = read_proc_status(pid)
        user_s, sys_s = read_proc_stat(pid)
        self.assertGreaterEqual(vol, 0)
        self.assertGreaterEqual(nonvol, 0)
        self.assertGreaterEqual(user_s, 0.0)
        self.assertGreaterEqual(sys_s, 0.0)

    def test_run_probe_generates_csv_and_system_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir)
            records, csv_path, sys_path = run_probe(results_dir=out_dir)

            self.assertEqual(len(records), 6)
            self.assertEqual([(r.group, r.nice) for r in records], [
                ("cpu", 0), ("cpu", 5), ("cpu", 10),
                ("io", 0), ("io", 5), ("io", 10),
            ])
            self.assertTrue(csv_path.is_file())
            self.assertTrue(sys_path.is_file())

            with csv_path.open("r", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 6)
            self.assertIn("voluntary_ctxt_switches", rows[0])
            self.assertIn("nonvoluntary_ctxt_switches", rows[0])

            sys_txt = sys_path.read_text(encoding="utf-8")
            self.assertIn("=== uname -r ===", sys_txt)
            self.assertIn("=== ps -eo pid,ni,pri,stat,comm ===", sys_txt)
            self.assertIn("=== pstree -p ===", sys_txt)

            cpu_nonvol = sum(r.nonvoluntary_ctxt_switches for r in records if r.group == "cpu")
            io_vol = sum(r.voluntary_ctxt_switches for r in records if r.group == "io")
            self.assertGreater(io_vol, 0)
            self.assertGreaterEqual(cpu_nonvol, 0)

    def test_handle_probe_rejects_extra_args(self) -> None:
        self.assertTrue(handle_probe(["extra"]).startswith("ERR ARGS:"))
        self.assertTrue(handle_probe(["--sched", "bogus"]).startswith("ERR ARGS:"))

    def test_run_probe_all_cores_stretch(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir)
            records, csv_path, _ = run_probe(results_dir=out_dir, all_cores=True, sched_policy="batch")
            self.assertEqual(len(records), 6)
            self.assertEqual(csv_path.name, "probe_all_cores.csv")
            self.assertTrue(csv_path.is_file())


if __name__ == "__main__":
    unittest.main()

