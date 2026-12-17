"""os/cranium.py, whole program: cat's lookup of a name in the file table (ROADMAP.md milestone 10;
ISSUES 3.1.2). Original (82cd7c5): each of an entry's 8 name bytes is compared with the typed
name's cell by three drains (the byte out of the name cell, the name cell into x and a spare, the
spare back), for all 16 entries, whether the entry still matches or not. Candidate: the byte is
compared only while the entry still matches (a flag in column 2's character, then its colour, in
turn); a compare is two drains (the name cell out of the byte and into the spare, the spare back).
A byte not compared stays in x until the next ',' reads over it. Every byte is still read.

    python3 tools/compare tools/compare/specs/os_lookup.py

Cases: os_cases.py, all five lists (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B, ARGS_FILES_CALC),
fixed before this candidate.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "82cd7c5"
NAME = "os_lookup"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at, with the disk's "
        "ports fed: both may assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B + os_cases.ARGS_FILES_CALC
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("3b4a7a8", "os/cranium.py")
