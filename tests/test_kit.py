"""The kit's idioms, run in the simulator for every value a cell can hold."""
import unittest

from tests.helpers import BASE, KitError, Program, Sim, cells, run_many

ALL = range(256)


class Constants(unittest.TestCase):
    def test_set_from_zero_ram_is_a_plain_run(self):
        p = Program()
        a, = cells(p, 1)
        p.set(a, 5)
        self.assertEqual(p.code(), b"+++++")

    def test_set_goes_the_cheaper_way_round(self):
        p = Program()
        a, = cells(p, 1)
        p.set(a, 250)
        self.assertEqual(p.code(), b"------")

    def test_set_from_a_known_value_is_a_delta(self):
        p = Program()
        a, = cells(p, 1)
        p.set(a, 100)
        p.set(a, 103)
        self.assertEqual(p.code(), b"+" * 103)      # the two runs merge into one

    def test_clear_of_known_zero_emits_nothing(self):
        p = Program()
        a, = cells(p, 1)
        p.clear(a)
        self.assertEqual(p.code(), b"")

    def test_set_and_clear_on_unknown_values(self):
        for target in (0, 1, 72, 128, 255):
            p = Program()
            a, b = cells(p, 2)
            p.forget(a)
            p.set(a, target)
            p.forget(b)
            p.clear(b)
            for v, (mem, _) in zip(ALL, run_many(p, [{0: v, 1: v} for v in ALL])):
                self.assertEqual(mem[:2], [target, 0], f"start {v}")

    def test_clear_cost_formula(self):
        # [-] on a value v: 27 if v is 0, else 42 v - 3
        p = Program()
        a, = cells(p, 1)
        p.forget(a)
        p.clear(a)
        for v, (_, r) in zip(ALL, run_many(p, [{0: v} for v in ALL])):
            self.assertEqual(r["x86"] - 21, 27 if v == 0 else 42 * v - 3)     # 21 = the final halt


class Moving(unittest.TestCase):
    def test_drain_with_factors(self):
        p = Program()
        a, b, c, d = cells(p, 4)
        p.forget(a)
        p.set(d, 7)
        p.drain(a, [b, (c, 3), (d, -1)])
        for v, (mem, _) in zip(ALL, run_many(p, [{0: v} for v in ALL])):
            self.assertEqual(mem[:4], [0, v, 3 * v % 256, (7 - v) % 256])

    def test_drain_cost_is_value_times_distance(self):
        # per unit of the value: 56 + 22 per cell of distance
        for dist in (1, 2, 5, 40):
            p = Program()
            a = p.cell(BASE)
            p.forget(a)
            p.drain(a, a + dist)
            sim = Sim(p.code(), meta=p.sim_meta())
            r0, r1, r9 = sim.run_many([{BASE: 1}, {BASE: 2}, {BASE: 9}])
            self.assertEqual(r1["x86"] - r0["x86"], 56 + 22 * dist)
            self.assertEqual(r9["x86"] - r0["x86"], 8 * (56 + 22 * dist))

    def test_drain_of_a_known_value_needs_no_loop(self):
        p = Program()
        a, b = cells(p, 2)
        p.set(a, 3)
        p.drain(a, [(b, 2)])
        self.assertNotIn(b"[", p.code())
        (mem, _), = run_many(p, [{}])
        self.assertEqual(mem[:2], [0, 6])

    def test_copy(self):
        p = Program()
        a, b, t = cells(p, 3)
        p.forget(a)
        p.set(b, 10)
        p.copy(a, b, t)
        for v, (mem, _) in zip(ALL, run_many(p, [{0: v} for v in ALL])):
            self.assertEqual(mem[:3], [v, (v + 10) % 256, 0])

    def test_copy_refuses_a_scratch_cell_not_known_zero(self):
        p = Program()
        a, b, t = cells(p, 3)
        p.forget(t)
        with self.assertRaises(KitError):
            p.copy(a, b, t)


class Conditions(unittest.TestCase):
    def test_when(self):
        p = Program()
        a, b = cells(p, 2)
        p.forget(a)
        with p.when(a):
            p.add(b, 5)
        self.assertEqual(p.known(a), 0)
        self.assertIsNone(p.known(b))
        for v, (mem, _) in zip(ALL, run_many(p, [{0: v} for v in ALL])):
            self.assertEqual(mem[:2], [0, 5 if v else 0])

    def test_test_keeps_the_cell_and_costs_the_same_for_every_value(self):
        p = Program()
        a, flag, spare, y, n = cells(p, 5)
        p.forget(a)
        p.test(a, then=lambda: p.add(y, 1), orelse=lambda: p.add(n, 1))
        p.add(y, 0)
        results = run_many(p, [{0: v} for v in ALL])
        for v, (mem, _) in zip(ALL, results):
            self.assertEqual(mem[:5], [v, 0, 0, 1 if v else 0, 0 if v else 1])
        self.assertEqual(len({r["x86"] for (_, r) in results[1:]}), 1, "cost must not depend on the value")
        self.assertLess(results[1][1]["x86"], 250)
        self.assertLess(results[0][1]["x86"], 250)

    def test_test_then_head_is_where_the_kit_thinks(self):
        # after test() the kit must know where the head is on both paths
        p = Program()
        a, flag, spare, y = cells(p, 4)
        p.forget(a)
        p.test(a, then=lambda: p.add(y, 1))
        p.add(a, 1)
        for v, (mem, _) in zip(ALL, run_many(p, [{0: v} for v in ALL])):
            self.assertEqual(mem[:4], [(v + 1) % 256, 0, 0, 1 if v else 0])

    def test_test_on_a_known_value_emits_only_the_live_branch(self):
        p = Program()
        a, flag, spare, y, n = cells(p, 5)
        p.set(a, 3)
        p.test(a, then=lambda: p.add(y, 1), orelse=lambda: p.add(n, 1))
        self.assertNotIn(b"[", p.code())

    def test_test_needs_its_two_neighbours_zero(self):
        p = Program()
        a, flag = cells(p, 2)
        p.forget(a)
        p.forget(flag)
        with self.assertRaises(KitError):
            p.test(a, then=lambda: None)

    def test_switch(self):
        p = Program()
        x, flag, out = cells(p, 3)
        p.forget(x)
        cases = {0: 11, 1: 22, 3: 33, 10: 44, 200: 55}
        p.switch(x, flag, {v: (lambda r=r: p.add(out, r)) for v, r in cases.items()},
                 default=lambda: p.add(out, 99))
        self.assertEqual(p.known(x), 0)
        self.assertEqual(p.known(flag), 0)
        for v, (mem, _) in zip(ALL, run_many(p, [{0: v} for v in ALL])):
            self.assertEqual(mem[:3], [0, 0, cases.get(v, 99)], f"value {v}")

    def test_switch_without_default(self):
        p = Program()
        x, flag, out = cells(p, 3)
        p.forget(x)
        p.switch(x, flag, {5: lambda: p.add(out, 1), 6: lambda: p.add(out, 2)})
        for v, (mem, _) in zip(ALL, run_many(p, [{0: v} for v in ALL])):
            self.assertEqual(mem[:3], [0, 0, {5: 1, 6: 2}.get(v, 0)])

    def test_monus_compares(self):
        p = Program()
        a, b, flag, spare, over = cells(p, 5)
        p.forget(a)
        p.forget(b)
        p.monus(a, b, over)
        vals = [0, 1, 2, 3, 7, 50, 127, 128, 200, 254, 255]
        jobs = [{0: x, 1: y} for x in vals for y in vals]
        for job, (mem, _) in zip(jobs, run_many(p, jobs)):
            x, y = job[0], job[1]
            self.assertEqual(mem[:5], [0, max(y - x, 0), 0, 0, max(x - y, 0)], f"{x} from {y}")


class Loops(unittest.TestCase):
    def test_loop_returns_the_head(self):
        p = Program()
        a, b, c = cells(p, 3)
        p.forget(a)
        with p.loop(a):
            p.add(a, -1)
            p.add(c, 1)
        p.add(b, 1)
        self.assertEqual(p.code(), b"[->>+<<]>+")

    def test_loop_forgets_what_its_body_changes(self):
        p = Program()
        a, b = cells(p, 2)
        p.forget(a)
        with p.loop(a):
            p.add(a, -1)
            p.add(b, 1)
        self.assertIsNone(p.known(b))
        self.assertEqual(p.known(a), 0)

    def test_loop_rejects_code_that_is_only_right_on_the_first_pass(self):
        p = Program()
        a, b = cells(p, 2)
        p.forget(a)
        with self.assertRaises(KitError):
            with p.loop(a):
                p.add(a, -1)
                p.set(b, 3)         # emitted as +++ because b is known zero: wrong on pass two

    def test_the_same_loop_is_accepted_after_forget(self):
        p = Program()
        a, b = cells(p, 2)
        p.forget(a)
        p.forget(b)
        with p.loop(a):
            p.add(a, -1)
            p.set(b, 3)
        for v, (mem, _) in zip(ALL, run_many(p, [{0: v, 1: v} for v in ALL])):
            self.assertEqual(mem[:2], [0, 3 if v else v])

    def test_loop_rejects_a_derived_value_relied_on_later(self):
        p = Program()
        a, b = cells(p, 2)
        p.forget(a)
        with self.assertRaises(KitError):
            with p.loop(a):
                p.add(a, -1)
                p.add(b, 1)         # b: 0 -> 1 on the first pass only
                p.set(b, 5)         # relies on b being 1 here

    def test_scratch_used_and_restored_inside_a_loop_is_fine(self):
        p = Program()
        a, b, t, out = cells(p, 4)
        p.forget(a)
        p.set(b, 2)
        with p.loop(a):
            p.add(a, -1)
            p.copy(b, out, t)       # relies on t being zero each pass, and leaves it zero
        for v, (mem, _) in zip(range(100), run_many(p, [{0: v} for v in range(100)])):
            self.assertEqual(mem[:4], [0, 2, 0, 2 * v])

    def test_loop_on_known_zero_is_an_error(self):
        p = Program()
        a, = cells(p, 1)
        with self.assertRaises(KitError):
            with p.loop(a):
                pass

    def test_nested_loops(self):
        p = Program()
        a, b, c, t = cells(p, 4)
        p.forget(a)
        p.forget(b)
        with p.loop(a):
            p.add(a, -1)
            p.copy(b, c, t)
        vals = [0, 1, 2, 5, 13]
        jobs = [{0: x, 1: y} for x in vals for y in vals]
        for job, (mem, _) in zip(jobs, run_many(p, jobs)):
            self.assertEqual(mem[:4], [0, job[1], job[0] * job[1], 0])


class Travel(unittest.TestCase):
    def test_stride_walk_lands_on_the_landmark_and_restores_cells(self):
        p = Program()
        p.stride_walk(8, until=9, lands_at=p.cell(BASE + 80))
        p.add(p.cell(BASE + 81), 1)
        sim = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, 96)])
        r = sim.run({BASE + 80: 9, BASE + 8: 200, BASE + 16: 1, BASE + 13: 9})
        self.assertEqual(r["failures"], [])
        self.assertEqual(r["head"], BASE + 81)
        mem = r["peek"][0]
        self.assertEqual((mem[8], mem[16], mem[80], mem[81]), (200, 1, 9, 1))

    def test_stride_walk_leftwards(self):
        p = Program()
        p.right(40)
        p.stride_walk(-4, until=255, lands_at=p.cell(BASE + 8))
        p.add(p.cell(BASE + 8), 1)
        r = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, 16)]).run({BASE + 8: 255})
        self.assertEqual((r["failures"], r["peek"][0][8]), ([], 0))

    def test_stride_walk_refuses_an_unreachable_landing(self):
        p = Program()
        with self.assertRaises(KitError):
            p.stride_walk(8, until=1, lands_at=p.cell(BASE + 81))

    def test_wrong_landing_is_caught_by_the_simulator(self):
        p = Program()
        p.stride_walk(8, until=9, lands_at=p.cell(BASE + 80))
        p.add(p.cell(BASE + 80), 1)
        r = Sim(p.code(), meta=p.sim_meta()).run({BASE + 40: 9, BASE + 80: 9})   # a 9 on the way
        self.assertTrue(r["failures"])

    def test_scan_stops_on_the_first_zero(self):
        p = Program()
        end = p.cell(BASE + 12)
        p.scan(2, lands_at=end)
        p.add(end, 7)
        r = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, 16)]).run({BASE + i: 1 for i in range(0, 12, 2)})
        self.assertEqual((r["failures"], r["peek"][0][12]), ([], 7))

    def test_cells_in_another_frame_cannot_be_reached_by_walking(self):
        from kit import Cell
        p = Program()
        with self.assertRaises(KitError):
            p.add(Cell("cursor", 0), 1)
            p.code()

    def test_scan_to_a_run_time_place_then_work_relative_to_it(self):
        from kit import Cell
        p = Program()
        cur = Cell("end-of-text", 0, "end")
        p.scan(1, lands_at=cur)
        p.set(cur, 33)
        p.add(cur + 1, 2)
        r = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, 8)]).run({BASE: 5, BASE + 1: 6, BASE + 2: 7, BASE + 4: 1})
        self.assertEqual(r["peek"][0][:5], [5, 6, 7, 33, 3])

    def test_goto_after_a_pending_run_lands_on_the_cell(self):
        p = Program()
        a, b, c = cells(p, 3)
        p.add(c, 3)                 # pending: the head is not on c yet
        p.goto(a)                   # right(a - head) worked out now would be wrong
        p.raw("+")                  # raw code: the kit does not know which cell it changes
        r = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, 3)]).run()
        self.assertEqual((r["failures"], r["peek"][0]), ([], [1, 0, 3]))

    def test_a_scan_inside_a_loop_needs_no_forget(self):
        # Each pass scans right along a run of non-zero cells from a fixed cell to its end,
        # marks the end, and comes back. Before scan() recorded its landing as a write, closing
        # the loop failed unless the landing cell was forgotten and assumed again.
        from kit import Cell
        p = Program()
        a, start = p.cell(BASE), p.cell(BASE + 2)
        end = Cell("end", 0)
        p.set(a, 3)
        p.set(start, 1)
        with p.loop(a):
            p.add(a, -1)
            p.goto(start)
            p.scan(1, lands_at=end)
            p.add(end, 5)           # the end is now non-zero: the next pass stops one further on
            p.goto(end)
            p.scan(-1, lands_at=p.cell(BASE + 1))       # back along the run to the zero at BASE+1
        r = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, 8)]).run()
        self.assertEqual((r["failures"], r["peek"][0]), ([], [0, 0, 1, 5, 5, 5, 0, 0]))

    def test_finding_a_place_again_forgets_what_was_known_there(self):
        from kit import Cell
        p = Program()
        end = Cell("end", 0)
        p.goto(p.cell(BASE + 1))
        p.scan(1, lands_at=end)
        p.set(end + 1, 4)
        self.assertEqual(p.known(end + 1), 4)
        p.goto(end + 2)
        p.scan(-1, lands_at=p.cell(BASE))
        p.scan(1, lands_at=end)                 # found again: it may be elsewhere now
        self.assertIsNone(p.known(end + 1))
        self.assertEqual(p.known(end), 0)

    def test_walk_moves_and_lands(self):
        # [<[-]>>>] on colour cells: clear the character left of each, stop on a zero colour
        p = Program()
        p.goto(p.cell(BASE + 1))
        with p.walk(2, lands_at=p.cell(BASE + 9)) as at:
            p.clear(at - 1)
        p.add(p.cell(BASE + 9), 1)
        self.assertEqual(p.code(), b">[<[-]>>>]+")
        start = {BASE + i: 7 if i % 2 else 65 for i in range(9)}
        r = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, 11)]).run(start)
        self.assertEqual((r["failures"], r["peek"][0]), ([], [0, 7, 0, 7, 0, 7, 0, 7, 65, 1, 0]))

    def test_walk_landing_is_checked_by_the_simulator(self):
        p = Program()
        with p.walk(1, lands_at=p.cell(BASE + 3)):
            pass
        p.add(p.cell(BASE + 3), 1)
        r = Sim(p.code(), meta=p.sim_meta()).run({BASE: 1, BASE + 1: 1})    # really lands on BASE+2
        self.assertTrue(r["failures"])

    def test_walk_leftwards_with_several_cells_per_pass(self):
        # the input line's wipe: each character cell becomes 0x60, its colour 0, right to left
        p = Program()
        p.goto(p.cell(BASE + 8))
        with p.walk(-2, lands_at=p.cell(BASE + 2)) as at:
            p.set(at, 0x60)
            p.clear(at + 1)
        self.assertEqual(p.code(), b">" * 8 + b"[[-]" + b"+" * 0x60 + b">[-]<<<]")
        start = {BASE + i: 7 if i % 2 else 65 for i in range(3, 10)}
        r = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, 11)]).run(start)
        self.assertEqual(r["failures"], [])
        self.assertEqual(r["peek"][0], [0, 0, 0, 7, 0x60, 0, 0x60, 0, 0x60, 0, 0])

    def test_walk_forgets_what_it_may_have_written(self):
        p = Program()
        a = p.cell(0xB8004)
        p.set(a, 9)
        p.goto(p.cell(0xB8001))
        with p.walk(2, lands_at=p.cell(0xB8011), writes=[(0xB8000, 0xB8010)]) as at:
            p.clear(at - 1)
        self.assertIsNone(p.known(a))
        with self.assertRaises(KitError):
            with p.walk(1, lands_at=p.cell(BASE), writes=[(BASE, BASE + 4)]):
                pass

    def test_walk_body_cannot_reach_fixed_cells(self):
        p = Program()
        with self.assertRaises(KitError):
            with p.walk(1, lands_at=p.cell(BASE + 5)):
                p.add(p.cell(BASE), 1)
                p.goto(p.cell(BASE + 1))


class Ports(unittest.TestCase):
    def test_out_and_in(self):
        p = Program()
        st = p.station(BASE, 0x3F8)
        p.build_station(st)
        p.set(st.data, ord("A"))
        p.out(st)
        p.inp(st)
        self.assertIsNone(p.known(st.data))
        p.out(st)
        r = Sim(p.code(), meta=p.sim_meta(), inputs={0x3F8: b"z"}).run()
        self.assertEqual(r["out"], [[0x3F8, ord("A")], [0x3F8, ord("z")]])
        self.assertEqual(r["failures"], [])

    def test_out_refuses_a_station_that_was_not_built(self):
        p = Program()
        st = p.station(BASE, 0x3F8)
        with self.assertRaises(KitError):
            p.out(st)

    def test_station_may_not_cross_a_64k_boundary(self):
        p = Program()
        with self.assertRaises(KitError):
            p.station(0x1FFFE, 0x60)
        p.station(0x1FFFD, 0x60)


class SideFile(unittest.TestCase):
    def test_a_wrong_assumption_is_caught_when_run(self):
        p = Program()
        a, = cells(p, 1)
        p.assume(a, 4)
        p.set(a, 6)
        ok, bad = Sim(p.code(), meta=p.sim_meta()).run_many([{BASE: 4}, {BASE: 5}])
        self.assertEqual(ok["failures"], [])
        self.assertTrue(bad["failures"])

    def test_routines_get_their_bytes_and_costs(self):
        p = Program()
        a, b = cells(p, 2)

        @p.routine
        def bump(c):
            p.add(c, 3)

        bump(a)
        bump(b)
        self.assertEqual(p.routines()[1], ("bump", 7, 2))
        r = Sim(p.code(), meta=p.sim_meta()).run()
        self.assertEqual(r["routines"][1][0], 6 * 9 + 5)
        lst = p.listing()
        self.assertEqual(lst["spans"], [[0, 7, 1]])
        self.assertEqual(lst["heads"], [[0, 4, BASE, 0], [4, 3, BASE + 1, 0]])

    def test_listing_says_where_each_byte_came_from(self):
        p = Program()
        a = p.cell(BASE, "a")
        b = p.cell(BASE + 1)

        @p.routine
        def bump(c):
            p.add(c, 3)          # the line every byte of a bump is charged to

        bump(a)                  # first call
        bump(b)                  # second call
        lst = p.listing()
        self.assertEqual(lst["src"], [[0, 3, 0], [3, 4, 1]])
        first, second = lst["sources"]
        self.assertEqual(first["op"], "add")
        self.assertEqual([c[2] for c in first["at"]][:2], ["bump", "test_listing_says_where_each_byte_came_from"])
        self.assertEqual(first["at"][0][:2], second["at"][0][:2])   # same line inside bump ...
        self.assertNotEqual(first["at"][1][1], second["at"][1][1])   # ... called from two lines
        self.assertTrue(first["at"][0][0].endswith("test_kit.py"))
        self.assertEqual(lst["cells"], [[BASE, "a"]])                # only named cells

    def test_listing_charges_a_loop_to_its_with_line(self):
        p = Program()
        a, b = cells(p, 2)
        p.set(a, 2)
        with p.loop(a):          # the [ and ] belong here, not to contextlib
            p.add(a, -1)
        lst = p.listing()
        files = {s["at"][0][0].split("/")[-1] for s in lst["sources"]}
        self.assertEqual(files, {"test_kit.py"})
        self.assertIn("loop", {s["op"] for s in lst["sources"]})

    def test_simulator_profile_adds_up(self):
        p = Program()
        a, b = cells(p, 2)
        p.set(a, 3)
        with p.loop(a):
            p.add(a, -1)
            p.add(b, 2)
        r = Sim(p.code(), meta=p.sim_meta(), profile=True).run()
        prof = {off: (n, x86) for off, n, x86, _scan in r["profile"]}
        self.assertEqual(sum(x86 for _, x86 in prof.values()), r["x86"])
        self.assertEqual(sum(n for n, _ in prof.values()), sum(r["fetch"].values()) + 1)   # + the halt
        close = p.code().index(b"]")
        self.assertEqual(prof[close][0], 3)        # the loop's ] is fetched once per pass

    def test_program_size_limit(self):
        p = Program()
        p.right(0x10000)
        with self.assertRaises(KitError):
            p.code()


if __name__ == "__main__":
    unittest.main()
