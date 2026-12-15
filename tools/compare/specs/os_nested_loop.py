"""os/cranium.py, whole program: the main loop as one loop (every key byte scans the Enter-only
command code forwards and the whole loop backwards), against an inner loop for keys that Enter
and Esc leave, with the command code in the outer loop, run once per Enter.

    python3 tools/compare tools/compare/specs/os_nested_loop.py

Original: the commit before the change (2fe61bb, the media-key fix). Candidate: the change's
commit (5752df3). Cases: os_cases.py. Result (16 Dec, at 5752df3): Mixed, 15.9% cheaper summed
over 23 scripts, cheaper on 22, dearer on 1 (boot then Esc, +306 x86); a letter 271,662 ->
92,944 x86.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "2fe61bb"
NAME = "os_nested_loop"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself (5752df3), so later changes to os/cranium.py do not alter
    # what this spec compares
    return compare.at_commit("5752df3", "os/cranium.py")
