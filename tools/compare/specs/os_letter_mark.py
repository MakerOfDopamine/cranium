"""os/cranium.py, whole program: who marks "a letter was typed" (c+7, read by advance() after
the key switch). Original: each of the 37 letter cases adds 1 to c+7. Candidate: c+7 is set to
1 once before the switch, and the few other paths (Esc, Enter, Backspace, 0xE0, and the default
for key releases and unknown keys) take it off again: less code in the loop every key byte runs.

    python3 tools/compare tools/compare/specs/os_letter_mark.py

Original: the commit before the change (7d8079f). Candidate: the change's commit (a18ffc1).
Cases: os_cases.py. Result (16 Dec, at a18ffc1): Cheaper, 0.8% over 23 scripts, never dearer;
a letter 80,292 -> 74,458 x86, 293 bytes fewer.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "7d8079f"
NAME = "os_letter_mark"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("a18ffc1", "os/cranium.py")
