"""os/cranium.py, whole program: three long runs of '+' in the key loop made short loops
(ISSUES 1.2.1.1.10). The key loop's code is scanned on every key byte and these run rarely:
Backspace makes the cursor's '_' (95 '+'), a letter puts back the 0x60 three cells on (96 '+'),
and a letter refused on a full line puts the '_' back (95 '+'). Original (3b4a7a8): the runs.
Candidate: each a loop of a few passes counted on a cell that is 0 there (the switched cell
c+1 inside Backspace's case; c+3, the switch's flag and the station's high byte, after the
switch), chosen for the fewest bytes as the letter cases' loops are (letter_loop()).

    python3 tools/compare tools/compare/specs/os_key_runs.py

Cases: os_cases.py, all five lists (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B, ARGS_FILES_CALC),
fixed before this candidate.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "3b4a7a8"
NAME = "os_key_runs"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at, with the disk's "
        "ports fed: both may assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B + os_cases.ARGS_FILES_CALC
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("d297426", "os/cranium.py")
