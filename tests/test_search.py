"""The search tool (tools/search): its evaluator must cost code exactly as the simulator does,
its contracts must be the kit's, and its search must find what is there."""
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import search  # noqa: E402
from search import Hole, Task, constants, fill, sim_costs, tasks, walk  # noqa: E402
from search.tasks import BASE  # noqa: E402
from sim import Sim  # noqa: E402

# Every winner quoted in tools/search/specs and in the report: (task, code). Holes as chr(k).
WINNERS = [
    (tasks.clear, "[+]"),
    (tasks.clear, "[+[+]]"),
    (lambda: tasks.drain(1), "[>+<-]"),
    (lambda: tasks.when(2), "[\x01[+]]"),
    (tasks.copy, "[+>>+<<]>>[+<<+>+>]"),
    (constants.carry_task, "++[-<<<<----->>>+++++>]"),
    # the test() shapes the search found, with then() on the tested cell as the kit now has it
    (lambda: tasks.test_both(2), "[\x01>>+<]>-[+\x02>]"),
    (lambda: tasks.test_else(2), "[>>+<]>-[+\x02>]"),
    (lambda: tasks.test_then(2), "[\x01>>+<]>-[+>]"),
    (lambda: tasks.dec_test(2), "-[>>+<]>-[+\x02>]"),
    (lambda: tasks.dec_test(140), "-[>>+<]>-[+\x02>]"),
    (tasks.monus, "[->[->>+<]>-[+>>+<]<<<]"),
    (lambda: Task("add140", "add 140", W=3, allowed=[1], h0=1, hend=1, cases=[{1: v} for v in range(256)],
                  expect=lambda c: {1: c[1] + 140}, ref="+" * 140), "-" * 116),
]


def free_task(W=8, h0=3):
    """Any code may run here: every cell allowed, nothing checked but that it stops."""
    return Task("free", "random programs", W=W, allowed=range(W), h0=h0, hend=-1,
                cases=[{}], expect=lambda c: {}, ref="")


def random_program(rng, n):
    out, depth = [], 0
    for _ in range(n):
        ch = rng.choice("><+-+-[]")
        if ch == "]" and not depth:
            ch = "+"
        depth += {"[": 1, "]": -1}.get(ch, 0)
        out.append(ch)
    return "".join(out) + "]" * depth


class EvaluatorAgreesWithSimulator(unittest.TestCase):
    def check(self, task, code, cases=None):
        ok, costs, _, why = task.evaluate(code)
        self.assertTrue(ok, f"{search.show(code)}: {why}")
        idx = range(len(costs)) if cases is None else cases
        got = sim_costs(task, code, BASE, idx)
        for i, (x86, r) in zip(idx, got):
            self.assertEqual(r["stop"], "halt")
            self.assertEqual(x86, costs[i], f"{search.show(code)} case {i}")

    def test_kit_references(self):
        for t in [tasks.clear(), tasks.drain(1), tasks.drain(-1), tasks.drain(2), tasks.copy(), constants.carry_task()]:
            with self.subTest(t.name):
                step = max(1, len(t.cases) // 512)
                self.check(t, t.ref, range(0, len(t.cases), step))

    def test_winners(self):
        for make, code in WINNERS:
            t = make()
            with self.subTest(t.name, code=search.show(code)):
                if t.holes:
                    self.check_holes(t, code)
                else:
                    self.check(t, code)       # every case, in the real simulator

    def check_holes(self, t, code):
        """A hole costs nothing to run and 5 per byte to scan. Fill each with a real body of the
        same length that changes nothing ('+-' on a zero cell, 20 x86): then the evaluator on the
        filled code, the real simulator on it, and the evaluator on the hole version plus the
        bodies' own cost must all agree."""
        bodies = {k: "+-" * (h.length // 2) for k, h in t.holes.items()}
        ok, hole_costs, _, why = t.evaluate(code)
        self.assertTrue(ok, why)
        given = [None] * len(t.cases)
        for pos, i in enumerate(t.order):
            given[i] = t.cases[pos]
        plain = Task(t.name, t.what, W=t.W, allowed=t.allowed, h0=t.h0, hend=t.hend, cases=given,
                     expect=lambda c: {}, ref="")
        filled = fill(code, bodies)
        ok, plain_costs, _, why = plain.evaluate(filled)
        self.assertTrue(ok, why)
        # A hole may stand for a body that writes a cell (kit.when's body leaves any value);
        # '+-' writes nothing, so only the cases where the body leaves the cell as it was count.
        def same(case):
            return all(h.sets is None or all(h.pre(case).get(i) == v for i, v in h.sets(case).items())
                       for k, h in t.holes.items() if k in t.runs(case))
        keep = [i for i, case in enumerate(given) if same(case)]
        for i in keep:
            case = given[i]
            runs = t.runs(case)
            body_x86 = sum(20 * (t.holes[k].length // 2) for k in runs)
            self.assertEqual(hole_costs[i] + body_x86, plain_costs[i], f"case {case}")
        idx = keep[::max(1, len(keep) // 512)]
        for i, (x86, r) in zip(idx, sim_costs(plain, filled, BASE, idx)):
            self.assertEqual(x86, plain_costs[i])

    def test_test_shapes_with_holes(self):
        for t in [tasks.test_both(2), tasks.test_else(2), tasks.test_then(2), tasks.dec_test(2), tasks.dec_test(140)]:
            with self.subTest(t.name):
                self.check_holes(t, t.ref)

    def test_random_programs(self):
        rng = random.Random(1)
        t = free_task()
        t.set_cap(200_000)
        checked = 0
        while checked < 300:
            code = random_program(rng, rng.randint(1, 30))
            start = {i: rng.randrange(256) for i in range(t.W)}
            t2 = Task("free", "", W=t.W, allowed=range(t.W), h0=t.h0, hend=-1, cases=[start],
                      expect=lambda c: {}, ref="")
            t2.set_cap(200_000)
            ok, costs, _, why = t2.evaluate(code)
            if not ok:
                continue                      # left the window or ran too long: not comparable
            (x86, r), = sim_costs(t2, code, BASE)
            self.assertEqual(r["stop"], "halt", code)
            self.assertEqual(x86, costs[0], code)
            checked += 1


class Contracts(unittest.TestCase):
    def test_kit_code_meets_its_own_contract(self):
        for t in tasks.tasks() + [tasks.copy(), tasks.monus(), constants.carry_task()]:
            with self.subTest(t.name):
                t.ref_costs()                 # raises if not

    def test_a_cell_the_kit_does_not_use_is_refused(self):
        # clearing with the help of a neighbour: correct brainfuck, but the kit needs no neighbour
        ok, _, _, why = tasks.clear().evaluate(">+<[-]>-<")
        self.assertFalse(ok)
        self.assertIn("may not", why)

    def test_a_body_must_not_be_depended_on(self):
        # after test()'s else-body the tested cell belongs to the body; reading it again is refused
        t = tasks.test_else(2)
        ok, _, _, why = t.evaluate(">+<[>-]>[-\x02<[-]>>]")
        self.assertFalse(ok)

    def test_wrong_on_one_input_is_refused(self):
        # drains every src but 200, which it leaves where it is
        code = "-" * 200 + "[" + "+" * 200 + "[->+<]]"
        t = tasks.drain(1)
        ok, _, _, why = t.evaluate(code)
        self.assertFalse(ok)
        self.assertIn("{1: 200", why)
        ok, _, _, _ = t.evaluate("[" + "[->+<]]")     # and its shape is fine otherwise
        self.assertTrue(ok)


class Search(unittest.TestCase):
    def test_monus_family_has_the_kit_and_the_new_shape(self):
        t = tasks.monus()
        ref, _ = t.ref_costs()
        t.set_cap(4 * max(ref) + 1000)
        fam = {code: costs for code, costs, _, _ in tasks.monus_family(t)}
        old = fam["[->>+<[>-<->]>[->>+<]<<<]"]      # the kit's monus before tools/search
        new = fam["[->[->>+<]>-[+>>+<]<<<]"]
        self.assertTrue(all(x < r for x, r in zip(new, old)))

    def test_finds_the_kit_and_the_known_alternatives(self):
        r = tasks.clear().search()
        self.assertEqual(r["never_dearer"][0][0]["code"], "[-]")
        self.assertIn("[+]", [d["code"] for d in r["total"][0]])
        r = tasks.when(2).search()
        self.assertEqual(r["never_dearer"][0][0]["code"], "[{1}[-]]")

    def test_finds_cheapest_drain(self):
        r = tasks.drain(1).search(maxlen=8)
        best = r["never_dearer"][5][0]
        self.assertEqual(best["mean"], r["kit"]["mean"])

    def test_constants_lower_bound(self):
        # adding d at L = 0: the kit's run is the cheapest possible
        for d in range(256):
            k = constants.kit_run(d)
            self.assertEqual(constants.run_cost(k, 0), min(9 * d, 11 * (256 - d)))
        # and an exhaustive search on one cell finds nothing cheaper for small d
        for d in (1, 3, 5):
            t = Task(f"add{d}", "", W=3, allowed=[1], h0=1, hend=1, cases=[{}], expect=lambda c, d=d: {1: d},
                     ref="+" * d, maxlen=d + 3)
            r = t.search()
            self.assertEqual(r["never_dearer"][0][0]["mean"], 9 * d)


class Walk(unittest.TestCase):
    def test_formula_matches_simulator(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("hi", os.path.join(ROOT, "os", "hi.py"))
        hi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hi)
        stride, land = getattr(hi, "STRIDE", 512), walk.SCREEN + getattr(hi, "LANDS", 1)
        p = walk.build_hi(1, stride, land)
        self.assertEqual(p.code(), hi.build().code(), "build_hi must emit what os/hi.py emits")
        r = Sim(p.code(), meta=p.sim_meta()).run()
        mem = bytearray(0x100000)
        mem[0xA0000:0xB8000] = b"\xff" * 0x18000
        for a in range(0xB8000, 0xC0000, 2):
            mem[a], mem[a + 1] = 0x20, 0x07
        c = walk.candidates(bytes(mem), strides=[stride], max_bytes=0x10000)
        cur = next(d for d in c if d["k"] == 1)
        self.assertEqual(cur["land"], land)
        moves = walk.TARGET - land
        self.assertEqual(cur["x86"], r["routines"][1][0] + (5 * moves if moves > 0 else -7 * moves))
        self.assertEqual(cur["bytes"], len(p.code()))


if __name__ == "__main__":
    unittest.main()
