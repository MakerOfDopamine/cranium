"""Adding a constant inside a loop: the kit picks '+' or '-' by 9d <= 11(256 - d), as if the
code ran once. Inside a loop each byte is also scanned on every pass, and for d = 137..140
(one loop, L = 5) the shorter '-' run is cheaper. Found by tools/search (constants.direction_table).

    python3 tools/compare tools/search/specs/search_direction.py

At L = 0 the kit's choice is the cheapest possible (see tools/search/constants.py), so this is
dearer as code run once and cheaper only inside a loop: read the "inside a loop" line.
"""
H = 0x17E00
NAME = "search_direction"
WHAT = "Add 140 to a cell holding any value (one cell, nothing else used)"
KIND = "snippet"
OBSERVE = [(H, 1)]
CASES = [{"name": str(v), "cells": {H: v}} for v in range(256)]


def original():
    return "+" * 140          # the kit: 140 x 9 = 1,260 <= 116 x 11 = 1,276


def candidate():
    return "-" * 116
