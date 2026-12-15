"""os/cranium.py, whole program: the walk to the screen. Original: strides of 512 from
0x17E01, landing on 0xB8001 (row 0's first colour byte), as os/hi.py on main. Candidate: strides
of 4399 from 0x17E01, landing on 0xB8F8B (row 24, column 69's colour byte), 21 cells before
home, where the boot goes next. Found with tools/search's walk family (walk.candidates, with home
as the target), the cheapest with no more bytes than now.

Rule 7 applies: the walk relies on what the BIOS leaves in memory (ISSUES 3.2). The simulator
starts from zero RAM, so the candidate was also booted in QEMU and run in the simulator from
QEMU's own start memory (tests/test_cranium.py). Neither walk tests any cell holding 0x07 before
its landing in QEMU's dump; the candidate tests no cell of the BIOS data at 0x9FC00-0x9FFFF (the
original tests two, 0x9FC01 and 0x9FE01, which hold 0 under SeaBIOS).

    python3 tools/compare tools/compare/specs/os_walk.py

Original: the commit before the change (2833a7c). Candidate: the change's commit (90dbc5b).
Cases: os_cases.py. Result (16 Dec, at 90dbc5b): Cheaper, 2.3% over 23 scripts, never dearer:
266,461 x86 less per boot (10,006,993 -> 9,740,532 to boot and Esc), 91 bytes fewer.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "2833a7c"
NAME = "os_walk"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("90dbc5b", "os/cranium.py")
