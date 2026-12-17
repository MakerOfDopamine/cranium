"""os/cranium.py, whole program: the column shift of command() (ROADMAP.md, "The 16 KB limit comes
first"; ISSUES 1.2.1.1.9). Original (75651cb): columns 3 to 6 of the input row are shifted down
by 0x5F before the command tree with a run of 95 '-' each, and back after it with 95 '+' each.
Candidate (471b36c): one loop each way, 19 passes of 5 for the four columns, counted on column
1's zero character. Done for bytes: the 16 KB test counts bytes, not x86.

    python3 tools/compare tools/compare/specs/os_shift_loop.py

Cases: os_cases.py, all of CASES, WORD_SAME, WORD_CHANGED and CLOCK_B (fixed before this candidate).
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "75651cb"
NAME = "os_shift_loop"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("471b36c", "os/cranium.py")
