"""os/cranium.py, whole program, before (commit 3a340db) and after the kit gained goto(), walk()
and scan() landings recorded as writes. The program does not use them, so this should find
nothing to compare (the same bytes).

    python3 tools/compare tools/compare/specs/kit_walk_cranium.py
"""
import compare

BASE_COMMIT = "3a340db"
NAME = "kit_walk_cranium"
WHAT = "os/cranium.py (milestone 1): the banner on row 10 and the debug port"
OBSERVE = [(0xB8000 + 10 * 160, 160)]


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.load_program("os/cranium.py")
