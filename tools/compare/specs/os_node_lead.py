"""os/cranium.py, whole program: how a switch deep in the command tree starts counting
(ISSUES 1.2.1.1.13). A switch counts its cell down from 0 to its smallest case first. On a
column that is not shifted (7 and 8: the ends of "clear" and "reboot") that is a run of 95 '-'
or 140 '+', and before an argument's space (after "cat", "calc", "echo", where the space is the
only case) a run of 63 '+'. These run only on lines that get that far, and are scanned on every
Enter. Original (1eb3acc): the runs. Candidate: a short loop counted on the switch's flag cell
(the column before, 0 there), where that is fewer bytes; the cases are then counted from the
smallest. The root switch (column 2, run on every Enter) is left as it was, and so are the two
on the way to the end of "reboot" (that line ends the machine and never gets the outer loop's
scan back over the bytes saved: with them the first run of this spec was "Mixed", dearer only on
"reboot alone", by 1,702 x86).

    python3 tools/compare tools/compare/specs/os_node_lead.py

Cases: os_cases.py, all five lists (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B, ARGS_FILES_CALC),
fixed before this candidate.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "1eb3acc"
NAME = "os_node_lead"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at, with the disk's "
        "ports fed: both may assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B + os_cases.ARGS_FILES_CALC
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("6966863", "os/cranium.py")
