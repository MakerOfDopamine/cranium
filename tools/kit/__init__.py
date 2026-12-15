"""The kit: how Cranium's brainfuck is written.

This is not a compiler. There are no variables, registers, stack or pointers here. You decide
where every cell lives and which way the head walks; the kit emits the brainfuck for it and
keeps three kinds of books so that the result is correct and its cost is visible:

  * where the head is. The kit emits every '<' and '>' itself. Loops always end where they
    began. The head may only move by a data-dependent amount inside a travel primitive
    (stride_walk, scan), which says where it lands.
  * what each cell holds, when that is known while building: a number, or unknown. This is
    used to skip needless clearing, to reach a constant from the value already there, and to
    refuse code that would only be right by luck.
  * which routine each emitted byte belongs to, so the simulator can say what each costs.

Costs are x86 instructions executed by the boot sector (boot/boot.asm); tools/sim counts them.
The rules that follow from that interpreter are in DESIGN.md, "Writing brainfuck for Cranium".

A small example (os/hi.py is the real one):

    p = Program()
    a, b = p.cell(0x17E00, "a"), p.cell(0x17E01, "b")
    p.set(a, 5)                 # RAM starts as zero, so this is just +++++
    with p.loop(a):             # [
        p.add(a, -1)            #   -
        p.add(b, 2)             #   >++
                                # <]   (the kit walks back to a by itself)
    code = p.code()

Things the code relies on (a cell being zero, the head being at an address) are written to a
side file; the simulator checks every one of them while it runs the program.
"""
import functools
import os
import sys
from contextlib import contextmanager

_KIT_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_KIT_DIR))
_STDLIB = os.path.dirname(os.path.abspath(contextmanager.__code__.co_filename))  # Python's own library


def _not_program(path):
    """Frames that are not the kit program's own code: the kit, and Python's library (a `with
    p.loop(...)` block enters through contextlib)."""
    return os.path.dirname(path) == _KIT_DIR or path.startswith(_STDLIB + os.sep)

ABS = "abs"                 # the anchor of cells whose physical address is known
HEAD_START = 0x17E00        # where boot/boot.asm puts the head
RAM_ZERO = (0x17E00, 0x9FC00)   # measured: zero when the interpreter starts (see DESIGN.md)
PROGRAM_MAX = 0x10000 - 1
MEM = 0x100000

# x86 instructions per brainfuck instruction, from boot/boot.asm (see tools/sim/sim.c).
COST = {">": 5, "<": 7, "+": 9, "-": 11, "[": 13, "]": 15, ".": 19, ",": 21}

_MISSING = object()


class KitError(Exception):
    pass


class Cell:
    """One tape cell: an anchor and an offset from it. For anchor ABS the offset is the
    physical address. Other anchors name a place found at run time (where a scan lands)."""
    __slots__ = ("anchor", "off", "name")

    def __init__(self, anchor, off, name=None):
        self.anchor, self.off, self.name = anchor, off, name

    @property
    def key(self):
        return (self.anchor, self.off)

    @property
    def addr(self):
        if self.anchor != ABS:
            raise KitError(f"{self} has no fixed address")
        return self.off

    def __add__(self, n):
        return Cell(self.anchor, self.off + n)

    def __sub__(self, n):
        return Cell(self.anchor, self.off - n)

    def __eq__(self, other):
        return isinstance(other, Cell) and self.key == other.key

    def __hash__(self):
        return hash(self.key)

    def __repr__(self):
        where = f"0x{self.off:X}" if self.anchor == ABS else f"{self.anchor}{self.off:+d}"
        return f"{self.name} ({where})" if self.name else where


class Frame:
    """A named group of cells at fixed offsets from an origin cell.

    cells may be a list of names (offsets 0, 1, 2, ...), a dict name -> offset, or a function
    from an index to an offset: frame[i] or frame[row, col]."""

    def __init__(self, name, origin, cells=None):
        self._name, self._origin = name, origin
        self._index = cells if callable(cells) else None
        if cells is None or callable(cells):
            self._offsets = {}
        elif isinstance(cells, dict):
            self._offsets = dict(cells)
        else:
            self._offsets = {n: i for i, n in enumerate(cells)}

    def __getattr__(self, name):
        if name.startswith("_") or name not in self._offsets:
            raise AttributeError(name)
        c = self._origin + self._offsets[name]
        c.name = f"{self._name}.{name}"
        return c

    def __getitem__(self, i):
        if self._index is None:
            raise KitError(f"frame {self._name} has no index function")
        args = i if isinstance(i, tuple) else (i,)
        c = self._origin + self._index(*args)
        c.name = f"{self._name}[{', '.join(map(str, args))}]"
        return c


class Station:
    """Three cells side by side for port I/O: data, port low byte, port high byte."""

    def __init__(self, data, port, name=None):
        self.data, self.lo, self.hi, self.port = data, data + 1, data + 2, port
        base = name or f"port{port:#x}"
        self.data.name, self.lo.name, self.hi.name = base + ".data", base + ".lo", base + ".hi"


class _Block:
    """An open bracket pair: a loop, or a body that runs at most once."""

    def __init__(self, cell, once):
        self.cell, self.once = cell, once
        self.written = {}     # key -> what was known about it when the body first wrote it
        self.relied = {}      # key -> the value the body's code needs it to have on entry


class Program:
    def __init__(self, head=HEAD_START, zero=(RAM_ZERO,)):
        """head: where the interpreter starts the head. zero: address ranges (start, end) known
        to hold zero when the program starts."""
        self._out = bytearray()
        self._head = Cell(ABS, head)      # where the emitted code leaves the head
        self._dynamic = 0                 # > 0 while the head's position depends on data
        self._zero = tuple(zero)
        self._known = {}                  # key -> number, or None for "unknown"
        self._deps = {}                   # key -> set of (block, key): entry values this one was worked out from
        self._pend = None                 # [cell, delta]: a +/- run not emitted yet
        self._blocks = []
        self._rnames = ["(top level)"]
        self._rcalls = [1]
        self._rstack = [0]
        self._rid = bytearray()           # routine id of each emitted byte (low byte) ...
        self._rid_hi = bytearray()        # ... and high byte
        self._heads = {}                  # program offset -> expected head address
        self._asserts = []                # (program offset, address, value)
        self._srcs, self._src_ids = [], {}  # (file, line, function, kit operation), and their ids
        self._src = []                    # source id of each emitted byte
        self._where_now = None            # while flushing a +/- run: where that run was asked for
        self._names = {}                  # address -> name of a named cell the code reached
        self._walks = 0                   # walk() frames made so far

    # ------------------------------------------------------------------ cells and frames

    def cell(self, addr, name=None):
        return Cell(ABS, addr, name)

    def frame(self, name, at, cells=None):
        return Frame(name, at if isinstance(at, Cell) else Cell(ABS, at), cells)

    def station(self, at, port, name=None):
        data = at if isinstance(at, Cell) else Cell(ABS, at)
        if data.anchor == ABS and (data.addr & 0xFFFF) > 0xFFFD:
            raise KitError(f"a port station at 0x{data.addr:X} would cross a 64 KiB boundary; "
                           "the boot sector reads the port number wrongly there")
        return Station(data, port, name)

    # ------------------------------------------------------------------ what is known

    def _default(self, key):
        if key[0] == ABS:
            for lo, hi in self._zero:
                if lo <= key[1] < hi:
                    return 0
        return None

    def _val(self, key):
        v = self._known.get(key, _MISSING)
        return self._default(key) if v is _MISSING else v

    def known(self, cell):
        """What the cell is known to hold right now (a number or None), without relying on it.
        Use value() if the code you emit next depends on the answer."""
        return self._val(cell.key)

    def _alldeps(self, key):
        d = set(self._deps.get(key, ()))
        for b in self._blocks:
            if key not in b.written:
                d.add((b, key))
        return d

    def _entry_val(self, block, key):
        return block.written[key] if key in block.written else self._val(key)

    def _rely_deps(self, deps):
        for block, key in deps:
            block.relied.setdefault(key, self._entry_val(block, key))

    def value(self, cell):
        """What the cell is known to hold, as something the next emitted code depends on.
        Returns None if it is unknown. A known value is recorded so that loops can check it is
        true on every pass, and so the simulator can check it at run time."""
        v = self._val(cell.key)
        if v is None:
            return None
        self._rely_deps(self._alldeps(cell.key))
        self._flush()
        if cell.anchor == ABS and not self._dynamic:
            self._asserts.append((len(self._out), cell.addr & (MEM - 1), v))
        return v

    def _write(self, cell, val, deps=()):
        key = cell.key
        old = self._val(key)
        for b in self._blocks:
            if key not in b.written:
                b.written[key] = old
        self._known[key] = val
        if val is None or not deps:
            self._deps.pop(key, None)
        else:
            self._deps[key] = set(deps)

    def forget(self, cell):
        """Stop assuming anything about the cell's value."""
        self._flush()
        self._write(cell, None)

    def assume(self, cell, val):
        """Declare that the cell holds val here (no code is emitted). The simulator checks it."""
        self._flush()
        self._write(cell, val & 0xFF)
        if cell.anchor == ABS:
            self._asserts.append((len(self._out), cell.addr & (MEM - 1), val & 0xFF))

    def _require(self, cell, val, why):
        got = self.value(cell)
        if got != val:
            raise KitError(f"{cell} must be known to hold {val} {why}; "
                           f"it is {'unknown' if got is None else got}")

    # ------------------------------------------------------------------ emitting

    def _where(self):
        """Where the code being emitted now was asked for: the outermost kit operation called (set,
        loop, stride_walk...) and the program's own call chain to it, innermost first, as
        ((file, line, function), ...), at most 16 deep."""
        if self._where_now is not None:
            return self._where_now
        f, op = sys._getframe(1), None
        while f is not None and _not_program(os.path.abspath(f.f_code.co_filename)):
            if os.path.dirname(os.path.abspath(f.f_code.co_filename)) == _KIT_DIR and not f.f_code.co_name.startswith("_"):
                op = f.f_code.co_name
            f = f.f_back
        chain = []
        while f is not None and len(chain) < 16:
            path = os.path.abspath(f.f_code.co_filename)
            if _not_program(path):                   # a routine's wrapper, contextlib: not the program
                f = f.f_back
                continue
            if path.startswith(os.path.join(_ROOT, "tools") + os.sep):
                break                                # the build tool that loaded the program
            rel = os.path.relpath(path, _ROOT) if path.startswith(_ROOT + os.sep) else os.path.basename(path)
            chain.append((rel, f.f_lineno, f.f_code.co_name))
            f = f.f_back
        return (op, tuple(chain))

    def _emit(self, ch, n=1):
        where = self._where()
        sid = self._src_ids.get(where)
        if sid is None:
            sid = self._src_ids[where] = len(self._srcs)
            self._srcs.append(where)
        self._src.extend([sid] * n)
        rid = self._rstack[-1]
        record = not self._dynamic and self._head.anchor == ABS
        step = {">": 1, "<": -1}.get(ch, 0)
        for _ in range(n):
            if record:
                self._heads[len(self._out)] = self._head.off & (MEM - 1)
            self._out.append(ord(ch))
            self._rid.append(rid & 0xFF)
            self._rid_hi.append(rid >> 8)
            if step:
                self._head = self._head + step

    def _goto(self, cell):
        if cell.name and cell.anchor == ABS:
            self._names[cell.off & (MEM - 1)] = cell.name
        if cell.anchor != self._head.anchor:
            raise KitError(f"the head is at {self._head}; {cell} is in another frame and can only "
                           "be reached with a travel primitive")
        d = cell.off - self._head.off
        self._emit(">" if d > 0 else "<", abs(d))

    def _flush(self):
        if self._pend is None:
            return
        cell, delta, where = self._pend
        self._pend = None
        d = delta % 256
        if d == 0:
            return
        self._where_now = where   # charge the run to the line that asked for it, not the next one
        try:
            self._goto(cell)
            if d * COST["+"] <= (256 - d) * COST["-"]:
                self._emit("+", d)
            else:
                self._emit("-", 256 - d)
        finally:
            self._where_now = None

    def right(self, n=1):
        """Move the head n cells right (left if negative) for what comes next."""
        self._flush()
        self._goto(self._head + n)

    def left(self, n=1):
        self.right(-n)

    def goto(self, cell):
        """Move the head to the cell for what comes next. Any pending '+'/'-' run is emitted
        first, so the move starts from where that run left the head (right(cell - head) worked
        out beforehand would not)."""
        self._flush()
        self._goto(cell)

    @property
    def head(self):
        return self._head

    # ------------------------------------------------------------------ routines

    def routine(self, fn):
        """Decorator: the brainfuck a function emits is charged to its name in cost reports.
        Routines are not calls: every use emits the code again."""
        name = fn.__name__
        if name in self._rnames:
            rid = self._rnames.index(name)
        else:
            rid = len(self._rnames)
            self._rnames.append(name)
            self._rcalls.append(0)

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            self._flush()
            self._rcalls[rid] += 1
            self._rstack.append(rid)
            try:
                return fn(*args, **kwargs)
            finally:
                self._flush()
                self._rstack.pop()
        return wrapper

    # ------------------------------------------------------------------ straight-line idioms

    def add(self, cell, n):
        """Add the constant n to the cell (n may be negative; cells wrap at 256).
        Cost: 9 per '+', 11 per '-'; the cheaper direction round the wrap is chosen."""
        n %= 256
        if n == 0:
            return
        if self._pend is not None and self._pend[0] != cell:
            self._flush()
        k = self._val(cell.key)
        deps = self._alldeps(cell.key) if k is not None else ()
        self._write(cell, None if k is None else (k + n) % 256, deps)
        if self._pend is None:
            self._pend = [cell, n, self._where()]
        else:
            self._pend[1] += n

    def sub(self, cell, n):
        self.add(cell, -n)

    def clear(self, cell):
        """Make the cell zero. Known value: reached with '+'/'-' (nothing if already zero).
        Unknown: [-], which costs 42 per unit of the value."""
        k = self.value(cell)
        if k is not None:
            self.add(cell, -k)
            self._deps.pop(cell.key, None)
            return
        self._flush()
        self._goto(cell)
        self._emit("[")
        self._emit("-")
        self._emit("]")
        self._write(cell, 0)

    def set(self, cell, n):
        """Make the cell hold n: a '+'/'-' run from its known value, or clear it first."""
        n &= 0xFF
        k = self.value(cell)
        if k is None:
            self.clear(cell)
            k = 0
        self.add(cell, n - k)
        if self._val(cell.key) == n:
            self._deps.pop(cell.key, None)     # the value was relied on, so the result is certain

    # ------------------------------------------------------------------ loops and conditions

    def _open(self, cell, once):
        self._flush()
        self._goto(cell)
        self._emit("[")
        block = _Block(cell, once)
        self._blocks.append(block)
        return block

    def _close(self, block):
        self._flush()
        self._goto(block.cell)
        if not block.once:
            self._check_loop(block)
        self._emit("]")
        self._blocks.pop()
        for key, before in block.written.items():
            if self._val(key) != before:
                self._known[key] = None
        for key in list(self._deps):
            self._deps[key] = {d for d in self._deps[key] if d[0] is not block}
            if not self._deps[key]:
                del self._deps[key]
        # the loop cell is zero now, on every path
        self._known[block.cell.key] = 0
        self._deps.pop(block.cell.key, None)
        for b in self._blocks:
            b.written.setdefault(block.cell.key, None)

    def _check_loop(self, block):
        """The body was emitted believing some cells held certain values on entry. That must
        still be true at the end of the body, or the second pass runs wrong code."""
        changed = True
        while changed:                      # end values worked out from entry values rely on those too
            changed = False
            for key in list(block.relied):
                for b, k in self._alldeps(key):
                    if b is block and k not in block.relied:
                        block.relied[k] = self._entry_val(block, k)
                        changed = True
        for key, want in block.relied.items():
            got = self._val(key)
            if got != want:
                c = Cell(*key)
                raise KitError(
                    f"the loop on {block.cell} was written assuming {c} holds {want} at the start of "
                    f"each pass, but at the end of the body it is {'unknown' if got is None else got}. "
                    f"Call forget() on it before the loop, or restore it inside the body.")

    @contextmanager
    def loop(self, cell):
        """with p.loop(cell): ...   emits [ body ] on the cell. The kit returns the head to the
        cell at the end of the body. Each pass costs 26 plus 5 per byte of the body (the
        backward bracket scan), on top of the body itself."""
        if self.value(cell) == 0:
            raise KitError(f"loop on {cell}, which is known to be zero: the body would never run")
        block = self._open(cell, once=False)
        yield
        self._close(block)

    @contextmanager
    def when(self, cell):
        """with p.when(cell): ...   runs the body once if the cell is not zero, and leaves the
        cell zero either way (the test uses the cell up). Skipping costs 5 per byte of body."""
        if self.value(cell) == 0:
            raise KitError(f"when() on {cell}, which is known to be zero: the body would never run")
        block = self._open(cell, once=True)
        yield
        self.clear(cell)
        self._close(block)

    def _snapshot(self):
        return dict(self._known), {k: set(v) for k, v in self._deps.items()}

    def _restore(self, snap):
        self._known, self._deps = dict(snap[0]), {k: set(v) for k, v in snap[1].items()}

    def _join(self, a, b):
        """Keep what is known on both of two paths."""
        known = {}
        for key in set(a[0]) | set(b[0]):
            va = a[0][key] if key in a[0] else self._default(key)
            vb = b[0][key] if key in b[0] else self._default(key)
            known[key] = va if va == vb else None
        deps = {}
        for key in set(a[1]) | set(b[1]):
            if known.get(key) is not None:
                deps[key] = set(a[1].get(key, ())) | set(b[1].get(key, ()))
        self._known, self._deps = known, deps

    def test(self, cell, then=None, orelse=None):
        """Run then() if the cell is not zero, orelse() if it is, without changing the cell.
        Cost is about 100 whatever the cell holds; a test that copies the cell costs about 100
        per unit of its value. Price: the two cells right of it (cell+1, cell+2) must be zero, and both
        bodies must leave them zero. then() starts with the head on the cell, orelse() on cell+1;
        the kit moves the head on from wherever a body leaves it."""
        flag, spare = cell + 1, cell + 2
        k = self.value(cell)
        if k is not None:                   # decided while building: emit only the live branch
            body = then if k else orelse
            if body:
                body()
            return
        self._require(flag, 0, "for test() (the cell right of the tested one)")
        self._require(spare, 0, "for test() (two cells right of the tested one)")
        self._flush()
        self._goto(cell)
        before = self._snapshot()
        # cell != 0:  [ then  >> + < ]      marks spare, ends on flag, which is 0
        # (found by tools/search: the same bytes as setting flag first, and 2 x86 cheaper when
        # the cell is zero, because the else path then undoes a '-' with a '+'. The then-body
        # starts on the cell, so a body that works on the cell moves nothing.)
        self._emit("[")
        if then:
            then()
        self._require(flag, 0, "at the end of test()'s then-body")
        self._require(spare, 0, "at the end of test()'s then-body")
        self._flush()
        self._goto(spare)
        self._emit("+")
        self._write(spare, 1)
        self._goto(flag)
        self._emit("]")
        self._write(spare, 0)               # the '-' below takes it back to 0 on this path
        after_then = self._snapshot()
        # Now the head is on flag (cell was not zero; spare is 1) or on cell (it was zero).
        self._restore(before)
        self._known[cell.key] = 0
        self._dynamic += 1
        self._emit(">")                     # ... on spare (1), or on flag (0)
        self._emit("-")                     # ... which makes it 0, or 255
        self._emit("[")
        self._dynamic -= 1
        self._head = flag
        self._emit("+")
        self._write(flag, 0)
        if orelse:
            orelse()
        self._require(flag, 0, "at the end of test()'s else-body")
        self._require(spare, 0, "at the end of test()'s else-body")
        self._flush()
        self._goto(spare)
        self._emit("]")                     # both paths end here, on spare
        self._join(after_then, self._snapshot())

    def switch(self, cell, flag, cases, default=None):
        """Run cases[v]() if the cell holds v, else default(). Uses the cell up (it ends zero).
        flag is any cell known to be zero; it ends zero. The bodies must leave both alone.
        Cost grows with the value (it is counted down), not with the number of cases, plus
        5 per byte of every body that is skipped."""
        self._require(flag, 0, "to be switch()'s flag")
        self.add(flag, 1)
        values = sorted(v & 0xFF for v in cases)
        if len(set(values)) != len(values):
            raise KitError("switch() cases must be different values")
        bodies = {v & 0xFF: f for v, f in cases.items()}

        def level(i, prev):
            if i == len(values):
                if default:
                    default()
                self.add(flag, -1)
                return
            self.add(cell, prev - values[i])
            with self.when(cell):
                level(i + 1, values[i])
            with self.when(flag):
                bodies[values[i]]()

        if self.known(cell) is not None:
            self.forget(cell)               # keep the general shape; a known value is a caller's mistake
        level(0, 0)

    # ------------------------------------------------------------------ moving values

    def drain(self, src, into):
        """Empty src into other cells: each gets src times its factor added. into is a cell, or
        a list of cells or (cell, factor) pairs. This is the cheapest way to move a value, and
        it costs, per unit of the value, 56 plus 22 per cell of distance: do not move values far."""
        if isinstance(into, Cell):
            into = [into]
        pairs = [(d, 1) if isinstance(d, Cell) else d for d in into]
        for d, _ in pairs:
            if d == src:
                raise KitError("drain() into the cell being drained")
        k = self.value(src)
        if k is not None:                   # known while building: no loop needed
            for d, f in pairs:
                self.add(d, f * k)
            self.add(src, -k)
            self._deps.pop(src.key, None)
            return
        with self.loop(src):
            self.add(src, -1)
            for d, f in pairs:
                self.add(d, f)

    def copy(self, src, dst, tmp):
        """Add src to dst, keeping src. tmp must be zero and ends zero. Costs two drains."""
        self._require(tmp, 0, "to be copy()'s scratch cell")
        self.drain(src, [dst, tmp])
        self.drain(tmp, src)

    def monus(self, a, b, over):
        """Subtract a from b without going below zero; what could not be subtracted is added to
        over. a ends zero. So afterwards: over != 0 exactly when a was greater than b, and
        b != 0 exactly when b was greater. Needs b+1 and b+2 zero (see test()).
        Cost: about 340 per unit of a, so compare small numbers, or avoid comparing (switch)."""
        if self.known(b) is not None:
            self.forget(b)                  # the loop changes b; its code must not assume a value
        with self.loop(a):
            self.add(a, -1)
            self.test(b, then=lambda: self.add(b, -1), orelse=lambda: self.add(over, 1))

    # ------------------------------------------------------------------ travel

    def stride_walk(self, stride, until, lands_at):
        """Walk the head in steps of `stride` cells (negative: leftwards) until it is on a cell
        holding `until`; the kit then takes the head to be at `lands_at`. The cell under the
        head now is tested first. Every tested cell is left as it was, and cells that ignore
        writes (the gap below the screen) are fine. This is how the head crosses distances too
        long to spell out. Cost: about 10 per cell crossed (5 to step over it, 5 for the bracket
        scan over that '>'), plus about 30 per unit of `until` per stride, so use a long stride."""
        self._flush()
        if self._head.anchor == ABS and lands_at.anchor == ABS:
            d = lands_at.addr - self._head.addr
            if d % stride or d // stride < 0:
                raise KitError(f"a walk of stride {stride} from {self._head} can never land on {lands_at}")
        until &= 0xFF
        down = until * COST["-"] + until * COST["+"] <= (256 - until) * (COST["-"] + COST["+"])
        there, back = ("-", "+") if down else ("+", "-")
        n = until if down else 256 - until
        ch = ">" if stride > 0 else "<"
        self._dynamic += 1
        self._emit(there, n)
        self._emit("[")
        self._emit(back, n)
        self._emit(ch, abs(stride))
        self._emit(there, n)
        self._emit("]")
        self._emit(back, n)
        self._dynamic -= 1
        self._land(lands_at, until)

    def _land(self, lands_at, val):
        """The head has moved by a data-dependent amount and is now on lands_at, which holds val.
        If that is a place found at run time (not a fixed address) in another frame than the
        head was in, it has just been found again and may be somewhere else than last time: all
        that was known about cells of that frame is dropped."""
        if lands_at.anchor != ABS and lands_at.anchor != self._head.anchor:
            for key in list(self._known):
                if key[0] == lands_at.anchor:
                    self._write(Cell(*key), None)
        self._head = Cell(lands_at.anchor, lands_at.off)
        self._write(lands_at, val)        # a write, so a loop around this knows it is set here

    def scan(self, stride, lands_at):
        """Move the head in steps of `stride` while the cell under it is not zero: [>] with a
        longer step. The kit then takes the head to be at `lands_at`, which is known to be zero.
        Cost per step: 26 plus 10 per cell of stride."""
        self._flush()
        self._dynamic += 1
        self._emit("[")
        self._emit(">" if stride > 0 else "<", abs(stride))
        self._emit("]")
        self._dynamic -= 1
        self._land(lands_at, 0)

    @contextmanager
    def walk(self, stride, lands_at, writes=()):
        """with p.walk(stride, lands_at) as at: ...   a loop that moves: [ body, then stride
        cells on ]. Each pass works on the cells around `at`, the cell the pass started on, and
        the next pass starts `stride` cells further. It runs until it starts a pass on a zero
        cell; the kit then takes the head to be at `lands_at` (checked by the simulator if that
        is a fixed address). Nothing is known about the cells round `at` at the start of a pass,
        and the body cannot reach cells outside that frame. `writes`: cells, or (start, end)
        address ranges, that the walk may have changed; what was known about them is dropped.
        Cost per pass: the body, the stride's moves, and 26 plus 5 per byte for the ']'."""
        self._flush()
        if not stride:
            raise KitError("walk() needs a stride")
        self._walks += 1
        at = Cell(f"walk{self._walks}", 0, "walk")
        self._dynamic += 1
        self._emit("[")
        block = _Block(at, once=True)       # writes inside are recorded, not checked: every
        self._blocks.append(block)          # pass starts knowing nothing about its frame
        self._head = at
        self._write(at, None)
        try:
            yield at
            self._flush()
            self._goto(at + stride)
        finally:
            self._blocks.pop()
        for key in list(self._deps):
            self._deps[key] = {d for d in self._deps[key] if d[0] is not block}
            if not self._deps[key]:
                del self._deps[key]
        self._emit("]")
        self._dynamic -= 1
        for key in list(self._known):
            if key[0] == at.anchor:
                del self._known[key]
                self._deps.pop(key, None)
        for w in writes:
            if isinstance(w, Cell):
                self._write(w, None)
            else:
                lo, hi = w
                for key in [k for k in self._known if k[0] == ABS and lo <= k[1] < hi]:
                    self._write(Cell(*key), None)
                if any(lo < b and a < hi for a, b in self._zero):
                    raise KitError("walk(writes=...) overlaps memory the kit takes to start as zero; "
                                   "it cannot forget a whole range of that")
        self._head = Cell(lands_at.anchor, lands_at.off)
        self._write(lands_at, 0)

    def raw(self, code, lands_at=None, writes=()):
        """Emit brainfuck as given. You say where the head ends up (default: where it was) and
        which cells it may have changed. For idioms the kit does not have yet."""
        self._flush()
        if any(ch not in "+-<>[].," for ch in code):
            raise KitError("raw() takes the eight brainfuck instructions only")
        self._dynamic += 1
        for ch in code:
            self._emit(ch)
        self._dynamic -= 1
        if lands_at:                        # otherwise: where the '<' and '>' in the code add up to
            self._head = Cell(lands_at.anchor, lands_at.off)
        for c in writes:
            self._write(c, None)

    # ------------------------------------------------------------------ ports

    def build_station(self, st):
        """Write the port number into a station's two port cells (once; then it stands)."""
        self.set(st.lo, st.port & 0xFF)
        self.set(st.hi, st.port >> 8)

    def _check_station(self, st):
        self._require(st.lo, st.port & 0xFF, f"(low byte of port {st.port:#x})")
        self._require(st.hi, st.port >> 8, f"(high byte of port {st.port:#x})")

    def out(self, st):
        """Write the station's data cell to its port ('.'). Cost 19."""
        self._check_station(st)
        self._flush()
        self._goto(st.data)
        self._emit(".")

    def inp(self, st):
        """Read the station's port into its data cell (','). Cost 21."""
        self._check_station(st)
        self._flush()
        self._goto(st.data)
        self._emit(",")
        self._write(st.data, None)

    # ------------------------------------------------------------------ results

    def code(self):
        """The finished program: bare brainfuck, as it goes on the disk."""
        self._flush()
        if self._blocks:
            raise KitError("code() called inside an open loop")
        if len(self._out) > PROGRAM_MAX:
            raise KitError(f"the program is {len(self._out)} bytes; the limit is {PROGRAM_MAX}")
        return bytes(self._out)

    def routines(self):
        """[(name, bytes of code, times inlined)] by routine id."""
        self._flush()
        sizes = [0] * len(self._rnames)
        for lo, hi in zip(self._rid, self._rid_hi):
            sizes[lo | hi << 8] += 1
        return list(zip(self._rnames, sizes, self._rcalls))

    def _spans(self):
        spans, start = [], 0
        ids = [lo | hi << 8 for lo, hi in zip(self._rid, self._rid_hi)]
        for i in range(1, len(ids) + 1):
            if i == len(ids) or ids[i] != ids[start]:
                spans.append((start, i, ids[start]))
                start = i
        return spans

    def sim_meta(self):
        """The side file in the simulator's format (see tools/sim/sim.c)."""
        self._flush()
        lines = [f"R {s} {e} {r}" for s, e, r in self._spans()]
        lines += [f"H {o} {a}" for o, a in sorted(self._heads.items())]
        lines += [f"V {o} {a} {v}" for o, a, v in self._asserts]
        return "\n".join(lines) + "\n"

    def listing(self):
        """The side file as JSON-ready data (build/<name>.lst.json)."""
        self._flush()
        heads = []                  # runs: [first offset, count, first address, step per offset]
        for o, a in sorted(self._heads.items()):
            if heads:
                r = heads[-1]
                step = a - (r[2] + r[3] * (r[1] - 1))
                if o == r[0] + r[1] and ((r[1] == 1 and step in (-1, 0, 1)) or (r[1] > 1 and step == r[3])):
                    r[3] = step
                    r[1] += 1
                    continue
            heads.append([o, 1, a, 0])
        return {
            "head_start": HEAD_START,
            "routines": [{"name": n, "bytes": b, "inlined": c} for n, b, c in self.routines()],
            "spans": [list(s) for s in self._spans()],
            "heads": heads,
            "asserts": [list(a) for a in self._asserts],
            # Where each byte came from: "sources" lists {"op": kit operation, "at": [[file, line,
            # function], ...] innermost first}; "src" is runs of [first offset, count, index].
            "sources": [{"op": op, "at": [list(c) for c in chain]} for op, chain in self._srcs],
            "src": self._src_runs(),
            # Named cells the code reached: [address, name].
            "cells": [[a, n] for a, n in sorted(self._names.items())],
        }

    def _src_runs(self):
        runs = []
        for o, s in enumerate(self._src):
            if runs and runs[-1][2] == s and runs[-1][0] + runs[-1][1] == o:
                runs[-1][1] += 1
            else:
                runs.append([o, 1, s])
        return runs
