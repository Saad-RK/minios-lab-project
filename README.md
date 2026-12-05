# MiniOS Lab — CS 225 Operating Systems Project

**MiniOS Lab** is a Python 3.10+ operating systems simulator built for CS 225. It provides an interactive shell (`minios>`), a batch script runner, and an optional local Web UI (`--ui`) covering process management, CPU scheduling, synchronization primitives, Banker's algorithm & deadlock detection, contiguous/paged memory & TLB/page replacement, Linux `/proc` probing, and multi-seed benchmarking.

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
python3 -m minios --ui --port 8765
```

- `[command ...]`: Run a single MiniOS command directly and exit (e.g., `python3 -m minios probe` or `python3 -m minios help load`).
- `--script <file>`: Run commands non-interactively from a script file.
- `--seed <N>`: Set a deterministic random seed.
- `--ui` / `--port <PORT>`: Launch the optional local stdlib `http.server` Web UI dashboard (default port: `8765`).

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
| `load` | `load <file>` | Load processes from a workload CSV file (e.g., `workloads/sample.csv`). |
| `ps` | `ps [--tree]` | Display the process table or parent-child `fork` tree. |
| `spawn` | `spawn <name> <arrival> <burst> <priority>` | Spawn a new process into the process table. |
| `fork` | `fork <pid>` | Fork a child process from an existing PID. |
| `kill` | `kill <pid>` | Terminate a process by PID. |
| `log` | `log` | Show the process state-transition log. |
| `reset` | `reset` | Reset simulator state across modules. |
| `sched` | `sched <algo> [quantum] [--preempt] [--aging] [--fairness] [--animate]` | Run CPU scheduling (`fcfs`, `sjf`, `srtf`, `rr`, `priority`, `mlfq`). |
| `sync` | `sync <problem> [threads] [seconds] [--deadlock]` | Run synchronization lab experiments (`race`, `bounded-buffer`, `philosophers`, `readers-writers`). |
| `bankers` | `bankers <file>` | Load Banker's algorithm state and run safety check (`workloads/bankers.txt`). |
| `request` | `request <pid> <r1 r2 ...>` | Simulate a resource request via Banker's algorithm. |
| `detect` | `detect [file]` | Detect deadlocked processes and print the wait-for graph. |
| `mem` | `mem [init <KB>]` | Inspect or initialize contiguous memory state. |
| `malloc` | `malloc <pid> <KB> <first\|best\|worst>` | Allocate a contiguous memory block. |
| `free` | `free <pid>` | Free an allocated memory block and coalesce adjacent holes. |
| `pagesize` | `pagesize [bytes]` | Get or set the virtual memory page size (power of 2). |
| `pagetable` | `pagetable <pid> <f0 f1 ...>` | Define or display a process page table. |
| `translate` | `translate <pid> <logical>` | Translate a logical address to physical (updates TLB). |
| `tlb` | `tlb [reset]` | Inspect 4-entry LRU TLB hit ratio and effective access time (EAT). |
| `pagerep` | `pagerep <fifo\|lru\|opt> <frames> <r0 r1 ...>` | Simulate page replacement and report page faults. |
| `probe` | `probe` | Probe host Linux `/proc` metrics and export `results/probe.csv` & `results/system.txt`. |
| `bench` | `bench [num_seeds]` | Run 50-process scheduling benchmarks (`>= 10` seeds) and export `results/bench.csv`. |
| `ui` | `ui [port]` | Start the optional local Web UI dashboard from inside the shell. |

---

## Team Task Split

| Team Member | Assigned Modules & Deliverables |
| :--- | :--- |
| **Member 1** | M0 (`__main__.py`, `shell.py`, `pcb.py`), M1 (`scheduler.py`), M6 (`bench.py`), `secret.csv` analysis |
| **Member 2** | M2 (`sync_lab.py`), M3 (`banker.py`), Change Request A (`crA`), `tests/` (15+ unit tests), `README.md` |
| **Member 3** | M4 (`memory.py`), M5 (`probe.py`), M6 (`analysis.py`), Change Request B (`crB`), generating `probe.csv`, `system.txt`, and `results/plots/*.png` |

---

## Known Limitations

- `probe` reads Linux `/proc` files (`/proc/stat`, `/proc/<pid>/stat`, `/proc/<pid>/status`) and requires a Linux host environment.
- `sched mlfq` uses fixed 3-level queue quanta (`4`, `8`, FCFS) without periodic priority-boost reset; `sched priority --aging` uses a fixed default aging interval of 5 waiting ticks via the CLI.
- The optional Web UI (`minios/webui.py`) binds locally to `127.0.0.1` for single-user interactive visualization without authentication.
- `minios/analysis.py` is kept as a placeholder stub; offline `pandas`/`matplotlib` chart generation is implemented in root `analysis.py`.
