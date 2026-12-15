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


def expected_screen(line="", panel=(), cursor_colour=0x07, clock="", mem=""):
    """The whole screen as it should be: title, panel rows (texts), the input row holding `line`,
    and the clock's and the memory size's text on row 23."""
    s = bytearray([0, 0x07] * 2000)
    r23 = 23 * 160
    for col in (cranium.CMOS, cranium.CMOS + 1, cranium.CMOS + 3, cranium.CMOS + 5, cranium.CMOS + 7):
        s[r23 + 2 * col + 1] = 0                  # the clock chip's working cells, black on black
    s[r23 + 2 * (cranium.CMOS + 1)] = 0x70
    for i, ch in enumerate(clock):
        s[r23 + 2 * (cranium.CLOCK + i)] = ord(ch)
    for i, ch in enumerate(mem):
        s[r23 + 2 * (cranium.MEM + i)] = ord(ch)
    for i, ch in enumerate(cranium.TITLE):
        s[2 * i] = ord(ch)
    for r, text in enumerate(panel):
        for i, ch in enumerate(text):
            s[(cranium.PANEL + r) * 160 + 2 * i] = 0 if ch == " " else ord(ch)   # a space is left 0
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


def expected_home(status=0):
    h = bytearray(cranium.HOME_CELLS)
    h[2], h[3], h[8], h[9] = status, 0x64, ord("\n"), 0xE9
    h[12], h[13], h[14] = ord("\n"), 0xF8, 0x03
    return bytes(h)


class ScreenCase(unittest.TestCase):
    def assertScreen(self, r, line="", panel=(), status=0, **kw):
        got, want = bytes(r["peek"][0]), expected_screen(line, panel, **kw)
        for row in range(25):
            g, w = got[row * 160:(row + 1) * 160], want[row * 160:(row + 1) * 160]
            if g != w:
                self.fail(f"screen row {row}:\n got  {g.hex(' ')}\n want {w.hex(' ')}")
        self.assertEqual(bytes(r["peek"][1]).hex(" "), expected_home(status).hex(" "), "home")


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
        prog = cranium.build(probe=cranium.PROBE_KEYS)
        q = qemu.boot(build.build_image(prog.code(), "probe", outdir=TMP), keys=list("cranium1"))
        self.assertTrue(q.halted)
        self.assertEqual(q.keys_sent, 8)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(cursor_colour=0x82))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())
        self.assertEqual(q.screen_text()[0], cranium.TITLE)
        self.assertEqual(q.debug_out.decode(), cranium.TITLE + "\n")


def typing(text, idle=0, prog=None, **kw):
    """Type text (ending with Esc, which halts) into the OS in the simulator."""
    return run(prog or PROG, inputs=cranium.key_inputs(cranium.scancodes(text), idle=idle), **kw)


LONG = "abcdefghijklmnopqrstuvwxyz0123456789 " * 3          # 111 characters


class Echo(ScreenCase):
    def test_esc_alone_halts_with_the_screen_as_laid_out(self):
        r = typing("\x1b")
        self.assertScreen(r)
        self.assertEqual(debug_text(r), cranium.TITLE + "\n")

    def test_typed_text_appears_at_the_cursor(self):
        for text in ("a", "hello world", "qwertyuiopasdfghjklzxcvbnm", "1234567890", "   x"):
            with self.subTest(text=text):
                self.assertScreen(typing(text + "\x1b", idle=2), line=text)

    def test_other_keys_and_releases_do_nothing(self):
        # arrows (with their 0xE0 prefix), F1, left Shift, a lone release
        codes = [0xE0, 0x48, 0xE0, 0xC8, 0x3B, 0xBB, 0x2A, 0xAA, 0x9E] + cranium.scancodes("ok\x1b")
        r = run(PROG, inputs=cranium.key_inputs(codes))
        self.assertScreen(r, line="ok")

    def test_sixty_letters(self):
        self.assertScreen(typing("x" * 60 + "\x1b"), line="x" * 60)

    def test_a_full_line_refuses_letters_and_home_is_untouched(self):
        for n in (74, 75, 76, 80):
            with self.subTest(letters=n):
                self.assertScreen(typing(LONG[:n] + "\x1b"), line=LONG[:min(n, cranium.LINE_MAX)])
        self.assertEqual(cranium.LINE_MAX, 75)

    def test_costs(self):
        esc = typing("\x1b", mem=None)
        one = typing("a\x1b", mem=None)
        two = typing("am\x1b", mem=None)
        idle = typing("a\x1b", idle=50, mem=None)
        # a press, its release and Esc are read (Esc halts before its release): 3 x 50 idle polls
        self.assertEqual((idle["x86"] - one["x86"]) / 150, 707, "x86 per idle poll")
        self.assertLess(esc["x86"], 10_200_000, "boot, then Esc")
        # the main loop grows with each milestone, and every key pays to scan it
        self.assertLess(one["x86"] - esc["x86"], 300_000, "a letter: press and release")
        self.assertLess(two["x86"] - one["x86"], 300_000, "a second letter")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        text = "hello world 42"
        q = qemu.boot(build.build_image(PROG.code(), "cranium", outdir=TMP),
                      keys=cranium.qemu_keys(text + "\x1b"))
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(line=text))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())
        self.assertEqual(q.screen_text()[24][:len(text) + 3], "> " + text + "_")


def panel(text):
    """The panel with a reply on row 22."""
    return ("", "", text)


NOT_A_COMMAND = panel("?")      # the panel after Enter on a line that is not a command


class LineEditing(ScreenCase):
    def test_backspace(self):
        self.assertScreen(typing("\b\bab\bc\b\b\b\bz\x1b"), line="z")
        self.assertScreen(typing("hello\b\x1b"), line="hell")
        self.assertScreen(typing("a\b\x1b"), line="")

    def test_backspace_on_an_empty_line_does_nothing(self):
        self.assertScreen(typing("\b\b\b\x1b"), line="")

    def test_enter_answers_and_empties_the_line(self):
        r = typing("jello world\n\x1b", idle=1)
        self.assertScreen(r, panel=NOT_A_COMMAND)

    def test_enter_on_an_empty_line(self):
        self.assertScreen(typing("\n\x1b"))           # an empty line empties the panel
        self.assertScreen(typing("x\n\n\x1b"))

    def test_typing_after_enter(self):
        self.assertScreen(typing("abc\nxy\bz\x1b"), line="xz", panel=NOT_A_COMMAND)

    def test_a_full_line_still_takes_backspace_and_enter(self):
        full = LONG[:cranium.LINE_MAX]
        self.assertScreen(typing(LONG[:80] + "\bq\x1b"), line=full[:-1] + "q")
        self.assertScreen(typing(LONG[:80] + "\b\bq\nab\x1b"), line="ab", panel=NOT_A_COMMAND)

    def test_costs(self):
        a = typing("a\x1b", mem=None)
        back = typing("a\b\x1b", mem=None)
        enter = typing("a\n\x1b", mem=None)
        enter20 = typing("x" * 20 + "\n\x1b", mem=None)
        x20 = typing("x" * 20 + "\x1b", mem=None)
        self.assertLess(back["x86"] - a["x86"], 300_000, "Backspace")
        self.assertLess(enter["x86"] - a["x86"], 1_000_000, "Enter on a 1-letter line")
        self.assertLess(enter20["x86"] - x20["x86"], 1_000_000, "Enter on a 20-letter line")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        q = qemu.boot(build.build_image(PROG.code(), "cranium", outdir=TMP),
                      keys=cranium.qemu_keys("jellp\bo\nab\x1b"))
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(line="ab", panel=NOT_A_COMMAND))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())


class Shell(ScreenCase):
    def test_commands(self):
        for text, reply in [("help", cranium.HELP), ("ver", cranium.TITLE), ("xyz", "?"), ("h", "?"),
                            ("hq", "?"), ("he", cranium.HELP), ("vxyz", cranium.TITLE), ("9", "?"),
                            (" help", "?"), ("e", "?")]:
            with self.subTest(line=text):
                self.assertScreen(typing(text + "\n\x1b"), panel=panel(reply))

    def test_clear_and_an_empty_line_empty_the_panel(self):
        self.assertScreen(typing("help\nclear\n\x1b"))
        self.assertScreen(typing("ver\n\n\x1b"))
        self.assertScreen(typing("ver\nc\n\x1b"))

    def test_a_long_line_and_a_full_line(self):
        self.assertScreen(typing("help me with this\n\x1b"), panel=panel(cranium.HELP))
        self.assertScreen(typing("h" * 80 + "\n\x1b"), panel=panel("?"))
        self.assertScreen(typing("v" * 80 + "\nab\x1b"), line="ab", panel=panel(cranium.TITLE))

    def test_halt(self):
        r = typing("halt\n")
        self.assertScreen(r, panel=panel("halted"))
        self.assertEqual([o for o in r["out"] if o[0] != 0x3F8], [[DEBUG_PORT, b] for b in (cranium.TITLE + "\n").encode()])

    def test_reboot_writes_0xfe_to_port_0x64(self):
        r = typing("reboot\n")
        self.assertEqual(r["out"][-1], [0x64, 0xFE])
        self.assertScreen(r, status=0xFE)

    def test_the_program_runs_its_own_inputs(self):
        r = run(PROG, inputs=cranium.SIM_INPUTS)
        self.assertScreen(r, panel=panel("halted"), clock="12:34:56", mem="3C00")

    def test_costs(self):
        esc = typing("\x1b", mem=None)
        a = typing("a\x1b", mem=None)
        help_ = typing("help\n\x1b", mem=None)
        help_typed = typing("help\x1b", mem=None)
        self.assertLess(len(PROG.code()) - cranium.BOOT_BYTES(PROG), 16_384, "main loop under 16 KB")
        self.assertLess(a["x86"] - esc["x86"], 300_000, "a letter: press and release")
        self.assertLess(help_["x86"] - help_typed["x86"], 600_000, "Enter, running help")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        img = build.build_image(PROG.code(), "cranium", outdir=TMP)
        q = qemu.boot(img, keys=cranium.qemu_keys("help\nvez\br\n\x1b"))
        self.assertEqual(q.keys_sent, 12)
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(panel=panel(cranium.TITLE)))
        q = qemu.boot(img, keys=cranium.qemu_keys("help\nhalt\n"))
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(panel=panel("halted")))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())
        q = qemu.boot(img, keys=cranium.qemu_keys("ver\nreboot\n"), timeout=20)
        self.assertTrue(q.exited, "QEMU resets, and exits under -no-reboot")
        self.assertEqual(q.keys_sent, 11)


def clock_typing(text, clock, **kw):
    inputs = cranium.key_inputs(cranium.scancodes(text))
    inputs[0x71] = bytes(clock)
    return run(PROG, inputs=inputs, **kw)


class Clock(ScreenCase):
    def test_time_shows_the_bcd_registers(self):
        r = clock_typing("time\n\x1b", [0x12, 0x34, 0x56])
        self.assertScreen(r, clock="12:34:56")
        self.assertEqual([o for o in r["out"] if o[0] == 0x70], [[0x70, 4], [0x70, 2], [0x70, 0]])

    def test_every_digit(self):
        for regs, text in [([0x00, 0x00, 0x00], "00:00:00"), ([0x23, 0x59, 0x59], "23:59:59"),
                           ([0x09, 0x10, 0x01], "09:10:01"), ([0x19, 0x48, 0x37], "19:48:37"),
                           ([0x20, 0x26, 0x15], "20:26:15")]:
            with self.subTest(text=text):
                self.assertScreen(clock_typing("time\n\x1b", regs), clock=text)

    def test_time_again_and_other_commands_after_it(self):
        r = clock_typing("time\ntime\nver\nab\x1b", [0x23, 0x59, 0x09, 0x00, 0x01, 0x02])
        self.assertScreen(r, clock="00:01:02", line="ab", panel=panel(cranium.TITLE))

    def test_costs(self):
        t = clock_typing("time\x1b", [0x23, 0x59, 0x59], mem=None)
        tn = clock_typing("time\n\x1b", [0x23, 0x59, 0x59], mem=None)
        self.assertLess(tn["x86"] - t["x86"], 1_000_000, "Enter with time, 23:59:59")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        q = qemu.boot(build.build_image(PROG.code(), "cranium", outdir=TMP), keys=cranium.qemu_keys("time\n\x1b"),
                      extra=["-rtc", "base=2026-03-04T12:34:05"])
        self.assertTrue(q.halted)
        self.assertEqual(q.screen_text()[23][cranium.CLOCK:cranium.CLOCK + 6], "12:34:")
        seconds = q.screen_text()[23][cranium.CLOCK + 6:]
        self.assertTrue(seconds.isdigit() and 5 <= int(seconds) < 40, seconds)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(clock="12:34:" + seconds))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())


class MemoryAndSerial(ScreenCase):
    def test_mem_shows_two_registers_in_hex(self):
        r = clock_typing("mem\n\x1b", [0x3C, 0x00])
        self.assertScreen(r, mem="3C00")
        self.assertEqual([o for o in r["out"] if o[0] == 0x70], [[0x70, 0x18], [0x70, 0x17]])

    def test_every_byte_in_hex(self):
        for b in range(256):
            r = clock_typing("mem\n\x1b", [b, b ^ 0xFF])
            got = bytes(r["peek"][0][23 * 160 + 2 * cranium.MEM:23 * 160 + 2 * cranium.MEM + 8:2]).decode()
            self.assertEqual(got, f"{b:02X}{b ^ 0xFF:02X}")

    def test_mem_then_time_then_another_command(self):
        r = clock_typing("mem\ntime\nver\nmem\nx\x1b", [0xFF, 0xFE, 0x01, 0x02, 0x03, 0x7C, 0x00])
        self.assertScreen(r, mem="7C00", clock="01:02:03", line="x")

    def test_the_banner_goes_to_the_serial_port_too(self):
        r = typing("\x1b")
        self.assertEqual(bytes(v for port, v in r["out"] if port == 0x3F8).decode(), cranium.TITLE + "\n")
        self.assertEqual(r["out"][-1], [DEBUG_PORT, ord("\n")], "the debug port's newline comes last")

    def test_costs(self):
        m = clock_typing("mem\x1b", [0xFF, 0xFF], mem=None)
        mn = clock_typing("mem\n\x1b", [0xFF, 0xFF], mem=None)
        self.assertLess(mn["x86"] - m["x86"], 2_500_000, "Enter with mem, FFFF")
        self.assertLess(len(PROG.code()) - cranium.BOOT_BYTES(PROG), 16_384, "main loop under 16 KB")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        img = build.build_image(PROG.code(), "cranium", outdir=TMP)
        for megabytes, text in ((16, "3C00"), (32, "7C00")):
            q = qemu.boot(img, keys=cranium.qemu_keys("mem\n\x1b"), extra=["-m", str(megabytes)])
            self.assertTrue(q.halted)
            self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(mem=text))
            self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())
            self.assertEqual(q.serial_out.decode(), cranium.TITLE + "\n")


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
        build.write_profile(PROG, path)
        with open(path) as f:
            self.assertEqual(json.load(f)["stop"], "limit", "with no keys it waits for Esc for ever")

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
