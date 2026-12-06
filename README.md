# MiniOS Lab — CS 225 Operating Systems Project

**MiniOS Lab** is a Python 3.10+ operating systems simulator built for CS 225. Launching `python3 -m minios` interactively opens the **MiniOS Web UI** (with a silver metallic startup splash) alongside the full-screen silver **Terminal App** (`minios>`), while `--tui`, `--web`, `--script`, and `--seed` provide dedicated modes across process management, CPU scheduling, synchronization primitives, Banker's algorithm & deadlock detection, contiguous/paged memory & TLB/page replacement, Linux `/proc` probing, and multi-seed benchmarking.

> **Standard Library Rule:** All simulator modules inside `minios/` use only the Python 3.10+ standard library. Third-party packages (`pandas` and `matplotlib`) are only permitted in `analysis.py` for offline plot generation.

---

## Setup & Running

### Prerequisites
- Python 3.10 or higher
- Linux `/proc` filesystem for `probe` (M5)
- `pandas` and `matplotlib` (only for `analysis.py`)

### Run Interactive Shell
```bash
python3 -m minios
```

### CLI Options
```bash
python3 -m minios --help
python3 -m minios --script workloads/commands.txt
python3 -m minios --seed 42
python3 -m minios probe
python3 -m minios --tui
python3 -m minios --web --port 8765
```

- `[command ...]`: Run a single MiniOS command directly and exit (e.g., `python3 -m minios probe` or `python3 -m minios help load`).
- `--script <file>`: Run commands non-interactively from a script file.
- `--seed <N>`: Set a deterministic random seed.
- `--tui`: Launch the terminal-only instruction-driven interactive app (no web server).
- `--web` / `--port <PORT>`: Launch the standalone Web UI server on `http://127.0.0.1:<PORT>` (default port: `8765`).

### Generate Benchmark Plots (M6)
```bash
python3 -m minios bench
python3 analysis.py
```

### Run Unit Tests
```bash
python3 -m unittest discover -s tests -v
```

---

## CLI Command Reference

| Command | Usage | Description |
| :--- | :--- | :--- |
| `help` | `help [command]` | Show command summary or usage for one command. |
| `exit` | `exit` | Exit the MiniOS shell. |
| `load` | `load <file>` | Load processes from a `.csv` (comma) or `.txt` (whitespace/comma) workload file. |
| `ps` | `ps [--tree]` | Display the process table or parent-child `fork` tree. |
| `spawn` | `spawn <name> <arrival> <burst> <priority>` | Spawn a new process into the process table. |
| `fork` | `fork <pid>` | Fork a child process from an existing PID. |
| `kill` | `kill <pid>` | Terminate a process by PID. |
| `log` | `log` | Show the process state-transition log. |
| `reset` | `reset` | Reset simulator state across modules. |
| `sched` | `sched <algo> [quantum] [--preempt] [--aging] [--fairness] [--animate] [--detail]` | Run CPU scheduling (`fcfs`, `sjf`, `srtf`, `rr`, `priority`, `mlfq`). |
| `sync` | `sync <problem> [threads] [seconds] [--deadlock]` | Run synchronization lab experiments (`race`, `bounded-buffer`, `philosophers`, `readers-writers`). |
| `bankers` | `bankers <file>` | Load Banker's state (`.txt` or `.csv`) and run safety check (`workloads/bankers.txt`). |
| `request` | `request <pid> <r1 r2 ...>` | Simulate a resource request via Banker's algorithm. |
| `detect` | `detect [file]` | Detect deadlocked processes and print the wait-for graph. |
| `mem` | `mem [--visual \| init <KB>]` | Inspect memory map (with optional RAM bar) or initialize contiguous memory state. |
| `malloc` | `malloc <pid> <KB> <first\|best\|worst>` | Allocate a contiguous memory block. |
| `free` | `free <pid>` | Free an allocated memory block and coalesce adjacent holes. |
| `pagesize` | `pagesize [bytes]` | Get or set the virtual memory page size in bytes. |
| `pagetable` | `pagetable <pid> <f0 f1 ...>` | Define or display a process page table. |
| `translate` | `translate <pid> <logical>` | Translate a logical address to physical (updates TLB). |
| `tlb` | `tlb [reset]` | Inspect 4-entry LRU TLB hit ratio and effective access time (EAT). |
| `pagerep` | `pagerep <fifo\|lru\|opt> <frames> <r0 r1 ...>` | Simulate page replacement and report page faults. |
| `probe` | `probe [--all-cores] [--sched <other\|batch\|rr>]` | Probe host Linux `/proc` metrics and export `results/probe.csv` & `results/system.txt`. |
| `bench` | `bench [num_seeds]` | Run 50-process scheduling benchmarks (`>= 10` seeds) and export `results/bench.csv`. |
| `guide` | `guide` | Show step-by-step instructions for every MiniOS module. |
| `tui` | `tui` | Open the instruction-driven interactive terminal menu. |
| `web` | `web [port]` | Open or serve the local stdlib Web UI dashboard. |

---

## Team Task Split

| Team Member | Assigned Modules & Deliverables |
| :--- | :--- |
| **Member 1** | M0 (`__main__.py`, `shell.py`, `pcb.py`), M1 (`scheduler.py`), M6 (`bench.py`), `secret.csv` analysis |
| **Member 2** | M2 (`sync_lab.py`), M3 (`banker.py`), Change Request A (`crA`), `tests/` (15+ unit tests), `README.md` |
| **Member 3** | M4 (`memory.py`), M5 (`probe.py`), M6 (`analysis.py`), Change Request B (`crB`), generating `probe.csv`, `system.txt`, and `results/plots/*.png` |

---

## Known Limitations

- `probe` reads Linux `/proc/<pid>/status` and `/proc/<pid>/stat` and requires a Linux host environment.
- `sched mlfq` uses fixed 3-level queue quanta (`4`, `8`, FCFS) without periodic priority-boost reset; `sched priority --aging` uses a fixed default aging interval of 5 waiting ticks via the CLI.
- The silver startup splash, live `--animate` bar, and alternate-screen workspace live in `minios/tui.py`, and the optional stdlib `http.server` Web UI lives in `minios/webui.py` (binding locally to `127.0.0.1` without authentication), with plain non-TTY fallbacks for `--script` mode.
- Offline `pandas`/`matplotlib` chart generation lives in root `analysis.py` so the `minios/` simulator package stays strictly Python standard-library only.
