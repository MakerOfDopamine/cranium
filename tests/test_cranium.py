"""The OS (os/cranium.py), in the simulator and in QEMU. ROADMAP.md says what each milestone does."""
import os
import shutil
import tempfile
import unittest

from tests.helpers import Sim
from tests.test_programs import load

import build
import qemu

HAVE_QEMU = bool(shutil.which(qemu.QEMU) and shutil.which("nasm"))

SCREEN = 0xB8000
DEBUG_PORT = 0xE9


def setUpModule():
    global cranium, PROG
    cranium = load("os/cranium.py")
    PROG = cranium.build()


def run(prog, **kw):
    r = Sim(prog.code(), meta=prog.sim_meta(), peek=[(SCREEN, 4000)], **kw).run()
    assert r["failures"] == [], r["failures"]
    assert r["stop"] == "halt", r["stop"]
    return r


def row_text(screen, row):
    return bytes(screen[row * 160:(row + 1) * 160:2]).decode("cp437").replace("\0", " ").rstrip()


def debug_text(r):
    return bytes(v for port, v in r["out"] if port == DEBUG_PORT).decode()


class Banner(unittest.TestCase):
    def test_in_the_simulator(self):
        r = run(PROG)
        self.assertEqual(row_text(r["peek"][0], cranium.BANNER_ROW), cranium.TITLE)
        self.assertEqual(debug_text(r), cranium.TITLE + "\n")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        with tempfile.TemporaryDirectory(prefix="cranium-os-") as tmp:
            q = qemu.boot(build.build_image(PROG.code(), "cranium", outdir=tmp))
            self.assertTrue(q.halted)
            self.assertEqual(q.screen_text()[cranium.BANNER_ROW], cranium.TITLE)
            self.assertEqual(q.debug_out.decode(), cranium.TITLE + "\n")


if __name__ == "__main__":
    unittest.main()
