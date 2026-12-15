"""os/cranium.py, whole program: how the cases that go home (Enter, Esc, keypad Enter) come back
to the cursor. Original: from home to row 24's start in a straight run (159 '<'), then a scan
right to the cursor. Candidate: a scan left along the character cells to column 1's zero, then
the same scan right. The run is code in the inner loop, scanned on every key byte; the scan
left costs more each time it runs, but runs only on Enter and Esc.

    python3 tools/compare tools/compare/specs/os_way_back.py

Original: the commit before the change (5ac4f58). Candidate: the change's commit (e26d71e).
Cases: os_cases.py. Result (16 Dec, at e26d71e): Mixed, 1.0% cheaper summed over 23 scripts,
cheaper on 22, dearer on 1 (boot then Esc, +1,238 x86); a letter 92,944 -> 83,860 x86.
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
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("e26d71e", "os/cranium.py")
