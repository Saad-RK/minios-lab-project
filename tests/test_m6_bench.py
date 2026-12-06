"""Unit tests for M6 benchmark runner and analysis plot generation."""

from __future__ import annotations

import csv
import importlib.util
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from minios.bench import generate_workload, handle_bench, run_benchmark

_REPO_ROOT = Path(__file__).resolve().parents[1]


class TestM6BenchAndAnalysis(unittest.TestCase):
    """Tests covering workload generation, CSV output, determinism, and plots."""

    def test_workload_profiles_and_determinism(self) -> None:
        cpu_a = generate_workload("cpu-heavy", seed=7)
        cpu_b = generate_workload("cpu-heavy", seed=7)
        self.assertEqual(len(cpu_a), 50)
        self.assertEqual([p.burst for p in cpu_a], [p.burst for p in cpu_b])
        self.assertTrue(all(p.burst >= 20 for p in cpu_a))

        interactive = generate_workload("interactive", seed=7)
        self.assertEqual(len(interactive), 50)
        self.assertTrue(all(p.burst <= 5 for p in interactive))

        mixed = generate_workload("mixed", seed=7)
        self.assertEqual(len(mixed), 50)
        short = sum(1 for p in mixed if p.burst <= 5)
        long_ = sum(1 for p in mixed if p.burst >= 20)
        self.assertEqual(short, 40)
        self.assertEqual(long_, 10)

    def test_benchmark_csv_and_analysis_plots(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir)
            rows, csv_path = run_benchmark(seeds=tuple(range(1, 11)), results_dir=out_dir)
            # 3 workloads x 10 seeds x (4 non-RR + 5 RR quanta) = 270 rows
            self.assertEqual(len(rows), 270)
            self.assertTrue(csv_path.is_file())

            with csv_path.open("r", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(
                    reader.fieldnames,
                    [
                        "workload",
                        "seed",
                        "algo",
                        "quantum",
                        "avg_wt",
                        "avg_tat",
                        "avg_rt",
                        "cpu_util",
                        "throughput",
                        "switches",
                    ],
                )
                self.assertEqual(len(list(reader)), 270)

            analysis_path = _REPO_ROOT / "analysis.py"
            if analysis_path.is_file():
                spec = importlib.util.spec_from_file_location("m6_analysis", analysis_path)
                assert spec and spec.loader
                analysis_mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(analysis_mod)

                plots_dir = out_dir / "plots"
                plots = analysis_mod.generate_all_plots(csv_path, plots_dir)
                self.assertEqual(len(plots), 5)
                for plot_path in plots:
                    self.assertTrue(plot_path.is_file(), msg=f"Missing plot {plot_path}")
                    self.assertGreater(plot_path.stat().st_size, 1000)

                df = analysis_mod.load_bench_dataframe(csv_path)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    analysis_mod.print_littles_law_check(df)
                    analysis_mod.print_recommendations(df)
                summary_txt = buf.getvalue()
                self.assertIn("Little's Law Check", summary_txt)
                self.assertIn("Recommended Policies by Workload", summary_txt)

    def test_handle_bench_arg_validation(self) -> None:
        self.assertTrue(handle_bench(["5"]).startswith("ERR ARGS:"))
        self.assertTrue(handle_bench(["abc"]).startswith("ERR ARGS:"))
        self.assertTrue(handle_bench(["10", "extra"]).startswith("ERR ARGS:"))


if __name__ == "__main__":
    unittest.main()

