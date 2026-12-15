"""kit.monus, built on kit.test, before (commit dd6e3a1) and after test() takes the shape
tools/search found. Block "monus" of tools/search/specs/blocks.py: a at 0x17E00, b at
0x17E01, b+1 and b+2 zero, over at 0x17E04.

    python3 tools/compare tools/search/specs/search_monus.py

Cases: every pair (a, b), with over 0. monus only ever adds to over ('+' in test()'s else-body,
the same in both versions), so over's starting value is not varied.
"""
import compare

H = 0x17E00
BASE_COMMIT = "dd6e3a1"
NAME = "search_monus"
WHAT = "kit.monus(a, b, over): a, b any value; b+1, b+2 zero; over 0"
KIND = "snippet"
OBSERVE = [(H, 5)]
CASES = [{"name": f"{a},{b}", "cells": {H: a, H + 1: b}} for a in range(256) for b in range(256)]


def original():
    return compare.at_commit(BASE_COMMIT, "tools/search/specs/blocks.py", block="monus")


def candidate():
    return compare.load_program("tools/search/specs/blocks.py", block="monus")
