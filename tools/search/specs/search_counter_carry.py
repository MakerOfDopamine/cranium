"""examples/counter.py, whole program, before (commit b3069ad) and after its carry adds its
two constants with a loop on the test's flag (tools/search, task "carry"; snippet in
search_carry.py). A change to the program, not to the kit.

    python3 tools/compare tools/search/specs/search_counter_carry.py
"""
import compare

BASE_COMMIT = "b3069ad"
NAME = "search_counter_carry"
WHAT = "examples/counter.py: print 000 to 119 on port 0xE9"


def original():
    return compare.at_commit(BASE_COMMIT, "examples/counter.py")


def candidate():
    return compare.load_program("examples/counter.py")
