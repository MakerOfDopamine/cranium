"""The OS (os/cranium.py), in the simulator and in QEMU. ROADMAP.md says what each milestone does.

The simulator cannot check code written relative to the cursor (ISSUES 3.3.3), so every
simulator test here compares the whole screen, characters and colours, and home with what is
expected, not just the text it is about.
"""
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
TMP = None
START_MEM = None      # memory as QEMU's BIOS leaves it (BIOS text on the screen), if QEMU is here


def setUpModule():
    global cranium, PROG, TMP, START_MEM
    cranium = load("os/cranium.py")
    PROG = cranium.build()
    TMP = tempfile.mkdtemp(prefix="cranium-os-")
    if HAVE_QEMU:
        blank = qemu.boot(build.build_image(b"", "blank", outdir=TMP))
        assert blank.halted
        START_MEM = os.path.join(TMP, "start.mem")
        with open(START_MEM, "wb") as f:
            f.write(blank.mem)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def run(prog, **kw):
    """One run in the simulator, from QEMU's start memory when there is one. Peeks the screen
    and home."""
    kw.setdefault("mem", START_MEM)
    r = Sim(prog.code(), meta=prog.sim_meta(), peek=[(SCREEN, 4000), (cranium.HOME, cranium.HOME_CELLS)],
            **kw).run()
    assert r["failures"] == [], r["failures"]
    assert r["stop"] == "halt", r["stop"]
    return r


def row_text(screen, row):
    return bytes(screen[row * 160:(row + 1) * 160:2]).decode("cp437").replace("\0", " ").rstrip()


def debug_text(r):
    return bytes(v for port, v in r["out"] if port == DEBUG_PORT).decode()


def expected_screen(line="", panel=(), cursor_colour=0x07):
    """The whole screen as it should be: title, panel rows (texts), the input row holding `line`."""
    s = bytearray([0, 0x07] * 2000)
    for i, ch in enumerate(cranium.TITLE):
        s[2 * i] = ord(ch)
    for r, text in enumerate(panel):
        for i, ch in enumerate(text):
            s[(cranium.PANEL + r) * 160 + 2 * i] = ord(ch)
    s[(cranium.PANEL + 3) * 160 + 1] = 0
    row = 24 * 160
    s[row] = ord(">")
    for i, ch in enumerate(line):
        s[row + 4 + 2 * i] = ord(ch)
    s[row + 4 + 2 * len(line)] = cranium.CURSOR
    s[row + 5 + 2 * len(line)] = cursor_colour
    for col in range(3 + len(line), 80):
        s[row + 2 * col], s[row + 2 * col + 1] = cranium.BLANK, 0
    return bytes(s)


def expected_home(debug_last="\n"):
    h = bytearray(cranium.HOME_CELLS)
    h[3], h[8], h[9] = 0x64, ord(debug_last), 0xE9
    return bytes(h)


class ScreenCase(unittest.TestCase):
    def assertScreen(self, r, line="", panel=(), **kw):
        got, want = bytes(r["peek"][0]), expected_screen(line, panel, **kw)
        for row in range(25):
            g, w = got[row * 160:(row + 1) * 160], want[row * 160:(row + 1) * 160]
            if g != w:
                self.fail(f"screen row {row}:\n got  {g.hex(' ')}\n want {w.hex(' ')}")
        self.assertEqual(bytes(r["peek"][1]).hex(" "), expected_home().hex(" "), "home")


class Banner(ScreenCase):
    def test_in_the_simulator(self):
        r = run(cranium.build(probe=0))
        self.assertScreen(r)
        self.assertEqual(debug_text(r), cranium.TITLE + "\n")

    def test_from_the_simulators_own_start_screen(self):
        r = run(cranium.build(probe=0), mem=None)
        self.assertScreen(r)
        self.assertLess(r["x86"], 10_000_000)


class KeyProbe(ScreenCase):
    def test_the_cursor_colour_holds_the_last_key_byte(self):
        fed = [0x1E, 0x9E, 0x30]
        for n in (1, 2, 3):
            r = run(cranium.build(probe=n), inputs=cranium.key_inputs(fed, idle=n + 1))
            self.assertScreen(r, cursor_colour=fed[n - 1])
            self.assertEqual(debug_text(r), cranium.TITLE + "\n")

    def test_costs(self):
        one = run(cranium.build(probe=1), inputs=cranium.key_inputs([0x1E]), mem=None)
        idle = run(cranium.build(probe=1), inputs=cranium.key_inputs([0x1E], idle=100), mem=None)
        two = run(cranium.build(probe=2), inputs=cranium.key_inputs([0x1E, 0x9E]), mem=None)
        self.assertEqual((idle["x86"] - one["x86"]) / 100, 707, "x86 per idle poll")
        self.assertLess(one["x86"], 10_500_000, "boot to the first key")
        self.assertLess(two["x86"] - one["x86"], 5000, "x86 per key byte")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        q = qemu.boot(build.build_image(PROG.code(), "cranium", outdir=TMP), keys=list("cranium1"))
        self.assertTrue(q.halted)
        self.assertEqual(q.keys_sent, 8)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(cursor_colour=0x82))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())
        self.assertEqual(q.screen_text()[0], cranium.TITLE)
        self.assertEqual(q.debug_out.decode(), cranium.TITLE + "\n")


class Tools(unittest.TestCase):
    def test_build_runs_the_programs_own_inputs(self):
        import json
        mod = build.load_kit_module(os.path.join(os.path.dirname(cranium.__file__), "cranium.py"))
        inputs = build.sim_inputs(mod)
        self.assertTrue(inputs)
        path = os.path.join(TMP, "x.prof.json")
        build.write_profile(PROG, path, inputs)
        with open(path) as f:
            prof = json.load(f)
        self.assertEqual(prof["stop"], "halt")
        self.assertEqual(prof["inputs"]["96"], inputs[0x60].hex())

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_qemu_copes_with_a_reset(self):
        # 0xFE to port 0x64 resets the machine; under -no-reboot QEMU then exits by itself
        from kit import HEAD_START, Program
        p = Program()
        kb = p.station(HEAD_START, 0x64)
        p.build_station(kb)
        p.set(kb.data, 0xFE)
        p.out(kb)
        q = qemu.boot(build.build_image(p.code(), "reset", outdir=TMP), timeout=20, keys=["a"], ready=b"never")
        self.assertTrue(q.exited)
        self.assertFalse(q.halted)
        self.assertIsNone(q.mem)
        self.assertEqual(q.keys_sent, 0)


if __name__ == "__main__":
    unittest.main()
