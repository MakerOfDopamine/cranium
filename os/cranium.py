"""Cranium: the OS. ROADMAP.md lays out the milestones; this is milestone 2: the screen cleared,
a title on row 0, a prompt and a cursor on row 24, and a line on the debug port.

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

Boot: the head walks to the screen as os/hi.py does (it lands on 0xB8001, the first colour
cell), runs straight on to home and clears it, comes back to row 0 and writes the title, then
clears every character cell after the title with a walking loop that stops on home's second
cell (0). The debug line's last byte, a newline, tells a test that the program has got this far.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from kit import Program  # noqa: E402

VERSION = "0.1"
TITLE = "Cranium " + VERSION

SCREEN = 0xB8000
ROW = SCREEN + 24 * 160       # the input row
HOME = SCREEN + 4000          # the first cell after the screen
HOME_CELLS = 12               # cleared at boot: they start as 0x20/0x07, not zero
CURSOR = ord("_")
BLANK = 0x60                  # an empty cell after the cursor: character 0x60 (the port), colour 0
PANEL = 20                    # first row of the reply panel


def build():
    p = Program()
    screen = p.frame("screen", SCREEN, lambda row, col: 2 * (80 * row + col))
    colour = p.frame("colour", SCREEN + 1, lambda row, col: 2 * (80 * row + col))
    pad = p.cell(HOME, "pad")                       # always 0: scans from the input row stop here
    end = p.cell(HOME + 1, "end")                   # always 0: the clearing walk stops here
    status = p.station(HOME + 2, 0x64, "status")    # keyboard status; also used for reboot
    debug = p.station(HOME + 8, 0xE9, "debug")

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

    to_screen()
    p.goto(pad)
    clear_home()
    title()
    clear_screen()
    layout()
    say(TITLE + "\n")
    return p
