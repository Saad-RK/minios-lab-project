"""Unit tests for M4 contiguous memory allocation and paging translation."""

from __future__ import annotations

import unittest

from minios.memory import reset_state
from minios.shell import execute_line


class TestM4MemoryAndPaging(unittest.TestCase):
    """Tests covering first/best/worst fit, coalescing, and paging self-checks."""

    def setUp(self) -> None:
        reset_state()

    def test_paging_manual_self_check(self) -> None:
        execute_line("pagesize 4096")
        execute_line("pagetable 1 5 2 7 1")

        out_valid, _ = execute_line("translate 1 9000")
        self.assertEqual(out_valid, "PAGE=2 OFFSET=808 FRAME=7 PHYSICAL=29480")

        out_invalid, _ = execute_line("translate 1 16400")
        self.assertEqual(out_invalid, "INVALID: page beyond page table")

    def test_contiguous_first_best_worst_and_coalesce(self) -> None:
        self.assertEqual(execute_line("mem init 100")[0], "Initialized memory: 100 KB.")
        execute_line("malloc 1 20 first")
        execute_line("malloc 2 30 first")
        execute_line("malloc 3 15 first")
        execute_line("malloc 4 25 first")
        # Layout: [0..20) P1, [20..50) P2, [50..65) P3, [65..90) P4, [90..100) FREE(10)
        execute_line("free 2")
        # Holes now: [20..50)=30 KB and [90..100)=10 KB -> total=40 KB, largest=30 KB

        mem_out, _ = execute_line("mem")
        self.assertIn("total holes=40 KB, largest hole=30 KB", mem_out)

        # Best-fit 8 KB should pick the 10 KB hole at [90..98)
        best_out, _ = execute_line("malloc 5 8 best")
        self.assertIn("[90..98)", best_out)

        # Free 1 and 3 -> [0..50) merges into a single 50 KB hole with P2 already free
        execute_line("free 1")
        execute_line("free 3")
        mem_after, _ = execute_line("mem")
        self.assertIn("[0..65)", mem_after)

        # Worst-fit 10 KB picks the 65 KB hole at [0..10)
        worst_out, _ = execute_line("malloc 6 10 worst")
        self.assertIn("[0..10)", worst_out)

    def test_memory_error_handling(self) -> None:
        for bad in (
            "mem",
            "malloc 1 10 first",
            "free 1",
            "translate 1 0",
        ):
            out, _ = execute_line(bad)
            self.assertTrue(out.startswith("ERR "), msg=f"{bad} -> {out}")

        execute_line("mem init 50")
        self.assertTrue(execute_line("malloc 1 60 first")[0].startswith("ERR NOMEM:"))
        self.assertTrue(execute_line("malloc 1 10 bogus")[0].startswith("ERR ARGS:"))
        self.assertTrue(execute_line("free 99")[0].startswith("ERR NOT_FOUND:"))


if __name__ == "__main__":
    unittest.main()
