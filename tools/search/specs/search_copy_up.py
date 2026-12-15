"""kit.copy counting the source up to 256 instead of down to 0. Found by tools/search (copy
family): the cheapest copy in total over all 65,536 pairs, and dearer on about half of them.

    python3 tools/compare tools/search/specs/search_copy_up.py
"""
H = 0x17E00
SRC, DST, TMP = H, H + 1, H + 2
NAME = "search_copy_up"
WHAT = "kit.copy(src, dst, tmp): src and dst any value, tmp 0 and ends 0; src kept, dst += src"
KIND = "snippet"
OBSERVE = [(SRC, 3)]
CASES = [{"name": f"{a},{b}", "cells": {SRC: a, DST: b}} for a in range(256) for b in range(256)]


def original():
    return "[->+>+<<]>>[-<<+>>]"     # the kit


def candidate():
    return "[+>>+<<]>>[+<<+>+>]"
