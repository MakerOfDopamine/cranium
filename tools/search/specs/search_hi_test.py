"""os/hi.py, whole program, before (commit de18db5) and after kit.test takes the shape
tools/search found. "Hi" does not use test(), so this should find nothing to compare.

    python3 tools/compare tools/search/specs/search_hi_test.py
"""
import compare

BASE_COMMIT = "de18db5"
NAME = "search_hi_test"
WHAT = "os/hi.py: write Hi on screen row 9"
OBSERVE = [(0xB8000 + 9 * 160, 4)]


def original():
    return compare.at_commit(BASE_COMMIT, "os/hi.py")


def candidate():
    return compare.load_program("os/hi.py")
