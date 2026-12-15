"""kit.test with the shape tools/search found, against the kit before the change (commit de18db5).
Block "dec_test" of tools/search/specs/blocks.py: the tested cell at 0x17E00 holds any value;
cell+1 and cell+2 are zero (test()'s price); the bodies add 1 to cell+3 (then) or cell+4 (else).

    python3 tools/compare tools/search/specs/search_dec_test.py
"""
import compare

H = 0x17E00
BASE_COMMIT = "de18db5"          # main, the last commit before the kit change
NAME = "search_dec_test"
WHAT = ("kit.test (dec_test): cell any value, cell+1 and cell+2 zero and ending zero, "
        "cell+3 and cell+4 zero (the bodies' cells)")
KIND = "snippet"
OBSERVE = [(H, 5)]
CASES = [{"name": str(v), "cells": {H: v}} for v in range(256)]


def original():
    return compare.at_commit(BASE_COMMIT, "tools/search/specs/blocks.py", block="dec_test")


def candidate():
    return compare.load_program("tools/search/specs/blocks.py", block="dec_test")
