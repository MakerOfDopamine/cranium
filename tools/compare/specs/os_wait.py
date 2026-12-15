"""os/cranium.py, whole program: the wait for a key. Original (main, b644729): read port 0x64,
take 0x1C off, and leave when anything is left: any status but QEMU's idle 0x1C means "a byte
waits". Candidate (branch search/os-wait, 9fece13): read port 0x64, take 0x1D off, and loop
while anything is left: only QEMU's 0x1D means "a byte waits"; 13 bytes, no flag cell.

The cases are os_cases.py (QEMU's two status values only) and, fixed before the run, one
case where the status reads 0x3D once before the first key (a byte from the mouse waiting, on
QEMU's controller) and one where the status reads 0x14 then 0x15 (a controller whose idle value
is not QEMU's): the two versions do different things there, so the verdict cannot be "Cheaper"
however the costs fall.

    python3 tools/compare tools/compare/specs/os_wait.py
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

NAME = "os_wait"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
_a = os_cases.codes("a\x1b")
CASES = os_cases.CASES + [
    {"name": "status 0x3D once, then a, Esc",
     "inputs": {0x64: bytes([0x3D]) + bytes([0x1D]) * len(_a), 0x60: bytes(_a)}},
    {"name": "idle 0x14, ready 0x15: a, Esc",
     "inputs": {0x64: bytes([0x14, 0x15]) * len(_a), 0x60: bytes(_a)}},
]
MAX_X86 = 100_000_000


def original():
    return compare.at_commit("b644729", "os/cranium.py")


def candidate():
    return compare.at_commit("9fece13", "os/cranium.py")
