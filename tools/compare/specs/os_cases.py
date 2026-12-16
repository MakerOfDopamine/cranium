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

# Added 17 Dec, before the full-word matcher was built (OPEN-QUESTIONS 31), and not to be changed
# to suit a result. WORD_CHANGED: lines that run a command under first-letter matching and answer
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
