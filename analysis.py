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


def plot_littles_law_occupancy(df: pd.DataFrame, out_path: Path) -> None:
    """Plot Little's Law (L = lambda * W) average jobs in system across workloads and policies."""
    # Lecture concept (CLO 3 / Queueing Theory): Little's Law system occupancy visualization
    policies = ["FCFS", "SJF", "SRTF", "PRIORITY", "RR (q=4)"]
    sub = df[df["policy"].isin(policies)].copy()
    sub["L"] = sub["throughput"] * sub["avg_tat"]
    workloads = ["cpu-heavy", "interactive", "mixed"]

    stats = sub.groupby(["workload", "policy"])["L"].mean().reset_index()
    fig, ax = plt.subplots(figsize=(10, 5.0))
    x = list(range(len(workloads)))
    width = 0.15
    offsets = [(i - (len(policies) - 1) / 2) * width for i in range(len(policies))]

    for idx, policy in enumerate(policies):
        vals = [
            float(stats[(stats["workload"] == wl) & (stats["policy"] == policy)]["L"].iloc[0])
            for wl in workloads
        ]
        ax.bar([xi + offsets[idx] for xi in x], vals, width=width, label=policy)

    ax.set_title("Little's Law Check: Average Jobs in System (L = Throughput × Turnaround)")
    ax.set_xlabel("Workload Type")
    ax.set_ylabel("Average Jobs in System L (processes)")
    ax.set_xticks(x)
    ax.set_xticklabels(["CPU-heavy", "Interactive", "Mixed (80/20)"])
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(title="Policy")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_policy_tradeoff_heatmap(df: pd.DataFrame, out_path: Path) -> None:
    """Plot a normalized multi-metric heatmap comparing all policies across workloads."""
    # Lecture concept (CLO 3): Multi-criteria scheduling trade-off comparison (WT, RT, Switches)
    workloads = ["cpu-heavy", "interactive", "mixed"]
    titles = {"cpu-heavy": "CPU-heavy", "interactive": "Interactive", "mixed": "Mixed (80/20)"}
    metrics = ["avg_wt", "avg_rt", "avg_tat", "switches"]
    metric_labels = ["Wait Time", "Response Time", "Turnaround", "Switches"]

    fig, axes = plt.subplots(1, 3, figsize=(14.5, 5.2), sharey=True)
    order = ["FCFS", "SJF", "SRTF", "PRIORITY", "RR (q=1)", "RR (q=2)", "RR (q=4)", "RR (q=8)", "RR (q=16)"]

    for ax, wl in zip(axes, workloads):
        wdf = df[df["workload"] == wl].groupby("policy")[metrics].mean().reindex(order)
        norm = (wdf - wdf.min()) / (wdf.max() - wdf.min()).replace(0, 1)
        im = ax.imshow(norm.values, cmap="YlGnBu_r", aspect="auto", vmin=0.0, vmax=1.0)
        ax.set_title(f"{titles[wl]}\n(Darker Blue = Better / Lower)")
        ax.set_xticks(range(len(metric_labels)))
        ax.set_xticklabels(metric_labels, rotation=25, ha="right", fontsize=8)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels(order, fontsize=8)
        for r_i, pol in enumerate(order):
            for c_i, col in enumerate(metrics):
                val = wdf.loc[pol, col]
                txt = f"{val:.0f}" if col == "switches" else f"{val:.1f}"
                color = "white" if norm.iloc[r_i, c_i] < 0.45 else "#0f172a"
                ax.text(c_i, r_i, txt, ha="center", va="center", fontsize=7.5, color=color)

    fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.75, label="Normalized Cost (0 = Best, 1 = Worst)")
    fig.suptitle("Scheduling Policy Trade-off Matrix Across Workloads (Lower is Better)")
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_probe_validation(probe_csv: Path, out_path: Path) -> None:
    """Plot real Linux kernel /proc probe results: CPU-bound vs I/O-bound across nice values."""
    # Lecture concept (Lecture 3, 4, 7 / M5): Real Linux CFS nice & context-switch behavior
    pdf = pd.read_csv(probe_csv)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.6))

    for grp, marker, label in (("cpu", "o", "CPU-bound"), ("io", "s", "I/O-bound")):
        sub = pdf[pdf["group"] == grp].sort_values("nice")
        ax1.plot(sub["nice"], sub["wall_time_s"], marker=marker, linewidth=2, label=label)

    ax1.set_title("Linux Kernel (1 Core): Nice Value vs. Wall Time")
    ax1.set_xlabel("Nice Value (0 = higher priority, 10 = lower)")
    ax1.set_ylabel("Wall-Clock Completion Time (seconds)")
    ax1.set_xticks([0, 5, 10])
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend()

    labels = [f"{r['group'].upper()}\nnice={int(r['nice'])}" for _, r in pdf.iterrows()]
    x = list(range(len(labels)))
    w = 0.38
    ax2.bar([i - w / 2 for i in x], pdf["voluntary_ctxt_switches"], width=w, label="Voluntary CSW")
    ax2.bar([i + w / 2 for i in x], pdf["nonvoluntary_ctxt_switches"], width=w, label="Non-voluntary CSW")
    ax2.set_title("Linux /proc Context Switches (CPU-bound vs. I/O-bound)")
    ax2.set_xlabel("Child Process Group & Nice Level")
    ax2.set_ylabel("Context Switches (count)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8)
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.legend()

    fig.suptitle("M5 Real Ubuntu Kernel Validation (/proc Metrics)")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def generate_all_plots(
    csv_path: Path,
    plots_dir: Path,
    *,
    probe_csv: Path | None = None,
) -> list[Path]:
    """Generate all M6 (and optional M5) analysis plots from benchmark CSVs."""
    # Lecture concept (CLO 3): Exporting publication-ready benchmark visualizations
    df = load_bench_dataframe(csv_path)
    plots_dir.mkdir(parents=True, exist_ok=True)

    outputs = [
        plots_dir / "avg_wt_by_algo_workload.png",
        plots_dir / "rr_quantum_sweep.png",
        plots_dir / "response_vs_turnaround.png",
        plots_dir / "littles_law_occupancy.png",
        plots_dir / "policy_tradeoff_heatmap.png",
    ]
    plot_avg_wt_with_ci(df, outputs[0])
    plot_rr_quantum_sweep(df, outputs[1])
    plot_response_vs_turnaround(df, outputs[2])
    plot_littles_law_occupancy(df, outputs[3])
    plot_policy_tradeoff_heatmap(df, outputs[4])

    if probe_csv is not None and probe_csv.is_file():
        probe_out = plots_dir / "probe_linux_validation.png"
        plot_probe_validation(probe_csv, probe_out)
        outputs.append(probe_out)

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


def print_littles_law_check(df: pd.DataFrame) -> None:
    """Print Little's Law (L = lambda * W) verification across workloads and policies (Stretch)."""
    # Lecture concept (CLO 3 / Queueing Theory): Little's Law L = throughput * avg_tat
    grouped = (
        df.groupby(["workload", "policy"])
        .agg(lambda_rate=("throughput", "mean"), w_tat=("avg_tat", "mean"))
        .reset_index()
    )
    grouped["L_in_system"] = grouped["lambda_rate"] * grouped["w_tat"]
    sample = grouped[grouped["policy"].isin(["FCFS", "SJF", "SRTF", "RR (q=4)"])]
    print("\n=== Little's Law Check (L = throughput * avg_tat) ===")
    print(sample[["workload", "policy", "lambda_rate", "w_tat", "L_in_system"]].to_string(index=False))


def print_recommendations(df: pd.DataFrame) -> None:
    """Print the lowest-waiting and lowest-response policies per workload for report reference."""
    # Lecture concept (CLO 3): Evidence-based CPU scheduling policy recommendations & trade-offs
    agg = (
        df.groupby(["workload", "policy"])
        .agg(wt=("avg_wt", "mean"), rt=("avg_rt", "mean"), sw=("switches", "mean"))
        .reset_index()
    )
    print("\n=== Recommended Policies by Workload ===")
    for wl in ("cpu-heavy", "interactive", "mixed"):
        sub = agg[agg["workload"] == wl]
        best_wt = sub.sort_values("wt").iloc[0]
        best_rt = sub.sort_values("rt").iloc[0]
        print(
            f"  {wl:<12} Min Waiting: {best_wt['policy']} (WT={best_wt['wt']:.2f}, SW={best_wt['sw']:.1f}) | "
            f"Min Response: {best_rt['policy']} (RT={best_rt['rt']:.2f}, WT={best_rt['wt']:.2f}, SW={best_rt['sw']:.1f})"
        )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python3 analysis.py`."""
    # Lecture concept (CLO 3): Offline benchmark summarization and plot export
    parser = argparse.ArgumentParser(description="Generate M6 plots from results/bench.csv")
    parser.add_argument("--input", type=Path, default=Path("results/bench.csv"))
    parser.add_argument("--plots-dir", type=Path, default=Path("results/plots"))
    parser.add_argument("--summary-only", action="store_true", help="Print stats without regenerating PNGs.")
    args = parser.parse_args(argv)

    df = load_bench_dataframe(args.input)
    print_summary_table(df)
    print_littles_law_check(df)
    print_recommendations(df)
    if not args.summary_only:
        probe_path = Path("results/probe.csv")
        outputs = generate_all_plots(
            args.input,
            args.plots_dir,
            probe_csv=probe_path if probe_path.is_file() else None,
        )
        print("\nGenerated plots:")
        for path in outputs:
            print(f"  - {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
