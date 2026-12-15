"""os/cranium.py, whole program: where the key switch keeps its flag. Original: c+5 (c is the
cursor's character cell, c+1 the switched key byte), four cells from the key, so every level of
the switch moves 4 cells to the flag and 4 back, and every case body 5 to the cursor and 5 back.
Candidate: c+3, the station's high byte (0 when the switch starts), two cells from the key;
Backspace's mark moves from c+3 to c+5, and the 0xE0 case puts c+3 back to 0 while it reads.

    python3 tools/compare tools/compare/specs/os_switch_flag.py

Original: the commit before the change (ee472c4). Candidate: the change's commit (5865f7e).
Cases: os_cases.py. Result (16 Dec, at 5865f7e): Cheaper, 0.5% over 23 scripts, never dearer;
a letter 83,860 -> 80,292 x86, 164 bytes fewer.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "ee472c4"
NAME = "os_switch_flag"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("5865f7e", "os/cranium.py")
