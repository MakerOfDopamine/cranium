"""Clearing a cell of unknown value: the kit's [-] against [+[+]], the cheapest in total over
all 256 values that tools/search found (task "clear"). [+[+]] counts up, and its first '+' is
outside the inner loop, so the inner loop's ']' scans one byte less. Like [+] (the compare
example clear.py), it is cheap for large values and dear for small ones.

    python3 tools/compare tools/search/specs/search_clear_peel.py
"""
H = 0x17E00
NAME = "search_clear_peel"
WHAT = "Clear a cell holding any value (one cell, nothing else used)"
KIND = "snippet"
OBSERVE = [(H, 1)]
CASES = [{"name": str(v), "cells": {H: v}} for v in range(256)]


def original():
    return "[-]"


def candidate():
    return "[+[+]]"
