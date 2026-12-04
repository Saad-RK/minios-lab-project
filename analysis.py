"""Offline data analysis and matplotlib visualization for M6 (results/bench.csv -> results/plots/)."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def load_bench_dataframe(csv_path: Path) -> pd.DataFrame:
    """Load results/bench.csv and attach human-readable policy labels."""
    # Lecture concept (CLO 3): Quantitative scheduling analysis using pandas
    if not csv_path.is_file():
        raise FileNotFoundError(f"Benchmark CSV not found: {csv_path}")
    df = pd.read_csv(csv_path)
    df["policy"] = df.apply(
        lambda r: r["algo"].upper() if pd.isna(r["quantum"]) else f"RR (q={int(r['quantum'])})",
        axis=1,
    )
    return df


def plot_avg_wt_with_ci(df: pd.DataFrame, out_path: Path) -> None:
    """Plot mean waiting time per algorithm per workload with 95% confidence intervals."""
    # Lecture concept (CLO 3): Mean waiting time comparison with 95% confidence intervals across seeds
    policies = ["FCFS", "SJF", "SRTF", "PRIORITY", "RR (q=4)"]
    sub = df[df["policy"].isin(policies)]
    workloads = ["cpu-heavy", "interactive", "mixed"]

    stats = sub.groupby(["workload", "policy"])["avg_wt"].agg(["mean", "std", "count"]).reset_index()
    stats["ci95"] = 1.96 * stats["std"].fillna(0.0) / (stats["count"] ** 0.5)

    fig, ax = plt.subplots(figsize=(10, 5.5))
    x = list(range(len(workloads)))
    width = 0.15
    offsets = [(i - (len(policies) - 1) / 2) * width for i in range(len(policies))]

    for idx, policy in enumerate(policies):
        means = []
        cis = []
        for wl in workloads:
            match = stats[(stats["workload"] == wl) & (stats["policy"] == policy)]
            means.append(float(match["mean"].iloc[0]))
            cis.append(float(match["ci95"].iloc[0]))
        positions = [xi + offsets[idx] for xi in x]
        ax.bar(positions, means, width=width, yerr=cis, capsize=3, label=policy)

    ax.set_title("Mean Waiting Time by Algorithm and Workload (95% CI across seeds)")
    ax.set_xlabel("Workload Type")
    ax.set_ylabel("Average Waiting Time (ticks)")
    ax.set_xticks(x)
    ax.set_xticklabels(["CPU-heavy", "Interactive", "Mixed (80/20)"])
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(title="Policy")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_rr_quantum_sweep(df: pd.DataFrame, out_path: Path) -> None:
    """Plot Round Robin quantum vs. mean waiting time and context switches."""
    # Lecture concept (Lecture 7, Ch. 6 / CLO 3): Quantum size trade-off (responsiveness vs overhead)
    rr = df[df["algo"] == "rr"].copy()
    rr["quantum"] = rr["quantum"].astype(int)
    grouped = (
        rr.groupby(["workload", "quantum"])
        .agg(wt_mean=("avg_wt", "mean"), sw_mean=("switches", "mean"))
        .reset_index()
        .sort_values("quantum")
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.8))
    labels = {"cpu-heavy": "CPU-heavy", "interactive": "Interactive", "mixed": "Mixed (80/20)"}

    for wl in ["cpu-heavy", "interactive", "mixed"]:
        sub = grouped[grouped["workload"] == wl]
        ax1.plot(sub["quantum"], sub["wt_mean"], marker="o", label=labels[wl])
        ax2.plot(sub["quantum"], sub["sw_mean"], marker="s", label=labels[wl])

    ax1.set_title("RR Quantum vs. Average Waiting Time")
    ax1.set_xlabel("Time Quantum (ticks)")
    ax1.set_ylabel("Average Waiting Time (ticks)")
    ax1.set_xticks([1, 2, 4, 8, 16])
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend()

    ax2.set_title("RR Quantum vs. Context Switches")
    ax2.set_xlabel("Time Quantum (ticks)")
    ax2.set_ylabel("Context Switches (count)")
    ax2.set_xticks([1, 2, 4, 8, 16])
    ax2.grid(True, linestyle="--", alpha=0.4)
    ax2.legend()

    fig.suptitle("Round Robin Time Quantum Sweep Across Workloads")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_response_vs_turnaround(df: pd.DataFrame, out_path: Path) -> None:
    """Plot mean response time vs. turnaround time trade-off across policies."""
    # Lecture concept (CLO 3): Responsiveness vs. turnaround time trade-off across scheduling policies
    policies = ["FCFS", "SJF", "SRTF", "PRIORITY", "RR (q=1)", "RR (q=4)", "RR (q=16)"]
    sub = df[df["policy"].isin(policies)]
    workloads = ["cpu-heavy", "interactive", "mixed"]
    titles = {"cpu-heavy": "CPU-heavy", "interactive": "Interactive", "mixed": "Mixed (80/20)"}

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.5))
    for ax, wl in zip(axes, workloads):
        wdf = sub[sub["workload"] == wl].groupby("policy")[["avg_rt", "avg_tat"]].mean().reset_index()
        ax.scatter(wdf["avg_rt"], wdf["avg_tat"], s=70)
        for _, row in wdf.iterrows():
            ax.annotate(
                row["policy"],
                (row["avg_rt"], row["avg_tat"]),
                textcoords="offset points",
                xytext=(5, 4),
                fontsize=8,
            )
        ax.set_title(titles[wl])
        ax.set_xlabel("Mean Response Time (ticks)")
        ax.set_ylabel("Mean Turnaround Time (ticks)")
        ax.grid(True, linestyle="--", alpha=0.4)

    fig.suptitle("Response Time vs. Turnaround Time Trade-off per Workload")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def generate_all_plots(csv_path: Path, plots_dir: Path) -> list[Path]:
    """Generate all M6 analysis plots from results/bench.csv."""
    # Lecture concept (CLO 3): Exporting publication-ready benchmark visualizations
    df = load_bench_dataframe(csv_path)
    plots_dir.mkdir(parents=True, exist_ok=True)

    outputs = [
        plots_dir / "avg_wt_by_algo_workload.png",
        plots_dir / "rr_quantum_sweep.png",
        plots_dir / "response_vs_turnaround.png",
    ]
    plot_avg_wt_with_ci(df, outputs[0])
    plot_rr_quantum_sweep(df, outputs[1])
    plot_response_vs_turnaround(df, outputs[2])
    return outputs


def print_summary_table(df: pd.DataFrame) -> None:
    """Print mean + 95% CI summary metrics per workload and policy."""
    # Lecture concept (CLO 3): Evidence-based policy recommendation summary
    summary = (
        df.groupby(["workload", "policy"])
        .agg(
            wt_mean=("avg_wt", "mean"),
            wt_std=("avg_wt", "std"),
            tat_mean=("avg_tat", "mean"),
            rt_mean=("avg_rt", "mean"),
            sw_mean=("switches", "mean"),
            n=("avg_wt", "count"),
        )
        .reset_index()
    )
    summary["wt_ci95"] = 1.96 * summary["wt_std"].fillna(0.0) / (summary["n"] ** 0.5)
    print(summary[["workload", "policy", "wt_mean", "wt_ci95", "tat_mean", "rt_mean", "sw_mean"]].to_string(index=False))


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python3 analysis.py`."""
    parser = argparse.ArgumentParser(description="Generate M6 plots from results/bench.csv")
    parser.add_argument("--input", type=Path, default=Path("results/bench.csv"))
    parser.add_argument("--plots-dir", type=Path, default=Path("results/plots"))
    args = parser.parse_args(argv)

    df = load_bench_dataframe(args.input)
    outputs = generate_all_plots(args.input, args.plots_dir)
    print_summary_table(df)
    print("\nGenerated plots:")
    for path in outputs:
        print(f"  - {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
