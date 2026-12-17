"""os/cranium.py, whole program: how wipe_panel() gets round the panel on every Enter (ISSUES
1.2.1.1.11). Original (d297426): from row 22 column 79's colour, a scan left along the panel's
colour cells to the top mark (row 19 column 63's colour), then a walk right that clears the
characters and stops on row 23 column 0's colour. Candidate: the walk clears going left and
stops on the top mark; the way back is a scan right in strides of 10 cells (5 columns), which
lands on row 23 column 48's colour (0 at rest, calc's countdown), 96 cells nearer the input
row, where command() starts.

    python3 tools/compare tools/compare/specs/os_wipe_back.py

Cases: os_cases.py, all five lists (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B, ARGS_FILES_CALC),
fixed before this candidate.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "d297426"
NAME = "os_wipe_back"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at, with the disk's "
        "ports fed: both may assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B + os_cases.ARGS_FILES_CALC
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("1eb3acc", "os/cranium.py")
