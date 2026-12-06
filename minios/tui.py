"""Full-screen terminal startup splash, instruction-driven workspace, and TUI (M0-M6)."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Callable

from minios import banker, memory, pcb
from minios.shell import execute_line

_SILVER_GRADIENT = (
    "\033[1;38;5;255m",
    "\033[1;38;5;252m",
    "\033[1;38;5;250m",
    "\033[1;38;5;247m",
    "\033[1;38;5;244m",
)
_SILVER = "\033[38;5;250m"
_BOLD_SILVER = "\033[1;38;5;255m"
_CYAN = "\033[96m"
_BOLD_CYAN = "\033[1;96m"
_GREEN = "\033[92m"
_YELLOW = "\033[93m"
_DIM = "\033[2m"
_RESET = "\033[0m"

_ALT_ENTER = "\033[?1049h"
_ALT_EXIT = "\033[?1049l"
_CLEAR_SCREEN = "\033[2J\033[H"
_HIDE_CURSOR = "\033[?25l"
_SHOW_CURSOR = "\033[?25h"

_LOGO_LINES = (
    "    ▄██▄  ▄██▄   ▄           ▄     ▄▄▄▄▄▄     ▄▄▄▄▄▄     ",
    "    ████▄▄████   ▄  ▄████▄   ▄    ██▀▀▀▀██   ██▀▀▀▀▀     ",
    "    ██ ▀██▀ ██   █  ██  ██   █    ██    ██   ▀█████▄     ",
    "    ██  ▀▀  ██   █  ██  ██   █    ██▄▄▄▄██   ▄▄▄▄▄██     ",
    "    ▀▀      ▀▀   ▀  ▀▀  ▀▀   ▀     ▀▀▀▀▀▀     ▀▀▀▀▀▀     ",
)

_BOOT_MODULES = (
    "Initializing PCB & Process Table (M0)...",
    "Loading Tick-Driven CPU Scheduler (M1)...",
    "Mounting Synchronization Primitives (M2)...",
    "Starting Banker's Deadlock Engine (M3)...",
    "Configuring Paging MMU & LRU TLB (M4)...",
    "Ready: Linux /proc Probe & Benchmark (M5-M6).",
)


def _supports_color() -> bool:
    """Return True when stdout is an interactive TTY supporting ANSI sequences."""
    return sys.stdout.isatty() and os.environ.get("TERM", "") != "dumb"


def render_startup_screen(
    *,
    use_color: bool | None = None,
    progress: float = 1.0,
    status_text: str = "System Ready",
    center: bool = False,
) -> str:
    """Build the crystal rounded MiniOS startup splash screen with team credits."""
    # Lecture concept (Lecture 4, Ch. 3): OS bootstrap splash screen & kernel initialization
    color = _supports_color() if use_color is None else use_color
    c_border = _SILVER if color else ""
    c_credit = _BOLD_SILVER if color else ""
    c_ok = _GREEN if color else ""
    c_dim = _DIM if color else ""
    c_end = _RESET if color else ""

    width = 64
    top = f"{c_border}╭{'─' * width}╮{c_end}"
    bot = f"{c_border}╰{'─' * width}╯{c_end}"
    empty = f"{c_border}│{c_end}{' ' * width}{c_border}│{c_end}"

    def box_line(text: str, style: str = "") -> str:
        pad = max(0, width - len(text))
        return f"{c_border}│{c_end}{style}{text}{c_end}{' ' * pad}{c_border}│{c_end}"

    bar_len = 34
    clamped = max(0.0, min(1.0, progress))
    filled = round(clamped * bar_len)
    pct = int(clamped * 100)
    bar_str = f"[{'█' * filled}{'░' * (bar_len - filled)}] {pct:>3}%"

    lines = [top, empty]
    for idx, art in enumerate(_LOGO_LINES):
        shade = _SILVER_GRADIENT[min(idx, len(_SILVER_GRADIENT) - 1)] if color else ""
        lines.append(box_line(art.center(width), shade))
    lines.extend(
        [
            empty,
            box_line("by Saad, Javeria & Ezzah".center(width), c_credit),
            box_line("CS 225 Operating Systems Simulator".center(width), c_dim),
            empty,
            box_line(bar_str.center(width), c_ok),
            box_line(status_text[:width].center(width), c_dim),
            empty,
            bot,
        ]
    )

    if center:
        term_cols, term_rows = shutil.get_terminal_size((80, 24))
        left_pad = " " * max(0, (term_cols - (width + 2)) // 2)
        top_pad = "\n" * max(0, (term_rows - len(lines)) // 2)
        return top_pad + "\n".join(left_pad + ln for ln in lines)

    return "\n".join(lines)


def show_splash_screen(*, duration: float = 2.2) -> None:
    """Display the animated MiniOS splash screen in the alternate terminal buffer."""
    # Lecture concept (Lecture 4, Ch. 3): Dedicated OS boot splash transition before shell/app start
    if not (_supports_color() and sys.stdin.isatty()):
        return

    steps = len(_BOOT_MODULES)
    step_delay = max(0.05, duration / (steps * 2))
    print(_HIDE_CURSOR, end="", flush=True)
    try:
        for idx, msg in enumerate(_BOOT_MODULES):
            for sub in (0.5, 1.0):
                frac = (idx + sub) / steps
                frame = render_startup_screen(
                    use_color=True,
                    progress=frac,
                    status_text=msg,
                    center=True,
                )
                print(_CLEAR_SCREEN + frame, end="", flush=True)
                time.sleep(step_delay)
        time.sleep(0.3)
    finally:
        print(_CLEAR_SCREEN + _SHOW_CURSOR, end="", flush=True)


def _get_live_status_summary() -> str:
    """Summarize active simulator state for the main application header."""
    procs = pcb.get_process_table()
    banker_state = banker.get_state()
    banker_lbl = f"P={banker_state.num_processes}" if banker_state is not None else "None"
    mem_kb = getattr(memory, "_TOTAL_KB", 0)
    page_sz = getattr(memory, "_PAGE_SIZE", 4096)
    mem_lbl = f"{mem_kb} KB" if mem_kb > 0 else "Uninit"
    return f"Processes: {len(procs)}  |  Banker's: {banker_lbl}  |  RAM: {mem_lbl}  |  Page: {page_sz} B"


def render_app_workspace(*, use_color: bool | None = None, web_url: str | None = None) -> str:
    """Render the main MiniOS instruction-driven application screen."""
    # Lecture concept (Lecture 4, Ch. 3): Instruction-driven OS control panel & shell header
    color = _supports_color() if use_color is None else use_color
    c_border = _SILVER if color else ""
    c_title = _BOLD_SILVER if color else ""
    c_hint = _YELLOW if color else ""
    c_dim = _DIM if color else ""
    c_end = _RESET if color else ""

    width = 70
    top = f"{c_border}╭{'─' * width}╮{c_end}"
    mid = f"{c_border}├{'─' * width}┤{c_end}"
    bot = f"{c_border}╰{'─' * width}╯{c_end}"

    def row(text: str, style: str = "") -> str:
        pad = max(0, width - len(text))
        return f"{c_border}│{c_end}{style}{text}{c_end}{' ' * pad}{c_border}│{c_end}"

    lines = [
        top,
        row("  MiniOS Lab — Main Operating System Workspace".ljust(width), c_title),
        row(f"  {_get_live_status_summary()}".ljust(width), c_dim),
    ]
    if web_url:
        lines.append(row(f"  Web UI Active: {web_url}  (open in browser)".ljust(width), _GREEN if color else ""))
    lines.extend([
        mid,
        row("  [1] Process Manager (M0)       load, spawn, fork, kill, ps, log"),
        row("  [2] CPU Scheduler (M1)         fcfs, sjf, srtf, rr, priority, mlfq"),
        row("  [3] Synchronization Lab (M2)   race, bounded-buf, philosophers, r/w"),
        row("  [4] Banker's & Deadlock (M3)   safety check, request, detect"),
        row("  [5] Memory & Paging (M4)       malloc, free, mem --visual, translate"),
        row("  [6] Linux /proc Probe (M5)     CPU vs I/O kernel validation"),
        row("  [7] Benchmark & Plots (M6)     270-run sweep & analysis.py"),
        mid,
        row("  Instructions: Enter 1-7 (guided wizard), 'g' (guide), 'h' (help),", c_hint),
        row("                'w' (open Web UI), 'c' (clear), 'q' (exit) or command.", c_hint),
        bot,
    ])
    return "\n".join(lines)


def format_guide() -> str:
    """Return an instruction-driven walkthrough covering all MiniOS modules."""
    # Lecture concept (Lecture 4, Ch. 3): Built-in interactive OS command manual
    return "\n".join(
        [
            "=== MiniOS Step-by-Step User Guide ===",
            "",
            "1. Process Management (M0):",
            "   load workloads/sample.csv        Load processes from CSV",
            "   ps                               View process table (add --tree after fork)",
            "   spawn jobA 4 6 2                 Create a new process dynamically",
            "   fork 1                           Fork child process from PID 1",
            "   kill 2 / log / reset             Terminate PID, view transitions, or reset",
            "",
            "2. CPU Scheduling (M1):",
            "   sched fcfs                       Run FCFS (also: sjf, srtf, priority, mlfq)",
            "   sched rr 4 --animate             Run Round Robin (q=4) with live Gantt bar",
            "   sched priority --preempt --aging Compare starvation fix + add --fairness",
            "",
            "3. Synchronization Lab (M2):",
            "   sync race                        Show lost updates vs. mutex lock (1M/thread)",
            "   sync bounded-buffer 4 1.5        Producers/consumers over 5-slot buffer",
            "   sync philosophers 5 1.0          Deadlock-free dining (--deadlock for watchdog)",
            "   sync readers-writers 5 0.8       Writer-priority readers/writers demo",
            "",
            "4. Deadlock & Banker's Algorithm (M3):",
            "   bankers workloads/bankers.txt    Print Need matrix & SAFE/UNSAFE status",
            "   request 1 1 0 2                  Test resource request (GRANTED / DENIED)",
            "   detect                           Run deadlock detection & wait-for graph",
            "",
            "5. Memory & Paging (M4):",
            "   mem init 100                     Initialize 100 KB physical memory",
            "   malloc 1 25 best                 Allocate block (first | best | worst)",
            "   free 1 / mem --visual            Free block & view visual RAM map",
            "   pagesize 4096                    Set page size",
            "   pagetable 1 5 2 7 1              Define page table for PID 1",
            "   translate 1 9000                 Translate logical address -> physical",
            "   tlb                              Inspect 4-entry LRU TLB hit ratio & EAT",
            "   pagerep fifo 3 1 2 3 4 1 2 5 1 2 3 4 5   Page faults (FIFO / LRU / OPT)",
            "",
            "6. Host Kernel Probe (M5) & Benchmark Plots (M6):",
            "   probe                            Run CPU vs I/O procs & read /proc metrics",
            "   bench                            Run 270 seeded simulations -> results/bench.csv",
        ]
    )


def _prompt_with_default(label: str, default: str, input_fn: Callable[[str], str]) -> str:
    """Ask the user for input with a visible default value."""
    raw = input_fn(f"  {label} [{default}]: ").strip()
    return raw if raw else default


def _run_cmd_and_show(cmd: str, output_fn: Callable[[str], None]) -> None:
    """Execute a MiniOS command via shell.execute_line and display output."""
    output_fn(f"\nminios> {cmd}")
    output, _ = execute_line(cmd)
    if output:
        output_fn(output)


def _handle_tui_module(
    choice: str,
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> None:
    """Handle one module submenu inside the interactive terminal application."""
    # Lecture concept (Lecture 4, Ch. 3): Instruction-driven OS terminal control menu
    if choice == "1":
        output_fn("\n[M0 Process Manager]  a) Load sample.csv  b) Spawn  c) Fork PID  d) Kill PID  e) View ps/tree  f) Log  g) Reset")
        sub = input_fn("  Choose [a-g]: ").strip().lower()
        if sub == "a":
            path = _prompt_with_default("CSV path", "workloads/sample.csv", input_fn)
            _run_cmd_and_show(f"load {path}", output_fn)
            _run_cmd_and_show("ps", output_fn)
        elif sub == "b":
            name = _prompt_with_default("Name", "worker", input_fn)
            arr = _prompt_with_default("Arrival", "0", input_fn)
            burst = _prompt_with_default("Burst", "5", input_fn)
            prio = _prompt_with_default("Priority", "2", input_fn)
            _run_cmd_and_show(f"spawn {name} {arr} {burst} {prio}", output_fn)
        elif sub == "c":
            pid = _prompt_with_default("Parent PID", "1", input_fn)
            _run_cmd_and_show(f"fork {pid}", output_fn)
        elif sub == "d":
            pid = _prompt_with_default("PID to kill", "1", input_fn)
            _run_cmd_and_show(f"kill {pid}", output_fn)
        elif sub == "e":
            _run_cmd_and_show("ps", output_fn)
            _run_cmd_and_show("ps --tree", output_fn)
        elif sub == "f":
            _run_cmd_and_show("log", output_fn)
        elif sub == "g":
            _run_cmd_and_show("reset", output_fn)
        return

    if choice == "2":
        output_fn("\n[M1 CPU Scheduler]  Policies: fcfs, sjf, srtf, rr, priority, mlfq")
        algo = _prompt_with_default("Algorithm", "rr", input_fn).lower()
        cmd = f"sched {algo}"
        if algo == "rr":
            q = _prompt_with_default("Quantum", "4", input_fn)
            cmd = f"sched rr {q}"
        anim = _prompt_with_default("Animate Gantt? (y/n)", "y", input_fn).lower()
        if anim.startswith("y"):
            cmd += " --animate"
        fair = _prompt_with_default("Show Jain's fairness? (y/n)", "y", input_fn).lower()
        if fair.startswith("y"):
            cmd += " --fairness"
        detail = _prompt_with_default("Show arrival/burst calculation breakdown? (y/n)", "y", input_fn).lower()
        if detail.startswith("y"):
            cmd += " --detail"
        _run_cmd_and_show(cmd, output_fn)
        return

    if choice == "3":
        output_fn("\n[M2 Sync Lab]  a) Race condition  b) Bounded-buffer  c) Philosophers  d) Readers-Writers  e) Deadlock watchdog")
        sub = input_fn("  Choose [a-e]: ").strip().lower()
        mapping = {
            "a": "sync race",
            "b": "sync bounded-buffer 4 1.0",
            "c": "sync philosophers 5 0.8",
            "d": "sync readers-writers 5 0.6",
            "e": "sync philosophers 5 0.5 --deadlock",
        }
        if sub in mapping:
            _run_cmd_and_show(mapping[sub], output_fn)
        return

    if choice == "4":
        output_fn("\n[M3 Banker's & Deadlock]  a) Load bankers.txt  b) Evaluate request  c) Run detect")
        sub = input_fn("  Choose [a-c]: ").strip().lower()
        if sub == "a":
            path = _prompt_with_default("Banker's file", "workloads/bankers.txt", input_fn)
            _run_cmd_and_show(f"bankers {path}", output_fn)
        elif sub == "b":
            pid = _prompt_with_default("PID", "1", input_fn)
            vec = _prompt_with_default("Resource vector", "1 0 2", input_fn)
            _run_cmd_and_show(f"request {pid} {vec}", output_fn)
        elif sub == "c":
            _run_cmd_and_show("detect", output_fn)
        return

    if choice == "5":
        output_fn("\n[M4 Memory & Paging]  a) Init RAM  b) Malloc  c) Free  d) Visual RAM map  e) Paging setup & translate  f) TLB  g) Page replacement")
        sub = input_fn("  Choose [a-g]: ").strip().lower()
        if sub == "a":
            kb = _prompt_with_default("Memory size (KB)", "100", input_fn)
            _run_cmd_and_show(f"mem init {kb}", output_fn)
        elif sub == "b":
            pid = _prompt_with_default("PID", "1", input_fn)
            kb = _prompt_with_default("Size (KB)", "25", input_fn)
            fit = _prompt_with_default("Strategy (first/best/worst)", "best", input_fn)
            _run_cmd_and_show(f"malloc {pid} {kb} {fit}", output_fn)
        elif sub == "c":
            pid = _prompt_with_default("PID to free", "1", input_fn)
            _run_cmd_and_show(f"free {pid}", output_fn)
        elif sub == "d":
            _run_cmd_and_show("mem --visual", output_fn)
        elif sub == "e":
            psize = _prompt_with_default("Page size (bytes)", "4096", input_fn)
            _run_cmd_and_show(f"pagesize {psize}", output_fn)
            pid = _prompt_with_default("PID", "1", input_fn)
            frames = _prompt_with_default("Frames", "5 2 7 1", input_fn)
            _run_cmd_and_show(f"pagetable {pid} {frames}", output_fn)
            addr = _prompt_with_default("Logical address", "9000", input_fn)
            _run_cmd_and_show(f"translate {pid} {addr}", output_fn)
        elif sub == "f":
            _run_cmd_and_show("tlb", output_fn)
        elif sub == "g":
            algo = _prompt_with_default("Algorithm (fifo/lru/opt)", "fifo", input_fn)
            frames = _prompt_with_default("Frames", "3", input_fn)
            refs = _prompt_with_default("Reference string", "1 2 3 4 1 2 5 1 2 3 4 5", input_fn)
            _run_cmd_and_show(f"pagerep {algo} {frames} {refs}", output_fn)
        return

    if choice == "6":
        output_fn("\n[M5 Linux /proc Probe]  a) 1-Core (taskset -c 0)  b) All-Cores (Stretch)  c) SCHED_BATCH (Stretch)")
        sub = input_fn("  Choose [a-c] [a]: ").strip().lower() or "a"
        if sub == "b":
            _run_cmd_and_show("probe --all-cores", output_fn)
        elif sub == "c":
            _run_cmd_and_show("probe --sched batch", output_fn)
        else:
            _run_cmd_and_show("probe", output_fn)
        return

    if choice == "7":
        seeds = _prompt_with_default("Number of seeds (>=10)", "10", input_fn)
        _run_cmd_and_show(f"bench {seeds}", output_fn)
        plot_ans = _prompt_with_default("Generate matplotlib plots with analysis.py? (y/n)", "n", input_fn).lower()
        if plot_ans.startswith("y") and Path("analysis.py").is_file():
            res = subprocess.run([sys.executable, "analysis.py"], capture_output=True, text=True, check=False)
            output_fn(res.stdout.strip() or res.stderr.strip())


def run_app(
    *,
    show_startup: bool = True,
    use_alt_screen: bool | None = None,
    with_web: bool = False,
    web_port: int = 8765,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> int:
    """Launch the separate full-screen MiniOS app (and optional live Web UI server)."""
    # Lecture concept (Lecture 4, Ch. 3): Full-screen OS application lifecycle (boot -> workspace -> shutdown)
    alt = (_supports_color() and sys.stdin.isatty()) if use_alt_screen is None else use_alt_screen
    web_server = None
    web_url: str | None = None

    if with_web:
        from minios.webui import open_browser_if_gui, start_web_background

        web_server, actual_port = start_web_background(port=web_port)
        web_url = f"http://127.0.0.1:{actual_port}"
        open_browser_if_gui(web_url)

    if alt:
        try:
            import readline  # noqa: F401
        except ImportError:
            pass
        print(_ALT_ENTER + _CLEAR_SCREEN, end="", flush=True)

    try:
        if show_startup:
            if alt:
                show_splash_screen()
            else:
                output_fn(render_startup_screen(use_color=False))

        output_fn(render_app_workspace(use_color=alt, web_url=web_url))

        prompt_str = f"\n{_BOLD_CYAN}minios>{_RESET} " if alt else "\nminios> "
        while True:
            try:
                raw = input_fn(prompt_str)
            except EOFError:
                output_fn("")
                return 0
            except KeyboardInterrupt:
                output_fn("")
                continue

            cmd = raw.strip()
            low = cmd.lower()
            if not cmd:
                continue
            if low in ("q", "quit", "exit"):
                output_fn("Shutting down MiniOS.")
                return 0
            if low in ("g", "guide"):
                output_fn("\n" + format_guide())
                continue
            if low == "h":
                _run_cmd_and_show("help", output_fn)
                continue
            if low in ("w", "web"):
                if web_url is None:
                    from minios.webui import open_browser_if_gui, start_web_background

                    web_server, actual_port = start_web_background(port=web_port)
                    web_url = f"http://127.0.0.1:{actual_port}"
                else:
                    from minios.webui import open_browser_if_gui
                open_browser_if_gui(web_url)
                output_fn(f"Web UI active at {web_url}")
                continue
            if low in ("c", "clear", "m", "menu", "tui"):
                if alt:
                    print(_CLEAR_SCREEN, end="", flush=True)
                output_fn(render_app_workspace(use_color=alt, web_url=web_url))
                continue
            if low in {"1", "2", "3", "4", "5", "6", "7"}:
                _handle_tui_module(low, input_fn, output_fn)
                continue

            from minios.shell import EXEC_LOCK

            with EXEC_LOCK:
                output, should_exit = execute_line(cmd)
            if output:
                output_fn(output)
            if should_exit:
                return 0
    finally:
        if web_server is not None:
            web_server.shutdown()
            web_server.server_close()
        if alt:
            print(_SHOW_CURSOR + _ALT_EXIT, end="", flush=True)


def run_tui(
    *,
    show_startup: bool = True,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> int:
    """Alias for `run_app` keeping backwards compatibility with `--tui`."""
    return run_app(show_startup=show_startup, input_fn=input_fn, output_fn=output_fn)
