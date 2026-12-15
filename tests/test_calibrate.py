"""The simulator's instruction counts must equal what QEMU really executes.

Each program is booted in QEMU with a log of every instruction, and the instructions executed
inside the boot sector from bf_fetch to hlt are counted. Slow (a few seconds per program)."""
import shutil
import tempfile
import unittest

from tests.helpers import ROOT, Sim  # noqa: F401

import build
import qemu

PROGRAMS = {
    "simple loop": "+++[>++<-]>.\n",
    "nested loops, skips, comment bytes inside loops": "++[>+++[>++<-]<-]>>[-]~x[skip[nested]~^]+[->+<]",
    "head crossing a 64 KiB boundary both ways": ">" * 0x8200 + "+" + "<" * 3 + ">" * 5 + "<" * 6 + "++[-]",
    "port output and input": ">++++++[<+++++++++++>-]<->" + "-" * 23 + "<.,.",
    "unmatched [ halts in the scan": "+[-]~[++",
    "unmatched ] halts in the scan": "~+]",
    "comment bytes": "a b\nc~^_`{|}\x7f\xff+",
}


@unittest.skipUnless(shutil.which(qemu.QEMU) and shutil.which("nasm"), "needs QEMU and nasm")
class Calibrate(unittest.TestCase):
    def test_simulator_matches_qemu(self):
        with tempfile.TemporaryDirectory(prefix="cranium-cal-") as tmp:
            for i, (name, src) in enumerate(PROGRAMS.items()):
                with self.subTest(name):
                    code = src.encode("latin1")
                    img = build.build_image(code, f"cal{i}", outdir=tmp)
                    want = Sim(code, inputs={0xE9: b"\xe9"}).run()["x86"]
                    # QEMU's log now and then counts one instruction twice on long runs (seen
                    # as 166634 instead of 166633, about one run in four), so a mismatch gets
                    # two more tries.
                    for _ in range(3):
                        q = qemu.boot(img, count=True)
                        self.assertTrue(q.halted)
                        if q.insns == want:
                            break
                    self.assertEqual(q.insns, want)


if __name__ == "__main__":
    unittest.main()
