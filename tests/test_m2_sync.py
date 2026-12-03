"""Unit tests for M2 synchronization lab (real threads, locks, semaphores)."""

from __future__ import annotations

import unittest

from minios.shell import execute_line
from minios.sync_lab import (
    BUFFER_CAPACITY,
    run_bounded_buffer,
    run_philosophers,
    run_race,
)


class TestM2SyncLab(unittest.TestCase):
    """Verify M2 multithreaded synchronization demos."""

    def test_race_unlocked_vs_locked(self) -> None:
        res = run_race(threads=2, live=False)
        self.assertEqual(res.expected_total, 2_000_000)
        self.assertEqual(res.locked_total, 2_000_000)
        self.assertLess(res.unlocked_total, res.expected_total)
        self.assertEqual(res.lost_updates, res.expected_total - res.unlocked_total)

    def test_bounded_buffer_invariants(self) -> None:
        res = run_bounded_buffer(threads=4, seconds=0.4, live=False)
        self.assertGreater(res.produced, 0)
        self.assertGreater(res.consumed, 0)
        self.assertLessEqual(res.max_observed_size, BUFFER_CAPACITY)
        self.assertGreaterEqual(res.min_observed_size, 0)
        self.assertEqual(res.produced - res.consumed, res.remaining_in_buffer)

    def test_philosophers_deadlock_free_all_eat(self) -> None:
        res = run_philosophers(count=5, seconds=0.4, live=False)
        self.assertEqual(len(res.eat_counts), 5)
        self.assertTrue(all(c >= 1 for c in res.eat_counts), msg=f"eat_counts={res.eat_counts}")

    def test_sync_shell_dispatch_and_errors(self) -> None:
        for bad in ("sync", "sync bogus", "sync race 1", "sync bounded-buffer 1 1", "sync philosophers 1"):
            out, should_exit = execute_line(bad)
            self.assertFalse(should_exit)
            self.assertIsNotNone(out)
            self.assertTrue(out.startswith("ERR ARGS:"), msg=f"{bad} -> {out}")


if __name__ == "__main__":
    unittest.main()

