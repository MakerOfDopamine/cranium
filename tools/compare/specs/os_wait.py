"""os/cranium.py, whole program: the wait for a key, after the boot's keyboard controller
commands (0xAE, 0xA7 to port 0x64; ISSUES 19). Original (0e8f899): read port 0x64, take 0x1C off,
and leave when anything is left: any status but 0x1C means "a byte waits". Candidate (fc1257b: the exact
wait of branch search/os-wait, 9fece13, re-applied on main): read port 0x64, take 0x1D off, and
loop while anything is left: only 0x1D means "a byte waits"; no flag cell.

The assumption, stated plainly: after the boot's commands, an 8042 reads 0x1C idle and 0x1D with
a key byte waiting (a write to port 0x64 sets status bit 3, and the mouse port is off, so its
0x3D cannot come). Measured in QEMU (17 Dec). The cases are every key script of os_cases.py
(CASES, WORD_SAME, WORD_CHANGED), which use only those two values.

The two cases of the first version of this spec (16 Dec, original b644729, candidate 9fece13,
verdict "Not comparable") are left out, as outside the assumption: 0x3D (a mouse byte) cannot
come with the mouse port off; and 0x14 idle, 0x15 ready is now a controller that ignored the
commands. On that one the candidate polls for ever and reads no key (the machine looks hung;
Esc does nothing), where the original read port 0x60 on every poll and took the last byte again
and again (a repeated key, or nothing for a release). Neither works there.

    python3 tools/compare tools/compare/specs/os_wait.py
"""
import os
import sys

import compare

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_cases  # noqa: E402

BASE_COMMIT = "0e8f899"
NAME = "os_wait"
WHAT = ("os/cranium.py booted in the simulator (its own start memory) and typed at: both may "
        "assume only what the boot leaves; the screen, home and port output must end the same")
OBSERVE = os_cases.OBSERVE
CASES = os_cases.CASES + os_cases.WORD_SAME + os_cases.WORD_CHANGED + os_cases.CLOCK_B   # CLOCK_B added after the first run
MAX_X86 = 100_000_000


def original():
    return compare.at_commit(BASE_COMMIT, "os/cranium.py")


def candidate():
    # pinned to the change itself, so later changes to os/cranium.py do not alter this comparison
    return compare.at_commit("fc1257b", "os/cranium.py")
