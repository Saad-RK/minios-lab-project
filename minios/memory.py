"""Memory allocation, paging, 4-entry LRU TLB, and page replacement (M4 Core + Stretch)."""

from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass


@dataclass
class MemoryBlock:
    """Represents a contiguous segment of simulated physical memory in KB."""

    start: int
    size: int
    pid: int | None = None

    @property
    def end(self) -> int:
        return self.start + self.size


_TOTAL_KB: int = 0
_BLOCKS: list[MemoryBlock] = []
_PAGE_SIZE: int = 4096
_PAGE_TABLES: dict[int, list[int]] = {}

TLB_CAPACITY = 4
TLB_TIME_NS = 10
MEMORY_TIME_NS = 100
_TLB: OrderedDict[tuple[int, int], int] = OrderedDict()
_TLB_HITS: int = 0
_TLB_MISSES: int = 0


def reset_state() -> None:
    """Reset contiguous memory map, page size, page tables, and TLB state."""
    global _TOTAL_KB, _PAGE_SIZE, _TLB_HITS, _TLB_MISSES
    _TOTAL_KB = 0
    _BLOCKS.clear()
    _PAGE_SIZE = 4096
    _PAGE_TABLES.clear()
    _TLB.clear()
    _TLB_HITS = 0
    _TLB_MISSES = 0


def _parse_pid(raw: str, *, min_value: int = 0) -> int:
    """Parse a PID token such as '1' or 'P1' into an integer."""
    cleaned = raw.strip().upper()
    if cleaned.startswith("P") and cleaned[1:].isdigit():
        cleaned = cleaned[1:]
    try:
        pid = int(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid PID '{raw}'.") from exc
    if pid < min_value:
        raise ValueError(f"PID must be >= {min_value}, got {pid}.")
    return pid


def _parse_int(raw: str, name: str, *, min_value: int = 0) -> int:
    """Parse an integer argument with a lower bound."""
    try:
        val = int(raw)
    except ValueError as exc:
        raise ValueError(f"'{name}' must be an integer, got '{raw}'.") from exc
    if val < min_value:
        raise ValueError(f"'{name}' must be >= {min_value}, got {val}.")
    return val


def _coalesce_free_blocks() -> None:
    """Merge adjacent free holes in the memory map."""
    if not _BLOCKS:
        return
    merged: list[MemoryBlock] = [_BLOCKS[0]]
    for blk in _BLOCKS[1:]:
        prev = merged[-1]
        if prev.pid is None and blk.pid is None:
            prev.size += blk.size
        else:
            merged.append(blk)
    _BLOCKS[:] = merged


def format_memory_map() -> str:
    """Format the memory block layout and external fragmentation metrics."""
    # Lecture concept (Lecture 12-13, Ch. 8): Contiguous memory map & external fragmentation
    if _TOTAL_KB <= 0 or not _BLOCKS:
        return "ERR STATE: Memory not initialized. Run 'mem init <KB>' first."

    lines = [f"Memory Map (Total: {_TOTAL_KB} KB):"]
    for blk in _BLOCKS:
        owner = "FREE" if blk.pid is None else f"PID {blk.pid}"
        span = f"[{blk.start}..{blk.end})"
        lines.append(f"  {span:<14} {blk.size:>5} KB  {owner}")

    holes = [blk.size for blk in _BLOCKS if blk.pid is None]
    total_holes = sum(holes)
    largest_hole = max(holes, default=0)
    lines.append(
        f"External Fragmentation: {total_holes} KB "
        f"(total holes={total_holes} KB, largest hole={largest_hole} KB)"
    )
    return "\n".join(lines)


def format_visual_memory_bar(width: int = 56) -> str:
    """Render a proportional ASCII bar of contiguous RAM blocks and holes."""
    # Lecture concept (Lecture 12-13, Ch. 8): Visual physical memory map & fragmentation bar
    if _TOTAL_KB <= 0 or not _BLOCKS:
        return "ERR STATE: Memory not initialized. Run 'mem init <KB>' first."

    parts: list[str] = []
    for blk in _BLOCKS:
        cols = max(3, round(blk.size / _TOTAL_KB * width))
        tag = f"FREE:{blk.size}K" if blk.pid is None else f"P{blk.pid}:{blk.size}K"
        fill = "░" if blk.pid is None else "█"
        inner = tag.center(cols, fill) if len(tag) <= cols else tag[:cols]
        parts.append(inner)
    bar = "[" + "|".join(parts) + "]"
    return f"RAM Bar: {bar}\n{format_memory_map()}"


def handle_mem(args: list[str]) -> str:
    """Inspect memory map (`mem [--visual]`) or initialize memory (`mem init <KB>`)."""
    # Lecture concept (Lecture 12-13, Ch. 8): Contiguous physical memory initialization
    global _TOTAL_KB
    if not args:
        return format_memory_map()

    if args == ["--visual"]:
        return format_visual_memory_bar()

    if len(args) == 2 and args[0].lower() == "init":
        try:
            size_kb = _parse_int(args[1], "KB", min_value=1)
        except ValueError as exc:
            return f"ERR ARGS: {exc}"
        _TOTAL_KB = size_kb
        _BLOCKS[:] = [MemoryBlock(start=0, size=size_kb, pid=None)]
        return f"Initialized memory: {size_kb} KB."

    return "ERR ARGS: Usage: mem [--visual | init <KB>]"


def handle_malloc(args: list[str]) -> str:
    """Allocate a contiguous memory block using first-fit, best-fit, or worst-fit."""
    # Lecture concept (Lecture 12-13, Ch. 8): Dynamic storage allocation (First/Best/Worst Fit)
    if _TOTAL_KB <= 0 or not _BLOCKS:
        return "ERR STATE: Memory not initialized. Run 'mem init <KB>' first."

    if len(args) != 3:
        return "ERR ARGS: Usage: malloc <pid> <KB> <first|best|worst>"

    try:
        pid = _parse_pid(args[0], min_value=1)
        size_kb = _parse_int(args[1], "KB", min_value=1)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    strategy = args[2].lower()
    if strategy not in ("first", "best", "worst"):
        return f"ERR ARGS: Unknown fit strategy '{args[2]}'. Choose first, best, or worst."

    candidates = [i for i, blk in enumerate(_BLOCKS) if blk.pid is None and blk.size >= size_kb]
    if not candidates:
        return f"ERR NOMEM: Cannot allocate {size_kb} KB for PID {pid} (no contiguous hole >= {size_kb} KB)."

    if strategy == "first":
        idx = candidates[0]
    elif strategy == "best":
        idx = min(candidates, key=lambda i: (_BLOCKS[i].size, _BLOCKS[i].start))
    else:
        idx = min(candidates, key=lambda i: (-_BLOCKS[i].size, _BLOCKS[i].start))

    hole = _BLOCKS[idx]
    allocated = MemoryBlock(start=hole.start, size=size_kb, pid=pid)
    replacement = [allocated]
    if hole.size > size_kb:
        replacement.append(MemoryBlock(start=hole.start + size_kb, size=hole.size - size_kb, pid=None))
    _BLOCKS[idx : idx + 1] = replacement

    return f"Allocated {size_kb} KB for PID {pid} at [{allocated.start}..{allocated.end}) using {strategy}-fit."


def handle_free(args: list[str]) -> str:
    """Release all memory blocks owned by a PID and coalesce adjacent holes."""
    # Lecture concept (Lecture 12-13, Ch. 8): Deallocation & free-hole coalescing
    if _TOTAL_KB <= 0 or not _BLOCKS:
        return "ERR STATE: Memory not initialized. Run 'mem init <KB>' first."

    if len(args) != 1:
        return "ERR ARGS: Usage: free <pid>"

    try:
        pid = _parse_pid(args[0], min_value=1)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    freed_kb = 0
    for blk in _BLOCKS:
        if blk.pid == pid:
            blk.pid = None
            freed_kb += blk.size

    if freed_kb == 0:
        return f"ERR NOT_FOUND: No memory allocated for PID {pid}."

    _coalesce_free_blocks()
    return f"Freed {freed_kb} KB from PID {pid}."


def handle_pagesize(args: list[str]) -> str:
    """Get or set the virtual memory page size in bytes."""
    global _PAGE_SIZE
    if not args:
        return f"Page size: {_PAGE_SIZE} bytes."
    if len(args) != 1:
        return "ERR ARGS: Usage: pagesize [bytes]"
    try:
        _PAGE_SIZE = _parse_int(args[0], "bytes", min_value=1)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"
    return f"Page size set to {_PAGE_SIZE} bytes."


def handle_pagetable(args: list[str]) -> str:
    """Define or inspect a process page table (`pagetable <pid> <f0 f1 ...>`)."""
    # Lecture concept (Lecture 12-13, Ch. 8): Paging hardware page table mapping pages to frames
    if not args:
        return "ERR ARGS: Usage: pagetable <pid> <f0 f1 ...>"

    try:
        pid = _parse_pid(args[0], min_value=0)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    if len(args) == 1:
        table = _PAGE_TABLES.get(pid)
        if table is None:
            return f"ERR NOT_FOUND: No page table defined for PID {pid}."
        mapping = ", ".join(f"{pg}->{fr}" for pg, fr in enumerate(table))
        return f"Page table for PID {pid} ({len(table)} pages): {mapping}"

    try:
        frames = [_parse_int(tok, "frame", min_value=0) for tok in args[1:]]
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    _PAGE_TABLES[pid] = frames
    # Invalidate cached TLB entries for this PID whenever its page table changes.
    for key in [k for k in _TLB if k[0] == pid]:
        del _TLB[key]
    mapping = ", ".join(f"{pg}->{fr}" for pg, fr in enumerate(frames))
    return f"Set page table for PID {pid} ({len(frames)} pages): {mapping}"


def translate_address(pid: int, logical_addr: int) -> str:
    """Translate a logical address using PID's page table and update the 4-entry LRU TLB."""
    # Lecture concept (Lecture 12-13, Ch. 8): Logical-to-physical translation & 4-entry LRU TLB lookup
    global _TLB_HITS, _TLB_MISSES
    if logical_addr < 0:
        raise ValueError(f"Logical address must be >= 0, got {logical_addr}.")

    table = _PAGE_TABLES.get(pid)
    if table is None:
        raise KeyError(f"No page table defined for PID {pid}.")

    page = logical_addr // _PAGE_SIZE
    offset = logical_addr % _PAGE_SIZE
    if page >= len(table):
        return "INVALID: page beyond page table"

    key = (pid, page)
    if key in _TLB:
        _TLB_HITS += 1
        _TLB.move_to_end(key)
        frame = _TLB[key]
    else:
        _TLB_MISSES += 1
        frame = table[page]
        if len(_TLB) >= TLB_CAPACITY:
            _TLB.popitem(last=False)
        _TLB[key] = frame

    physical = frame * _PAGE_SIZE + offset
    return f"PAGE={page} OFFSET={offset} FRAME={frame} PHYSICAL={physical}"


def handle_translate(args: list[str]) -> str:
    """Translate a logical address to physical via `translate <pid> <logical>`."""
    # Lecture concept (Lecture 12-13, Ch. 8): MMU address translation command handler
    if len(args) != 2:
        return "ERR ARGS: Usage: translate <pid> <logical>"

    try:
        pid = _parse_pid(args[0], min_value=0)
        logical_addr = _parse_int(args[1], "logical", min_value=0)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    try:
        return translate_address(pid, logical_addr)
    except KeyError as exc:
        return f"ERR NOT_FOUND: {exc.args[0]}"
    except ValueError as exc:
        return f"ERR ARGS: {exc}"


def handle_tlb(args: list[str]) -> str:
    """Show 4-entry LRU TLB statistics and Effective Access Time, or reset (`tlb [reset]`)."""
    # Lecture concept (Lecture 12-13, Ch. 8): TLB hit ratio & Effective Access Time (EAT)
    global _TLB_HITS, _TLB_MISSES
    if args == ["reset"]:
        _TLB.clear()
        _TLB_HITS = 0
        _TLB_MISSES = 0
        return "TLB cleared."
    if args:
        return "ERR ARGS: Usage: tlb [reset]"

    total = _TLB_HITS + _TLB_MISSES
    hit_ratio = (_TLB_HITS / total) if total > 0 else 0.0
    # Hit: TLB + Memory = 110 ns; Miss: TLB + PageTable + Memory = 210 ns.
    eat = hit_ratio * (TLB_TIME_NS + MEMORY_TIME_NS) + (1.0 - hit_ratio) * (TLB_TIME_NS + 2 * MEMORY_TIME_NS)
    entries = ", ".join(f"(P{pid},pg={pg})->fr={fr}" for (pid, pg), fr in _TLB.items()) or "(empty)"
    return (
        f"TLB (LRU, cap={TLB_CAPACITY}): hits={_TLB_HITS} misses={_TLB_MISSES} "
        f"hit_ratio={hit_ratio * 100:.2f}% EAT={eat:.2f} ns\n"
        f"Entries (MRU last): {entries}"
    )


def simulate_page_replacement(algo: str, frames: int, refs: list[int]) -> int:
    """Count page faults for FIFO, LRU, or OPT page replacement (Stretch)."""
    # Lecture concept (Lecture 12-13, Ch. 9): Page replacement algorithms (FIFO, LRU, Optimal)
    algo = algo.lower()
    if algo not in ("fifo", "lru", "opt"):
        raise ValueError(f"Unknown page replacement algorithm '{algo}'.")
    if frames < 1:
        raise ValueError("frames must be >= 1.")

    faults = 0
    if algo == "fifo":
        queue: deque[int] = deque()
        resident: set[int] = set()
        for page in refs:
            if page in resident:
                continue
            faults += 1
            if len(queue) == frames:
                resident.remove(queue.popleft())
            queue.append(page)
            resident.add(page)
        return faults

    if algo == "lru":
        cache: OrderedDict[int, None] = OrderedDict()
        for page in refs:
            if page in cache:
                cache.move_to_end(page)
                continue
            faults += 1
            if len(cache) == frames:
                cache.popitem(last=False)
            cache[page] = None
        return faults

    resident_opt: list[int] = []
    for idx, page in enumerate(refs):
        if page in resident_opt:
            continue
        faults += 1
        if len(resident_opt) < frames:
            resident_opt.append(page)
            continue
        # Evict the resident page whose next use is farthest in the future (or never).
        future = refs[idx + 1 :]
        victim = max(
            resident_opt,
            key=lambda pg: future.index(pg) if pg in future else float("inf"),
        )
        resident_opt[resident_opt.index(victim)] = page
    return faults


def handle_pagerep(args: list[str]) -> str:
    """Run page replacement fault count (`pagerep <fifo|lru|opt> <frames> <r0 r1 ...>`)."""
    # Lecture concept (Lecture 12-13, Ch. 9): Page fault comparison & Belady's anomaly demo
    if len(args) < 3:
        return "ERR ARGS: Usage: pagerep <fifo|lru|opt> <frames> <ref_string...>"

    algo = args[0].lower()
    try:
        frames = _parse_int(args[1], "frames", min_value=1)
        refs = [_parse_int(tok, "page", min_value=0) for tok in args[2:]]
        faults = simulate_page_replacement(algo, frames, refs)
    except ValueError as exc:
        return f"ERR ARGS: {exc}"

    return f"PAGEREPLACEMENT algo={algo.upper()} frames={frames} refs={len(refs)} faults={faults}"

