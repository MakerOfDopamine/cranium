"""os/cranium.py, whole program: wipe_panel() in fewer, longer steps (step 3 of milestone R1;
ISSUES 1.2.1.1.14.2). Every Enter runs it. Original (55e76eb): from row 24 column 1, 163 '<' to
row 22 column 79's colour; a walk left along the panel's colour cells clearing one character a
pass (256 passes) to the top mark; back by a scan right 5 columns a step (61 steps). Candidate:
a scan left along row 23's colour cells from column 1's (0x07 before the tree runs), 27 columns
a step, to the end mark and 2 '<' on (23 bytes for 163); the walk clears 8 characters a pass
(32 passes); the scan back goes 20 columns a step (15 steps). The cells cleared and tested are
those of the original, and the head ends on the same cell.

    python3 tools/compare tools/compare/specs/os_panel_strides.py

Cases: os_cases.py, all five lists (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B, ARGS_FILES_CALC),
fixed before this candidate.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "55e76eb"
NAME = "os_panel_strides"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at, with the disk's "
        "ports fed: both may assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B + os_cases.ARGS_FILES_CALC
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("09205b5", "os/cranium.py")
