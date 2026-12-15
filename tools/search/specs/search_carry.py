"""The counter's carry body as a snippet: the kit's straight runs against a multiply loop on the
test's flag. Found by tools/search (constants.loop_family, task "carry").

    python3 tools/compare tools/search/specs/search_carry.py

The loop is dearer to run and 5 bytes shorter. This spec measures it as code run once (L = 0)
and, worked out, inside one loop (L = 5): both dearer. It can only pay where its bytes are
scanned far more often than it runs, as in the counter's carry (run on one pass in ten, scanned
on all of them). That is judged on the whole program: search_counter_carry.py, on the branch
that makes the change.
"""
H = 0x17E00
DIGIT, LEFT, FLAG, SPARE = H, H + 3, H + 4, H + 5      # the counter's layout for one digit

NAME = "search_carry"
WHAT = ("Carry body: digit -= 10, left += 10. Both start with the head on the flag (left+1); "
        "left, flag and spare are 0 (test()'s else-branch: the kit knows left is 0 and test() "
        "guarantees flag and spare are 0 and must end 0); the digit may hold anything. Both "
        "first walk 4 cells from 0x17E00 to the flag")
KIND = "snippet"
OBSERVE = [(DIGIT, 6)]
CASES = [{"name": str(v), "cells": {DIGIT: v}} for v in range(256)]


def original():
    return ">>>>" + "<<<<---------->>>++++++++++>"       # what the kit emits now


def candidate():
    return ">>>>" + "++[-<<<<----->>>+++++>]"
