"""os/cranium.py, whole program: how wipe_panel reaches the panel (ROADMAP.md, "The 16 KB limit
comes first"; ISSUES 1.2.1.1.9). Original (a2c50b6): a straight run of about 800 '<' from home
to row 20 column 0's colour, then a walk right that clears the characters. Candidate (75651cb):
row 19 column 63's colour cell is set to 0 at boot (the top mark); wipe_panel scans left along
row 24's characters to column 1, steps to row 22 column 79's colour, scans left along the colour
cells to the mark, and walks right from there (it also clears row 19's characters after the
mark, which are 0 already). Done for bytes: the 16 KB test counts bytes, not x86.

The one cell the change sets on purpose is left out of OBSERVE: row 19 column 63's colour
(0x07 in the original, 0 in the candidate). Every other cell of the screen, home and the port
output must end the same.

    python3 tools/compare tools/compare/specs/os_top_mark.py

Cases: os_cases.py, all of CASES, WORD_SAME, WORD_CHANGED and CLOCK_B (fixed before this candidate).
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "a2c50b6"
NAME = "os_top_mark"
MARK = os_cases.SCREEN + 19 * 160 + 2 * 63 + 1      # the top mark: changed by design
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen (but for the top mark's colour cell), "
        "home and port output must end the same")
OBSERVE = [(os_cases.SCREEN, MARK - os_cases.SCREEN), (MARK + 1, os_cases.SCREEN + 4000 - MARK - 1),
           (os_cases.HOME, 15)]
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("75651cb", "os/cranium.py")
