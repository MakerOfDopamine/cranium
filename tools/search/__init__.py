"""Search for cheaper brainfuck for the kit's small building blocks.

    python3 tools/search                  run every task, print the tables, write build/search_results.json
    python3 tools/search drain test_else  only these tasks
    python3 tools/search --list           the tasks and their contracts

Cost is x86 instructions executed by the boot sector, counted with the same tables as
tools/sim (tests/test_search.py checks the two agree). Each task states its contract the way
the kit's own code defines it (tools/search/tasks.py): which cells it may use, which are zero
on entry, what every cell holds at the end and where the head ends. Correctness is checked
on every input: all 256 values of one input cell, all 65,536 pairs of two.

A search ranks candidates by

    objective = own x86 cost (mean over the cases) + L x program bytes

L = 0 is code run once, outside any loop. Inside a loop every byte is scanned again by the
loop's ']' on each pass (about 5 x86 per byte per pass), so code that runs on every pass of
one loop has L = 5. Code that runs on one pass in ten (the counter's carry) is scanned about
ten times per run, forwards when skipped and backwards by the enclosing loop: L = 100.

Two lists per L: the best in total (may be dearer on some inputs: a "mixed" comparison), and
the best that is never dearer than the kit on any input (a "cheaper" comparison).

The C part (fastbf.c) is built into build/search_fastbf.so on first use.
"""
import ctypes
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
SRC = os.path.join(HERE, "fastbf.c")
LIB = os.path.join(ROOT, "build", "search_fastbf.so")

HALT_X86 = 21            # the final 0x00 under the instruction pointer (tools/sim/sim.c, C_HALT)
LS = (0, 5, 100)         # the L values reported (see above)
MAXH = 4
FAIL = {1: "unbalanced brackets", 2: "wrong result", 3: "over the step cap", 4: "touched a cell it may not",
        5: "a body ran wrongly", 6: "head ends in the wrong place", 7: "head left the window"}


def _lib():
    if not os.path.isfile(LIB) or os.path.getmtime(LIB) < os.path.getmtime(SRC):
        os.makedirs(os.path.dirname(LIB), exist_ok=True)
        tmp = f"{LIB}.{os.getpid()}.tmp"     # then rename: a running search keeps the old file mapped
        subprocess.run(["cc", "-O2", "-Wall", "-shared", "-fPIC", "-o", tmp, SRC], check=True)
        os.replace(tmp, LIB)
    lib = ctypes.CDLL(LIB)
    P, i32, i64 = ctypes.c_void_p, ctypes.c_int32, ctypes.c_int64
    lib.fb_eval.restype = ctypes.c_int
    lib.fb_eval.argtypes = [P, ctypes.c_char_p, ctypes.c_int, P, P]
    lib.fb_search.restype = i64
    # every argument typed: an untyped Python int is passed as a 32-bit int, which garbles int64_t
    lib.fb_search.argtypes = [P, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, P, ctypes.c_int, ctypes.c_int, P, i64,
                              i32, ctypes.c_char_p, ctypes.c_int, P]
    return lib


_LIB = None


def lib():
    global _LIB
    if _LIB is None:
        _LIB = _lib()
    return _LIB


class _Task(ctypes.Structure):
    _fields_ = [("W", ctypes.c_int32), ("h0", ctypes.c_int32), ("hend", ctypes.c_int32),
                ("ncases", ctypes.c_int32), ("nholes", ctypes.c_int32), ("cap", ctypes.c_int64),
                ("allowed", ctypes.c_void_p), ("care", ctypes.c_void_p), ("init", ctypes.c_void_p),
                ("final", ctypes.c_void_p), ("must", ctypes.c_void_p),
                ("hole_len", ctypes.c_int32 * MAXH), ("hole_head", ctypes.c_int32 * MAXH),
                ("hole_care", ctypes.c_void_p), ("hole_pre", ctypes.c_void_p), ("hole_setm", ctypes.c_void_p),
                ("hole_set", ctypes.c_void_p), ("hole_poison", ctypes.c_void_p)]


def _buf(b):
    return ctypes.create_string_buffer(bytes(b), max(1, len(b)))


class Hole:
    """A body the caller writes later (hole k is byte k in the code, k = 1..4).

    head: the cell (window index) the head is on when the body starts and ends.
    pre(case) -> {cell: value}: what the body is promised on entry.
    sets(case) -> {cell: value}: what the body leaves in those cells (for the code after it).
    poison: cells the body may change; the code after it may not test or change them, and they
    are not checked at the end.
    length: how many bytes the body stands for (a skipped body is scanned over)."""

    def __init__(self, head, pre, sets=None, poison=(), length=2):
        self.head, self.pre, self.sets, self.poison, self.length = head, pre, sets, tuple(poison), length


class Task:
    """A job, with its contract, for the evaluator and the search.

    W: window size (cells 0..W-1). allowed: cells the code may test or change. h0, hend: where
    the head starts and ends. cases: list of {cell: value} (cells not named start at zero).
    expect(case) -> {cell: value} for every cell checked at the end (default: every allowed cell).
    runs(case) -> set of hole numbers that must run on this case. ref: the kit's own code
    (hole k as chr(k)). zero: cells the contract says are zero on entry (for the report)."""

    def __init__(self, name, what, W, allowed, h0, hend, cases, expect, ref, holes=None, runs=None,
                 zero=(), note="", alphabet="><+-[]", balanced=True, maxlen=10, maxdepth=2, maxrun=12,
                 lo=None, hi=None, cap_factor=4, Ls=LS):
        self.name, self.what, self.W, self.allowed = name, what, W, sorted(allowed)
        self.h0, self.hend, self.ref, self.zero, self.note = h0, hend, ref, tuple(zero), note
        self.holes = dict(holes or {})
        self.runs = runs or (lambda case: set())
        self.alphabet, self.balanced, self.maxlen, self.maxdepth, self.maxrun = alphabet, balanced, maxlen, maxdepth, maxrun
        self.lo = min(self.allowed) if lo is None else lo
        self.hi = max(self.allowed) if hi is None else hi
        self.cap_factor, self.Ls = cap_factor, tuple(Ls)
        # Cases that tend to tell programs apart go first, so a wrong candidate fails fast.
        probe = (0, 1, 255, 2, 128, 3, 254, 10)
        def key(i):
            vals = list(cases[i].values())
            return (0 if all(v in probe for v in vals) else 1, i)
        self.order = sorted(range(len(cases)), key=key)
        self.cases = [cases[i] for i in self.order]
        self.expect = expect
        self._cap = None
        self._pack()

    def _pack(self):
        W, n, holes = self.W, len(self.cases), self.holes
        allowed = bytearray(W)
        for i in self.allowed:
            allowed[i] = 1
        init, final, must = bytearray(W * n), bytearray(W * n), bytearray(n)
        care = bytearray(W)
        for c, case in enumerate(self.cases):
            for i, v in case.items():
                if isinstance(i, int):          # other keys carry data for the contract only
                    init[c * W + i] = v & 0xFF
            exp = self.expect(case)
            for i, v in exp.items():
                care[i] = 1
                final[c * W + i] = v & 0xFF
            for k in self.runs(case):
                must[c] |= 1 << (k - 1)
        nh = len(holes)
        hcare, hpre = bytearray(MAXH * W), bytearray(MAXH * n * W)
        hsetm, hset, hpois = bytearray(MAXH * W), bytearray(MAXH * n * W), bytearray(MAXH * W)
        t = _Task()
        for k, h in holes.items():
            j = k - 1
            t.hole_len[j], t.hole_head[j] = h.length, h.head
            for i in h.poison:
                hpois[j * W + i] = 1
            for c, case in enumerate(self.cases):
                if k not in self.runs(case):
                    continue
                for i, v in h.pre(case).items():
                    hcare[j * W + i] = 1
                    hpre[(j * n + c) * W + i] = v & 0xFF
                for i, v in (h.sets(case) if h.sets else {}).items():
                    hsetm[j * W + i] = 1
                    hset[(j * n + c) * W + i] = v & 0xFF
        self._bufs = [_buf(x) for x in (allowed, care, init, final, must, hcare, hpre, hsetm, hset, hpois)]
        addr = [ctypes.cast(b, ctypes.c_void_p) for b in self._bufs]
        t.W, t.h0, t.hend, t.ncases, t.nholes = W, self.h0, self.hend, n, nh
        (t.allowed, t.care, t.init, t.final, t.must, t.hole_care, t.hole_pre, t.hole_setm,
         t.hole_set, t.hole_poison) = [a.value for a in addr]
        t.cap = 1 << 60
        self._t = t

    def set_cap(self, cap):
        self._t.cap = cap

    # ------------------------------------------------------------------ evaluation

    def evaluate(self, code):
        """Run code on every case. Returns (ok, per-case costs in the order the cases were given,
        bytes, why) where costs exclude the final halt; why is None or the failure."""
        code = code.encode("latin-1") if isinstance(code, str) else bytes(code)
        n = len(self.cases)
        costs = (ctypes.c_int64 * n)()
        nb = ctypes.c_int32()
        r = lib().fb_eval(ctypes.byref(self._t), code, len(code), costs, ctypes.byref(nb))
        if r:
            c = r // 16 - 1
            case = self.cases[c] if c >= 0 else None
            return False, None, None, f"{FAIL[r % 16]}" + (f" (case {case})" if case is not None else "")
        out = [0] * n
        for pos, i in enumerate(self.order):
            out[i] = costs[pos]
        return True, out, nb.value, None

    def ref_costs(self):
        ok, costs, nbytes, why = self.evaluate(self.ref)
        if not ok:
            raise AssertionError(f"task {self.name}: the kit's own code breaks the contract: {why}")
        return costs, nbytes

    # ------------------------------------------------------------------ search

    def search(self, K=8, maxlen=None, Ls=None):
        """Enumerate every program up to maxlen. Returns a dict with the kit's numbers, and per L
        the best in total and the best never dearer than the kit."""
        maxlen = maxlen or self.maxlen
        Ls = tuple(Ls or self.Ls)
        ref, refbytes = self.ref_costs()
        ref_ordered = [ref[i] for i in self.order]
        # A step cap stops endless loops. It drops any candidate that costs more than cap_factor
        # times the kit's dearest case on one case; such a one could only win on the total by
        # being much cheaper elsewhere. The report says so.
        cap = self.cap_factor * max(ref) + 1000
        self.set_cap(cap)
        alpha = self.alphabet + "".join(chr(k) for k in sorted(self.holes))
        n = len(self.cases)
        refarr = (ctypes.c_int64 * n)(*ref_ordered)
        Larr = (ctypes.c_int64 * len(Ls))(*Ls)
        out = ctypes.create_string_buffer(1 << 20)
        correct = ctypes.c_int64()
        all_holes = sum(1 << (k - 1) for k in self.holes)
        tried = lib().fb_search(ctypes.byref(self._t), alpha.encode("latin-1"), maxlen, self.maxdepth, self.maxrun,
                                int(self.balanced), self.lo, self.hi, Larr, len(Ls), K, refarr, refbytes,
                                all_holes, out, len(out), ctypes.byref(correct))
        self.set_cap(1 << 60)
        lists = {(kind, L): [] for kind in ("total", "never_dearer") for L in Ls}
        for line in out.value.decode().splitlines():
            kind, li, obj, total, nbytes, hexcode = line.split()
            code = bytes.fromhex(hexcode).decode("latin-1")
            lists[("total" if kind == "0" else "never_dearer", Ls[int(li)])].append(code)
        result = {"task": self.name, "what": self.what, "tried": tried, "correct": correct.value,
                  "maxlen": maxlen, "cap": cap, "Ls": Ls, "n_cases": n,
                  "kit": self.describe(self.ref, ref, refbytes, ref, refbytes, Ls)}
        # Sanity: the kit's own code is correct and never dearer than itself, so a search that
        # covers it must list it (or something at least as good) among the never-dearer ones.
        if len(self.ref) <= maxlen:
            best0 = lists[("never_dearer", Ls[0])]
            if not best0:
                raise AssertionError(f"task {self.name}: the search missed the kit's own code {show(self.ref)!r}")
        for (kind, L), codes in lists.items():
            rows = []
            for code in codes:
                ok, costs, nbytes, why = self.evaluate(code)
                assert ok, why
                rows.append(self.describe(code, costs, nbytes, ref, refbytes, Ls))
            result.setdefault(kind, {})[L] = rows
        return result

    def describe(self, code, costs, nbytes, ref, refbytes, Ls):
        n = len(costs)
        d = {"code": show(code), "bytes": nbytes, "mean": sum(costs) / n, "min": min(costs), "max": max(costs),
             "total": sum(costs)}
        for L in Ls:
            deltas = [(c + L * nbytes) - (r + L * refbytes) for c, r in zip(costs, ref)]
            d[f"L{L}"] = {"objective": sum(costs) / n + L * nbytes,
                          "cheaper": sum(x < 0 for x in deltas), "dearer": sum(x > 0 for x in deltas),
                          "worst": max(deltas)}
        return d


def show(code):
    """Code with holes written as {1}..{4}."""
    return "".join(f"{{{ord(ch)}}}" if 1 <= ord(ch) <= MAXH else ch for ch in code)


def fill(code, bodies):
    """Replace hole k with bodies[k] (brainfuck text)."""
    return "".join(bodies.get(ord(ch), "") if 1 <= ord(ch) <= MAXH else ch for ch in code)


def sim_costs(task, code, base, case_indices=None):
    """The same costs measured by the real simulator (tools/sim), for checking this evaluator.
    code must have no holes (fill them first). The simulator's head starts at 0x17E00, so the
    code is run after enough '>' to reach the task's starting cell, whose cost is taken off.
    Returns, per case, (x86 without the moves and the halt, result dict)."""
    sys_path = os.path.join(TOOLS)
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    from sim import Sim
    start = 0x17E00
    pre = base + task.h0 - start
    given = [None] * len(task.cases)
    for pos, i in enumerate(task.order):
        given[i] = task.cases[pos]
    idx = range(len(given)) if case_indices is None else case_indices
    jobs = [{base + k: v for k, v in given[i].items() if isinstance(k, int)} for i in idx]
    s = Sim((">" * pre + code).encode("latin-1"), peek=[(base, task.W)])
    return [(r["x86"] - 5 * pre - HALT_X86, r) for r in s.run_many(jobs)]
