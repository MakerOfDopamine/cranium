"""The jobs searched, each with its contract taken from the kit's code (tools/kit/__init__.py).

Window index i is tape address BASE + i. Index 0 and the last index are margins: the head may
pass over them but no code may touch them, so a candidate cannot use a cell the kit's version
does not use. The reference ("ref") is what the kit emits now, rebuilt from the kit on every run
so the search never compares against a stale copy.
"""
import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from kit import Program  # noqa: E402
from search import Hole, Task  # noqa: E402

BASE = 0x17E10
ALL = range(256)
PAIRS = [(a, b) for a in ALL for b in ALL]


def _hole(p, k):
    """Put hole k (a body written later) into the kit's output: the byte chr(k), which the
    search's evaluator reads as 'the body runs here'. Not a kit operation: only for the search."""
    p._flush()
    p._emit(chr(k))


def kit_code(fn, h0, inputs=()):
    """What the kit emits for fn(p, cell) with the head starting on window cell h0. Cells listed
    in inputs are made unknown first (forget emits nothing); every other cell is zero, as the
    kit assumes of RAM. Returns (code, window index where the head ends)."""
    p = Program(head=BASE + h0)
    cell = lambda i: p.cell(BASE + i)    # noqa: E731
    for i in inputs:
        p.forget(cell(i))
    fn(p, cell)
    return p.code().decode("latin-1"), p.head.off - BASE


# ---------------------------------------------------------------------------- clear, drain

def clear():
    ref, end = kit_code(lambda p, c: p.clear(c(1)), 1, [1])
    return Task("clear", "kit.clear on a cell of unknown value", W=3, allowed=[1], h0=1, hend=end,
                cases=[{1: v} for v in ALL], expect=lambda c: {1: 0}, ref=ref, maxlen=8)


def drain(dist):
    """kit.drain(src, dst) with dst `dist` cells right of src (left if negative)."""
    src = 1 if dist > 0 else 1 - dist
    dst = src + dist
    W = max(src, dst) + 2
    ref, end = kit_code(lambda p, c: p.drain(c(src), c(dst)), src, [src, dst])
    return Task(f"drain{dist:+d}", f"kit.drain(src, dst) with dst {dist:+d} cells away; src and dst any value",
                W=W, allowed=[src, dst], h0=src, hend=end,
                cases=[{src: a, dst: b} for a, b in PAIRS],
                expect=lambda c: {src: 0, dst: c[src] + c[dst]}, ref=ref, maxlen=10 if abs(dist) == 1 else 12)


# ---------------------------------------------------------------------------- test, when

TEST_CELL, FLAG, SPARE = 1, 2, 3


def _test_task(name, what, then, orelse, dec=False, then_len=2, else_len=2, maxlen=None):
    """kit.test(cell, then, orelse): the cell is any value; cell+1 and cell+2 are zero and end
    zero; then() starts and ends on the cell, orelse() on cell+1, and either may change the
    tested cell. With dec, the cell is first decremented (the counter's `add(left, -1)` then `test(left)`)."""
    def build(p, c):
        if dec:
            p.add(c(TEST_CELL), -1)
        p.test(c(TEST_CELL), then=(lambda: _hole(p, 1)) if then else None,
               orelse=(lambda: _hole(p, 2)) if orelse else None)
    ref, end = kit_code(build, TEST_CELL, [TEST_CELL])
    val = (lambda c: (c[TEST_CELL] - 1) & 0xFF) if dec else (lambda c: c[TEST_CELL])
    holes = {}
    if then:
        # then() starts on the tested cell (kit.test's docstring); the kit moves on from there
        holes[1] = Hole(TEST_CELL, lambda c: {TEST_CELL: val(c), FLAG: 0, SPARE: 0}, poison=[TEST_CELL], length=then_len)
    if orelse:
        holes[2] = Hole(FLAG, lambda c: {TEST_CELL: 0, FLAG: 0, SPARE: 0}, poison=[TEST_CELL], length=else_len)

    def runs(c):
        k = 1 if val(c) else 2
        return {k} if k in holes else set()
    return Task(name, what, W=5, allowed=[TEST_CELL, FLAG, SPARE], h0=TEST_CELL, hend=end,
                cases=[{TEST_CELL: v} for v in ALL],
                expect=lambda c: {TEST_CELL: val(c), FLAG: 0, SPARE: 0},
                ref=ref, holes=holes, runs=runs, zero=[FLAG, SPARE], balanced=False,
                maxlen=maxlen or len(ref), maxdepth=2, maxrun=3, lo=0, hi=4)


def test_both(n=2):
    return _test_task(f"test_both_b{n}", f"kit.test(cell, then, orelse), bodies of {n} bytes", True, True,
                      then_len=n, else_len=n)


def test_else(n=2):
    return _test_task(f"test_else_b{n}", f"kit.test(cell, orelse=...), body of {n} bytes", False, True, else_len=n)


def test_then(n=2):
    return _test_task(f"test_then_b{n}", f"kit.test(cell, then=...), body of {n} bytes", True, False, then_len=n)


def dec_test(n=2):
    return _test_task(f"dec_test_b{n}", f"add(cell, -1) then kit.test(cell, orelse=...), body of {n} bytes "
                      "(the counter's bump)", False, True, dec=True, else_len=n)


def when(n=2):
    """kit.when(cell): the body runs once if the cell is not zero, starting on the cell with its
    value; the body may leave any value in it; the cell ends zero either way."""
    def build(p, c):
        with p.when(c(1)):
            _hole(p, 1)
    ref, end = kit_code(build, 1, [1])
    cases = [{1: 0, "w": 0}] + [{1: v, "w": w} for v in range(1, 256) for w in ALL]
    # "w" is the value the body leaves; it is not a cell (the Task ignores non-integer keys).
    return Task(f"when_b{n}", f"kit.when(cell), body of {n} bytes that may leave any value in the cell",
                W=3, allowed=[1], h0=1, hend=end, cases=cases, expect=lambda c: {1: 0}, ref=ref,
                holes={1: Hole(1, lambda c: {1: c[1]}, sets=lambda c: {1: c["w"]}, length=n)},
                runs=lambda c: {1} if c[1] else set(), maxlen=8)


def tasks():
    """The tasks run by `python3 tools/search` (in order)."""
    return [clear(), drain(1), drain(-1), drain(2),
            test_both(2), test_else(2), test_then(2), dec_test(2), dec_test(140), when(2)]


# ---------------------------------------------------------------------------- copy

def copy():
    """kit.copy(src, dst, tmp): src and dst any value, tmp zero and ends zero; src keeps its
    value, dst gets src added. Layout src, dst, tmp side by side (as the kit's docstring)."""
    SRC, DST, TMP = 1, 2, 3
    ref, end = kit_code(lambda p, c: p.copy(c(SRC), c(DST), c(TMP)), SRC, [SRC, DST])
    return Task("copy", "kit.copy(src, dst, tmp): src, dst any; tmp zero", W=5, allowed=[SRC, DST, TMP],
                h0=SRC, hend=end, cases=[{SRC: a, DST: b} for a, b in PAIRS],
                expect=lambda c: {SRC: c[SRC], DST: c[SRC] + c[DST], TMP: 0}, ref=ref, zero=[TMP])


def drain_loops(task, plan):
    """Programs made of drain loops, in the order given: plan is [(counter, [targets])]. Every
    sign (count down or up; add or subtract) and every visiting order is tried, with shortest
    moves, ending on task.hend. Yields code."""
    def one(counter, targets, at):
        for csign in "-+":
            for signs in itertools.product("+-", repeat=len(targets)):
                for order in itertools.permutations(range(len(targets)) ):
                    for first in (True, False):
                        steps = [(targets[i], signs[i]) for i in order]
                        steps = [(counter, csign)] + steps if first else steps + [(counter, csign)]
                        code, p = _mv(at, counter) + "[", counter
                        for c, s in steps:
                            code += _mv(p, c) + s
                            p = c
                        yield code + _mv(p, counter) + "]", counter

    def rec(i, at):
        if i == len(plan):
            yield _mv(at, task.hend)
            return
        for code, end in one(plan[i][0], plan[i][1], at):
            for rest in rec(i + 1, end):
                yield code + rest
    yield from rec(0, task.h0)


def _mv(a, b):
    return ">" * (b - a) if b > a else "<" * (a - b)


def copy_family(task):
    """Every two-loop copy: src drained into tmp (and maybe dst), then tmp drained into src (and
    dst if the first did not). Returns [(code, costs, bytes)] for the correct ones."""
    SRC, DST, TMP = 1, 2, 3
    out = []
    for plan in ([(SRC, [DST, TMP]), (TMP, [SRC])], [(SRC, [TMP]), (TMP, [SRC, DST])]):
        for code in drain_loops(task, plan):
            ok, costs, nb, why = task.evaluate(code)
            if ok:
                out.append((code, costs, nb))
    return out


# ---------------------------------------------------------------------------- monus

def monus():
    """kit.monus(a, b, over): a, b any; b+1, b+2 zero and end zero; over 0 here (monus only adds
    to it). a ends 0, b ends max(b - a, 0), over gets max(a - b, 0). Layout a, b, b+1, b+2, over."""
    A, B, OVER = 1, 2, 5
    ref, end = kit_code(lambda p, c: p.monus(c(A), c(B), c(OVER)), A, [A, B, OVER])
    return Task("monus", "kit.monus(a, b, over): a, b any; b+1, b+2 zero; over 0", W=7,
                allowed=[A, B, B + 1, B + 2, OVER], h0=A, hend=end, cases=[{A: a, B: b} for a, b in PAIRS],
                expect=lambda c: {A: 0, B: max(c[B] - c[A], 0), B + 1: 0, B + 2: 0, OVER: max(c[A] - c[B], 0)},
                ref=ref, zero=[B + 1, B + 2, OVER])


# Every correct shape the search found for test() with both bodies (all programs up to 14
# symbols, a hole counting as one), then the hand-made one with the then-body on the tested cell.
TEST_SHAPES = ["[>{1}>+<]>-[+{2}>]", "[>{1}>-<]>+[-{2}>]", ">+<[>-{1}]>[-{2}>]", ">-<[>+{1}]>[+{2}>]"]
HAND_SHAPES = ["[{1}>>+<]>-[+{2}>]"]


def _cancel(code):
    """Drop adjacent '<>' and '><' (the kit never emits them: it moves the head directly)."""
    while "<>" in code or "><" in code:
        code = code.replace("<>", "").replace("><", "")
    return code


def monus_family(task, shapes=TEST_SHAPES + HAND_SHAPES):
    """monus = [ - a; test(b, then: b -= 1, else: over += 1) ] with each test() shape. A body
    goes from where its hole is to its cell and back. Returns [(code, costs, bytes, shape)]."""
    A, B, OVER = 1, 2, 5
    out = []
    for shape in shapes:
        # where each body starts, by test()'s contract: else on b+1; then on b+1, or on b for
        # the hand-made shapes. The shape always ends on b+2.
        then_at = B if shape in HAND_SHAPES else B + 1
        code = ""
        for ch in shape.replace("{1}", "\x01").replace("{2}", "\x02"):
            if ch == "\x01":
                code += _mv(then_at, B) + "-" + _mv(B, then_at)
            elif ch == "\x02":
                code += _mv(B + 1, OVER) + "+" + _mv(OVER, B + 1)
            else:
                code += ch
        full = _cancel("[-" + _mv(A, B) + code + _mv(B + 2, A) + "]")
        ok, costs, nb, why = task.evaluate(full)
        if ok:
            out.append((full, costs, nb, shape))
    return out
