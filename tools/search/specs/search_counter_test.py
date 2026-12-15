"""examples/counter.py, whole program, before (commit de18db5) and after kit.test takes the
shape tools/search found. The counter uses test() once per digit per pass, in bump.

    python3 tools/compare tools/search/specs/search_counter_test.py
"""
import compare

BASE_COMMIT = "de18db5"
NAME = "search_counter_test"
WHAT = "examples/counter.py: print 000 to 119 on port 0xE9"


def original():
    return compare.at_commit(BASE_COMMIT, "examples/counter.py")


def candidate():
    return compare.load_program("examples/counter.py")
