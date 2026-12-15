"""Cranium: the OS. ROADMAP.md lays out the milestones; this is milestone 5: the screen cleared,
a title on row 0, a prompt and a cursor on row 24, a line on the debug port, and then a line
editor: letters, digits and space typed on the keyboard appear at the cursor, Backspace takes
the last one back, Enter answers "ok" in the reply panel and empties the line. Esc halts the
machine. A full line (75 characters) refuses further letters. build(probe=n) builds milestone
3's key probe instead.

Build and run (never to the default name: a running viewer may have build/disk.img open):

    tools/build.py os/cranium.py -o cranium --report && tools/qemu.py build/cranium.img

The screen is a form with fixed places (DESIGN.md, "The screen and home"):

    row 0         title
    rows 20-22    reply panel
    row 23        column 0's colour cell is 0: the end mark for wiping the panel
    row 24        input: '>' in column 0, a zero character in column 1, text from column 2;
                  every cell after the cursor holds character 0x60 and colour 0, so the cursor's
                  colour cell and the next two cells always form a station for port 0x60
    after it      home (0xB8FA0 on): the OS's own cells, right next to the input row

The keyboard is polled (interrupts are off): status port 0x64 reads 0x1C when no byte waits,
0x1D when one does (measured in QEMU only; ISSUES 19). The wait loop subtracts 0x1C and leaves
when anything is left: a cheap test, but it trusts that exact idle value.

The cursor is not a number but a place: the first colour cell on row 24 that is 0 is the one
after the cursor's, and a scan finds it. Every pass of the main loop waits at home for a key,
goes to row 24's start (a fixed 159 cells), scans to the cursor, reads the key into the cursor's
colour cell (c+1; the station is c+1, c+2, c+3), handles it there, and scans on to home (the
first zero character cell after the cursor is home's pad). Around the cursor's character cell c:

    c-2   the character before the cursor (or the zero in column 1: the line is empty)
    c     the cursor '_'               c+1  its colour: the key is read here
    c+2   0x60, the station's port     c+3  0: the port's high byte
    c+4   0x60                         c+5  0: the switch's flag
    c+6   0x60, or home's pad (0)      c+7  0: "a letter was typed"
          when the line is full             (home's second cell when the line is full)

c+3 also marks "Backspace moved the cursor back", for the colour fix after the switch.

Backspace is all local: if c-2 holds a letter (not column 1's zero), c becomes 0x60 and c-2
the cursor. Enter, like Esc, has to reach home, which is not at a fixed distance from the
cursor: its case scans there, sets "entered" and scans back. The line is then run at home:
the panel is wiped and answers, and a walking loop wipes row 24 from the cursor leftwards to
column 1's zero.

A letter's case only adds to c (the cursor's '_' becomes the letter: 'a' is +2) and marks c+7.
After the switch, if c+6 is not the pad there is room: c+2 becomes the new cursor and c+3 its
colour. If c+6 is the pad, the line is full and c gets its '_' back: the letter is refused.
So the cursor stops at column 77 and no flag ever reaches past home's second cell.

Boot: the head walks to the screen as os/hi.py does (it lands on 0xB8001, the first colour
cell), runs straight on to home and clears it, comes back to row 0 and writes the title, then
clears every character cell after the title with a walking loop that stops on home's second
cell (0). The debug line's last byte, a newline, tells a test that the program has got this far.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from kit import Cell, Program, Station  # noqa: E402

VERSION = "0.1"
TITLE = "Cranium " + VERSION

SCREEN = 0xB8000
ROW = SCREEN + 24 * 160       # the input row
HOME = SCREEN + 4000          # the first cell after the screen
HOME_CELLS = 12               # cleared at boot: they start as 0x20/0x07, not zero
CURSOR = ord("_")
BLANK = 0x60                  # an empty cell after the cursor: character 0x60 (the port), colour 0
PANEL = 20                    # first row of the reply panel
LINE_MAX = 75                 # characters the input line holds: columns 2 to 76
IDLE = 0x1C                   # keyboard status with no byte waiting (measured in QEMU)
PROBE_KEYS = 16               # key bytes the probe shows before it halts

# Scancode set 1: press codes. A release is the press + 0x80.
SCANCODES = {"1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06, "6": 0x07, "7": 0x08,
             "8": 0x09, "9": 0x0A, "0": 0x0B,
             "q": 0x10, "w": 0x11, "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15, "u": 0x16,
             "i": 0x17, "o": 0x18, "p": 0x19,
             "a": 0x1E, "s": 0x1F, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23, "j": 0x24,
             "k": 0x25, "l": 0x26,
             "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F, "b": 0x30, "n": 0x31, "m": 0x32,
             " ": 0x39}
ESC, BACKSPACE, ENTER = 0x01, 0x0E, 0x1C
# QEMU's names for the keys, for the monitor's sendkey (tools/qemu.py boot(keys=...))
QEMU_KEYS = {" ": "spc", "\b": "backspace", "\n": "ret", "\x1b": "esc"}


def scancodes(text):
    """The bytes the keyboard sends for typing text: a press and a release per character.
    "\b" is Backspace, "\n" Enter, "\x1b" Esc."""
    codes = []
    for ch in text:
        sc = {"\b": BACKSPACE, "\n": ENTER, "\x1b": ESC}.get(ch) or SCANCODES[ch]
        codes += [sc, sc | 0x80]
    return codes


def qemu_keys(text):
    return [QEMU_KEYS.get(ch, ch) for ch in text]


def key_inputs(codes, idle=0):
    """Simulator inputs for a list of key bytes: for each, `idle` polls that find nothing, then
    one that finds a byte waiting (port 0x64), and the byte itself (port 0x60)."""
    return {0x64: bytes([IDLE] * idle + [IDLE + 1]) * len(codes), 0x60: bytes(codes)}


# What tools/build.py runs in the simulator for the profile and --report: a line typed with
# idle polls between the key bytes, then Esc (which halts).
SIM_INPUTS = key_inputs(scancodes("hello world 42\b\b43\n\x1b"), idle=3)


def build(probe=None):
    """probe: build milestone 3's key probe, which shows this many key bytes in the cursor's
    colour and halts. 0: halt once the screen is laid out."""
    p = Program()
    screen = p.frame("screen", SCREEN, lambda row, col: 2 * (80 * row + col))
    colour = p.frame("colour", SCREEN + 1, lambda row, col: 2 * (80 * row + col))
    pad = p.cell(HOME, "pad")                       # always 0: scans from the input row stop here
    end = p.cell(HOME + 1, "end")                   # always 0: the clearing walk stops here
    status = p.station(HOME + 2, 0x64, "status")    # keyboard status; also used for reboot
    wait = p.cell(HOME + 5, "wait")
    alive = p.cell(HOME + 6, "alive")               # the main loop runs while this is not 0
    entered = p.cell(HOME + 7, "entered")           # Enter was pressed: run the line
    debug = p.station(HOME + 8, 0xE9, "debug")
    count = p.cell(HOME + 11, "keys to go")

    @p.routine
    def to_screen():
        p.right(1)                                    # onto odd addresses, where the colour bytes are
        p.stride_walk(512, until=0x07, lands_at=p.cell(SCREEN + 1))

    @p.routine
    def clear_home():
        for i in range(HOME_CELLS):
            p.clear(p.cell(HOME + i))
        p.build_station(status)
        p.build_station(debug)

    @p.routine
    def title():
        for i, ch in enumerate(TITLE):
            p.set(screen[0, i], ord(ch))              # unknown cells (BIOS text): [-], then the run

    @p.routine
    def clear_screen():
        """Every character cell after the title becomes 0, which shows as a blank. Colours stay
        0x07. Walks right along the colour cells, so it must have the zero at `end` ahead of it:
        leftwards it would reach memory that ignores writes, and never stop."""
        p.goto(colour[0, len(TITLE)])
        with p.walk(2, lands_at=end, writes=[(SCREEN, HOME)]) as at:
            p.clear(at - 1)

    @p.routine
    def layout():
        # Every character cell is 0 now and every colour cell 0x07 (the simulator checks these).
        p.assume(colour[PANEL + 3, 0], 0x07)
        p.set(colour[PANEL + 3, 0], 0)                # the end mark for wiping the panel
        for col in range(3):
            p.assume(screen[24, col], 0)
            p.assume(colour[24, col], 0x07)
        p.set(screen[24, 0], ord(">"))
        p.set(screen[24, 2], CURSOR)
        # Every later cell of the row: character 0x60, colour 0. Stops on `end`.
        p.goto(colour[24, 3])
        with p.walk(2, lands_at=end) as at:
            p.clear(at)
            p.set(at - 1, BLANK)

    @p.routine
    def say(text):
        """Text to the debug port, each character reached from the one before."""
        for ch in text:
            p.set(debug.data, ord(ch))
            p.out(debug)

    @p.routine
    def wait_key():
        """Poll the keyboard status until a byte waits. 707 x86 per poll that finds nothing."""
        p.set(wait, 1)
        with p.loop(wait):
            p.inp(status)
            p.sub(status.data, IDLE)
            with p.when(status.data):
                p.add(wait, -1)

    @p.routine
    def key_probe():
        # The cursor's colour cell and the two after it are a station for port 0x60 (layout()).
        key = Station(colour[24, 2], 0x60, "key")
        p.assume(key.lo, 0x60)
        p.assume(key.hi, 0)
        p.set(count, probe)
        with p.loop(count):
            wait_key()
            p.inp(key)
            p.add(count, -1)

    # ------------------------------------------------------------------ the main loop
    cur = Cell("cursor", 0, "cursor")              # the cursor's character cell, found by scanning

    def found_cursor():
        """What is true around the cursor whenever the head has just found it."""
        p.assume(cur + 2, BLANK)
        for k in (3, 5, 7):
            p.assume(cur + k, 0)

    @p.routine
    def to_cursor():
        p.goto(colour[24, 0])
        p.scan(2, lands_at=cur + 3)                 # along the colour cells to the first 0
        found_cursor()

    @p.routine
    def to_home():
        p.goto(cur + 4)
        p.scan(2, lands_at=pad)                     # along the 0x60s after the cursor to the pad

    def typed(ch):
        def case():
            p.add(cur, ord(ch) - CURSOR)            # the '_' becomes the letter
            p.add(cur + 7, 1)
        return case

    def at_home(cell):
        """A case that must change a home cell: scan there, add 1, scan back."""
        def case():
            to_home()
            p.add(cell, 1 if cell != alive else -1)
            p.goto(colour[24, 0])
            p.scan(2, lands_at=cur + 1)             # the cursor's colour is 0 inside a case
            found_cursor()
            p.assume(cur + 5, 1)                    # the switch's flag, inside a case
        return case

    def backspace():
        with p.when(cur - 2):                       # a character (column 1's zero: empty line)
            p.add(cur, BLANK - CURSOR)              # the cursor's cell is an empty one again
            p.add(cur + 7, 1)
        with p.when(cur + 7):
            p.add(cur - 2, CURSOR)                  # the character's cell (now 0) is the cursor
            p.add(cur + 3, 1)                       # mark: the old cursor's colour must go to 0

    @p.routine
    def key():
        p.inp(Station(cur + 1, 0x60, "key"))
        cases = {sc: typed(ch) for ch, sc in SCANCODES.items()}
        cases[ESC] = at_home(alive)
        cases[ENTER] = at_home(entered)
        cases[BACKSPACE] = backspace
        p.switch(cur + 1, cur + 5, cases)          # key releases and other keys: nothing
        p.add(cur + 1, 0x07)                        # the cursor's colour again ...
        with p.when(cur + 3):                       # ... unless Backspace moved the cursor back:
            p.add(cur + 1, -0x07)                   # then this cell is the station's high byte
        advance()

    @p.routine
    def advance():
        """A letter was typed at c: move the cursor on, or refuse it if the line is full."""
        with p.when(cur + 7):
            # c+7 is 1, as the case left it: from here on it means "full" until room is found
            with p.when(cur + 6):                   # 0x60, or the pad when the line is full
                p.assume(cur + 6, BLANK)
                p.add(cur + 5, 1)
            with p.when(cur + 5):                   # room
                p.add(cur + 6, BLANK)
                p.add(cur + 7, -1)
                p.add(cur + 2, CURSOR - BLANK)      # the next cell is the cursor now ...
                p.add(cur + 3, 0x07)                # ... and the station moves on with it
            with p.when(cur + 7):                   # full: the letter goes, the '_' comes back
                p.set(cur, CURSOR)

    @p.routine
    def wipe_panel():
        """Rows 20 to 22: every character 0. Stops on row 23 column 0's colour (0)."""
        p.goto(colour[PANEL, 0])
        with p.walk(2, lands_at=colour[PANEL + 3, 0], writes=[(screen[PANEL, 0].addr, screen[PANEL + 3, 0].addr)]) as at:
            p.clear(at - 1)

    @p.routine
    def reply(row, text):
        """Text on a panel row just wiped. About 95 bytes and 900 x86 per character."""
        for i, ch in enumerate(text):
            p.assume(screen[PANEL + row, i], 0)
            p.set(screen[PANEL + row, i], ord(ch))

    @p.routine
    def wipe_line():
        """Row 24 from the cursor back to column 2: every cell an empty one (0x60, colour 0);
        then column 2 is the cursor. Stops on column 1's zero."""
        to_cursor()
        p.goto(cur)
        with p.walk(-2, lands_at=screen[24, 1], writes=[(ROW, HOME)]) as at:
            p.set(at, BLANK)
            p.clear(at + 1)
        p.assume(screen[24, 2], BLANK)
        p.assume(colour[24, 2], 0)
        p.set(screen[24, 2], CURSOR)
        p.set(colour[24, 2], 0x07)

    @p.routine
    def run_line():
        wipe_panel()
        reply(2, "ok")
        wipe_line()

    @p.routine
    def main_loop():
        p.set(alive, 1)
        with p.loop(alive):
            wait_key()
            to_cursor()
            key()
            to_home()
            with p.when(entered):
                run_line()

    to_screen()
    p.goto(pad)
    clear_home()
    title()
    clear_screen()
    layout()
    say(TITLE + "\n")
    if probe is None:
        main_loop()
    elif probe:
        key_probe()
    return p
