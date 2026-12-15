"""examples/counter.py, whole program, before (commit 3a340db) and after the kit gained goto(), walk()
and scan() landings recorded as writes. The program does not use them, so this should find
nothing to compare (the same bytes).

    python3 tools/compare tools/compare/specs/kit_walk_counter.py
"""
import compare

BASE_COMMIT = "3a340db"
NAME = "kit_walk_counter"
WHAT = "examples/counter.py: 000 to 119 on the debug port"
OBSERVE = []


def original():
    return compare.at_commit(BASE_COMMIT, "examples/counter.py")


def candidate():
    return compare.load_program("examples/counter.py")
