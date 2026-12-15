"""Single kit building blocks as kit programs, so a spec can build them at an older commit
(compare.at_commit(rev, "tools/search/specs/blocks.py", block=...)) and on disk now
(compare.load_program(..., block=...)), and compare the kit's output before and after a change.

The cells start at 0x17E00, where the head starts; the inputs are made unknown with forget(),
so the kit emits its general code for them. Bodies of test() are small and stand for real ones:
then adds 1 to cell+3, else adds 1 to cell+4 (both outside test()'s three cells).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
from kit import HEAD_START, Program  # noqa: E402

H = HEAD_START


def build(block="test_both"):
    p = Program()
    c = lambda i: p.cell(H + i)     # noqa: E731
    then = lambda: p.add(c(3), 1)   # noqa: E731
    orelse = lambda: p.add(c(4), 1)  # noqa: E731
    if block == "monus":            # a at 0, b at 1 (b+1, b+2 zero), over at 4
        for i in (0, 1, 4):
            p.forget(c(i))
        p.monus(c(0), c(1), c(4))
        return p
    for i in (0, 3, 4):
        p.forget(c(i))
    if block == "test_both":
        p.test(c(0), then=then, orelse=orelse)
    elif block == "test_else":
        p.test(c(0), orelse=orelse)
    elif block == "test_then":
        p.test(c(0), then=then)
    elif block == "dec_test":
        p.add(c(0), -1)
        p.test(c(0), orelse=orelse)
    else:
        raise ValueError(block)
    return p
