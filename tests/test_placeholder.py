"""Placeholder smoke tests for MiniOS Lab."""

import unittest

from minios.shell import execute_line


class TestShellSmoke(unittest.TestCase):
    """Basic smoke tests for the MiniOS command dispatcher."""

    def test_help_command(self) -> None:
        output, should_exit = execute_line("help")
        self.assertFalse(should_exit)
        self.assertIsNotNone(output)
        self.assertIn("Available commands:", output)

    def test_unknown_command(self) -> None:
        output, should_exit = execute_line("nonexistent_cmd")
        self.assertFalse(should_exit)
        self.assertIsNotNone(output)
        self.assertTrue(output.startswith("ERR UNKNOWN_CMD:"))

    def test_exit_command(self) -> None:
        output, should_exit = execute_line("exit")
        self.assertTrue(should_exit)
        self.assertIsNotNone(output)


if __name__ == "__main__":
    unittest.main()
