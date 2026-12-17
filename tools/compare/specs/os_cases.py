"""The fixed key scripts every os_*.py spec runs os/cranium.py on (not a spec itself).

Written on 16 Dec before any candidate was built (tools/compare/README.md, rule 3), and not to be
changed to suit a result: add a new list instead. Each case is one boot of the OS in the
simulator, from the simulator's own start memory (not QEMU's), with its own keys. Every script
ends in something that halts (Esc, halt or reboot). The cost of one key is the difference
between two cases that differ by that key, e.g. "a" minus "Esc": a letter, press and release.

Scancode set 1 (the keyboard's, not the program's), with "\b" Backspace, "\n" Enter, "\x1b" Esc.
Each key byte comes after `idle` status reads that find nothing (0x1C) and one that finds it (0x1D).
"""
SCREEN, HOME = 0xB8000, 0xB8000 + 4000
OBSERVE = [(SCREEN, 4000), (HOME, 15)]      # the whole screen, characters and colours; and home

_KEYS = dict(zip("1234567890", range(0x02, 0x0C)))
_KEYS.update(zip("qwertyuiop", range(0x10, 0x1A)))
_KEYS.update(zip("asdfghjkl", range(0x1E, 0x27)))
_KEYS.update(zip("zxcvbnm", range(0x2C, 0x33)))
_KEYS.update({" ": 0x39, "\b": 0x0E, "\n": 0x1C, "\x1b": 0x01})


def codes(text):
    out = []
    for ch in text:
        out += [_KEYS[ch], _KEYS[ch] | 0x80]
    return out


def case(name, key_bytes, idle=0, clock=b""):
    inputs = {0x64: bytes([0x1C] * idle + [0x1D]) * len(key_bytes), 0x60: bytes(key_bytes)}
    if clock:
        inputs[0x71] = bytes(clock)
    return {"name": name, "inputs": inputs}


def typed(name, text, **kw):
    return case(name, codes(text), **kw)


MEDIA = [0xE0, 0x30, 0xE0, 0xB0, 0xE0, 0x20, 0xE0, 0xA0]    # volume up, mute: press and release
LINE80 = "abcdefghijklmnopqrstuvwxyz0123456789 " * 2 + "abcdef"

CASES = [
    typed("Esc", "\x1b"),
    typed("a", "a\x1b"),
    typed("ab", "ab\x1b"),
    typed("a with 50 idle polls per byte", "a\x1b", idle=50),
    typed("a, Backspace", "a\b\x1b"),
    typed("Backspace on an empty line", "\b\x1b"),
    typed("help", "help\x1b"),
    typed("help, Enter", "help\n\x1b"),
    typed("Enter on an empty line", "\n\x1b"),
    typed("xyz, Enter", "xyz\n\x1b"),
    typed("ver, Enter", "ver\n\x1b"),
    typed("clear after help", "help\nclear\n\x1b"),
    typed("time", "time\x1b"),
    typed("time, Enter, 23:59:59", "time\n\x1b", clock=[0x23, 0x59, 0x59]),
    typed("mem", "mem\x1b"),
    typed("mem, Enter, FFFF", "mem\n\x1b", clock=[0xFF, 0xFF]),
    typed("80 letters", LINE80 + "\x1b"),
    typed("80 letters, Backspace, Enter", LINE80 + "\b\n\x1b"),
    case("media keys and keypad Enter", codes("ver") + MEDIA + [0xE0, 0x1C, 0xE0, 0x9C] + codes("x\x1b")),
    case("releases and unknown keys", [0x9E, 0xB0, 0x3B, 0xBB, 0x2A, 0xAA, 0xE1, 0x1D, 0x45] + codes("ok\x1b")),
    typed("halt", "help\nhalt\n"),
    typed("reboot", "ver\nreboot\n"),
    typed("session", "help\nver\ntime\nmem\nhello world 42\b\b43\n\nhalt\n", idle=3,
          clock=[0x12, 0x34, 0x56, 0x3C, 0x00]),
]

# Added 17 Dec for the full-word matcher (OPEN-QUESTIONS 31), and not to be changed to suit a
# result. The lines were chosen before the candidate was built; after a first run of it, the list
# was split into these two (by the rule below, not by the costs) and "hq", the clock inputs of
# "memo" and "ti", and "reboot alone" were added. WORD_CHANGED: lines that run a command under first-letter matching and answer
# "?" under full-word matching, so a comparison of the two rules must call them different (the
# verdict is "Not comparable" on them by design). WORD_SAME: lines both rules treat alike, where
# the cost of the change can be read; CASES above are all of that kind too.
WORD_CHANGED = [
    typed("r, Enter", "r\n\x1b"),
    typed("hel, Enter", "hel\n\x1b"),
    typed("helpx, Enter", "helpx\n\x1b"),
    typed("halts, Enter", "halts\n\x1b"),
    typed("memo, Enter", "memo\n\x1b", clock=[0x12, 0x34]),
    typed("ti, Enter", "ti\n\x1b", clock=[0x12, 0x34, 0x56]),
    typed("vre, Enter", "vre\n\x1b"),
    typed("reboot x, Enter", "reboot x\n\x1b"),
    typed("help with a space after, Enter", "help \n\x1b"),
]
WORD_SAME = [
    typed("h, Enter", "h\n\x1b"),
    typed("hq, Enter", "hq\n\x1b"),
    typed("clear, Enter", "clear\n\x1b"),
    typed("time, Enter, 12:34:56", "time\n\x1b", clock=[0x12, 0x34, 0x56]),
    typed("every command", "help\nver\nclear\ntime\nmem\nhalt\n", clock=[1, 2, 3, 4, 5]),
    typed("reboot alone", "reboot\n"),
]

# Added 17 Dec after ISSUES 24 (b5d2326 on), when `time` began to read the clock chip's register B
# first: in the scripts above, the first byte on port 0x71 is now taken as register B, and none of
# them is a value `time` trusts, so they answer "?" and no longer run the clock's code. These
# give B first (0x02, as QEMU's chip). Added after the candidates of os_keypad_enter.py and
# os_wait.py were built; both specs were re-run with them.
CLOCK_B = [
    typed("time, Enter, B 0x02, 23:59:59", "time\n\x1b", clock=[0x02, 0x23, 0x59, 0x59]),
    typed("every command, B 0x02", "help\nver\nclear\ntime\nmem\nhalt\n", clock=[0x02, 1, 2, 3, 4, 5]),
    typed("session, B 0x02", "help\nver\ntime\nmem\nhello world 42\b\b43\n\nhalt\n", idle=3,
          clock=[0x02, 0x12, 0x34, 0x56, 0x3C, 0x00]),
    typed("time, Enter, B 0x06 (binary mode)", "time\n\x1b", clock=[0x06, 0x23, 0x59, 0x59]),
]

# Added 18 Dec for the optimisation pass after milestones 9 to 11 (arguments, files, calc), before
# any candidate of that pass was built, and not to be changed to suit a result. The scripts above
# never type an argument, read the disk or use calc's keys. The disk's two ports are fed in step
# as tests/test_cranium.py feeds them (os/cranium.py, disk_inputs): `busy` status reads of 0xD0,
# then 0x58, then the sector's 256 bytes, for each sector the line reads. The sectors are frozen
# here as the build wrote them on 18 Dec (os/cranium.py at 1e26e38, FILES), so that a later change
# to the files cannot change these inputs.
_FILES = {
    "readme": ("This file was read from the disk, after the program, through the IDE ports.",
               "ls lists the files. cat and a name shows one here, three lines of 80 at most.",
               "The disk is only read: nothing in Cranium writes to it."),
    "notes": ("Notes",
              "Every byte of this text sits in the low half of a 16-bit word on the disk.",
              "Brainfuck reads it with one ',' per byte, straight into the screen."),
    "hello": ("Hello from a file.",),
}
_KEYS.update({"+": 0x4E, "-": 0x4A, "*": 0x37})     # the keypad's + - * (milestone 11)


def _file_sector(lines):
    body = b"".join(line.encode().ljust(80, b"\0") for line in lines)
    return bytes(16) + body.ljust(240, b"\0")


def _sectors():
    out, table = {}, b""
    for i, (name, lines) in enumerate(_FILES.items()):
        out[129 + i] = _file_sector(lines)
        table += (name.encode() + b"_" + b"`" * 8)[:8] + bytes([129 + i, 1]) + bytes(6)
    out[255] = table.ljust(256, b"\0")
    out[254] = _file_sector(["  ".join(_FILES)])
    return out


SECTORS = _sectors()
LISTING, TABLE = 254, 255


def disk_case(name, text, sectors, busy=2, key_bytes=None):
    c = case(name, key_bytes if key_bytes is not None else codes(text))
    c["inputs"][0x1F7] = bytes([0xD0] * busy + [0x58]) * len(sectors)
    c["inputs"][0x1F0] = b"".join(SECTORS[s] for s in sectors)
    return c


ARGS_FILES_CALC = [
    typed("echo hello world 42", "echo hello world 42\x1b"),
    typed("echo hello world 42, Enter", "echo hello world 42\n\x1b"),
    typed("echo, space, Enter", "echo \n\x1b"),
    typed("echo a, Enter", "echo a\n\x1b"),
    typed("echo with 70 characters, Enter", "echo " + LINE80[:70] + "\n\x1b"),
    typed("echo alone, Enter", "echo\n\x1b"),
    disk_case("ls, Enter", "ls\n\x1b", [LISTING]),
    disk_case("cat readme", "cat readme\x1b", []),
    disk_case("cat readme, Enter", "cat readme\n\x1b", [TABLE, 129]),
    disk_case("cat notes, Enter", "cat notes\n\x1b", [TABLE, 130]),
    disk_case("cat hello, Enter, drive busy 50 polls", "cat hello\n\x1b", [TABLE, 131], busy=50),
    disk_case("cat nosuch, Enter", "cat nosuch\n\x1b", [TABLE]),
    disk_case("cat read, Enter", "cat read\n\x1b", [TABLE]),
    disk_case("cat, space, Enter", "cat \n\x1b", [TABLE]),
    disk_case("ls, cat readme, typing", "ls\ncat readme\nab\x1b", [LISTING, TABLE, 129]),
    disk_case("cat readme, clear", "cat readme\nclear\n\x1b", [TABLE, 129]),
    typed("calc 2+3*4", "calc 2+3*4\x1b"),
    typed("calc 2+3*4, Enter", "calc 2+3*4\n\x1b"),
    typed("calc 12*12, Enter", "calc 12*12\n\x1b"),
    typed("calc 200-45*3, Enter", "calc 200-45*3\n\x1b"),
    typed("calc 2+a, Enter", "calc 2+a\n\x1b"),
    typed("calc, space, Enter", "calc \n\x1b"),
    typed("calc 1+2*3-4+5*6*7+8-9, Enter", "calc 1+2*3-4+5*6*7+8-9\n\x1b"),
    typed("+-* typed", "+-*\x1b"),
    case("main - and =, typed", [0x0C, 0x8C, 0x0D, 0x8D, 0x01]),
    typed("calc 6*7, then help", "calc 6*7\nhelp\n\x1b"),
    disk_case("session with echo, ls, cat and calc", "help\necho hi\nls\ncat readme\ncalc 2+3*4\nhalt\n",
              [LISTING, TABLE, 129]),
]
