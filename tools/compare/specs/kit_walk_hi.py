"""os/hi.py, whole program, before (commit 3a340db) and after the kit gained goto(), walk()
and scan() landings recorded as writes. The program does not use them, so this should find
nothing to compare (the same bytes).

    python3 tools/compare tools/compare/specs/kit_walk_hi.py
"""
import compare

BASE_COMMIT = "3a340db"
NAME = "kit_walk_hi"
WHAT = "os/hi.py: write Hi on screen row 9"
OBSERVE = [(0xB8000 + 9 * 160, 4)]


def original():
    return compare.at_commit(BASE_COMMIT, "os/hi.py")


def candidate():
    return compare.load_program("os/hi.py")
