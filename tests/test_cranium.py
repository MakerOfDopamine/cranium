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


def expected_screen(line="", panel=(), cursor_colour=0x07, clock="", mem="", answer=None):
    """The whole screen as it should be: title, panel rows (texts), the input row holding `line`,
    and the clock's, the memory size's and calc's answer (a number) on row 23."""
    s = bytearray([0, 0x07] * 2000)
    r23 = 23 * 160
    for col in (cranium.CMOS, cranium.CMOS + 1, cranium.CMOS + 3, cranium.CMOS + 5, cranium.CMOS + 7):
        s[r23 + 2 * col + 1] = 0                  # the clock chip's working cells, black on black
    for col in range(cranium.ANSWER + 3, cranium.ANSWER + 6):
        s[r23 + 2 * col + 1] = 0                  # calc's countdowns' zero cells, black on black
    if answer is not None:                        # right-aligned; leading zeros are blank (0)
        for i, ch in enumerate(f"{answer:>3}"):
            s[r23 + 2 * (cranium.ANSWER + i)] = 0 if ch == " " else ord(ch)
    s[r23 + 2 * (cranium.CMOS + 1)] = 0x70
    for i, ch in enumerate(clock):
        s[r23 + 2 * (cranium.CLOCK + i)] = ord(ch)
    for i, ch in enumerate(mem):
        s[r23 + 2 * (cranium.MEM + i)] = ord(ch)
    for i, ch in enumerate(cranium.TITLE):
        s[2 * i] = ord(ch)
    for r, text in enumerate(panel):
        for i, ch in enumerate(text):        # a reply's space is left 0; bytes (echo's text) are as given
            s[(cranium.PANEL + r) * 160 + 2 * i] = ch if isinstance(text, bytes) else 0 if ch == " " else ord(ch)
    s[(cranium.PANEL + 3) * 160 + 1] = 0
    s[cranium.TOP[0] * 160 + 2 * cranium.TOP[1] + 1] = 0      # the top mark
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
        idle1 = run(cranium.build(probe=1), inputs=cranium.key_inputs([0x1E], idle=1), mem=None)
        idle = run(cranium.build(probe=1), inputs=cranium.key_inputs([0x1E], idle=101), mem=None)
        two = run(cranium.build(probe=2), inputs=cranium.key_inputs([0x1E, 0x9E]), mem=None)
        # the exact wait (ISSUES 19.1): the first idle poll also enters the loop, so count from one
        self.assertEqual((idle["x86"] - idle1["x86"]) / 100, 516, "x86 per idle poll")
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
        idle1 = typing("a\x1b", idle=1, mem=None)
        idle = typing("a\x1b", idle=51, mem=None)
        # a press, its release and Esc are read (Esc halts before its release): 3 x 50 idle polls
        self.assertEqual((idle["x86"] - idle1["x86"]) / 150, 516, "x86 per idle poll")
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
                            ("hq", "?"), ("he", "?"), ("vxyz", "?"), ("9", "?"),
                            (" help", "?"), ("e", "?")]:
            with self.subTest(line=text):
                self.assertScreen(typing(text + "\n\x1b"), panel=panel(reply))

    def test_whole_words_only(self):
        """Every command runs on its exact word. Every proper prefix, every one-letter
        extension, the word with two neighbouring letters swapped, and the word with a space
        after it answer "?" and do nothing else: no reboot, no halt, no clock, no memory size."""
        words = ["help", "ver", "clear", "halt", "reboot", "time", "mem"]
        regs = [0x02, 0x12, 0x34, 0x56]           # register B (BCD, 24-hour), then the time
        runs = {"help": dict(panel=panel(cranium.HELP)), "ver": dict(panel=panel(cranium.TITLE)),
                "clear": {}, "halt": dict(panel=panel("halted")), "reboot": dict(status=0xFE),
                "time": dict(clock="12:34:56"), "mem": dict(mem="0212")}
        for word in words:
            with self.subTest(line=word):
                r = clock_typing(word + "\n\x1b", regs, mem=None)
                self.assertScreen(r, **runs[word])
                self.assertEqual(r["out"][-1] == [0x64, 0xFE], word == "reboot")
        near = set()
        for word in words:
            near |= {word[:i] for i in range(1, len(word))}
            near |= {word + ch for ch in "abcdefghijklmnopqrstuvwxyz0 "}
            near |= {word[:i] + word[i + 1] + word[i] + word[i + 2:] for i in range(len(word) - 1)}
            near.add(word + " x")
        near -= set(words)
        for text in sorted(near):
            with self.subTest(line=text):
                r = clock_typing(text + "\n\x1b", regs, mem=None)
                self.assertScreen(r, panel=NOT_A_COMMAND)
                self.assertNotEqual(r["out"][-1], [0x64, 0xFE], "no reboot")

    def test_clear_and_an_empty_line_empty_the_panel(self):
        self.assertScreen(typing("help\nclear\n\x1b"))
        self.assertScreen(typing("ver\n\n\x1b"))
        self.assertScreen(typing("ver\nc\n\x1b"), panel=NOT_A_COMMAND)

    def test_a_long_line_and_a_full_line(self):
        self.assertScreen(typing("help me with this\n\x1b"), panel=NOT_A_COMMAND)
        self.assertScreen(typing("h" * 80 + "\n\x1b"), panel=panel("?"))
        self.assertScreen(typing("v" * 80 + "\nab\x1b"), line="ab", panel=NOT_A_COMMAND)

    def test_halt(self):
        r = typing("halt\n")
        self.assertScreen(r, panel=panel("halted"))
        self.assertEqual([o for o in r["out"] if o[0] != 0x3F8],
                         [[0x64, 0xAE], [0x64, 0xA7]] + [[DEBUG_PORT, b] for b in (cranium.TITLE + "\n").encode()],
                         "the keyboard controller's commands at boot (ISSUES 19), then the banner")

    def test_reboot_writes_0xfe_to_port_0x64(self):
        r = typing("reboot\n")
        self.assertEqual(r["out"][-1], [0x64, 0xFE])
        self.assertScreen(r, status=0xFE)

    def test_the_program_runs_its_own_inputs(self):
        r = run(PROG, inputs=cranium.SIM_INPUTS)
        self.assertScreen(r, panel=panel("halted"), clock="12:34:56", mem="3C00", answer=14)

    def test_costs(self):
        esc = typing("\x1b", mem=None)
        a = typing("a\x1b", mem=None)
        help_ = typing("help\n\x1b", mem=None)
        help_typed = typing("help\x1b", mem=None)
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


class Arguments(ScreenCase):
    """Milestone 9: a word that takes an argument needs exactly one space after it; "echo " shows
    the rest of the line on row 22, as typed (a space is a 0x20 there, not a 0)."""

    def test_echo(self):
        for arg in ("hello world 42", "x", "1 2 3", " two spaces", "abcdefghijklmnopqrstuvwxyz0123456789"):
            with self.subTest(arg=arg):
                self.assertScreen(typing("echo " + arg + "\n\x1b", idle=1), panel=("", "", arg.encode()))

    def test_echo_every_key_and_runs_of_spaces(self):
        # every character the keyboard types (the keypad's + - * and the main '-' too), and
        # spaces anywhere in the argument, at the end of it, or as all of it
        every = "abcdefghijklmnopqrstuvwxyz0123456789 +-*"
        for arg in (every, every[::-1], "  a  b  ", " " * 70, "*" * 70):
            with self.subTest(arg=arg):
                self.assertScreen(typing("echo " + arg + "\n\x1b"), panel=("", "", arg.encode()))
        codes = cranium.scancodes("echo a") + [0x0C, 0x8C, 0x0D, 0x8D] + cranium.scancodes("b\n\x1b")
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes)), panel=("", "", b"a-+b"))

    def test_echo_with_nothing_empties_the_panel(self):
        self.assertScreen(typing("ver\necho \n\x1b"))
        self.assertScreen(typing("echo \nab\x1b"), line="ab")

    def test_the_word_alone_and_near_words_answer_a_question_mark(self):
        for text in ("echo", "echox", "ech", "ech o", "ecoh", "echo2", " echo x", "help ", "reboot now", "ver x"):
            with self.subTest(line=text):
                r = typing(text + "\n\x1b")
                self.assertScreen(r, panel=NOT_A_COMMAND)

    def test_a_full_line(self):
        # 70 characters of argument: the text passes the reply switch's two cells on row 22,
        # which is why echo runs after that switch
        arg = (LONG * 2)[:cranium.LINE_MAX - 5]
        self.assertEqual(len(arg), 70)
        self.assertScreen(typing("echo " + arg + "\n\x1b"), panel=("", "", arg.encode()))
        self.assertScreen(typing("echo " + arg + "xyz\n\x1b"), panel=("", "", arg.encode()))   # refused letters

    def test_commands_after_echo(self):
        self.assertScreen(typing("echo hi\nver\n\x1b"), panel=panel(cranium.TITLE))
        self.assertScreen(typing("echo hi\nab\bc\x1b"), line="ac", panel=("", "", b"hi"))
        self.assertScreen(typing("echo hi\necho\n\x1b"), panel=NOT_A_COMMAND)
        self.assertScreen(typing("echo hi\necho ho\n\x1b"), panel=("", "", b"ho"))
        self.assertScreen(typing("help\necho a\n\x1b"), panel=("", "", b"a"))

    def test_costs(self):
        empty = typing("echo \x1b", mem=None)
        empty_n = typing("echo \n\x1b", mem=None)
        a, a_n = typing("echo a\x1b", mem=None), typing("echo a\n\x1b", mem=None)
        # measured 18 Dec: 7,355 x86 per unit of the letter's value (97 units for 'a'), as planned
        # (ROADMAP.md milestone 9: 56 + 22 x 334 per unit, about 7,400)
        per_unit = ((a_n["x86"] - a["x86"]) - (empty_n["x86"] - empty["x86"])) / ord("a")
        self.assertTrue(7000 < per_unit < 7800, per_unit)

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        q = qemu.boot(build.build_image(PROG.code(), "cranium", outdir=TMP), keys=cranium.qemu_keys("echo hi\n\x1b"))
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(panel=("", "", b"hi")))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())
        self.assertEqual(q.screen_text()[22], "hi")
        every = "abcdefghijklmnopqrstuvwxyz0123456789 +-*"
        q = qemu.boot(build.build_image(PROG.code(), "cranium", outdir=TMP), keys=cranium.qemu_keys("echo " + every + "\n\x1b"))
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(panel=("", "", every.encode())))


def disk_typing(text, sectors, busy=0, files=None, **kw):
    """Type text into the OS in the simulator, with the disk's two ports fed for reading these
    sectors in this order (cranium.disk_inputs)."""
    inputs = cranium.key_inputs(cranium.scancodes(text))
    inputs.update(cranium.disk_inputs(sectors, busy=busy, files=files))
    return run(PROG, inputs=inputs, **kw)


def sectors_asked(r):
    """The sector numbers the program wrote to port 0x1F3, in order."""
    return [v for port, v in r["out"] if port == 0x1F3]


def ide_writes(r):
    return [o for o in r["out"] if 0x1F0 <= o[0] <= 0x1F7]


def shown(name, files=None):
    """The panel as a file shows it: its three lines, as bytes (a space is 0x20, the rest 0)."""
    lines = list((files or cranium.FILES)[name])
    return tuple(line.encode() for line in lines + [""] * (3 - len(lines)))


class Files(ScreenCase):
    """Milestone 10: ls and cat read disk sectors through the IDE ports. The simulator has no disk
    (ISSUES 1.1.2.4): the tests feed the status and data ports and check which sectors the
    program asked for; only QEMU proves a whole read."""

    def test_cat_shows_each_file(self):
        for i, name in enumerate(cranium.FILES):
            with self.subTest(name=name):
                r = disk_typing("cat " + name + "\n\x1b", [cranium.TABLE, cranium.FIRST_FILE + i], busy=3)
                self.assertScreen(r, panel=shown(name))
                self.assertEqual(sectors_asked(r), [cranium.TABLE, cranium.FIRST_FILE + i])

    def test_the_read_command(self):
        r = disk_typing("ls\n\x1b", [cranium.LISTING])
        self.assertEqual(ide_writes(r), [[0x1F2, 1], [0x1F4, 0], [0x1F5, 0], [0x1F6, 0xE0],
                                         [0x1F3, cranium.LISTING], [0x1F7, 0x20]])

    def test_ls(self):
        r = disk_typing("ls\n\x1b", [cranium.LISTING], busy=5)
        self.assertScreen(r, panel=(b"readme  notes  hello",))
        self.assertEqual(sectors_asked(r), [cranium.LISTING])

    def test_names_that_are_not_files(self):
        """A prefix of a name, a name with a letter more, a name with a space after it, no name:
        "?" after reading the table only."""
        for name in ("read", "readmex", "readme ", " readme", "", "nosuch", "hell", "helloo", "a", "1234567", "readme2"):
            with self.subTest(name=name):
                r = disk_typing("cat " + name + "\n\x1b", [cranium.TABLE])
                self.assertScreen(r, panel=NOT_A_COMMAND)
                self.assertEqual(sectors_asked(r), [cranium.TABLE])

    def test_the_words_alone_or_near(self):
        for text in ("cat", "ls ", "lsx", "l", "ca", "catx readme", "ls readme", " ls", "cta readme"):
            with self.subTest(line=text):
                r = disk_typing(text + "\n\x1b", [])
                self.assertScreen(r, panel=NOT_A_COMMAND)
                self.assertEqual(ide_writes(r), [], "no disk read")

    def test_seven_letters_and_sixteen_files(self):
        files = {f"file{i:03}": (f"text {i}", "", f"end {i}") for i in range(15)}
        files["z"] = ("zed",)
        for name in ("file000", "file014", "file007", "z"):
            with self.subTest(name=name):
                k = list(files).index(name)
                r = disk_typing("cat " + name + "\n\x1b", [cranium.TABLE, cranium.FIRST_FILE + k], files=files)
                self.assertScreen(r, panel=shown(name, files))
                self.assertEqual(sectors_asked(r), [cranium.TABLE, cranium.FIRST_FILE + k])
        r = disk_typing("cat file0000\n\x1b", [cranium.TABLE], files=files)     # 8 letters
        self.assertScreen(r, panel=NOT_A_COMMAND)

    def test_commands_after_cat_and_ls(self):
        tl = [cranium.TABLE, cranium.FIRST_FILE]
        r = disk_typing("cat readme\ncat notes\n\x1b", tl + [cranium.TABLE, cranium.FIRST_FILE + 1])
        self.assertScreen(r, panel=shown("notes"))
        r = disk_typing("cat readme\nhelp\n\x1b", tl)
        self.assertScreen(r, panel=panel(cranium.HELP))
        r = disk_typing("ls\necho hi\nab\x1b", [cranium.LISTING])
        self.assertScreen(r, line="ab", panel=("", "", b"hi"))
        r = disk_typing("cat nosuch\nls\n\x1b", [cranium.TABLE, cranium.LISTING])
        self.assertScreen(r, panel=(b"readme  notes  hello",))
        inputs = cranium.key_inputs(cranium.scancodes("cat hello\ntime\n\x1b"))
        inputs.update(cranium.disk_inputs([cranium.TABLE, cranium.FIRST_FILE + 2]))
        inputs[0x71] = bytes([0x02, 0x12, 0x34, 0x56])
        self.assertScreen(run(PROG, inputs=inputs), clock="12:34:56", panel=())   # time empties the panel

    def test_more_names_that_are_not_files(self):
        """Names with characters no file name has (+ - * and a space inside), two spaces after
        the word, a name the length of the whole line."""
        for name in ("+", "-", "*", "read me", "readme+", " ", "  readme", "x" * 70):
            with self.subTest(name=name):
                r = disk_typing("cat " + name + "\n\x1b", [cranium.TABLE])
                self.assertScreen(r, panel=NOT_A_COMMAND)
                self.assertEqual(sectors_asked(r), [cranium.TABLE])

    def test_typing_clear_and_ls_after_cat(self):
        tl = [cranium.TABLE, cranium.FIRST_FILE]
        self.assertScreen(disk_typing("cat readme\nab\bc\x1b", tl), line="ac", panel=shown("readme"))
        self.assertScreen(disk_typing("cat notes\nclear\nxy\x1b", [cranium.TABLE, cranium.FIRST_FILE + 1]), line="xy")
        self.assertScreen(disk_typing("cat readme\n\n\x1b", tl))             # an empty line empties it too
        self.assertScreen(disk_typing("ls\ncat readme\n\x1b", [cranium.LISTING] + tl), panel=shown("readme"))
        self.assertScreen(disk_typing("cat readme\ncat readm\n\x1b", tl + [cranium.TABLE]), panel=NOT_A_COMMAND)
        self.assertScreen(disk_typing("cat readme\necho x\n\x1b", tl), panel=("", "", b"x"))
        self.assertScreen(disk_typing("cat hello\ncalc 6*7\n\x1b", [cranium.TABLE, cranium.FIRST_FILE + 2]), answer=42)

    def disk_run(self, text, status, data):
        """Type text with the disk's status port and data port fed as given."""
        inputs = cranium.key_inputs(cranium.scancodes(text))
        inputs[0x1F7], inputs[0x1F0] = bytes(status), bytes(data)
        return run(PROG, inputs=inputs)

    def test_a_slow_drive_and_other_status_values(self):
        """The wait polls until the status is exactly 0x58 (ISSUES 1.1.2.1): 2,000 busy polls, and
        status values with the error bit or other bits set before it, change nothing."""
        s = cranium.disk_sectors()
        for status in ([cranium.DISK_BUSY] * 2000 + [cranium.DISK_READY]) * 2, \
                [0x51, 0x21, 0x01, 0x59, 0x5A, 0x50, 0x08, 0xD8, 0x00, 0xFF, 0x58, 0x58]:
            r = self.disk_run("cat readme\n\x1b", status, s[cranium.TABLE] + s[cranium.FIRST_FILE])
            self.assertScreen(r, panel=shown("readme"))

    def test_every_byte_value_in_a_sector(self):
        # the sector goes into the screen as it comes: bytes 0 to 15 on row 19 after the top
        # mark, the rest on rows 20 to 22; no colour changes
        s = cranium.disk_sectors()
        r = self.disk_run("cat readme\n\x1b", [0x58, 0x58], s[cranium.TABLE] + bytes(range(256)))
        scr = bytes(r["peek"][0])
        self.assertEqual(scr[19 * 160 + 128:19 * 160 + 160:2], bytes(range(16)))
        self.assertEqual(scr[20 * 160:23 * 160:2], bytes(range(16, 256)))
        self.assertEqual(scr[19 * 160 + 129:23 * 160:2], bytes([0x07]) * 256)

    def test_only_the_name_bytes_of_an_entry_are_compared(self):
        """Any bytes in an entry's length and spare fields, and entries of random bytes, change
        nothing; an entry that matches gives its own start sector."""
        import random
        s = cranium.disk_sectors()
        table, rng = bytearray(s[cranium.TABLE]), random.Random(1)
        for e in range(cranium.ENTRIES):            # a file's entry: after its sector; the rest: all
            for k in range(cranium.NAME_CELLS + 1 if e < len(cranium.FILES) else 0, cranium.ENTRY):
                table[cranium.ENTRY * e + k] = rng.randrange(256)
        table[cranium.ENTRY * 15:cranium.ENTRY * 15 + 10] = b"zz_`````" + bytes([cranium.FIRST_FILE + 2, 1])
        for i, name in enumerate(list(cranium.FILES) + ["zz", "nosuch"]):
            with self.subTest(name=name):
                sector = {"zz": cranium.FIRST_FILE + 2, "nosuch": None}.get(name, cranium.FIRST_FILE + i)
                r = self.disk_run("cat " + name + "\n\x1b", [0x58, 0x58], bytes(table) + s.get(sector, b""))
                self.assertScreen(r, panel=shown("hello" if name == "zz" else name) if sector else NOT_A_COMMAND)
                self.assertEqual(sectors_asked(r), [cranium.TABLE] + ([sector] if sector else []))

    def test_the_layout_on_the_disk(self):
        tail = cranium.DISK_TAIL
        self.assertEqual(len(tail), (cranium.TABLE + 1 - cranium.FIRST_FILE) * 512)
        self.assertEqual(tail[1::2], bytes(len(tail) // 2), "the high byte of every word is 0")
        table = tail[(cranium.TABLE - cranium.FIRST_FILE) * 512::2]
        self.assertEqual(table[:16], b"readme_`" + bytes([cranium.FIRST_FILE, 1]) + bytes(6))
        with self.assertRaises(ValueError):
            cranium.disk_sectors({"toolongname": ("x",)})
        with self.assertRaises(ValueError):
            cranium.disk_sectors({"x": ("a", "b", "c", "d")})
        with self.assertRaises(ValueError):
            cranium.disk_sectors({"x": ("y" * 81,)})

    def test_costs(self):
        ls, ls_n = disk_typing("ls\x1b", [], mem=None), disk_typing("ls\n\x1b", [cranium.LISTING], mem=None)
        cat, cat_n = (disk_typing("cat readme\x1b", [], mem=None),
                      disk_typing("cat readme\n\x1b", [cranium.TABLE, cranium.FIRST_FILE], mem=None))
        busy = disk_typing("ls\n\x1b", [cranium.LISTING], busy=10, mem=None)
        # measured 18 Dec (simulator): ls 540,425 x86; cat readme 9,715,004 (the lookup 9.1 million);
        # 1,460 per poll that finds the drive busy. After the guarded lookup (ISSUES 3.1.2, the
        # same night): cat readme about 1.9 million, so its limit was lowered from 12 million
        self.assertLess(ls_n["x86"] - ls["x86"], 700_000, "Enter with ls")
        self.assertLess(cat_n["x86"] - cat["x86"], 2_500_000, "Enter with cat readme")
        self.assertEqual((busy["x86"] - ls_n["x86"]) / 10, 1460, "x86 per busy poll")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        img = build.build_image(PROG.code(), "cranium-disk", outdir=TMP, tail=cranium.DISK_TAIL)
        for keys, want in (("cat readme\n\x1b", shown("readme")), ("ls\n\x1b", (b"readme  notes  hello",)),
                           ("cat nosuch\n\x1b", NOT_A_COMMAND), ("cat notes\ncat hello\n\x1b", shown("hello"))):
            with self.subTest(keys=keys):
                q = qemu.boot(img, keys=cranium.qemu_keys(keys))
                self.assertTrue(q.halted)
                self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(panel=want))
                self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu_typing_after_ls_and_cat(self):
        img = build.build_image(PROG.code(), "cranium-disk", outdir=TMP, tail=cranium.DISK_TAIL)
        q = qemu.boot(img, keys=cranium.qemu_keys("ls\ncat readme\nab\x1b"))
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(line="ab", panel=shown("readme")))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu_the_high_bytes_are_never_read(self):
        # each ',' on port 0x1F0 gives the low byte of a 16-bit word (ISSUES 1.1.2): random high
        # bytes in every word of the files' sectors change nothing
        import random
        rng, tail = random.Random(7), bytearray(cranium.DISK_TAIL)
        for i in range(1, len(tail), 2):
            tail[i] = rng.randrange(256)
        img = build.build_image(PROG.code(), "cranium-high", outdir=TMP, tail=bytes(tail))
        q = qemu.boot(img, keys=cranium.qemu_keys("ls\ncat notes\n\x1b"))
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(panel=shown("notes")))


def calc_value(expr):
    """What calc shows for an expression: its own machine, in Python (ROADMAP.md milestone 11).
    None for "?". Every operator needs a number after it; only the first number may be left out,
    and is then 0 (ISSUES 27)."""
    acc, term, num, after_op = 0, 1, 0, False
    for ch in expr + "_":
        if ch.isdigit():
            num, after_op = (num * 10 + int(ch)) % 256, False
        elif ch in "*x+-_":
            if after_op:
                return None
            after_op = True
            term, num = term * num % 256, 0
            if ch in "+-_":
                acc, term = (acc + term) % 256, (255 if ch == "-" else 1)
        else:
            return None
    return acc


class Calc(ScreenCase):
    """Milestone 11: calc works out + - * (and x for times) on numbers 0 to 255, wrapping, with
    * first, and shows the answer on row 23 until the next calc."""
    EXPRESSIONS = {"2+3*4": 14, "7": 7, "": 0, "10*10+5": 105, "255": 255, "9-4": 5, "2*3*4+5*6-1": 53,
                   "100+100+100": 44, "3-5": 254, "12*12": 144, "200-45*3": 65, "15*17": 255,
                   "2x3": 6, "-3": 253, "256": 0, "0": 0, "99": 99,
                   "2+a": None, "12a3": None, "1 + 2": None, "a": None,
                   # an operator needs a number after it (ISSUES 27); the first one may be left out
                   "2*-3": None, "2x-3": None, "1**2": None, "1--2": None, "1-+2": None, "2*+3": None,
                   "1++2": None, "2+x": None, "1+": None, "2*": None, "2-": None, "+": None, "-": None,
                   "*": None, "+3": 3, "*3": 0, "x3": 0, "-0": 0, "0*-1": None}

    def test_expressions(self):
        for expr, want in self.EXPRESSIONS.items():
            with self.subTest(expr=expr):
                self.assertEqual(calc_value(expr), want, "the test's own model")
                r = typing("calc " + expr + "\n\x1b")
                if want is None:
                    self.assertScreen(r, panel=NOT_A_COMMAND)
                else:
                    self.assertScreen(r, answer=want)

    def test_a_long_expression(self):
        expr = "1+2*3-4+5*6*7+8-9+" * 3 + "123"           # 57 characters
        self.assertEqual(len("calc " + expr), 62)
        self.assertScreen(typing("calc " + expr + "\n\x1b"), answer=calc_value(expr))
        full = "9" * (cranium.LINE_MAX - 5)                   # a full line: 70 nines
        self.assertScreen(typing("calc " + full + "\n\x1b"), answer=calc_value(full))

    def test_the_word_alone_and_near_words(self):
        for text in ("calc", "calcx", "cal", "calc2", "cal 2", "clac 2"):
            with self.subTest(line=text):
                self.assertScreen(typing(text + "\n\x1b"), panel=NOT_A_COMMAND)

    def test_the_answer_stays_until_the_next_calc(self):
        inputs = cranium.key_inputs(cranium.scancodes("calc 6*7\ntime\nver\ncalc 2+a\n\x1b"))
        inputs[0x71] = bytes([0x02, 0x12, 0x34, 0x56])
        self.assertScreen(run(PROG, inputs=inputs), answer=42, clock="12:34:56", panel=NOT_A_COMMAND)
        self.assertScreen(typing("calc 255\ncalc 1\n\x1b"), answer=1)
        self.assertScreen(typing("calc 100\nhelp\ncalc 9\nab\x1b"), answer=9, line="ab")

    def test_the_new_keys(self):
        # the keypad's + - * type themselves; the main '-' (0x0C) types '-', '=' (0x0D) types '+'
        codes = cranium.scancodes("calc 9") + [0x0D, 0x8D] + cranium.scancodes("1") + [0x0C, 0x8C] + \
            cranium.scancodes("2*3")
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes + [0x01])), line="calc 9+1-2*3")
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes + cranium.scancodes("\n\x1b"))), answer=4)
        self.assertScreen(typing("+-*x\x1b"), line="+-*x")
        self.assertScreen(typing("help+\n\x1b"), panel=NOT_A_COMMAND)

    def test_every_digit_and_operator_key(self):
        # 1234567890 wraps to 210; the main '-' (0x0C) and '=' (0x0D, which types '+') between them
        codes = cranium.scancodes("calc 1234567890+1") + [0x0C, 0x8C] + cranium.scancodes("2") + [0x0D, 0x8D] + \
            cranium.scancodes("3-4*5x6")
        self.assertEqual(calc_value("1234567890+1-2+3-4*5x6"), 92)
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes + cranium.scancodes("\n\x1b"))), answer=92)

    def test_backspace_and_commands_after_calc(self):
        self.assertScreen(typing("calc 12\b\b34\n\x1b"), answer=34)
        self.assertScreen(typing("calc \b5\n\x1b"), panel=NOT_A_COMMAND)       # "calc5"
        self.assertScreen(typing("calc 2+3\nab\x1b"), answer=5, line="ab")
        self.assertScreen(typing("calc 2+3\nclear\n\x1b"), answer=5)
        self.assertScreen(typing("calc 9\necho a\n\x1b"), answer=9, panel=("", "", b"a"))
        self.assertScreen(disk_typing("calc 9\nls\n\x1b", [cranium.LISTING]), answer=9, panel=(b"readme  notes  hello",))

    def test_costs(self):
        # measured 18 Dec (simulator): Enter with calc 2+3*4 535,024 x86; calc 200-45*3 3,419,721
        # (the dearest of the expressions: a product started at 255 runs its loop 255 times)
        for expr, most in (("2+3*4", 700_000), ("200-45*3", 4_000_000)):
            t, tn = typing("calc " + expr + "\x1b", mem=None), typing("calc " + expr + "\n\x1b", mem=None)
            self.assertLess(tn["x86"] - t["x86"], most, expr)

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        img = build.build_image(PROG.code(), "cranium", outdir=TMP)
        q = qemu.boot(img, keys=["c", "a", "l", "c", "spc", "2", "kp_add", "3", "kp_multiply", "4", "ret", "esc"])
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(answer=14))
        self.assertEqual(q.screen_text()[23][cranium.ANSWER:cranium.ANSWER + 3], " 14")
        q = qemu.boot(img, keys=["c", "a", "l", "c", "spc", "9", "equal", "1", "minus", "2", "kp_subtract", "3", "x",
                                 "2", "ret", "esc"])     # 9+1-2-3x2
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(answer=2))
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())


class Clock(ScreenCase):
    def test_time_shows_the_bcd_registers(self):
        r = clock_typing("time\n\x1b", [0x02, 0x12, 0x34, 0x56])
        self.assertScreen(r, clock="12:34:56")
        self.assertEqual([o for o in r["out"] if o[0] == 0x70], [[0x70, 0x0B], [0x70, 4], [0x70, 2], [0x70, 0]])

    def test_time_only_in_bcd_24_hour_mode(self):
        """Register B (ISSUES 24): the time shows for 0x02, 0x03, 0x0A and 0x0B; for any other
        value `time` answers "?" and reads nothing more. B is never written."""
        for b in range(256):
            with self.subTest(b=hex(b)):
                r = clock_typing("time\n\x1b", [b, 0x12, 0x34, 0x56], mem=None)
                ok = b in (0x02, 0x03, 0x0A, 0x0B)
                self.assertScreen(r, **(dict(clock="12:34:56") if ok else dict(panel=NOT_A_COMMAND)))
                self.assertEqual([o for o in r["out"] if o[0] in (0x70, 0x71)],
                                 [[0x70, 0x0B]] + ([[0x70, 4], [0x70, 2], [0x70, 0]] if ok else []))

    def test_every_digit(self):
        for regs, text in [([0x00, 0x00, 0x00], "00:00:00"), ([0x23, 0x59, 0x59], "23:59:59"),
                           ([0x09, 0x10, 0x01], "09:10:01"), ([0x19, 0x48, 0x37], "19:48:37"),
                           ([0x20, 0x26, 0x15], "20:26:15")]:
            with self.subTest(text=text):
                self.assertScreen(clock_typing("time\n\x1b", [0x02] + regs), clock=text)

    def test_time_again_and_other_commands_after_it(self):
        r = clock_typing("time\ntime\nver\nab\x1b", [0x02, 0x23, 0x59, 0x09, 0x02, 0x00, 0x01, 0x02])
        self.assertScreen(r, clock="00:01:02", line="ab", panel=panel(cranium.TITLE))

    def test_costs(self):
        t = clock_typing("time\x1b", [0x02, 0x23, 0x59, 0x59], mem=None)
        tn = clock_typing("time\n\x1b", [0x02, 0x23, 0x59, 0x59], mem=None)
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
        r = clock_typing("mem\ntime\nver\nmem\nx\x1b", [0xFF, 0xFE, 0x02, 0x01, 0x02, 0x03, 0x7C, 0x00])
        self.assertScreen(r, mem="7C00", clock="01:02:03", line="x")

    def test_the_banner_goes_to_the_serial_port_too(self):
        r = typing("\x1b")
        self.assertEqual(bytes(v for port, v in r["out"] if port == 0x3F8).decode(), cranium.TITLE + "\n")
        self.assertEqual(r["out"][-1], [DEBUG_PORT, ord("\n")], "the debug port's newline comes last")

    def test_costs(self):
        m = clock_typing("mem\x1b", [0xFF, 0xFF], mem=None)
        mn = clock_typing("mem\n\x1b", [0xFF, 0xFF], mem=None)
        self.assertLess(mn["x86"] - m["x86"], 2_500_000, "Enter with mem, FFFF")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        img = build.build_image(PROG.code(), "cranium", outdir=TMP)
        for megabytes, text in ((16, "3C00"), (32, "7C00")):
            q = qemu.boot(img, keys=cranium.qemu_keys("mem\n\x1b"), extra=["-m", str(megabytes)])
            self.assertTrue(q.halted)
            self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(mem=text))
            self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())
            self.assertEqual(q.serial_out.decode(), cranium.TITLE + "\n")


class ExtendedKeys(ScreenCase):
    """Keys outside the typewriter keys send 0xE0 and then a byte, and some of those bytes are a
    letter's: volume up is 0xE0 0x30, 'b' is 0x30 (ISSUES 23)."""

    def test_the_byte_after_0xe0_types_nothing(self):
        for b in range(256):                        # keypad Enter (0x1C) too: OPEN-QUESTIONS 32
            with self.subTest(byte=hex(b)):
                codes = cranium.scancodes("a") + [cranium.EXTENDED, b] + cranium.scancodes("c\x1b")
                self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes), mem=None), line="ac")

    def test_keypad_enter_does_nothing(self):
        codes = cranium.scancodes("ver") + [0xE0, 0x1C, 0xE0, 0x9C] + cranium.scancodes("x\x1b")
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes, idle=2)), line="verx")

    def test_media_keys_after_a_full_line_and_after_enter(self):
        media = [0xE0, 0x30, 0xE0, 0xB0, 0xE0, 0x20, 0xE0, 0xA0, 0xE0, 0x2E, 0xE0, 0xAE]
        codes = cranium.scancodes(LONG[:80]) + media + cranium.scancodes("\b\n") + media + cranium.scancodes("k\x1b")
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes)), line="k", panel=NOT_A_COMMAND)

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu(self):
        img = build.build_image(PROG.code(), "cranium", outdir=TMP)
        q = qemu.boot(img, keys=["v", "e", "r", "volumeup", "audiomute", "volumedown", "audionext", "up", "kp_divide",
                                 "kp_enter", "a", "esc"])
        self.assertTrue(q.halted)
        self.assertEqual(q.mem[SCREEN:SCREEN + 4000], expected_screen(line="vera"))   # keypad Enter: nothing
        self.assertEqual(q.mem[cranium.HOME:cranium.HOME + cranium.HOME_CELLS], expected_home())


class OddSequences(ScreenCase):
    """Sequences the other tests do not try (checked by hand on 16 Dec, then kept)."""

    def test_releases_without_presses_and_held_keys(self):
        # releases of letters never pressed, then a held key (presses with no release) and Enter held
        codes = [0x9E, 0xB0, 0x9C, 0x8E, 0x81] + [0x2F] * 5 + [0xAF] + [0x1C] + cranium.scancodes("ab\x1b")
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes)), line="ab", panel=NOT_A_COMMAND)
        # Enter held: the first runs the line, the repeats run empty lines, which empty the panel
        codes = [0x2F] * 5 + [0x1C] * 3 + [0x9C] + cranium.scancodes("ab\x1b")
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes)), line="ab")

    def test_unknown_bytes(self):
        # keypad, F keys, Ctrl, Alt, Caps Lock, the 0xE1 of Pause, the keyboard's 0x00, 0xFA, 0xFE, 0xFF
        codes = [0x47, 0x4C, 0x3B, 0x58, 0x1D, 0x38, 0x3A, 0xE1, 0x1D, 0x45, 0xE1, 0x9D, 0xC5, 0x00, 0xFA, 0xFE, 0xFF]
        self.assertScreen(run(PROG, inputs=cranium.key_inputs(codes + cranium.scancodes("ok\x1b"))), line="ok")

    def test_repeated_enter_and_typing_after_clear(self):
        self.assertScreen(typing("ver\n\n\n\nclear\nab\bc\x1b"), line="ac")
        self.assertScreen(typing("help\nclear\n\nver\n\x1b", idle=1), panel=panel(cranium.TITLE))

    def test_commands_with_trailing_text(self):
        # a command's word followed by anything is not the command (OPEN-QUESTIONS 31)
        for text in ("ver 2", "help me", "clear all", "halted", "x help", "reboot now"):
            with self.subTest(line=text):
                r = typing(text + "\n\x1b")
                self.assertScreen(r, panel=NOT_A_COMMAND)
        self.assertScreen(clock_typing("timex\nmemory\n\x1b", [1, 2, 3, 4, 5]), panel=NOT_A_COMMAND)

    def test_time_shows_any_byte_as_two_nibbles(self):
        # the clock chip's bytes are BCD in 24-hour mode under QEMU. Anything else (binary mode,
        # 12-hour mode's PM bit) shows each nibble as '0' + nibble: 0x92 is "92", 0x3C is "3<"
        for b in range(256):
            r = clock_typing("time\n\x1b", [0x02, b, b, b], mem=None)
            got = bytes(r["peek"][0][23 * 160 + 2 * cranium.CLOCK:23 * 160 + 2 * cranium.CLOCK + 16:2]).decode("latin-1")
            d = chr(48 + b // 16) + chr(48 + b % 16)
            self.assertEqual(got, f"{d}:{d}:{d}")
            self.assertEqual(bytes(r["peek"][1]), expected_home())


class Model(ScreenCase):
    """Random key sequences in the simulator against a model of what the shell should show,
    written from the keyboard's side (ISSUES 23). Seeded, so a failure names its sequence."""

    @staticmethod
    def expect(codes, regs):
        letters = {v: k for k, v in cranium.SCANCODES.items()}
        letters.update(cranium.KEYS_ALSO)
        line, reply, clock, mem, status, regs, ext = "", None, "", "", 0, list(regs), False
        answer = None
        files, shown_panel, sectors = list(cranium.FILES), None, []     # what ls and cat show, and read
        for b in codes:
            if ext:                                 # the byte after 0xE0: nothing, keypad Enter too
                ext = False
                continue
            if b == cranium.EXTENDED:
                ext = True
            elif b in letters:
                line += letters[b] if len(line) < cranium.LINE_MAX else ""
            elif b == cranium.BACKSPACE:
                line = line[:-1]
            elif b == cranium.ESC:
                break
            elif b == cranium.ENTER:
                reply, shown_panel = None, None     # a command is its whole word, nothing more
                if line.startswith("calc "):
                    if calc_value(line[5:]) is None:
                        reply = "?"
                    else:
                        answer = calc_value(line[5:])
                elif line == "ls":
                    shown_panel = (b"  ".join(n.encode() for n in files),)
                    sectors.append(cranium.LISTING)
                elif line.startswith("cat "):
                    sectors.append(cranium.TABLE)
                    if line[4:] in files:
                        sectors.append(cranium.FIRST_FILE + files.index(line[4:]))
                        shown_panel = shown(line[4:])
                    else:
                        reply = "?"
                elif line == "time" and regs[0] in (0x02, 0x03, 0x0A, 0x0B):    # register B
                    clock = "{:02x}:{:02x}:{:02x}".format(*regs[1:4])
                    regs = regs[4:]
                elif line == "time":
                    reply, regs = "?", regs[1:]
                elif line == "mem":
                    mem = "{:02X}{:02X}".format(*regs[:2])
                    regs = regs[2:]
                elif line == "reboot":
                    status = 0xFE
                elif line in ("help", "halt"):
                    reply = cranium.HELP if line == "help" else "halted"
                elif line == "ver":
                    reply = cranium.TITLE
                elif line.startswith("echo "):
                    reply = line[5:].encode() or None     # the text on row 22; nothing empties the panel
                elif line not in ("", "clear"):
                    reply = "?"
                line = ""
                if status or reply == "halted":
                    break
        return dict(line=line, panel=shown_panel or (panel(reply) if reply else ()), status=status, clock=clock,
                    mem=mem, sectors=sectors, answer=answer)

    def test_random_sequences(self):
        import random
        letters, words = list(cranium.SCANCODES.values()), ["help", "ver", "time", "mem", "clear", "halt", "reboot", "ha", "xyz", "c", "hel", "r",
                                                    "memo", "verx", "timex", "rebootx",
                                                    "echo", "echo ", "echo hi", "echo  a1", "echox", "ech",
                                                    "ls", "ls ", "cat readme", "cat notes", "cat hello", "cat ", "cat", "cat x",
                                                    "calc 2+3*4", "calc 2+a", "calc ", "calc", "calc 7x8-9", "calc -1",
                                                    "calc 2*-3", "calc 1+", "calc +3", "calc 1**2"]
        letters += list(cranium.KEYS_ALSO)
        for seed in range(150):
            rng = random.Random(seed)
            codes = []
            for _ in range(rng.randint(1, 40)):
                r = rng.random()
                if r < 0.03:
                    codes += cranium.scancodes("".join(rng.choice("abcxyz ") for _ in range(rng.randint(70, 80))))
                    continue
                if r < 0.1:
                    codes += cranium.scancodes(rng.choice(words) + "\n")
                    continue
                sc = (rng.choice(letters) if r < 0.5 else cranium.BACKSPACE if r < 0.6 else cranium.ENTER if r < 0.7
                      else rng.randrange(0x80, 0x100) if r < 0.8 else rng.randrange(256))
                if r >= 0.9:
                    codes.append(cranium.EXTENDED)
                if sc != cranium.ESC:
                    codes += [sc, sc | 0x80] if rng.random() < 0.8 else [sc]
            if codes[-1] == cranium.EXTENDED:
                codes.append(0x48)
            codes.append(cranium.ESC)
            regs = [r for _ in range(10) for r in [rng.choice([0x02, 0x02, 0x03, 0x0A, 0x0B, 0x00, 0x06, 0x12, 0x82])] +
                    [int(f"{rng.randrange(n):02d}", 16) for n in (24, 60, 60)]]
            inputs = cranium.key_inputs(codes, idle=rng.randint(0, 2))
            inputs[0x71] = bytes(regs)
            want = self.expect(codes, regs)
            inputs.update(cranium.disk_inputs(want.pop("sectors"), busy=rng.randint(0, 2)))
            with self.subTest(seed=seed, codes=bytes(codes).hex(" ")):
                self.assertScreen(run(PROG, inputs=inputs, mem=None if seed % 2 else START_MEM), **want)

    def test_costs_after_the_optimisation_pass(self):
        # measured 16 Dec after ISSUES 1.2.1.1.1-5, 3.2.1.1 and 25: a letter 67,106 x86, Enter
        # on an empty line 193,317, boot to Esc 8,141,078. Headroom for later milestones.
        # 18 Dec, milestones 9 to 11 (simulator): a letter 68,586, Enter on an empty line
        # 283,357, boot to Esc 8,174,805. Every byte outside the key loop costs about 10 x86 per
        # Enter, and the two room-making changes about 21,000 (ISSUES 1.2.1.1.9), so the limit
        # for Enter was raised from 260,000 to 300,000 (OPEN-QUESTIONS 56); the others are as they were.
        # After the test and optimisation pass (18 Dec, OPEN-QUESTIONS 60): a letter 67,029, Enter on an
        # empty line 266,507, boot to Esc 8,172,260 (simulator). The limits are left as they were.
        esc = typing("\x1b", mem=None)
        a = typing("a\x1b", mem=None)
        enter = typing("\n\x1b", mem=None)
        # Milestone R1 (19 Dec): the limits for a letter and an empty line were lowered to 75,000
        # and 200,000 with the three loops (OPEN-QUESTIONS 62; the class Room has the rest).
        self.assertLess(esc["x86"], 8_500_000, "boot, then Esc")
        self.assertLess(a["x86"] - esc["x86"], 75_000, "a letter: press and release")
        self.assertLess(enter["x86"] - esc["x86"], 200_000, "Enter on an empty line")

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_keys_sent_with_no_gap(self):
        # keys sent back to back through the monitor (each sendkey still takes QEMU's monitor at
        # least 50 ms, far longer than any command runs, so this does not force a key to arrive
        # while a command is at work; the simulator cannot model that either)
        img = build.build_image(PROG.code(), "cranium", outdir=TMP)
        text = "mem\nhelp\ntime\nverify\nabcdefghij\b\bxy\x1b"
        q = qemu.boot(img, keys=cranium.qemu_keys(text), key_gap=0.0, hold_ms=5)
        self.assertTrue(q.halted)
        self.assertEqual(q.keys_sent, len(text))
        self.assertEqual(q.screen_text()[24][:13], "> abcdefghxy_")
        self.assertEqual(q.screen_text()[22], "?")      # "verify" is not "ver"
        self.assertEqual(q.screen_text()[23][cranium.MEM:cranium.MEM + 4], "3C00")


class Room(ScreenCase):
    """The limits that replaced the 16 KB test (milestone R1, ROADMAP.md "Room to grow";
    OPEN-QUESTIONS 62). A loop's ']' scans back over all of it on every pass, about 5 x86 a byte,
    so each loop's bytes and the cheapest thing that runs it are the same limit seen twice: the
    byte limit says which loop grew, the x86 limit catches cost that is not bytes. Figures in
    the comments are simulator measurements of 19 Dec."""

    def test_sizes(self):
        outer, line, keys = (size for _, _, size in cranium.LOOP_SPANS(PROG))
        # the whole program: 29,318 bytes; what the boot sector loads less 4 KiB of headroom
        self.assertLessEqual(len(PROG.code()), build.PROGRAM_MAX - 4096, "the whole program")
        self.assertLess(keys, 2_700, "the key loop's bytes")             # 2,316
        self.assertLess(line, 8_192, "the line loop's bytes")            # 5,657
        self.assertLess(outer, 32_768, "the outer loop's bytes (the commands' code and the line loop)")   # 15,812

    def test_costs(self):
        esc = typing("\x1b", mem=None)
        a, enter = typing("a\x1b", mem=None), typing("\n\x1b", mem=None)
        zz, zz_n = typing("zz\x1b", mem=None), typing("zz\n\x1b", mem=None)
        ver, ver_n = typing("ver\x1b", mem=None), typing("ver\n\x1b", mem=None)
        self.assertLess(a["x86"] - esc["x86"], 75_000, "a letter: press and release")          # 67,029
        self.assertLess(enter["x86"] - esc["x86"], 200_000, "Enter on an empty line")         # 154,178
        self.assertLess(zz_n["x86"] - zz["x86"], 220_000, "Enter on a word that is no command")   # 175,957
        self.assertLess(ver_n["x86"] - ver["x86"], 520_000, "Enter with ver, the cheapest command")   # 312,615

    def test_code_among_the_commands_costs_a_key_and_an_empty_line_nothing(self):
        """4,096 bytes of code that never runs, among the commands' code (build(filler=n)): a letter
        and an Enter on an empty line cost exactly what they cost without it. This fails if a
        command's code slips back into the line loop or the key loop."""
        big = cranium.build(filler=4096)
        self.assertGreaterEqual(len(big.code()) - len(PROG.code()), 4096)
        (o1, l1, k1), (o2, l2, k2) = ((s for _, _, s in cranium.LOOP_SPANS(q)) for q in (PROG, big))
        self.assertEqual((l2, k2), (l1, k1), "the line loop and the key loop are as they were")
        self.assertGreaterEqual(o2 - o1, 4096, "the filler is in the outer loop")
        for prog in (PROG, big):
            self.assertScreen(typing("ver\nab\x1b", prog=prog), line="ab", panel=panel(cranium.TITLE))
        costs = []
        for prog in (PROG, big):
            esc, a, enter = (typing(t, prog=prog, mem=None)["x86"] for t in ("\x1b", "a\x1b", "\n\x1b"))
            ver, ver_n = (typing(t, prog=prog, mem=None)["x86"] for t in ("ver\x1b", "ver\n\x1b"))
            costs.append((a - esc, enter - esc, ver_n - ver))
        self.assertEqual(costs[1][:2], costs[0][:2], "a letter, and Enter on an empty line")
        # and a command does pay for it: about 10 x86 a byte (5 skipping it, 5 scanning it back)
        self.assertGreater(costs[1][2] - costs[0][2], 9 * 4096, "Enter with ver")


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
