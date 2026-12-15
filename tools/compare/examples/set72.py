"""Demonstration: two ways to put 72 ('H') in a cell that holds zero.

    python3 tools/compare tools/compare/examples/set72.py

The candidate is a third of the length. Whether it is cheaper is the question.
"""
START = 0x17E00          # where the head starts; RAM is zero here

WHAT = "Put 72 in a zero cell (the cell to its right is zero and must stay zero)"
KIND = "snippet"
OBSERVE = [(START, 2)]


def original():
    return "+" * 72


def candidate():
    return ">++++++++[<+++++++++>-]<"       # 8 times: add 9
