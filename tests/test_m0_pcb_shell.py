"""Unit tests for M0 (PCB management, REPL shell, and CLI entry point)."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from minios.__main__ import main
from minios.pcb import get_process_table, reset_process_table
from minios.shell import execute_line

_REPO_ROOT = Path(__file__).resolve().parents[1]


class TestM0ProcessTableAndShell(unittest.TestCase):
    """Tests covering M0 PCB operations, shell safety, and CLI modes."""

    def setUp(self) -> None:
        reset_process_table()

    def test_load_sample_csv_and_ps(self) -> None:
        sample = _REPO_ROOT / "workloads" / "sample.csv"
        out, should_exit = execute_line(f"load {sample}")
        self.assertFalse(should_exit)
        self.assertEqual(out, f"Loaded 4 processes from {sample}.")

        ps_out, _ = execute_line("ps")
        self.assertIsNotNone(ps_out)
        self.assertIn("PID  NAME", ps_out)
        self.assertIn("P1", ps_out)
        self.assertIn("P4", ps_out)
        self.assertEqual(len(get_process_table()), 4)

    def test_spawn_kill_and_reset(self) -> None:
        out, _ = execute_line("spawn worker 2 7 1")
        self.assertIn("Spawned PID 1", out)
        procs = get_process_table()
        self.assertEqual(len(procs), 1)
        self.assertEqual(procs[0].state, "READY")
        self.assertEqual(procs[0].remaining, 7)

        kill_out, _ = execute_line("kill 1")
        self.assertEqual(kill_out, "Terminated PID 1 (worker).")
        self.assertEqual(get_process_table()[0].state, "TERMINATED")

        dup_kill, _ = execute_line("kill 1")
        self.assertTrue(dup_kill.startswith("ERR STATE:"))

        reset_out, _ = execute_line("reset")
        self.assertEqual(reset_out, "Simulator state reset.")
        self.assertEqual(len(get_process_table()), 0)

    def test_error_handling_never_crashes(self) -> None:
        cases = [
            ("unknown_cmd", "ERR UNKNOWN_CMD:"),
            ("load missing_file.csv", "ERR IO:"),
            ("spawn bad 0 0 1", "ERR ARGS:"),
            ("spawn bad -1 3 1", "ERR ARGS:"),
            ("kill 999", "ERR NOT_FOUND:"),
            ("kill abc", "ERR ARGS:"),
            ('load "unclosed quote', "ERR SYNTAX:"),
            ("ps extra", "ERR ARGS:"),
        ]
        for cmd, prefix in cases:
            out, should_exit = execute_line(cmd)
            self.assertFalse(should_exit)
            self.assertIsNotNone(out, msg=f"Missing output for {cmd}")
            self.assertTrue(out.startswith(prefix), msg=f"{cmd} -> {out}")

    def test_invalid_csv_header_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_csv = Path(tmpdir) / "bad.csv"
            bad_csv.write_text("pid,name,burst\n1,P1,5\n", encoding="utf-8")
            out, _ = execute_line(f"load {bad_csv}")
            self.assertIsNotNone(out)
            self.assertTrue(out.startswith("ERR FORMAT:"))

    def test_load_whitespace_txt_workload(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            txt_file = Path(tmpdir) / "jobs.txt"
            txt_file.write_text(
                "# whitespace workload file\n"
                "pid name arrival burst priority\n"
                "1   P1   0       5     2\n"
                "2\tP2\t1\t3\t1\n",
                encoding="utf-8",
            )
            out, _ = execute_line(f"load {txt_file}")
            self.assertEqual(out, f"Loaded 2 processes from {txt_file}.")
            procs = get_process_table()
            self.assertEqual([(p.name, p.arrival, p.burst, p.priority) for p in procs], [
                ("P1", 0, 5, 2),
                ("P2", 1, 3, 1),
            ])

    def test_cli_script_and_direct_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            script = Path(tmpdir) / "cmds.txt"
            script.write_text(
                "# comment line\nspawn alpha 0 4 2\nps\nexit\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["--seed", "42", "--script", str(script)])
            self.assertEqual(rc, 0)
            output = buf.getvalue()
            self.assertIn("Spawned PID 1", output)
            self.assertIn("alpha", output)

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = main(["help", "load"])
        self.assertEqual(rc2, 0)
        self.assertIn("Usage: load <file>", buf2.getvalue())


if __name__ == "__main__":
    unittest.main()

