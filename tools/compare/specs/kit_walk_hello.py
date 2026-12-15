"""examples/hello_port.py, whole program, before (commit 3a340db) and after the kit gained goto(), walk()
and scan() landings recorded as writes. The program does not use them, so this should find
nothing to compare (the same bytes).

    python3 tools/compare tools/compare/specs/kit_walk_hello.py
"""
import compare

BASE_COMMIT = "3a340db"
NAME = "kit_walk_hello"
WHAT = "examples/hello_port.py: a line on the debug port"
OBSERVE = []


def original():
    return compare.at_commit(BASE_COMMIT, "examples/hello_port.py")


def candidate():
    return compare.load_program("examples/hello_port.py")
