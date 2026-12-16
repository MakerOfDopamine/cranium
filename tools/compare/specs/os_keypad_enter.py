"""os/cranium.py, whole program: keypad Enter (0xE0 0x1C) dropped like every other 0xE0 key
(OPEN-QUESTIONS 32, the user's choice: "just ignore it"). Original: the 0xE0 case checks the byte
after it for 0x1C and then does what Enter does. Candidate: it drops every byte after 0xE0.

A behaviour change: the script "media keys and keypad Enter" (os_cases.CASES) is the only one
with keypad Enter, and the two versions must differ on it. It is left out here, named before the
run; every other script of os_cases.py (CASES, WORD_SAME, WORD_CHANGED) is run.

    python3 tools/compare tools/compare/specs/os_keypad_enter.py

Original: the commit before the change (ef3b99d). Candidate: the change's commit (5518134).
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "ef3b99d"
NAME = "os_keypad_enter"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = [c for c in os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B
         if c["name"] != "media keys and keypad Enter"]     # CLOCK_B added after the first run
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("5518134", "os/cranium.py")
