"""Cranium's first program: write "Hi" on the screen and halt.

Build and run:  tools/build.py --report && tools/qemu.py

The head starts at 0x17E00 and the screen is at 0xB8000, 655,872 cells away: too far to spell
out in '>' (the program may be 64 KiB at most). So the head walks there in strides of 512 and
stops at a landmark: the first cell holding 0x07, which is the colour byte of the screen's
first character (0xB8001). Everything before it is zero RAM, BIOS data or the gap that reads
0xFF. The character cells are no use as a landmark, because the BIOS leaves its own text on
the top rows. See DESIGN.md, "Reaching the screen".
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from kit import Program  # noqa: E402

SCREEN = 0xB8000
ROW = 9          # the first rows hold the BIOS's boot messages; this one is empty


def build():
    p = Program()
    # Each screen position is two cells: the character, then its colour.
    screen = p.frame("screen", SCREEN, lambda row, col: 2 * (80 * row + col))

    @p.routine
    def to_screen():
        p.right(1)                                    # onto odd addresses, where the colour bytes are
        p.stride_walk(512, until=0x07, lands_at=p.cell(SCREEN + 1))

    @p.routine
    def put(cell, ch):
        p.set(cell, ord(ch))      # the cell's value is unknown, so: [-] and then '+' x the character

    to_screen()
    put(screen[ROW, 0], "H")
    put(screen[ROW, 1], "i")
    return p
