"""Example: print 000, 001, 002, ... on the debug port (0xE9), one number per line.

This is the kind of program where translating from C goes badly. In C you would keep a number,
and to print it divide by 10 three times and copy each digit to an output register. In
brainfuck division is slow and every copy costs its value times the distance moved. So:

  * The counter is kept as its three printed characters. Nothing is ever converted.
  * Each character sits in the data cell of its own port station, so printing it is one '.'
    with nothing moved at all.
  * To know when a digit passes 9, each digit has a second cell that counts down from 10
    ("how many more before the carry"). Asking "is it zero?" of that cell is cheap (kit.test);
    asking "is the character past '9'?" would need a comparison.

Layout, one group per digit, most significant first, then the newline station:

    [char, 0xE9, 0x00, left, 0, 0]  x 3      [10, 0xE9, 0x00]      [lines to go]

    tools/build.py examples/counter.py -o counter --report
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from kit import HEAD_START, Program  # noqa: E402

DIGITS = 3
GROUP = 6          # cells per digit: station (3), countdown (1), two zero cells for kit.test (2)


def build(lines=120):
    p = Program()
    digit = [p.station(HEAD_START + GROUP * i, 0xE9, f"digit{i}") for i in range(DIGITS)]
    left = [p.cell(HEAD_START + GROUP * i + 3, f"left{i}") for i in range(DIGITS)]
    newline = p.station(HEAD_START + GROUP * DIGITS, 0xE9, "newline")
    todo = p.cell(HEAD_START + GROUP * DIGITS + 3, "lines to go")

    @p.routine
    def setup():
        for d, n in zip(digit, left):
            p.build_station(d)
            p.set(d.data, ord("0"))
            p.set(n, 10)
        p.build_station(newline)
        p.set(newline.data, ord("\n"))
        p.set(todo, lines)

    @p.routine
    def show():
        for d in digit:
            p.out(d)
        p.out(newline)

    @p.routine
    def bump(i=DIGITS - 1):
        """Add one to digit i, carrying into the digit to its left."""
        p.add(digit[i].data, 1)
        p.add(left[i], -1)

        def carry():
            # digit -= 10 and left += 10 as a loop of 2 on the test's flag (left+1), which is zero
            # here: longer to run than straight runs, but 5 bytes shorter, and this code is
            # scanned on every pass and run on one in ten (found by tools/search, task "carry")
            flag = left[i] + 1
            p.set(flag, 2)
            with p.loop(flag):
                p.add(flag, -1)
                p.add(digit[i].data, -5)
                p.add(left[i], 5)
            if i > 0:
                bump(i - 1)

        p.test(left[i], orelse=carry)

    setup()
    for c in [d.data for d in digit] + left:
        p.forget(c)            # the loop below changes these, so its code may not assume their values
    with p.loop(todo):
        p.add(todo, -1)
        show()
        bump()
    return p
