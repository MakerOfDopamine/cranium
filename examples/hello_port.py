"""Example: send a line of text to QEMU's debug port (0xE9), which QEMU can save to a file.

Shows a port station and constants reached from the value already in the cell: after sending
'H' (72), 'e' (101) is 29 more '+', not a fresh 101. The whole string costs one '+' or '-' per
step between neighbouring characters, and no loops at all.

    tools/build.py examples/hello_port.py -o hello --report
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from kit import HEAD_START, Program  # noqa: E402

TEXT = "Hello from Cranium\n"


def build(text=TEXT):
    p = Program()
    port = p.station(HEAD_START, 0xE9, "debug")

    @p.routine
    def setup():
        p.build_station(port)

    @p.routine
    def say(s):
        for ch in s:
            p.set(port.data, ord(ch))
            p.out(port)

    setup()
    say(text)
    return p
