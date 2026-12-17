"""os/cranium.py, whole program: `time`'s three fields with one loop (ISSUES 1.2.1.1.12).
Original (1eb3acc): for hours, minutes and seconds in turn, the register is read and counted
down into its two digit cells by its own copy of digits() (about 330 to 400 bytes each, outside
the key loop, so scanned on every Enter). Candidate: one loop of three passes on a counter (row
23 column 61's character, 6, 4, 2: copied into the clock chip's station as the register 4, 2,
0); each pass moves the fields shown so far one field left and counts the register into the
seconds' cells with the one digits().

    python3 tools/compare tools/compare/specs/os_clock_loop.py

Cases: os_cases.py, all five lists (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B, ARGS_FILES_CALC),
fixed before this candidate.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "1eb3acc"
NAME = "os_clock_loop"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at, with the disk's "
        "ports fed: both may assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B + os_cases.ARGS_FILES_CALC
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("6f22ddc", "os/cranium.py")   # on the local branch opt/clock-loop: not applied (ISSUES 1.2.1.1.12)
