"""os/cranium.py, whole program: the cursor the boot lays out (step 3 of milestone R1). Since
R1 the line loop's first pass wipes the line, and the wipe writes the cursor ('_') into column
2 itself. Original (6912945): the layout writes '_' there first, 95 '+' at boot, and the wipe's
walk then counts it down with [-] (95 passes). Candidate: the layout writes 1 (one '+', one pass
of [-]); the key probe's build, which has no line loop, still writes '_'.

    python3 tools/compare tools/compare/specs/os_boot_cursor.py

Cases: os_cases.py, all five lists (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B, ARGS_FILES_CALC),
fixed before this candidate.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "6912945"
NAME = "os_boot_cursor"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at, with the disk's "
        "ports fed: both may assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B + os_cases.ARGS_FILES_CALC
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("55e76eb", "os/cranium.py")
