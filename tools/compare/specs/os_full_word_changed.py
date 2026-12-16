"""os/cranium.py: the scripts on which first-letter and whole-word matching differ
(os_cases.WORD_CHANGED). The expected verdict is "Not comparable": it shows the change of
behaviour case by case; costs are read from os_full_word.py.

    python3 tools/compare tools/compare/specs/os_full_word_changed.py

Original: the commit before the change (04b9bc5). Candidate: the change's commit (b5d2326).
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "04b9bc5"
NAME = "os_full_word_changed"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.WORD_CHANGED
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("b5d2326", "os/cranium.py")
