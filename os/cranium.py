"""Cranium: the OS. Milestone 1 of ROADMAP.md: a banner on the screen and on the debug port.

Build and run (never to the default name: a running viewer may have build/disk.img open):

    tools/build.py os/cranium.py -o cranium --report && tools/qemu.py build/cranium.img

The head walks to the screen as os/hi.py does. Then each character of the banner is set in its
own screen cell, and the same text goes to QEMU's debug port (0xE9) from a station just after
the visible screen ("home", ROADMAP.md). The debug line's last byte, a newline, tells a test
that the program has got this far.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from kit import Program  # noqa: E402

VERSION = "0.1"
TITLE = "Cranium " + VERSION

SCREEN = 0xB8000
HOME = SCREEN + 4000          # the first cell after row 24
BANNER_ROW = 10               # under the BIOS's boot messages (rows 0, 3 and 7)


def build():
    p = Program()
    screen = p.frame("screen", SCREEN, lambda row, col: 2 * (80 * row + col))
    debug = p.station(HOME + 8, 0xE9, "debug")

    @p.routine
    def to_screen():
        p.right(1)                                    # onto odd addresses, where the colour bytes are
        p.stride_walk(512, until=0x07, lands_at=p.cell(SCREEN + 1))

    @p.routine
    def banner():
        for i, ch in enumerate(TITLE):
            p.set(screen[BANNER_ROW, i], ord(ch))     # unknown cells: [-], then the '+' run

    @p.routine
    def say(text):
        """Text to the debug port, each character reached from the one before."""
        p.build_station(debug)
        for ch in text:
            p.set(debug.data, ord(ch))
            p.out(debug)

    to_screen()
    banner()
    say(TITLE + "\n")
    return p
