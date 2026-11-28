# MiniOS Lab — CS 225 Operating Systems Project

**MiniOS Lab** is a Python 3.10+ operating systems simulator built for CS 225. It provides an interactive shell (`minios>`) and batch script runner covering process management, CPU scheduling, synchronization primitives, Banker's algorithm deadlock avoidance, memory allocation and paging, `/proc` system probing, and benchmarking.

> **Standard Library Rule:** All simulator modules inside `minios/` use only the Python 3.10+ standard library. Third-party packages (`pandas` and `matplotlib`) are only permitted in `minios/analysis.py`.

---

## Setup & Running

### Prerequisites
- Python 3.10 or higher

### Run Interactive Shell
```bash
python3 -m minios
```

### CLI Options
```bash
python3 -m minios --help
python3 -m minios --script workloads/commands.txt
python3 -m minios --seed 42
```

- `--script <file.txt>`: Run commands non-interactively from a script file.
- `--seed <N>`: Set a deterministic random seed.

### Run Unit Tests
```bash
python3 -m unittest discover -s tests
```

---

## CLI Command Reference

| Command | Description |
| :--- | :--- |
| `help` | Show available commands or help for a specific command. |
| `load` | Load processes from a workload CSV file (e.g., `workloads/sample.csv`). |
| `ps` | Display the current process table. |
| `spawn` | Spawn a new process into the process table. |
| `kill` | Terminate a process by PID. |
| `reset` | Reset the simulator state. |
| `exit` | Exit the MiniOS shell. |
| `sched` | Run CPU scheduling simulations. |
| `sync` | Run synchronization lab experiments. |
| `bankers` | Load/inspect Banker's algorithm state and run safety checks (`workloads/bankers.txt`). |
| `request` | Simulate a resource request using Banker's algorithm. |
| `mem` | Inspect or configure memory state. |
| `malloc` | Allocate a memory block. |
| `free` | Free an allocated memory block. |
| `pagesize` | Get or set the virtual memory page size. |
| `pagetable` | Display the page table. |
| `translate` | Translate a virtual address to a physical address. |
| `probe` | Probe host Linux `/proc` metrics. |
| `bench` | Run benchmarks and export results. |

---

## Team Task Split

| Team Member | Assigned Modules & Deliverables |
| :--- | :--- |
| **Member 1** | M0 (`__main__.py`, `shell.py`, `pcb.py`), M1 (`scheduler.py`), M6 (`bench.py`), `secret.csv` analysis |
| **Member 2** | M2 (`sync_lab.py`), M3 (`banker.py`), Change Request A (`crA`), `tests/` (15+ unit tests), `README.md` |
| **Member 3** | M4 (`memory.py`), M5 (`probe.py`), M6 (`analysis.py`), Change Request B (`crB`), generating `probe.csv`, `system.txt`, and `results/plots/*.png` |

---

## Known Limitations

- Placeholder stubs are currently in place for simulator commands (`load`, `ps`, `spawn`, `kill`, `reset`, `sched`, `sync`, `bankers`, `request`, `mem`, `malloc`, `free`, `pagesize`, `pagetable`, `translate`, `probe`, `bench`) and `minios/analysis.py`.
- Additional unit tests and workload scripts will be added as each module is implemented.
