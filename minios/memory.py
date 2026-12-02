"""Memory allocation (First/Best/Worst Fit) and virtual paging translation (M4)."""

from __future__ import annotations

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


def reset_state() -> None:
    """Reset contiguous memory map, page size, and all page tables."""
    global _TOTAL_KB, _PAGE_SIZE
    _TOTAL_KB = 0
    _BLOCKS.clear()
    _PAGE_SIZE = 4096
    _PAGE_TABLES.clear()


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


def handle_mem(args: list[str]) -> str:
    """Inspect memory map or initialize memory with `mem init <KB>`."""
    # Lecture concept (Lecture 12-13, Ch. 8): Contiguous physical memory initialization
    global _TOTAL_KB
    if not args:
        return format_memory_map()

    if len(args) == 2 and args[0].lower() == "init":
        try:
            size_kb = _parse_int(args[1], "KB", min_value=1)
        except ValueError as exc:
            return f"ERR ARGS: {exc}"
        _TOTAL_KB = size_kb
        _BLOCKS[:] = [MemoryBlock(start=0, size=size_kb, pid=None)]
        return f"Initialized memory: {size_kb} KB."

    return "ERR ARGS: Usage: mem [init <KB>]"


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
    mapping = ", ".join(f"{pg}->{fr}" for pg, fr in enumerate(frames))
    return f"Set page table for PID {pid} ({len(frames)} pages): {mapping}"


def translate_address(pid: int, logical_addr: int) -> str:
    """Translate a logical address using PID's page table and current page size."""
    # Lecture concept (Lecture 12-13, Ch. 8): Logical-to-physical address translation (page, offset, frame)
    if logical_addr < 0:
        raise ValueError(f"Logical address must be >= 0, got {logical_addr}.")

    table = _PAGE_TABLES.get(pid)
    if table is None:
        raise KeyError(f"No page table defined for PID {pid}.")

    page = logical_addr // _PAGE_SIZE
    offset = logical_addr % _PAGE_SIZE
    if page >= len(table):
        return "INVALID: page beyond page table"

    frame = table[page]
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

