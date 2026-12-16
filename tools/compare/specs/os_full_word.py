"""os/cranium.py, whole program: commands by their whole word instead of their first letter
(OPEN-QUESTIONS 31). A behaviour change, so this spec runs only the scripts on which both rules
do the same (os_cases.CASES and WORD_SAME): there it measures what the new matcher costs.
os_full_word_changed.py runs the scripts on which they differ, to show that they do.

Original: first-letter matching, one switch on column 2 (and one on column 3 for 'h').
Candidate: a switch per column, built from a table of words; columns 3 to 6, where 3 or more
switches can run, are first shifted down by 0x5F so their switches count from 0, and one shared
"?" answers every miss (match_plan() in os/cranium.py).

    python3 tools/compare tools/compare/specs/os_full_word.py

Original: the commit before the change (04b9bc5). Candidate: the change's commit (b5d2326).
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "04b9bc5"
NAME = "os_full_word"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("b5d2326", "os/cranium.py")
