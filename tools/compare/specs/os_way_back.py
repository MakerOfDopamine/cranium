"""os/cranium.py, whole program: how the cases that go home (Enter, Esc, keypad Enter) come back
to the cursor. Original: from home to row 24's start in a straight run (159 '<'), then a scan
right to the cursor. Candidate: a scan left along the character cells to column 1's zero, then
the same scan right. The run is code in the inner loop, scanned on every key byte; the scan
left costs more each time it runs, but runs only on Enter and Esc.

    python3 tools/compare tools/compare/specs/os_way_back.py

Original: the commit before the change (5ac4f58). Cases: os_cases.py.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "5ac4f58"
NAME = "os_way_back"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.load_program("os/cranium.py")
