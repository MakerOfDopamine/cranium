"""os/cranium.py, whole program: how a command's reply reaches the panel (OPEN-QUESTIONS 26,
ISSUES 1.2.1.1.8). Original: each reply's own code goes from row 24 to row 22 and back.
Candidate: the matched case leaves the reply's number (0 none, 1 "?", then help, ver, halted)
in column 1's colour cell; one drain moves it to row 22 column 40, and one switch there writes
the text, so the trip between the rows is made by the drain (about 5,400 x86 per unit of the
number) instead of by about 650 bytes of code per reply.

    python3 tools/compare tools/compare/specs/os_reply_codes.py

Original: the commit before the change (cecb09c). Candidate: the change's commit (5bfbec2).
Cases: os_cases.py, all of CASES, WORD_SAME and WORD_CHANGED (fixed before this candidate).
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "cecb09c"
NAME = "os_reply_codes"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("5bfbec2", "os/cranium.py")
