"""Demonstration: two ways to clear a cell whose value is not known, tried on all 256 values.

    python3 tools/compare tools/compare/examples/clear.py

Cells wrap, so counting up reaches zero too, and '+' is one compare cheaper than '-' in the
boot sector. Which is cheaper depends on what the cell holds, which is why every value is run.
"""
START = 0x17E00

WHAT = "Clear a cell holding any value"
KIND = "snippet"
OBSERVE = [(START, 1)]
CASES = [{"name": str(v), "cells": {START: v}} for v in range(256)]


def original():
    return "[-]"


def candidate():
    return "[+]"
