"""Unit tests for M3 Banker's algorithm (safety check and resource requests)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from minios.banker import get_state, reset_state
from minios.shell import execute_line

_REPO_ROOT = Path(__file__).resolve().parents[1]


class TestM3Banker(unittest.TestCase):
    """Tests covering Banker's safety check, Need matrix, and request outcomes."""

    def setUp(self) -> None:
        reset_state()

    def test_bankers_lecture_example_safe_and_requests(self) -> None:
        bankers_file = _REPO_ROOT / "workloads" / "bankers.txt"
        out, _ = execute_line(f"bankers {bankers_file}")
        self.assertIsNotNone(out)
        self.assertIn("Need", out)
        self.assertIn("7 4 3", out)
        self.assertIn("SAFE: P1,P3,P4,P0,P2", out)

        # Classic textbook requests on this state:
        # 1) P1 requests (1, 0, 2) -> GRANTED, Available becomes (2, 3, 0)
        r1, _ = execute_line("request 1 1 0 2")
        self.assertEqual(r1, "GRANTED")
        self.assertEqual(get_state().available, [2, 3, 0])

        # 2) P4 requests (3, 3, 0) -> exceeds Available (2, 3, 0)
        r2, _ = execute_line("request 4 3 3 0")
        self.assertEqual(r2, "DENIED (insufficient available)")

        # 3) P0 requests (0, 2, 0) -> leaves Available (2, 1, 0), unsafe state
        r3, _ = execute_line("request 0 0 2 0")
        self.assertEqual(r3, "DENIED (unsafe state)")
        self.assertEqual(get_state().available, [2, 3, 0])

        # 4) P1 requests (2, 0, 0) -> exceeds P1's remaining Need (0, 2, 0)
        r4, _ = execute_line("request P1 2 0 0")
        self.assertEqual(r4, "DENIED (exceeds need)")

    def test_unsafe_state_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            unsafe_file = Path(tmpdir) / "unsafe.txt"
            unsafe_file.write_text(
                "available 0 0 0\n"
                "allocation\n1 0 0\n0 1 0\n"
                "max\n2 0 0\n0 2 0\n",
                encoding="utf-8",
            )
            out, _ = execute_line(f"bankers {unsafe_file}")
            self.assertIsNotNone(out)
            self.assertTrue(out.endswith("UNSAFE"), msg=out)

    def test_bankers_accepts_csv_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_file = Path(tmpdir) / "bankers.csv"
            csv_file.write_text(
                "# comma-separated Banker's state\n"
                "available,3,3,2\n"
                "allocation\n0,1,0\n2,0,0\n3,0,2\n2,1,1\n0,0,2\n"
                "max\n7,5,3\n3,2,2\n9,0,2\n2,2,2\n4,3,3\n",
                encoding="utf-8",
            )
            out, _ = execute_line(f"bankers {csv_file}")
            self.assertIsNotNone(out)
            self.assertIn("SAFE: P1,P3,P4,P0,P2", out)

    def test_error_handling(self) -> None:
        r0, _ = execute_line("request 0 1 0 0")
        self.assertTrue(r0.startswith("ERR STATE:"))

        bankers_file = _REPO_ROOT / "workloads" / "bankers.txt"
        execute_line(f"bankers {bankers_file}")

        for bad in ("request", "request 9 1 0 0", "request 0 1 2", "request 0 -1 0 0", "bankers missing.txt"):
            out, _ = execute_line(bad)
            self.assertIsNotNone(out)
            self.assertTrue(out.startswith("ERR "), msg=f"{bad} -> {out}")


if __name__ == "__main__":
    unittest.main()

