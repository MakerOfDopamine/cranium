"""Constants: kit.add / kit.set on a cell whose value is known (set N on a zero cell, known A to
known B). Both come down to adding a constant d = B - A (mod 256) to one cell.

Outside loops (L = 0) nothing can beat the kit, and no search is needed. The only instructions
that change a cell are '+' (9 x86) and '-' (11 x86), each by one. Adding d with p '+' and m '-'
on the cell needs p - m = d (mod 256), so p >= d or m >= 256 - d, and the cost of those alone
is at least min(9d, 11(256 - d)), whatever else the code does, loops included. The kit emits
exactly that run (Program._flush). Cheaper code would need fewer '+'/'-' executions on the
cell, which cannot be.

Inside loops (L > 0) bytes cost too, and two things can win:
  * the direction: the kit picks '+' when 9d <= 11(256 - d), ignoring L; with L the cheaper
    side is (9 + L)d against (11 + L)(256 - d). Like-for-like: one cell, no scratch.
  * a multiply loop, which is shorter. It needs a zero cell for the loop counter that the kit's
    run does not need, so it is not like-for-like unless the contract gives a zero cell (as
    kit.test does to its bodies: cell+1 and cell+2). loop_family() searches those.
"""
import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from search import Task  # noqa: E402
from search.tasks import ALL, kit_code  # noqa: E402

PLUS, MINUS = 9, 11


def kit_run(d):
    """The kit's run for adding d (mod 256): ('+', d) or ('-', 256 - d)."""
    d %= 256
    return ("+", d) if d * PLUS <= (256 - d) * MINUS else ("-", 256 - d)


def best_run(d, L):
    """The cheapest straight run for adding d inside code with byte weight L."""
    d %= 256
    up, down = (PLUS + L) * d, (MINUS + L) * (256 - d)
    return ("+", d) if up <= down else ("-", 256 - d)


def run_cost(run, L):
    ch, n = run
    return n * ((PLUS if ch == "+" else MINUS) + L)


def direction_table(Ls=(0, 5, 100)):
    """For each L, the values of d where the kit's direction is dearer, and by how much."""
    out = {}
    for L in Ls:
        rows = []
        for d in range(1, 256):
            k, b = kit_run(d), best_run(d, L)
            if run_cost(b, L) < run_cost(k, L):
                rows.append((d, k, b, run_cost(k, L), run_cost(b, L)))
        out[L] = rows
    return out


def _moves(a, b):
    return ">" * (b - a) if b > a else "<" * (a - b)


def _straight(d):
    ch, n = kit_run(d)
    return ch * n


def loop_family(task, targets, counters, max_passes=16, max_step=12):
    """Multiply loops for adding constants to several cells at once:

        counter + a times;  [ - counter, then each target t += b_t, in some order ];
        then each target t += (delta_t - a*b_t) as a straight run

    targets: {cell: delta}; counters: zero cells that may be used (they end zero). The head
    starts at task.h0 and ends at task.hend, with the shortest moves in between. Every candidate
    is checked by the task on all its cases. Returns [(code, ok, costs, bytes)] for the correct ones."""
    out = []
    cells = list(targets)
    for k in counters:
        for a in range(2, max_passes + 1):
            steps = [range(-max_step, max_step + 1)] * len(cells)
            for bs in itertools.product(*steps):
                if not any(bs):
                    continue
                inside = [(c, b) for c, b in zip(cells, bs) if b]
                for order in itertools.permutations(inside):
                    for dec_first in (True, False):
                        code, at = _moves(task.h0, k) + "+" * a, k
                        body = [(k, -1)] + list(order) if dec_first else list(order) + [(k, -1)]
                        code += "["
                        for c, b in body:
                            code += _moves(at, c) + _straight(b)
                            at = c
                        code += _moves(at, k) + "]"
                        at = k
                        rest = [(c, (targets[c] - a * dict(order).get(c, 0)) % 256) for c in cells]
                        best = None
                        for perm in itertools.permutations(rest):
                            tail, p = "", at
                            for c, d in perm:
                                if d:
                                    tail += _moves(p, c) + _straight(d)
                                    p = c
                            tail += _moves(p, task.hend)
                            if best is None or len(tail) < len(best):
                                best = tail
                        code += best
                        ok, costs, nb, why = task.evaluate(code)
                        if ok:
                            out.append((code, costs, nb))
    return out


# ------------------------------------------------------------------------- the counter's carry

def carry_task():
    """The counter's carry body (examples/counter.py, bump: carry): digit -= 10, left += 10.
    It runs as test()'s else-body: the head starts and ends on left+1 (the test's flag), which is
    zero, as is left+2; both must end zero (kit.test's contract), so the body may use them.
    Left is known to be zero there (the test just found it so); the digit may hold anything.
    Layout as in the counter: digit at 1, left at 4, flag 5, spare 6."""
    DIGIT, LEFT, FLAG, SPARE = 1, 4, 5, 6

    def build(p, c):
        p.add(c(DIGIT), -10)
        p.add(c(LEFT), 10)
        p._flush()
        p.right(c(FLAG).off - p.head.off)       # back to the flag, as test() does after the body
    ref, end = kit_code(build, FLAG, [DIGIT])
    return Task("carry", "the counter's carry body: digit -= 10, left += 10 (left 0; flag, spare zero scratch)",
                W=8, allowed=[DIGIT, LEFT, FLAG, SPARE], h0=FLAG, hend=FLAG,
                cases=[{DIGIT: v} for v in ALL],
                expect=lambda c: {DIGIT: c[DIGIT] - 10, LEFT: 10, FLAG: 0, SPARE: 0},
                ref=ref, zero=[LEFT, FLAG, SPARE])
