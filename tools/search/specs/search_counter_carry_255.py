"""As search_counter_carry.py, but with the most lines the counter allows (255: its line count
is one cell): 000 to 254, so the tens digit carries 25 times and the hundreds twice.

    python3 tools/compare tools/search/specs/search_counter_carry_255.py
"""
import compare

BASE_COMMIT = "b3069ad"
NAME = "search_counter_carry_255"
WHAT = "examples/counter.py with lines=255: print 000 to 254"
MAX_X86 = 200_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "examples/counter.py", lines=255)


def candidate():
    return compare.load_program("examples/counter.py", lines=255)
