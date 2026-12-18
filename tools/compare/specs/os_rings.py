"""os/cranium.py, whole program: the loops nested by how often their code runs (milestone R1,
ROADMAP.md "Room to grow"; ISSUES 1.2.1.1.14). Original (a1ee292): two loops, the key loop
inside an outer loop that runs every line: each Enter scans all the code outside the key loop.
Candidate: three. The key loop as it was (one '+' moved: Enter marks column 1's zero character
instead of a home cell, at the place where its scan back already stops); around it the line
loop, which wipes the line, runs the panel's wipe, the tree and the "?" reply, and goes round
again by itself after an empty line, "clear" or no command; the commands' code after the line
loop's end, inside the outer loop, reached only when a command matched. halt and reboot leave
both loops, and their line is wiped after them.

    python3 tools/compare tools/compare/specs/os_rings.py

Cases: os_cases.py, all five lists (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B, ARGS_FILES_CALC),
fixed before this candidate (the planner ran the same 69 on its prototype).

Results (19 Dec, simulator). R1 alone (candidate 5c7266d, clean tree): "Mixed", 0.2% fewer x86
summed over the 69, cheaper on 22, dearer on 47, each by the one-off cost at boot and Esc (9,695;
reboot 11,654 and 12,458). With its two step-3 optimisations (candidate 09205b5, os_boot_cursor.py
and os_panel_strides.py, both "Cheaper"): "Mixed", 0.4% fewer, cheaper on 51, dearer on 18: the
17 scripts that only type, by 4,840 each (once per boot), and "reboot alone" by 1,088. Every Enter
is cheaper: an empty line by 112,329, a command by about 7,400.
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "a1ee292"
NAME = "os_rings"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at, with the disk's "
        "ports fed: both may assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B + os_cases.ARGS_FILES_CALC
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    return compare.at_commit("09205b5", "os/cranium.py")   # R1 with its step-3 optimisations (5c7266d was R1 alone)
