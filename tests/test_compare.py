"""The comparison tool (tools/compare): it must refuse unfair comparisons and count correctly."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import compare  # noqa: E402

START = 0x17E00


def spec(original, candidate, **more):
    return {"what": "test", "original": lambda: original, "candidate": lambda: candidate,
            "observe": [(START, 2)], **more}


class CompareTest(unittest.TestCase):
    def test_hand_counted_cost(self):
        # '+' is the third instruction tried: lodsb + 3 x (cmp, je) = 7, then inc + jmp = 2: 9.
        # The halt: lodsb + 8 x (cmp, je) = 17, then test, jnz, cli, hlt = 4: 21.
        r = compare.compare(spec("+++", "+++"))
        self.assertEqual(r["options"]["original"]["x86"], 3 * 9 + 21)
        self.assertEqual(compare.HALT_X86, 21)

    def test_same_program_is_no_difference(self):
        r = compare.compare(spec("++[>+<-]", "++[>+<-]"))
        self.assertTrue(r["equivalent"])
        self.assertEqual(r["verdict"]["code"], "identical")       # said outright, so it cannot pass as a finding
        self.assertEqual(r["options"]["original"], r["options"]["candidate"])

    def test_different_code_with_equal_cost_is_no_difference(self):
        r = compare.compare(spec("+>+<", ">+<+"))
        self.assertEqual(r["verdict"]["code"], "same")

    def test_different_result_is_refused_and_has_no_costs(self):
        r = compare.compare(spec("+++", "++"))
        self.assertFalse(r["equivalent"])
        self.assertEqual(r["verdict"]["code"], "not-equivalent")
        self.assertNotIn("x86", r["options"]["candidate"])
        self.assertNotIn("cases", r)
        self.assertIn("ends as 3 in the original and 2 in the candidate", r["differences"][0])

    def test_different_on_one_case_only_is_refused(self):
        # Both clear the cell and set a flag to its right, but the candidate forgets the flag
        # when the cell held exactly 200. One wrong case in 256 must be enough to refuse.
        cases = [{"name": str(v), "cells": {START: v}} for v in range(256)]
        r = compare.compare(spec("[-]>+<", "-" * 200 + "[[-]>+<]", cases=cases))
        self.assertFalse(r["equivalent"])
        self.assertEqual(r["n_differences"], 1)
        self.assertTrue(r["differences"][0].startswith("200: cell 0x17E01 ends as 1 in the original and 0"))

    def test_a_case_may_bring_its_own_inputs(self):
        # ',' reads the port given by the two cells after the head; here port 0 (zero RAM)
        cases = [{"name": "five", "inputs": {0: bytes([5])}}, {"name": "two", "inputs": {0: bytes([2])}}]
        r = compare.compare(spec(",", ",[>+<-]>[<+>-]<", cases=cases, observe=[(START, 1)]))
        self.assertTrue(r["equivalent"])
        self.assertEqual([c["name"] for c in r["cases"]], ["five", "two"])
        self.assertGreater(r["cases"][0]["candidate"][0], r["cases"][1]["candidate"][0])
        r = compare.compare(spec(",", ",+", cases=cases, observe=[(START, 1)]))
        self.assertFalse(r["equivalent"])
        self.assertIn("five: cell 0x17E00 ends as 5 in the original and 6", r["differences"][0])

    def test_scratch_cells_outside_observe_may_differ(self):
        r = compare.compare(spec("+++", ">>+<<+++", observe=[(START, 1)]))
        self.assertTrue(r["equivalent"])
        self.assertEqual(r["verdict"]["code"], "dearer")

    def test_head_position_counts_unless_waived(self):
        self.assertFalse(compare.compare(spec("+", "+>"))["equivalent"])
        self.assertTrue(compare.compare(spec("+", "+>", head=False))["equivalent"])

    def test_port_output_counts(self):
        # A port station: data cell, then the port number 0x00E9 in the next two cells.
        station = ">" + "+" * 0xE9 + "<"
        r = compare.compare(spec(station + "+.", station + "++.", observe=[(START + 1, 1)]))
        self.assertFalse(r["equivalent"])
        self.assertIn("port output differs", r["differences"][0])

    def test_not_halting_is_refused(self):
        r = compare.compare(spec("+", "+[]", max_x86=10_000, head=False))
        self.assertFalse(r["equivalent"])
        self.assertIn("did not reach its halt", " ".join(r["differences"]))

    def test_nothing_observable_is_refused(self):
        r = compare.compare(spec("+", "+", observe=[]))
        self.assertFalse(r["equivalent"])
        self.assertIn("nothing to judge by", r["differences"][0])

    def test_mixed_verdict_counts_cases(self):
        cases = [{"name": str(v), "cells": {START: v}} for v in range(256)]
        r = compare.compare(spec("[-]", "[+]", observe=[(START, 1)], cases=cases))
        self.assertEqual(r["verdict"]["code"], "mixed")
        n = r["case_counts"]
        self.assertEqual(n["cheaper"] + n["same"] + n["dearer"], 256)
        self.assertGreater(n["dearer"], 0)
        self.assertGreater(n["cheaper"], 0)
        self.assertEqual(sum(c["candidate"][0] for c in r["cases"]), r["options"]["candidate"]["x86"])
        self.assertIn("dearer on", r["verdict"]["text"])

    def test_cheaper_verdict(self):
        r = compare.compare(spec("++-", "+", observe=[(START, 1)]))
        self.assertEqual(r["verdict"]["code"], "cheaper")

    def test_scan_weight_matches_a_real_loop(self):
        # Put the snippet in a loop that runs twice; the second pass's extra cost over the
        # snippet alone must be what the tool works out.
        body = "+++>++<"
        once = compare.compare(spec(">>" + body, ">>" + body, head=False))["options"]["original"]["x86"]
        twice = compare.compare(spec("++[>>" + body + "<<-]", "++[>>" + body + "<<-]", head=False))["options"]["original"]
        own = once - 2 * 5 - compare.HALT_X86                       # minus the two '>' and the halt
        frame = lambda b: compare.compare(spec(b, b, head=False))["options"]["original"]["x86"]
        empty = frame("++[>><<-]")
        self.assertEqual(twice["x86"] - empty, 2 * own + compare.scan_weight(body.encode()))

    def test_kit_program_at_commit_matches_disk_and_has_routines(self):
        r = compare.compare({"what": "counter", "observe": [],
                             "original": lambda: compare.at_commit("HEAD", "examples/counter.py", lines=3),
                             "candidate": lambda: compare.load_program("examples/counter.py", lines=3)})
        if r["provenance"]["uncommitted_changes"]:
            self.skipTest("the working tree has uncommitted or untracked files, so HEAD and disk may differ")
        self.assertEqual(r["verdict"]["code"], "identical")
        self.assertIn("bump", r["options"]["original"]["routines"])

    def test_files_and_chart(self):
        with tempfile.TemporaryDirectory() as tmp:
            r, js, png = compare.run(os.path.join(ROOT, "tools", "compare", "examples", "clear.py"), outdir=tmp)
            self.assertTrue(os.path.getsize(png) > 10_000)
            with open(js) as f:
                saved = json.load(f)
            self.assertEqual(saved["verdict"], r["verdict"])
            self.assertEqual(len(saved["provenance"]["sha1"]["tools/sim/sim.c"]), 40)
            self.assertIn("dearer", compare.text_report(saved))
            # A comparison that is refused leaves no chart behind, not even an old one.
            bad = os.path.join(tmp, "clear.py")
            with open(bad, "w") as f:
                f.write("WHAT='x'\nOBSERVE=[(0x17E00,1)]\noriginal=lambda:'+'\ncandidate=lambda:'++'\n")
            r2, _, png2 = compare.run(bad, outdir=tmp)
            self.assertIsNone(png2)
            self.assertFalse(os.path.exists(png))


if __name__ == "__main__":
    unittest.main()
