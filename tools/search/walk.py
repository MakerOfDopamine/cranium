"""Other shapes of the walk to the screen (os/hi.py, kit.stride_walk), under its real constraints.

The walk cannot be enumerated like a small snippet: it is one long straight program. It is a
family with two numbers: k cells crossed with plain '>' first (top level, 5 x86 each, nothing
scanned), then a stride walk of s cells per pass, testing for 0x07, until it lands on a colour
byte; then the head goes to row 9 and "Hi" is written as os/hi.py writes it.

Constraints, from ISSUES 3.2 and the tests:
  * every cell the walk tests before it lands must be measured not to hold 0x07: zero RAM up to
    0x9FBFF, the BIOS data at 0x9FC00-0x9FFFF as dumped from QEMU, the gap 0xA0000-0xB7FFF
    (reads 0xFF), and on the screen only character bytes (0x20 or BIOS text) before the landing;
  * the landing is a colour byte (all 0x07 when the interpreter starts);
  * tests/test_programs.py holds "Hi" under 2,400 bytes of program.

The cost of a candidate here is worked out from the walk's shape; build_hi() builds the real
program with the kit, and the chosen ones are run through tools/sim and booted in QEMU
(tools/search/specs/search_walk.py).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from kit import HEAD_START, Program  # noqa: E402

SCREEN = 0xB8000
ROW = 9
TARGET = SCREEN + 2 * 80 * ROW            # row 9, column 0: the 'H'
UNTIL = 0x07


def build_hi(k=1, s=512, land=SCREEN + 1):
    """os/hi.py with the walk changed: k plain '>' first, then a stride walk of s that lands on
    `land`. With k=1, s=512, land=0xB8001 this emits exactly what os/hi.py emits."""
    p = Program()
    screen = p.frame("screen", SCREEN, lambda row, col: 2 * (80 * row + col))

    @p.routine
    def to_screen():
        p.right(k)
        p.stride_walk(s, until=UNTIL, lands_at=p.cell(land))

    @p.routine
    def put(cell, ch):
        p.set(cell, ord(ch))

    to_screen()
    put(screen[ROW, 0], "H")
    put(screen[ROW, 1], "i")
    return p


def walk_x86(s, n):
    """x86 of kit.stride_walk(s, until=7) making n passes (n strides): '-'x7, '[', per pass
    '+'x7 '>'xs '-'x7 and a ']' (jumping back on all but the last), then '+'x7. Crossing a 64 KiB
    boundary costs 4 more ('>' then moves the segment register); added by the caller."""
    body = 7 + s + 7
    per_pass = 7 * 9 + 5 * s + 7 * 11
    jump = 18 + 5 * body + 8               # ']' taken: dispatch, then the backward scan over the body and its '['
    return 7 * 11 + 13 + n * per_pass + (n - 1) * jump + 15 + 7 * 9


def tested_ok(addr, mem):
    """May the walk test this cell before it lands (it must not hold 0x07)?"""
    return mem[addr] != UNTIL


def candidates(mem, max_bytes=2400, strides=None, last=SCREEN + 4000, other_bytes=185):
    """Every (k, s) whose walk, run on `mem` (a 1 MiB dump of memory as the interpreter finds
    it), lands on a colour byte of the visible screen with nothing it tested before holding 0x07.
    The walk is followed on the dump itself, so the BIOS data and the screen's BIOS text are
    whatever was measured. Returns dicts sorted by x86 of the walk plus the moves to row 9."""
    assert not any(mem[0x17E00:0x9FC00]) and all(b == 0xFF for b in mem[0xA0000:SCREEN]), \
        "this dump is not the memory the shortcuts below assume"
    out = []
    for s in strides or range(256, max_bytes):
        for k in range(0, s):
            start = HEAD_START + k
            j = max(0, -(-(0x9FC00 - start) // s))   # RAM below 0x9FC00 is zero: start testing there
            if any(mem[a] == UNTIL for a in range(start + j * s, 0xA0000, s)):
                continue                               # it would stop in the BIOS data
            j = max(j, -(-(SCREEN - start) // s))      # the gap reads 0xFF: on to the screen
            while start + j * s < last and mem[start + j * s] != UNTIL:
                j += 1
            land = start + j * s
            if land >= last or (land - SCREEN) % 2 != 1:
                continue
            n = j                                      # passes: strides taken before the landing test
            wraps = sum(1 for b in range(0x20000, land + 1, 0x10000) if start < b)
            moves = abs(TARGET - land)
            x86 = 5 * k + walk_x86(s, n) + 4 * wraps + (5 * moves if TARGET > land else 7 * moves)
            size = k + 7 + 1 + 7 + s + 7 + 1 + 7 + moves
            if size + other_bytes <= max_bytes:     # other_bytes: the rest of "Hi" (writing the two letters)
                out.append({"k": k, "s": s, "passes": n, "land": land, "x86": x86, "bytes": size + other_bytes})
    out.sort(key=lambda d: d["x86"])
    return out


def start_memory(path=None):
    """Memory as the interpreter finds it, from QEMU: a blank program is booted and the first
    megabyte dumped once, to build/search_start.mem (as tests/test_programs.py does)."""
    import tempfile
    root = os.path.dirname(os.path.dirname(HERE))
    path = path or os.path.join(root, "build", "search_start.mem")
    if not os.path.isfile(path):
        import build
        import qemu
        with tempfile.TemporaryDirectory(prefix="search-blank-") as tmp:
            r = qemu.boot(build.build_image(b"", "blank", outdir=tmp))
            if not r.halted:
                raise RuntimeError("the blank image did not halt in QEMU")
        with open(path, "wb") as f:
            f.write(r.mem)
    with open(path, "rb") as f:
        return f.read()
