"""os/cranium.py, whole program: how a letter case turns the cursor's '_' (0x5F) into its
character. Original: a straight run (a digit is 38 to 47 '-', a space 63). Candidate: where it
is shorter, a multiply loop counted on c+1 (the switched key byte, 0 inside a case, and 0 again
when the loop ends), then a short run. The case code is scanned on every key byte and run only
when its key is pressed, so bytes cost more than the loop's passes.

    python3 tools/compare tools/compare/specs/os_letter_loops.py

Original: the commit before the change (8219813). Candidate: the change's commit (debcaec).
Cases: os_cases.py. Result (16 Dec, at debcaec): Cheaper, 1.0% over 23 scripts, never dearer;
a letter 74,458 -> 67,106 x86, 382 bytes fewer.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "8219813"
NAME = "os_letter_loops"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("debcaec", "os/cranium.py")
