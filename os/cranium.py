"""Cranium: the OS. ROADMAP.md lays out the milestones; this is milestone 11, with R1 (room to
grow: three loops): a small shell with a clock, the memory size, a command that takes an argument
(echo), read-only files on the disk (ls, cat) and a calculator (calc). The banner also goes to the
first serial port.

The screen is cleared, with a title on row 0 and a prompt and cursor on row 24. A line goes to
the debug port, and then a line editor runs. Letters, digits, space and + - * (the keypad's,
and the main '-' and '=' keys: '=' types '+', as there is no Shift) typed on the keyboard
appear at the cursor, and Backspace takes the last one back. A full line (75 characters)
refuses further letters. Enter runs the line as a command and answers in the reply panel
(row 22):

    help     lists the commands         ver      shows the version
    clear    empties the panel          halt     stops the machine
    reboot   restarts it                time     shows the hardware clock's hh:mm:ss on row 23
                                        ("?" if the clock chip is not in BCD, 24-hour mode)
    mem      shows the memory above 1 MB, in KB, in hex, on row 23 (columns 54-57)
    echo x   shows x (the rest of the line after "echo ") on row 22
    ls       shows the names of the files on the disk (rows 20-22)
    cat x    shows file x (its three lines, on rows 20-22); "?" if there is no such file
    calc x   works out x (digits, + - * and x for times, * first; numbers 0 to 255, wrapping) and
             shows it on row 23 (columns 45-47) until the next calc; "?" for anything else,
             and for an operator with no number after it ("2*-3", "1+": ISSUES 27)
    anything else answers "?"; an empty line empties the panel

A command is its whole word and nothing else: "hel", "helpx", "help " (a trailing space) and
"reboot now" all answer "?" (OPEN-QUESTIONS 31; the table `commands` in build(), match_plan()).
A command that takes an argument needs exactly one space after its word ("echo" alone answers
"?"; "echo " shows nothing); a second space belongs to the argument (OPEN-QUESTIONS 41).
Esc also halts. Keys outside the typewriter keys
(arrows, the keypad, the media keys) send 0xE0 and a second byte; that byte is read with the
0xE0 and dropped, keypad Enter's too (ISSUES 23, OPEN-QUESTIONS 32). build(probe=n) builds milestone 3's
key probe instead.

Build and run (never to the default name: a running viewer may have build/disk.img open):

    tools/build.py os/cranium.py -o cranium --report && tools/qemu.py build/cranium.img

The files (FILES) go on the disk after the program (DISK_TAIL, which tools/build.py appends):
sector 129 on, one file each (16 zero bytes, then three lines of 80); sector 254 the listing
that ls shows, written by the build; sector 255 the table (16 entries: the name as the input
row shows it, 8 bytes, then the start sector, the length in sectors and 6 zeros). A sector holds
256 useful bytes, the low byte of each 16-bit word (ISSUES 1.1.2). The OS reads them through the
IDE ports: the command to 0x1F2-0x1F7, a wait until the status (0x1F7) is exactly 0x58, then
256 ',' on 0x1F0 (disk(), lookup(), show_file()).

The screen is a form with fixed places (DESIGN.md, "The screen and home"):

    row 0         title
    row 19        column 63's colour cell is 0: the top mark, where scans left along the
                  panel's colour cells stop (the panel is found by scans, not long runs of '<')
    rows 20-22    reply panel
    row 23        column 0's colour cell is 0: the end mark for wiping the panel
    row 24        input: '>' in column 0, a zero character in column 1, text from column 2;
                  every cell after the cursor holds character 0x60 and colour 0, so the cursor's
                  colour cell and the next two cells always form a station for port 0x60
    after it      home (0xB8FA0 on): the OS's own cells, right next to the input row

The keyboard is polled (interrupts are off). At boot the OS writes 0xAE (keyboard on) and 0xA7
(mouse port off) to port 0x64; after that an 8042's status reads 0x1C when no byte waits and
0x1D when one does (bit 3, "last write was a command", is set by the writes; measured in QEMU;
ISSUES 19). The wait loop polls until the status is exactly 0x1D: a controller that ignored
the commands and shows other values would leave the shell waiting for ever (ISSUES 19.1).

The cursor is not a number but a place: the first colour cell on row 24 that is 0 is the one
after the cursor's, and a scan finds it. Every pass of the key loop waits at home for a key,
goes to row 24's start (a fixed 159 cells), scans to the cursor, reads the key into the cursor's
colour cell (c+1; the station is c+1, c+2, c+3), handles it there, and scans on to home (the
first zero character cell after the cursor is home's pad).

Every byte of a loop is scanned by its `]` on every pass, and code after a loop's `]` costs
nothing while that loop goes round. So the main loop is three loops, nested by how often their
code runs (ROADMAP.md, "Room to grow", milestone R1; main_loop()):

    the key loop      every key byte; Enter and Esc end it
    the line loop     around it: wipes the line, waits for keys, and after Enter wipes the panel
                      and matches the line (the tree). A line that needs no command's code (empty,
                      "clear", or no command: "?") is finished there and the line loop goes on.
    the outer loop    around that, after the line loop's end: the commands' code (run_command()),
                      reached only when a command matched; then the line loop again.

So a key byte scans only the key loop (2,316 bytes), an empty line or an unknown word only the
line loop, and only a command scans the commands' code: code added for commands costs an empty
Enter nothing (the tests check this with build(filler=n)). The line loop's and the outer loop's
cells are colour cells of row 23, columns 74 to 79 (0x07 at rest, as they show), next to row
24's start where both loops end; Enter marks the line by making column 1's zero character 1
(where its scan back stops on the way to the cursor), and the line loop runs the line when it
finds it so. halt and reboot end both loops; their line is wiped after them.

Around the cursor's character cell c:

    c-2   the character before the cursor (or the zero in column 1: the line is empty)
    c     the cursor '_'               c+1  its colour: the key is read here
    c+2   0x60, the station's port     c+3  0: the port's high byte; the switch's flag
    c+4   0x60                         c+5  0
    c+6   0x60, or home's pad (0)      c+7  0: "a letter was typed"
          when the line is full             (home's second cell when the line is full)

c+5 marks "Backspace moved the cursor back", for the colour fix after the switch.

Backspace is all local: if c-2 holds a letter (not column 1's zero), c becomes 0x60 and c-2
the cursor. Enter, like Esc, has to reach home, which is not at a fixed distance from the
cursor: its case scans there, ends the key loop (`typing`; Esc also clears "alive"), and scans
back: left along the characters to column 1's zero (which Enter makes 1: the line waits), then
right to the cursor. The line is then run at row 24's start, in the line loop: the panel is
wiped; the line is matched against the command words; and the next pass of the line loop
starts with a walking loop that wipes row 24 from the cursor leftwards to column 1's zero.

Matching is a tree of switches, one level per column, built from the table of words: a switch on
column 2 (a fixed cell, with column 1's zero as its flag) on the first letters; inside each case,
a switch on column 3 with column 2 (used up by its switch, so 0) as the flag, and so on. A word
ends where its next column holds the cursor '_': that case sets the command's flags (the code
runs later, in the outer loop). Every other value is a miss, and does nothing there. Column 1's
colour cell (0x07 at rest, invisible) holds the reply's number: it is made 1 ("?") first, and a
command's case changes it to its reply's number (0: no reply). For a command, one drain then
moves the number to row 22 and one switch there writes the reply, so the trip between the rows
is not in every reply's code (ISSUES 1.2.1.1.8); the line loop writes "?" itself. Columns where
3 or more switches can run (3 to 6 now) are first shifted down by 0x5F, so that the cursor is 0
and 'a' 2 and each switch counts from a small number, and shifted back afterwards (the cells
after the cursor are the key station's 0x60s). Both shifts are one loop each, counted on column
1's zero character: 19 passes of 5 for all four columns, fewer bytes than 95 '-' or '+' a column. A switch uses its cell up (leaves it 0): the shift
back makes such a cell non-zero again, and on an unshifted column it is set to 1, or the wipe
would stop early. Each byte of this code costs about 10 x86 on every Enter (scanned by the line
loop's ']', and run or skipped), so it is kept short; a key byte does not scan it.

c+7 is set to 1 ("a letter was typed") before the switch; every case that is not a letter, and
the default, takes it off again. A letter's case only adds to c (the cursor's '_' becomes the
letter: 'a' is +2), with a short loop on c+1 where that is fewer bytes.
After the switch, if c+6 is not the pad there is room: c+2 becomes the new cursor and c+3 its
colour. If c+6 is the pad, the line is full and c gets its '_' back: the letter is refused.
So the cursor stops at column 77 and no flag ever reaches past home's second cell.

The clock (`time`): the CMOS chip is asked for a register by writing its number to port 0x70
and answers on port 0x71, in BCD (0x34 means 34). Its station stands on row 23, made invisible:
data is column 59's colour cell (0 at rest), the port's low byte is column 60's character (0x70,
shown black on black because the port's high byte is column 60's colour, 0). Each byte is
counted down into two digit cells on row 23: every unit adds 1 to the ones digit, and every 16
units (a counter at column 62, with the colour cell beside it 0 for kit.test) take 16 off the
ones and add 1 to the tens. The clock shows what it read; it does not tick. Register B is read
first: unless it says BCD and 24-hour mode, `time` answers "?" (ISSUES 24).

Boot: the head walks to the screen as os/hi.py does, but in strides of 4399 (it lands on
0xB8F8B, row 24 column 69's colour, near home), runs straight on to home and clears it, comes back to row 0 and writes the title, then
clears every character cell after the title with a walking loop that stops on home's second
cell (0). The debug line's last byte, a newline, tells a test that the program has got this far.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from kit import Cell, Program, Station  # noqa: E402

VERSION = "0.1"
TITLE = "Cranium " + VERSION

SCREEN = 0xB8000
ROW = SCREEN + 24 * 160       # the input row
HOME = SCREEN + 4000          # the first cell after the screen
HOME_CELLS = 15               # cleared at boot: they start as 0x20/0x07, not zero
CURSOR = ord("_")
BLANK = 0x60                  # an empty cell after the cursor: character 0x60 (the port), colour 0
PANEL = 20                    # first row of the reply panel
TOP = (19, 63)                # its colour cell is 0: the top mark, where scans left along the
                              # colour cells stop (wipe_panel(), and files from milestone 10)
LINE_MAX = 75                 # characters the input line holds: columns 2 to 76
HELP = "help ver clear time mem halt reboot echo ls cat calc"
CLOCK = 72                    # row 23 column where hh:mm:ss starts
ANSWER = 45                   # row 23 columns 45 to 47: calc's answer; 48 to 53 its working cells
MEM = 54                      # row 23 column where the memory size (4 hex digits) starts
CMOS = 59                     # row 23 columns 59 to 66: the clock chip's working cells
STRIDE = 4399                 # the walk to the screen: cells per step
KBC_COMMANDS = (0xAE, 0xA7)    # to port 0x64 at boot: keyboard on, mouse port off
IDLE = 0x1C                   # keyboard status with no byte waiting (measured in QEMU)
CLOCK_MODES = (0x02, 0x03, 0x0A, 0x0B)   # clock register B values `time` trusts: BCD, 24-hour
PROBE_KEYS = 16               # key bytes the probe shows before it halts

# Scancode set 1: press codes. A release is the press + 0x80.
SCANCODES = {"1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06, "6": 0x07, "7": 0x08,
             "8": 0x09, "9": 0x0A, "0": 0x0B,
             "q": 0x10, "w": 0x11, "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15, "u": 0x16,
             "i": 0x17, "o": 0x18, "p": 0x19,
             "a": 0x1E, "s": 0x1F, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23, "j": 0x24,
             "k": 0x25, "l": 0x26,
             "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F, "b": 0x30, "n": 0x31, "m": 0x32,
             " ": 0x39,
             "+": 0x4E, "-": 0x4A, "*": 0x37}        # the keypad's + - * (milestone 11, calc)
KEYS_ALSO = {0x0C: "-", 0x0D: "+"}  # the main '-' key, and '=' (the shell has no Shift: it types '+')
ESC, BACKSPACE, ENTER = 0x01, 0x0E, 0x1C
EXTENDED = 0xE0                # the prefix of the keys outside the typewriter keys
KEY_OFFSET = 0x20              # added to a key byte before the switch: 0xE0 becomes 0
# QEMU's names for the keys, for the monitor's sendkey (tools/qemu.py boot(keys=...))
QEMU_KEYS = {" ": "spc", "\b": "backspace", "\n": "ret", "\x1b": "esc",
             "+": "kp_add", "-": "kp_subtract", "*": "kp_multiply"}


def scancodes(text):
    """The bytes the keyboard sends for typing text: a press and a release per character.
    "\b" is Backspace, "\n" Enter, "\x1b" Esc."""
    codes = []
    for ch in text:
        sc = {"\b": BACKSPACE, "\n": ENTER, "\x1b": ESC}.get(ch) or SCANCODES[ch]
        codes += [sc, sc | 0x80]
    return codes


def qemu_keys(text):
    return [QEMU_KEYS.get(ch, ch) for ch in text]


def key_inputs(codes, idle=0):
    """Simulator inputs for a list of key bytes: for each, `idle` polls that find nothing, then
    one that finds a byte waiting (port 0x64), and the byte itself (port 0x60)."""
    return {0x64: bytes([IDLE] * idle + [IDLE + 1]) * len(codes), 0x60: bytes(codes)}


# Milestone 10: files, in disk sectors after the program, read through the IDE ports (ROADMAP.md).
# A sector holds 256 useful bytes: each ',' on port 0x1F0 gives the low byte of the next 16-bit
# word, and the high byte is lost (ISSUES 1.1.2), so the build stores one byte per word.
FIRST_FILE = 129              # the first sector after the 64 KiB program: one file per sector
LISTING = 254                 # what `ls` shows: a file the build writes from the table
TABLE = 255                   # the file table: 16 entries of 16 bytes
ENTRIES, ENTRY = 16, 16
NAME_CELLS = 8                # a name as the input row shows it: 1 to 7 characters, the cursor, 0x60s
FILE_LINES, FILE_WIDTH = 3, 80
FILES = {
    "readme": ("This file was read from the disk, after the program, through the IDE ports.",
               "ls lists the files. cat and a name shows one here, three lines of 80 at most.",
               "The disk is only read: nothing in Cranium writes to it."),
    "notes": ("Notes",
              "Every byte of this text sits in the low half of a 16-bit word on the disk.",
              "Brainfuck reads it with one ',' per byte, straight into the screen."),
    "hello": ("Hello from a file.",),
}


def name_key(name):
    """A file's name as the input row shows it once typed: its characters, the cursor, 0x60s."""
    if not 1 <= len(name) < NAME_CELLS or any(ch == " " or ch not in SCANCODES for ch in name):
        raise ValueError(f"file name {name!r}: 1 to {NAME_CELLS - 1} letters or digits")
    return (name.encode() + bytes([CURSOR]) + bytes([BLANK]) * NAME_CELLS)[:NAME_CELLS]


def file_text(lines):
    """A file's sector (256 useful bytes): 16 zero bytes, which land on row 19 after the top
    mark, then three lines of 80 characters, each padded with zeros (a zero shows as a blank)."""
    if len(lines) > FILE_LINES or any(len(line) > FILE_WIDTH for line in lines):
        raise ValueError(f"a file is at most {FILE_LINES} lines of {FILE_WIDTH} characters")
    if any(not 0x20 <= ord(ch) < 0x7F for line in lines for ch in line):
        raise ValueError("a file's text is printable ASCII")
    body = b"".join(line.encode().ljust(FILE_WIDTH, b"\0") for line in lines)
    return bytes(256 - FILE_LINES * FILE_WIDTH) + body.ljust(FILE_LINES * FILE_WIDTH, b"\0")


def listing_lines(names):
    """The names, two spaces apart, in lines of 80 at most."""
    lines = [""]
    for name in names:
        if lines[-1] and len(lines[-1]) + 2 + len(name) > FILE_WIDTH:
            lines.append("")
        lines[-1] += ("  " if lines[-1] else "") + name
    return lines


def disk_sectors(files=None):
    """{sector: its 256 useful bytes} for the files (name -> lines of text): one sector each from
    FIRST_FILE on, the table, and the listing that `ls` shows."""
    files = FILES if files is None else files
    if len(files) > min(ENTRIES, LISTING - FIRST_FILE):
        raise ValueError(f"at most {ENTRIES} files")
    sectors, table = {}, b""
    for i, (name, lines) in enumerate(files.items()):
        sectors[FIRST_FILE + i] = file_text(lines)
        table += name_key(name) + bytes([FIRST_FILE + i, 1]) + bytes(ENTRY - NAME_CELLS - 2)
    sectors[TABLE] = table.ljust(ENTRIES * ENTRY, b"\0")
    sectors[LISTING] = file_text(listing_lines(files))
    return sectors


def disk_tail(files=None):
    """The disk after the program (tools/build.py appends it): sectors FIRST_FILE to TABLE, one
    useful byte in the low half of each 16-bit word."""
    sectors = disk_sectors(files)
    return b"".join(bytes(b for ch in sectors.get(n, bytes(256)) for b in (ch, 0))
                    for n in range(FIRST_FILE, TABLE + 1))


DISK_TAIL = disk_tail()
DISK_READY = 0x58             # the disk's status while a sector's data waits (measured in QEMU)
DISK_BUSY = 0xD0              # ... and just after a command


def disk_inputs(sectors, busy=0, files=None):
    """Simulator inputs for reading these sectors in this order: for each, `busy` status reads
    that find the drive busy, then one that finds the data waiting (port 0x1F7), and its 256
    bytes (port 0x1F0). The simulator has no disk (ISSUES 1.1.2.4): it cannot tell whether the
    program asked for these sectors; a test checks the sector numbers written to port 0x1F3."""
    data = disk_sectors(files)
    return {0x1F7: bytes([DISK_BUSY] * busy + [DISK_READY]) * len(sectors),
            0x1F0: b"".join(data.get(n, bytes(256)) for n in sectors)}


# What tools/build.py runs in the simulator for the profile and --report: commands typed with
# idle polls between the key bytes, ending with "halt".
SIM_INPUTS = {**key_inputs(scancodes("help\nver\ntime\nmem\nhello world 42\b\b43\n\nls\ncat readme\ncalc 2+3*4\nhalt\n"),
                            idle=3),
              0x71: bytes([0x02, 0x12, 0x34, 0x56, 0x3C, 0x00]),   # the clock chip: register B
                                                     # (BCD, 24-hour), hours, minutes, seconds (BCD),
                                                     # memory high and low byte
              **disk_inputs([LISTING, TABLE, FIRST_FILE], busy=2)}   # ls, then cat readme


def text_loop(values):
    """(passes, step) for making these character values with one loop that adds `step` to
    each of them per pass, chosen for the fewest bytes; (0, 0) if plain runs are shorter.
    Bytes counted: the counter's run, `step` per character per pass (plus 2 to move on),
    and each character's distance from the base."""
    best, plain = (0, 0), sum(values)
    for step in range(1, 16):
        for n in range(1, 128):
            base = n * step
            near = [v for v in values if abs(v - base) < v]
            if len(near) < 2:
                continue
            size = 8 + n + len(near) * (step + 2) + sum(abs(v - base) for v in near) + \
                sum(v for v in values if abs(v - base) >= v)
            if size < plain:
                best, plain = (n, step), size
    return best


def letter_loop(delta, distance=1):
    """(passes, step) for adding delta to a cell with a loop on a zero cell `distance` cells from
    it (the cursor's cell and the one beside it, for a letter), if that is fewer bytes than a
    straight run, else (0, 0). The loop costs about 6 bytes more than its counter's run, its step
    and the run left over, and 2 more for each further cell between the two."""
    best, size = (0, 0), abs(delta)
    extra = 6 + 2 * (distance - 1)
    for step in range(-30, 31):
        for n in range(1, 30):
            if step and n * abs(step) <= abs(delta) + abs(step) and n + abs(step) + abs(delta - n * step) + extra < size:
                best, size = (n, step), n + abs(step) + abs(delta - n * step) + extra
    return best


class MatchPlan:
    """How command() matches the line: which input-row columns are first shifted down by
    OFFSET, so that their switches count from small numbers (the cursor is 0, 'a' is 2); and
    the shift's loop, (passes, step) with passes * step = OFFSET, chosen for the fewest bytes."""
    def __init__(self, offsets):
        self.offsets = offsets
        if len(set(offsets.values())) > 1:
            raise ValueError("every shifted column must have the same offset (one loop shifts them all)")
        cols = len(offsets)
        self.loop = min(((n, OFFSET // n) for n in range(1, OFFSET + 1) if OFFSET % n == 0),
                        key=lambda ns: ns[0] + cols * ns[1])


OFFSET = CURSOR     # the cursor becomes 0, letters 2 to 27; the 0x60 after the cursor becomes 1
REPLY_GAP = 5       # the reply's number goes this many columns past the longest reply (os_reply_codes.py)
MATCH_MIN = 3       # switches a column needs to be shifted (match_plan())


def match_plan(words):
    """A column gets the offset when at least 3 switches can run on it: the offset costs about
    2 * OFFSET bytes (down before the switches, up after), each switch on an unshifted column
    about OFFSET (its first count down, from 0 to the smallest case). Column 2 has one switch
    (the first letter) and is never shifted. Each byte of command() costs about 10 x86 on every
    Enter (scanned by the line loop's ']', then run or skipped), so fewer bytes is cheaper too."""
    offsets = {}
    for depth in range(1, max(len(w) for w in words) + 1):
        switches = {w[:depth] for w in words if len(w) >= depth}
        if len(switches) >= MATCH_MIN:
            offsets[2 + depth] = OFFSET
    return MatchPlan(offsets)


def BOOT_BYTES(p):
    """Bytes of the program before the main loop (run once), for size budgets."""
    once = ("(top level)", "to_screen", "clear_home", "keyboard_commands", "title", "clear_screen", "layout", "clock_station", "say")
    return sum(size for name, size, _ in p.routines() if name in once)


def LOOP_SPANS(p):
    """The loops of main_loop() that hold one another, outermost first: [(offset of its '[',
    offset of the matching ']', bytes from one to the other, both included)]. A loop's `]`
    scans back over all of it on every pass, so these are the sizes that cost: the key loop's
    is paid twice per key byte, each other loop's once per pass (ROADMAP.md, "Room to grow").
    BOOT_BYTES adds up routines, which cannot say how long a loop is."""
    code = p.code()
    names = [n for n, _, _ in p.routines()]
    rid = names.index("main_loop")
    owner = [0] * len(code)
    for start, end, r in p.listing()["spans"]:
        owner[start:end] = [r] * (end - start)
    match, stack = {}, []
    for i, b in enumerate(code):
        if b == ord("["):
            stack.append(i)
        elif b == ord("]"):
            match[stack.pop()] = i
    first = owner.index(rid)
    spans, i = [], code.index(b"[", first)
    while True:
        spans.append((i, match[i], match[i] - i + 1))
        j = i + 1
        while j < match[i] and not (code[j] == ord("[") and owner[j] == rid):
            j = match[j] + 1 if code[j] == ord("[") else j + 1
        if j >= match[i]:
            return spans
        i = j


def build(probe=None, filler=0):
    """probe: build milestone 3's key probe, which shows this many key bytes in the cursor's
    colour and halts. 0: halt once the screen is laid out.
    filler: this many bytes of code that never runs ('+-' pairs in a `when` on a cell that is
    0 there), placed among the commands' code: for the tests that check what a command's code
    costs a key or an Enter (ROADMAP.md, "Room to grow")."""
    p = Program()
    screen = p.frame("screen", SCREEN, lambda row, col: 2 * (80 * row + col))
    colour = p.frame("colour", SCREEN + 1, lambda row, col: 2 * (80 * row + col))
    pad = p.cell(HOME, "pad")                       # always 0: scans from the input row stop here
    end = p.cell(HOME + 1, "end")                   # always 0: the clearing walk stops here
    status = p.station(HOME + 2, 0x64, "status")    # keyboard status; also used for reboot
    wait = p.cell(HOME + 5, "wait")                 # unused since the exact wait (ISSUES 19.1)
    alive = p.cell(HOME + 6, "alive")               # the main loop runs while this is not 0
    entered = p.cell(HOME + 7, "entered")           # unused since milestone R1: Enter marks column 1
    debug = p.station(HOME + 8, 0xE9, "debug")
    serial = p.station(HOME + 12, 0x3F8, "com1")    # the first serial port (not set up: QEMU
                                                    # takes bytes without; real hardware may not)
    count = p.cell(HOME + 11, "keys to go")         # the key probe's
    typing = p.cell(HOME + 11, "typing")            # the shell's: the inner loop runs while this is not 0

    @p.routine
    def to_screen():
        p.right(1)                                    # onto odd addresses, where the colour bytes are
        # Strides of 4399 from 0x17E01 test zero RAM, then the gap that reads 0xFF, and land on
        # the first screen cell they test, row 24 column 69's colour, 21 cells before home: no
        # cell of the BIOS data at 0x9FC00-0x9FFFF is tested (found with tools/search's walk
        # family; tools/compare/specs/os_walk.py)
        p.stride_walk(STRIDE, until=0x07, lands_at=colour[24, 69])

    @p.routine
    def clear_home():
        for i in range(HOME_CELLS):
            p.clear(p.cell(HOME + i))
        p.build_station(status)
        p.build_station(debug)
        p.build_station(serial)
        keyboard_commands()

    @p.routine
    def keyboard_commands():
        """Commands to the keyboard controller (port 0x64), before the first poll: 0xAE enables
        the keyboard, 0xA7 disables the mouse port. On an 8042 a write to 0x64 sets status bit 3
        ("the last write was a command"), so the idle status is 0x1C whatever the BIOS wrote last
        (a BIOS that set the LEDs through port 0x60 leaves 0x14), and with the mouse off its
        bytes (status 0x3D) cannot come. Measured in QEMU: 0x1C idle, 0x1D with a key waiting,
        before and after the commands (QEMU's BIOS leaves bit 3 set). A real 8042 wants status
        bit 1 (its input buffer full) clear before each write. There is no wait for it: at boot
        the BIOS has finished with the controller, and a bit test costs a division in brainfuck
        (a loop counting the status down). If a command were lost anyway, the keyboard and mouse
        stay as the BIOS left them, and the idle status may be another value (ISSUES 19)."""
        for cmd in KBC_COMMANDS:
            p.set(status.data, cmd)
            p.out(status)
        p.set(status.data, 0)

    @p.routine
    def title():
        for i, ch in enumerate(TITLE):
            p.set(screen[0, i], ord(ch))              # unknown cells (BIOS text): [-], then the run

    @p.routine
    def clear_screen():
        """Every character cell after the title becomes 0, which shows as a blank. Colours stay
        0x07. Walks right along the colour cells, so it must have the zero at `end` ahead of it:
        leftwards it would reach memory that ignores writes, and never stop. Nearly every
        character is a blank (0x20) at boot, so 0x20 is taken off first: then [-] finds 0 and
        runs no pass, where it would run 32 (tools/compare/specs/os_clear.py)."""
        p.goto(colour[0, len(TITLE)])
        with p.walk(2, lands_at=end, writes=[(SCREEN, HOME)]) as at:
            p.add(at - 1, -0x20)
            p.clear(at - 1)

    @p.routine
    def layout():
        # Every character cell is 0 now and every colour cell 0x07 (the simulator checks these).
        p.assume(colour[TOP], 0x07)
        p.set(colour[TOP], 0)                         # the top mark: the panel is found by a scan
        p.assume(colour[PANEL + 3, 0], 0x07)
        p.set(colour[PANEL + 3, 0], 0)                # the end mark for wiping the panel
        for col in range(3):
            p.assume(screen[24, col], 0)
            p.assume(colour[24, col], 0x07)
        p.set(screen[24, 0], ord(">"))
        # The shell's line loop starts by wiping the line, which writes the cursor: the wipe's
        # walk needs a character that is not 0 there, and 1 is reached with one '+' (and cleared
        # by one pass of its [-]) where '_' takes 95 each. The key probe has no line loop.
        p.set(screen[24, 2], CURSOR if probe is not None else 1)
        # Every later cell of the row: character 0x60, colour 0. Stops on `end`.
        p.goto(colour[24, 3])
        with p.walk(2, lands_at=end) as at:
            p.clear(at)
            p.set(at - 1, BLANK)

    @p.routine
    def clock_station():
        """Row 23: the clock chip's station and counter, all shown black on black."""
        for col in (CMOS, CMOS + 1, CMOS + 3, CMOS + 5, CMOS + 7):
            p.assume(colour[23, col], 0x07)
            p.set(colour[23, col], 0)
        p.assume(screen[23, CMOS + 1], 0)
        p.set(screen[23, CMOS + 1], 0x70)
        for col in (ANSWER + 3, ANSWER + 4, ANSWER + 5):   # calc's countdowns: kit.test's zero cells
            p.assume(colour[23, col], 0x07)
            p.set(colour[23, col], 0)

    @p.routine
    def say(text):
        """Text to the serial port and the debug port, each character reached from the one
        before; the debug port gets each one last, so its last byte means "ready"."""
        for ch in text:
            p.set(serial.data, ord(ch))
            p.out(serial)
            p.set(debug.data, ord(ch))
            p.out(debug)

    @p.routine
    def wait_key():
        """Poll the keyboard status until it reads exactly 0x1D: a byte waits (bit 0), with bit 3
        set by the boot's commands (keyboard_commands()) and the mouse port off. Any other value
        keeps it polling (ISSUES 19.1): a controller that ignored the commands and idles at 0x14
        would show 0x15 with a key, and the shell would wait for ever. 516 x86 per poll that
        finds nothing (707 for the old wait, which left on any value but 0x1C)."""
        p.inp(status)
        p.add(status.data, -(IDLE + 1))
        with p.loop(status.data):
            p.inp(status)
            p.add(status.data, -(IDLE + 1))

    @p.routine
    def key_probe():
        # The cursor's colour cell and the two after it are a station for port 0x60 (layout()).
        key = Station(colour[24, 2], 0x60, "key")
        p.assume(key.lo, 0x60)
        p.assume(key.hi, 0)
        p.set(count, probe)
        with p.loop(count):
            wait_key()
            p.inp(key)
            p.add(count, -1)

    # ------------------------------------------------------------------ the main loop
    cur = Cell("cursor", 0, "cursor")              # the cursor's character cell, found by scanning

    def found_cursor():
        """What is true around the cursor whenever the head has just found it."""
        p.assume(cur + 2, BLANK)
        for k in (3, 5, 7):
            p.assume(cur + k, 0)

    @p.routine
    def to_cursor():
        p.goto(colour[24, 0])
        p.scan(2, lands_at=cur + 3)                 # along the colour cells to the first 0
        found_cursor()

    @p.routine
    def to_home():
        p.goto(cur + 4)
        p.scan(2, lands_at=pad)                     # along the 0x60s after the cursor to the pad

    def add_by_loop(counter, cell, delta):
        """Add delta to cell with a short loop counted on `counter` (known to be zero, and zero
        again after), where that is fewer bytes than a run: key-loop code is scanned on every
        key byte and runs rarely (ISSUES 1.2.1.1.10)."""
        n, step = letter_loop(delta, abs(cell.off - counter.off))
        if n:
            p.add(counter, n)
            with p.loop(counter):
                p.add(counter, -1)
                p.add(cell, step)
            delta -= n * step
        p.add(cell, delta)

    def typed(ch):
        def case():
            # the '_' becomes the letter (c+7 is 1 already). This code is scanned on every key
            # byte and runs only for its key, so it is made short: a loop counted on c+1 (the
            # switched cell: 0 inside a case, and 0 again when the loop ends) where that is shorter
            delta = ord(ch) - CURSOR
            n, step = letter_loop(delta)
            if n:
                p.assume(cur + 1, 0)
                p.add(cur + 1, n)
                with p.loop(cur + 1):
                    p.add(cur + 1, -1)
                    p.add(cur, step)
                delta -= n * step
            p.add(cur, delta)
        return case

    def at_home(cell):
        """A case that leaves the key loop (Enter, Esc): scan home, end the key loop (Esc also
        takes `alive` to 0), scan back; Enter makes column 1's zero character 1 on the way (the
        line waits), where the scan back stops anyway, so the key loop is no longer for it."""
        def case():
            not_a_letter()
            to_home()
            p.add(typing, -1)
            if cell == alive:
                p.add(alive, -1)                    # Esc
            # back: left along the characters to column 1's zero (every character from column 2
            # to 79 is a letter, the cursor or 0x60), then right along the colours to the cursor's.
            # Shorter code than the straight run of 159 '<' that to_cursor() uses, so cheaper on
            # every key byte that skips it, and dearer when it runs (only on Enter and Esc).
            p.goto(screen[24, 79])
            p.scan(-2, lands_at=screen[24, 1])
            if cell != alive:
                p.add(screen[24, 1], 1)             # Enter: the line waits to be run
            p.goto(colour[24, 1])
            p.scan(2, lands_at=cur + 1)             # the cursor's colour is 0 inside a case
            found_cursor()
            p.assume(cur + 3, 1)                    # the switch's flag, inside a case
        return case

    def not_a_letter():
        """c+7 is set to 1 before the switch ("a letter was typed"): every case that is not a
        letter, and the default, takes it off again first."""
        p.assume(cur + 7, 1)
        p.add(cur + 7, -1)

    def backspace():
        not_a_letter()
        with p.when(cur - 2):                       # a character (column 1's zero: empty line)
            p.add(cur, BLANK - CURSOR)              # the cursor's cell is an empty one again
            p.add(cur + 7, 1)
        with p.when(cur + 7):
            p.assume(cur + 1, 0)                    # the switched cell, 0 inside a case
            add_by_loop(cur + 1, cur - 2, CURSOR)   # the character's cell (now 0) is the cursor
            p.add(cur + 5, 1)                       # mark: the old cursor's colour must go to 0

    def extended():
        """0xE0 comes before the byte of a key outside the typewriter keys (arrows, keypad Enter,
        the media keys), and some of those bytes are a letter's (volume up is 0xE0 0x30, 'b').
        The keyboard sends the two bytes together, so the byte after it is waited for and read
        here, in the cursor's station (made a station for port 0x64 for the wait), and dropped.
        Keypad Enter (0xE0 0x1C) is dropped too (OPEN-QUESTIONS 32, the user's choice)."""
        p.assume(cur + 2, BLANK)                    # as found_cursor(): no other case has run
        p.assume(cur + 5, 0)
        p.assume(cur + 7, 1)                        # set before the switch: the wait's flag here
        p.assume(cur + 3, 1)                        # the switch's flag, inside a case
        p.add(cur + 3, -1)                          # the switch's flag: the port's high byte for now
        with p.loop(cur + 7):
            p.add(cur + 2, 0x64 - BLANK)
            p.inp(Station(cur + 1, 0x64, "key status"))
            p.add(cur + 2, BLANK - 0x64)
            p.add(cur + 1, -IDLE)
            with p.when(cur + 1):
                p.add(cur + 7, -1)
        p.inp(Station(cur + 1, 0x60, "extended key"))
        p.add(cur + 3, 1)
        p.clear(cur + 1)                            # dropped; c+7 is 0 already: not a letter

    @p.routine
    def key():
        p.inp(Station(cur + 1, 0x60, "key"))
        cases = {sc: typed(ch) for ch, sc in SCANCODES.items()}
        cases.update({sc: typed(ch) for sc, ch in KEYS_ALSO.items()})
        cases[ESC] = at_home(alive)
        cases[ENTER] = at_home(screen[24, 1])
        cases[BACKSPACE] = backspace
        cases[EXTENDED] = extended
        # 0x20 is added first so that 0xE0 is counted down as 0, the first case, rather than
        # past every case; key releases (0x80 to 0xDF) become 0xA0 to 0xFF, past them all
        p.add(cur + 1, KEY_OFFSET)
        p.add(cur + 7, 1)                           # "a letter was typed", unless a case says not
        # the flag is c+3, two cells from the key, so each level of the switch moves little
        p.switch(cur + 1, cur + 3, {(sc + KEY_OFFSET) & 0xFF: f for sc, f in cases.items()},
                 default=not_a_letter)              # key releases and other keys: nothing else
        p.add(cur + 1, 0x07)                        # the cursor's colour again ...
        with p.when(cur + 5):                       # ... unless Backspace moved the cursor back:
            p.add(cur + 1, -0x07)                   # then this cell is the station's high byte
        advance()

    @p.routine
    def advance():
        """A letter was typed at c: move the cursor on, or refuse it if the line is full."""
        with p.when(cur + 7):
            # c+7 is 1, as set before the switch: from here on it means "full" until room is found
            with p.when(cur + 6):                   # 0x60, or the pad when the line is full
                p.assume(cur + 6, BLANK)
                p.add(cur + 5, 1)
            with p.when(cur + 5):                   # room
                add_by_loop(cur + 3, cur + 6, BLANK)   # c+3: the switch's flag, 0 after it
                p.add(cur + 7, -1)
                p.add(cur + 2, CURSOR - BLANK)      # the next cell is the cursor now ...
                p.add(cur + 3, 0x07)                # ... and the station moves on with it
            with p.when(cur + 7):                   # full: the letter goes, the '_' comes back
                p.clear(cur)
                add_by_loop(cur + 3, cur, CURSOR)

    @p.routine
    def wipe_panel():
        """Rows 20 to 22, and row 19 after the top mark: every character 0. It starts at row 24
        column 1, where the line loop finds Enter's mark (until milestone R1 it came from home,
        by a scan left along row 24's characters): a scan left from column 1's colour along row
        23's colour cells, 27 columns a step, to the end mark (row 23 column 0's), which is 2
        cells after row 22 column 79's colour. A walk left along the panel's colour cells clears
        the characters, 8 a pass, and stops on the top mark. The way back is a scan right in
        strides of 20 columns, which tests only colour cells that are 0x07 (the panel's, and row
        23's columns 8 and 28) until row 23 column 48's, which is 0 at rest (calc's countdown,
        black on black): fewer x86 than scanning the whole panel to find the top mark and walking
        back, and it ends 96 cells nearer the input row (ISSUES 1.2.1.1.11). The strides are
        ISSUES 1.2.1.1.14.2."""
        p.goto(code)                                # 0x07: the reply's number is not made yet
        p.scan(-54, lands_at=colour[PANEL + 3, 0])  # row 23 columns 54, 27, then the end mark
        p.goto(colour[PANEL + 2, 79])
        # 8 characters a pass: a pass's ']' and moves are paid once for 8 (512 cells to the top
        # mark: 32 passes)
        with p.walk(-16, lands_at=colour[TOP], writes=[(screen[TOP].addr + 2, screen[PANEL + 3, 0].addr)]) as at:
            for k in range(1, 16, 2):
                p.clear(at - k)
        p.goto(colour[TOP] + 10)
        p.scan(40, lands_at=colour[PANEL + 3, ANSWER + 3])

    @p.routine
    def reply(row, text):
        """Text on a panel row just wiped, written as short code: this sits in the commands' code,
        so every byte of it is scanned on every command, and it runs only for its own. Spaces are left as
        the 0 the wipe left (it shows as a blank). Characters near one another are made by one
        loop that adds a base to all of them at once (the cell after the text counts), then a
        short run each; the rest by a plain run each."""
        cells = [(screen[PANEL + row, i], ord(ch)) for i, ch in enumerate(text) if ch != " "]
        for c, _ in cells:
            p.assume(c, 0)
        n, step = text_loop([v for _, v in cells])
        looped = [(c, v) for c, v in cells if n and abs(v - n * step) < v]
        if n:
            counter = screen[PANEL + row, len(text)]
            p.assume(counter, 0)
            p.set(counter, n)
            with p.loop(counter):
                p.add(counter, -1)
                for c, _ in looped:
                    p.add(c, step)
        for c, v in cells:
            p.add(c, v - n * step if (c, v) in looped else v)

    @p.routine
    def wipe_line():
        """Row 24 from the cursor back to column 2: every cell an empty one (0x60, colour 0);
        then column 2 is the cursor. Stops on column 1's zero."""
        to_cursor()
        p.goto(cur)
        with p.walk(-2, lands_at=screen[24, 1], writes=[(ROW, HOME)]) as at:
            p.set(at, BLANK)
            p.clear(at + 1)
        p.assume(screen[24, 2], BLANK)
        p.assume(colour[24, 2], 0)
        p.set(screen[24, 2], CURSOR)
        p.set(colour[24, 2], 0x07)

    def reboot():
        """0xFE to the keyboard controller's port 0x64 resets the machine (measured in QEMU).
        In the simulator nothing resets, so the machine is halted as well."""
        p.set(status.data, 0xFE)
        p.out(status)

    cmos = Station(colour[23, CMOS], 0x70, "cmos")
    count16 = screen[23, CMOS + 3]                  # each counter's colour cell and the next
    count_lo = screen[23, CMOS + 5]                 # character are 0 (kit.test)
    count_hi = screen[23, CMOS + 7]

    def read_cmos(reg):
        """The clock chip's register `reg` into the station's data cell: its number to port 0x70,
        the answer from port 0x71."""
        p.set(cmos.data, reg)
        p.out(cmos)
        p.add(cmos.lo, 1)
        p.inp(Station(cmos.data, 0x71, "cmos.answer"))
        p.add(cmos.lo, -1)

    def counter(c, n):
        p.assume(c + 1, 0)
        p.assume(c + 2, 0)                          # kit.test's two zero cells
        p.set(c, n)

    def digits(tens, ones, hexa):
        """Count the byte in the station's data cell down into two digit cells: each unit adds
        1 to `ones`; every 16 units take 16 off it and add 1 to `tens` (a countdown of 16). The
        clock's bytes are BCD, so a digit never passes 9. For hex (hexa=True), a countdown of 10
        per digit adds 7 when the digit passes '9', so it goes on at 'A'."""
        p.set(tens, ord("0"))
        p.set(ones, ord("0"))
        counter(count16, 16)
        if hexa:
            counter(count_lo, 10)
            counter(count_hi, 10)
        for c in (tens, ones, count16, count_lo, count_hi):
            p.forget(c)                             # the loop changes them
        with p.loop(cmos.data):
            p.add(cmos.data, -1)
            p.add(ones, 1)
            p.add(count16, -1)
            if hexa:
                p.add(count_lo, -1)
                p.test(count_lo, orelse=lambda: p.add(ones, 7))     # '9' + 1 + 7 = 'A'

            def carry():
                p.add(ones, -16 - (7 if hexa else 0))
                p.add(tens, 1)
                p.add(count16, 16)
                if hexa:
                    p.add(count_lo, 16)             # it was 10 - 16: back to 10
                    p.add(count_hi, -1)
                    p.test(count_hi, orelse=lambda: p.add(tens, 7))
            p.test(count16, orelse=carry)
        for c in (count16, count_lo, count_hi) if hexa else (count16,):
            p.clear(c)

    @p.routine
    def clock():
        """hh:mm:ss on row 23 from the clock chip's registers 4, 2 and 0 (BCD), if register B says
        BCD and 24-hour mode; otherwise the reply is "?" (ISSUES 24). B is 0x02 under QEMU: bit 1
        24-hour, bit 2 clear for BCD. Bits 0 (daylight saving) and 3 (square wave) do not change
        the time's format and may be set; any of bits 4 to 7 (interrupts, "set" mode) also gives
        "?", which is cautious: their values are just not tried. B is only read, never written."""
        p.assume(cmos.data, 0)
        read_cmos(0x0B)
        p.assume(count16, 0)

        def show():
            for reg, col in ((4, CLOCK), (2, CLOCK + 3), (0, CLOCK + 6)):
                read_cmos(reg)
                digits(screen[23, col], screen[23, col + 1], hexa=False)
            for col in (CLOCK + 2, CLOCK + 5):
                p.set(screen[23, col], ord(":"))
        ok = count_lo                               # 0 at rest; `time` does not use it

        p.assume(ok, 0)
        p.switch(cmos.data, count16, {b: (lambda: p.add(ok, 1)) for b in CLOCK_MODES},
                 default=lambda: p.add(code, 1))   # the reply's number: 1 is "?"
        with p.when(ok):
            show()

    @p.routine
    def memory():
        """The memory above 1 MB, in KB, as 4 hex digits on row 23: the clock chip's registers
        0x18 (high byte) and 0x17 (low byte), as the BIOS set them."""
        p.assume(cmos.data, 0)
        for reg, col in ((0x18, MEM), (0x17, MEM + 2)):
            read_cmos(reg)
            digits(screen[23, col], screen[23, col + 1], hexa=True)

    def nothing():
        pass

    def filler_code():
        """build(filler=n): n bytes that never run, in a `when` on column 1's zero character."""
        if filler:
            p.forget(screen[24, 1])
            with p.when(screen[24, 1]):
                p.raw("+-" * (filler // 2) + "+" * (filler % 2))

    # The commands: a line runs one only if it is exactly its word (no trailing space). Adding a
    # command is one entry here: (its reply on the panel or None, what else it does or None),
    # and its word in HELP, which the build checks.
    # node() builds the switches from this table. "" is the empty line.
    commands = {
        "": (None, None),                           # an empty line: the panel is wiped already
        "help": (HELP, None),
        "ver": (TITLE, None),
        "clear": (None, None),                      # the panel is wiped already
        "time": (None, lambda: p.add(time_flag, 1)),
        "mem": (None, lambda: p.add(mem_flag, 1)),
        "halt": ("halted", lambda: p.add(end_flag, 1)),
        "reboot": (None, lambda: p.add(end_flag, 2)),
        "echo ": (None, lambda: p.add(echo_flag, 1)),   # the text is copied after the reply
        "ls": (None, lambda: p.add(prompt, -2)),        # sector LISTING (disk())
        "cat ": (None, lambda: (p.add(prompt, -1), p.add(echo_flag, 1))),   # TABLE, and look the name up
        "calc ": ("?", lambda: p.add(calc_flag, 1)),    # "?" unless the expression ends well
    }
    plan = match_plan([w.rstrip() for w in commands])
    # The reply's number: 0 none, 1 "?" (no command matched), then each reply in the table.
    replies = ["?"] + [r for r, _ in commands.values() if r not in (None, "?")]
    words = [w.rstrip() for w in commands]
    if HELP.split() != sorted(HELP.split(), key=words.index) or set(HELP.split()) != set(words) - {""}:
        raise ValueError("HELP must list every command in `commands`, in the same order")
    # past every reply's text and the loop counter reply() puts right after it (the switch's flag
    # is the column before), and near them: column 40 for "help ver clear time mem halt reboot"
    reply_col = max(len(r) for r in replies) + REPLY_GAP
    if reply_col > 79:
        raise ValueError("a reply is too long for one panel row")
    code = colour[24, 1]                            # 0x07 at rest; the reply's number while a line runs
    echo_flag = colour[24, 2]                       # 0x07 at rest; 8 when the line is "echo ..." (or
                                                    # "cat ...": the lookup's flag, see disk())
    prompt = screen[24, 0]                          # '>' at rest; less the sector to read for ls, cat
    calc_flag = colour[24, 0]                       # the prompt's colour: 0x07 at rest, 8 for "calc ..."
    file_mark = screen[23, 1]                       # 0 at rest; 1 while a sector waits to be shown
    FILE = len(replies) + 1                         # the reply's number for "show the sector read"
    if (ord(">") - (256 - LISTING)) & 0xFF != ord(">") - 2 or (ord(">") - (256 - TABLE)) & 0xFF != ord(">") - 1:
        raise ValueError("ls and cat take 2 and 1 off the prompt: LISTING and TABLE must be 254 and 255")
    panel_code = screen[PANEL + 2, reply_col]       # the number, moved to the panel (0 after the wipe)
    # The loops' cells and the commands' flags: colour cells of row 23 (0x07 at rest, as shown),
    # next to row 24's start, where the tree runs and both outer loops end. Each is 0x07 again
    # before a key is read (ISSUES 1.2.1.1.14, ROADMAP.md milestone R1).
    light = colour[23, 79]                          # 1 while the tree runs; 0 once a command matched
    time_flag, mem_flag = colour[23, 78], colour[23, 77]   # 8 for time, mem
    end_flag = colour[23, 76]                       # 8 for halt, 9 for reboot
    command_waits = colour[23, 75]                  # 8: the line loop ended for a command's code
    again = colour[23, 74]                          # the line loop's and the outer loop's cell
    waiting = screen[24, 1]                         # column 1's zero character: 1 after Enter
    LIGHT = ("", "clear")                           # lines the line loop finishes itself (and "?")

    def node(prefix):
        """The switch on the column after `prefix` (column 2 + len(prefix)), with the column
        before it as the flag (used up by the switch one level up, so 0; column 1's zero for the
        first). A case is a letter that continues some command's word, or the cursor, which ends
        the word there; for a word that takes an argument (written with its space in `commands`)
        the space ends it instead, and the cursor is not a case: "echo" alone answers "?". Nothing
        else is a case: the default does nothing, and "?" comes later."""
        col = 2 + len(prefix)
        cell, off = screen[24, col], plan.offsets.get(col, 0)
        cases = {}
        for word, (text, action) in commands.items():
            if word.rstrip() == prefix:
                def matched(text=text, action=action, word=word):
                    p.add(code, (replies.index(text) + 1 if text else 0) - 1)
                    if word not in LIGHT:
                        p.add(light, -1)
                    if action:
                        action()
                end = ord(" ") if word.endswith(" ") else CURSOR
                cases[(end - off) & 0xFF] = matched
        stems = [w.rstrip() for w in commands]
        for ch in sorted({w[len(prefix)] for w in stems if w.startswith(prefix) and len(w) > len(prefix)}):
            cases[(ord(ch) - off) & 0xFF] = lambda ch=ch: node(prefix + ch)
        flag = screen[24, col - 1]
        if prefix:
            # The switch first counts the cell from 0 down to its smallest case. On a column
            # that is not shifted, or before a space, that is a long run, which runs only on lines
            # that get this far and is scanned on every Enter: the column before (the flag, 0
            # here) counts a short loop for it instead, where that is fewer bytes (ISSUES 1.2.1.1.13).
            # Not on the way to "reboot"'s end: that line ends the machine, so it never gets a
            # loop's scan back over the bytes saved, and the loop would make it dearer.
            below = {w.rstrip() for w in commands if w.startswith(prefix)}
            low = min(cases) if below - {"reboot"} else 0
            delta = -low if low <= 128 else 256 - low
            n, step = letter_loop(delta, 2) if low else (0, 0)
            if n:
                p.assume(flag, 0)
                add_by_loop(flag, cell, delta)
                cases = {(v - low) & 0xFF: f for v, f in cases.items()}
        p.switch(cell, flag, cases)
        if col not in plan.offsets and prefix:
            p.add(cell, 1)                          # used up: non-zero again for wipe_line()

    @p.routine
    def match():
        """The tree (in the line loop). Leaves the reply's number in `code`, the commands' flags,
        and `light`: 1 if no command matched, or the line is one the line loop finishes itself
        (LIGHT); 0 for a command, whose code runs after the line loop."""
        p.assume(code, 0x07)
        p.add(code, 1 - 0x07)
        p.assume(light, 0x07)
        p.add(light, 1 - 0x07)
        shift(-1)
        node("")
        p.set(screen[24, 2], 1)
        shift(1)

    @p.routine
    def question():
        """The line loop's only reply: "?" on row 22 column 0 if `code` is 1 (else it is 0). Runs
        inside the `when` on `light`, which is cleared first: the way back lands on it."""
        p.forget(code)
        with p.when(code):
            p.scan(-18, lands_at=colour[23, 0])     # row 23's colours, 9 columns a step, to the end mark
            p.assume(screen[PANEL + 2, 0], 0)
            p.assume(screen[PANEL + 2, 1], 0)
            add_by_loop(screen[PANEL + 2, 1], screen[PANEL + 2, 0], ord("?"))
            p.goto(colour[PANEL + 2, 1])
            p.scan(2, lands_at=colour[23, 0])       # along row 22's colours (0x07) to the end mark
            p.goto(colour[23, 1])
            p.scan(52, lands_at=light)              # columns 27, 53, then `light` (0)
        p.add(code, 0x07)

    @p.routine
    def run_command():
        """What the matched command does: in the outer loop, after the line loop has ended for
        it. Each command's code runs on its flag (or the prompt's sector, or the reply's number),
        and the line loop goes on afterwards, unless the command was halt or reboot."""
        for c in (time_flag, mem_flag, end_flag, calc_flag, code, echo_flag, prompt, screen[24, 2]):
            p.forget(c)
        p.assume(cmos.data, 0)
        p.add(time_flag, -0x07)
        with p.when(time_flag):
            clock()
        p.add(time_flag, 0x07)
        p.add(mem_flag, -0x07)
        with p.when(mem_flag):
            memory()
        p.add(mem_flag, 0x07)
        p.add(calc_flag, -0x07)
        with p.when(calc_flag):
            calc()
        p.add(calc_flag, 0x07)
        disk()
        filler_code()
        p.assume(panel_code, 0)
        p.forget(code)
        p.drain(code, panel_code)
        p.add(code, 0x07)
        p.assume(screen[PANEL + 2, reply_col - 1], 0)
        cases = {i: (lambda t=t: reply(2, t)) if i else nothing for i, t in enumerate([None] + replies)}
        cases[FILE] = lambda: p.add(file_mark, 1)
        p.switch(panel_code, screen[PANEL + 2, reply_col - 1], cases)
        show_file()
        echo()
        p.assume(screen[24, 1], 0)
        p.add(again, 1)                             # the line loop again ...
        p.add(end_flag, -0x07)
        with p.when(end_flag):                      # ... unless halt or reboot: both loops end
            p.add(again, -1)
            p.add(end_flag, -1)
            with p.when(end_flag):                  # reboot
                to_pad()
                reboot()
                from_pad()
        p.add(end_flag, 0x07)

    # calc's machine: the word's cells, right beside the window (column 7, the argument's first
    # character), all non-zero again when it is done, as wipe_line() needs
    acc, r = screen[24, 2], colour[24, 2]           # the sum so far; a spare (column 2's colour: 7 again after)
    tmp, num = screen[24, 3], colour[24, 3]         # a spare; the number being typed
    term, f_sub = screen[24, 4], colour[24, 4]      # the product so far; "a '-' was read"
    f_add, f_op = screen[24, 5], colour[24, 5]      # "add the term"; "an operator was read"
    dig, go = screen[24, 6], colour[24, 6]          # the digit read; "go on" (the loop's cell)
    window, wflag = screen[24, 7], colour[24, 7]    # the window; the switch's flag
    ended = screen[24, 1]                           # "the expression ended well" (column 1's zero)
    ok = calc_flag                                  # 1 while calc runs: no operator lacked a number
    machine = (acc, r, tmp, num, term, f_sub, f_add, f_op, dig, go, wflag)

    @p.routine
    def calc():
        """calc's expression (ROADMAP.md milestone 11; prototype in its appendix 2) is pulled through
        one cell, the window (column 7), and the machine does not move: each step runs one switch
        on the window, then moves every character from column 8 to the cursor one column left.
        When the window holds the cursor, the expression is done. Precedence without a stack:
        num is the number being typed, term the product so far, acc the sum so far. A digit d:
        num = num * 10 + d. '*' (or 'x'): term = term * num, num = 0. '+', '-' and the end: the
        same, then acc = acc + term, and term starts again at 1, or at 255 after a '-' (cells
        wrap at 256, so multiplying by 255 subtracts). Anything else stops it with "?". The
        answer goes to row 23 (show_answer()).
        Every operator needs a number after it: an operator right after an operator, or at the
        end, answers "?" (ISSUES 27: "2*-3" was 253). Only the first number may be left out, and
        then it is 0, as for "calc " alone: "-3" is 253. r carries "the last character was an
        operator" from one step to the next (it is drained into tmp first, since the product
        uses r); such a step clears ok (the prompt's colour cell, the `when` that runs calc: 1
        until then), and the answer is shown only if ok is still 1."""
        for c in machine:
            p.forget(c)
            p.clear(c)
        p.set(term, 1)
        p.forget(r)
        p.set(go, 1)
        with p.loop(go):
            p.add(go, -1)
            p.drain(r, tmp)                         # tmp: the last character was an operator
            calc_step()
            p.forget(go)
            with p.when(go):
                pull()
                p.add(f_op, 1)
            p.drain(f_op, go)
            p.forget(go)
        p.forget(ended)
        with p.when(ended):
            p.add(window, CURSOR - 1)
            with p.when(ok):                        # no operator without a number after it
                show_answer()
                p.add(code, -1)                     # no reply ("?" was 1)
        p.add(window, 1)                            # used up by the switch: the cursor, or not 0
        for c in machine:
            p.set(c, 0x07 if c in (r, wflag) else 1)

    def calc_step():
        def digit(d):
            return lambda: (p.add(dig, d), p.add(go, 1))

        def op(add, sub):
            def case():
                p.add(go, 1)
                p.add(f_op, 1)
                if add:
                    p.add(f_add, 1)
                if sub:
                    p.add(f_sub, 1)
            return case

        def end():
            p.add(f_op, 1)
            p.add(f_add, 1)
            p.add(ended, 1)
        cases = {ord(str(d)): digit(d) for d in range(10)}
        cases[ord("*")] = cases[ord("x")] = op(False, False)
        cases[ord("+")] = op(True, False)
        cases[ord("-")] = op(True, True)
        cases[CURSOR] = end
        p.forget(window)
        p.switch(window, wflag, cases)
        for c in (dig, go, f_op, f_add, f_sub, ended):
            p.forget(c)
        with p.when(f_op):                          # term = term * num; num = 0
            with p.when(tmp):                       # an operator (or the end) after an operator
                p.clear(ok)
            p.forget(num)
            p.forget(term)
            p.forget(r)
            with p.loop(term):
                p.add(term, -1)
                p.drain(num, [tmp, r])
                p.drain(tmp, num)
            p.clear(num)
            p.drain(r, term)
            p.add(r, 1)                             # this character is an operator
        p.clear(tmp)                                # (after a digit: tmp may still be 1)
        with p.when(f_add):                         # acc = acc + term; term = 1
            p.forget(term)
            p.forget(acc)
            p.drain(term, acc)
            p.add(term, 1)
        with p.when(f_sub):                         # term = 255: the next product is subtracted
            p.add(term, -2)
        p.forget(num)
        p.forget(tmp)
        p.drain(num, [(tmp, 10)])                   # num = num * 10 + dig
        p.drain(tmp, num)
        p.drain(dig, num)

    @p.routine
    def pull():
        """Every character from column 8 to the cursor moves one column left, by a walk along
        the colour cells that stops on the 0 after the cursor's; the old cursor cell becomes an
        empty one (0x60, colour 0), and a scan left along the colours comes back to the
        window's (0 while calc runs)."""
        after = Cell("after", 0, "after the cursor")
        p.goto(colour[24, 8])
        with p.walk(2, lands_at=after, writes=[(screen[24, 7].addr, HOME)]) as at:
            p.drain(at - 1, at - 3)
        p.assume(after - 3, 0)
        p.set(after - 3, BLANK)
        p.assume(after - 2, 0x07)
        p.set(after - 2, 0)
        p.goto(after - 4)
        p.scan(-2, lands_at=wflag)

    @p.routine
    def show_answer():
        """acc, 0 to 255, as decimal on row 23 (columns 45 to 47), where it stays until the next
        calc, as the clock does: drained to row 23 and counted down into three digit cells, with
        a countdown of 10 per digit (kit.test() needs the two cells after each at 0: their
        colours are 0 from boot). Leading zeros are blank: the tens and hundreds start at 0 and
        get '0' added at their first carry."""
        h, t, o = (screen[23, ANSWER + i] for i in range(3))
        c1, c2 = screen[23, ANSWER + 3], colour[23, ANSWER + 4]
        v, ft, fh = screen[23, ANSWER + 6], screen[23, ANSWER + 7], screen[23, ANSWER + 8]
        for c in (h, t, o):
            p.forget(c)
            p.clear(c)
        for c in (v, c1, c2, ft, fh):
            p.assume(c, 0)
        p.set(c1, ord("0") // 4)                    # '0' in the ones and in the two flags: one loop
        with p.loop(c1):
            p.add(c1, -1)
            for c in (o, ft, fh):
                p.add(c, 4)
        p.forget(acc)
        p.drain(acc, v)
        p.set(c1, 10)
        p.set(c2, 10)
        for c in (h, t, o, c1, c2, ft, fh):
            p.forget(c)
        for c in (c1 + 1, c1 + 2, c2 + 1, c2 + 2):
            p.assume(c, 0)                          # kit.test()'s two cells after each countdown
        with p.loop(v):
            p.add(v, -1)
            p.add(o, 1)
            p.add(c1, -1)

            def hundred():
                p.add(t, -10)
                p.add(h, 1)
                p.add(c2, 10)
                p.drain(fh, h)                      # the first carry: '0' too (a blank before)

            def ten():
                p.add(o, -10)
                p.add(t, 1)
                p.add(c1, 10)
                p.add(c2, -1)
                p.drain(ft, t)
                p.test(c2, orelse=hundred)
            p.test(c1, orelse=ten)
        for c in (c1, c2, ft, fh):
            p.clear(c)

    @p.routine
    def disk():
        """ls and cat: read a disk sector through the IDE ports (ROADMAP.md milestone 10). Their
        cases took 2 or 1 off the prompt's '>' (column 0's character, which no switch of the tree
        uses), so with '>' taken off it is the sector to read: LISTING (254) for ls, TABLE (255)
        for cat, 0 for every other line. A loop on it runs a pass per sector: the read command,
        then a wait until the disk's status is exactly 0x58 (data waiting). For cat (column 2's
        colour is 8, as for echo) the first pass then looks the typed name up in the table,
        which reads all 256 bytes and leaves the file's sector, or 0, in the prompt's cell: so
        the loop runs once for ls, twice for a file that exists, and once for a name that does
        not. A pass that leaves its sector waiting sets the reply's number to FILE; the lookup
        sets it to "?" (1). The 256 bytes left waiting are read later, into the panel
        (show_file()). Every sector is read to its end (ISSUES 1.1.2.2)."""
        p.add(prompt, -ord(">"))
        with p.loop(prompt):
            disk_pass()
        p.add(prompt, ord(">"))

    def disk_pass():
        # The word's cells are free once the tree has run (all non-zero, as wipe_line() needs):
        # column 3's character and colour and column 4's character are a station; the prompt's
        # cell, column 0's colour and column 1's character (0) are another, for port 0x1F3.
        x, lo, hi = screen[24, 3], colour[24, 3], screen[24, 4]
        p.forget(code)
        p.set(code, FILE)
        for c in (x, lo, hi):
            p.forget(c)
            p.clear(c)
        p.set(hi, 1)

        def wr(reg, v):
            p.set(lo, reg & 0xFF)
            p.set(x, v)
            p.out(Station(x, reg, "ide"))
        wr(0x1F2, 1)                                # one sector
        wr(0x1F4, 0)                                # LBA bits 8 to 23: 0
        wr(0x1F5, 0)
        wr(0x1F6, 0xE0)                             # LBA mode, the first drive
        p.assume(colour[24, 0], 0x07)               # the prompt's colour (the simulator checks)
        p.set(colour[24, 0], 0xF3)
        p.set(screen[24, 1], 1)
        p.out(Station(prompt, 0x1F3, "sector"))     # LBA bits 0 to 7: the sector
        p.set(colour[24, 0], 0x07)
        p.set(screen[24, 1], 0)
        p.clear(prompt)
        wr(0x1F7, 0x20)                             # read
        p.set(x, 1)
        with p.loop(x):                             # until the status is exactly 0x58
            p.inp(Station(x, 0x1F7, "ide status"))
            p.add(x, -DISK_READY)
        p.add(echo_flag, -0x07)
        with p.when(echo_flag):
            lookup(x, lo)
        p.add(echo_flag, 0x07)
        for c in (x, lo, hi):
            p.set(c, 1)

    @p.routine
    def lookup(x, lo):
        """The typed name (columns 6 to 13) against the table's 16 entries, as the sector is read.
        Each entry's 8 name bytes are compared with the name's cells only while the entry still
        matches: a flag (m, then m2, then m again: a `when` uses its cell up) says so. A compare:
        the name cell is drained out of x (the entry's byte, just read) and into T; x is then
        entry - typed, and anything left in it clears the next flag; T goes back. A byte that is
        not compared is left in x, and the next ',' reads over it. After 8 bytes the entry's
        start sector is read and added to the prompt's cell if the flag is still set; 7 more reads
        end the entry. 16 x 16 = 256: the sector is read to its end."""
        m, m2, cnt, sec, T = screen[24, 2], colour[24, 2], colour[24, 4], screen[24, 5], colour[24, 5]
        names = [screen[24, 6 + i] for i in range(NAME_CELLS)]
        for c in (m, m2, cnt, sec, T):
            p.forget(c)
            p.clear(c)
        p.set(lo, 0xF0)
        disk = Station(x, 0x1F0, "disk")
        p.set(code, 1)                              # "?" unless the name is found
        p.set(cnt, ENTRIES)
        for a in names:
            p.forget(a)
        with p.loop(cnt):
            p.add(cnt, -1)
            p.add(m, 1)
            flags = (m, m2)
            for i, a in enumerate(names):
                now, after = flags[i % 2], flags[1 - i % 2]
                p.inp(disk)
                with p.when(now):
                    p.drain(a, [(x, -1), (T, 1)])   # x = entry - typed, T = typed, a = 0
                    p.add(after, 1)
                    with p.when(x):
                        p.add(after, -1)
                    p.drain(T, a)
            p.inp(disk)                             # the entry's start sector
            with p.when(flags[NAME_CELLS % 2]):
                p.drain(x, sec)
            for _ in range(ENTRY - NAME_CELLS - 1):
                p.inp(disk)
        p.drain(sec, prompt)
        for c in (m, cnt, sec, T):
            p.set(c, 1)

    @p.routine
    def show_file():
        """After the reply switch, if its FILE case set the mark: the sector waiting on the disk
        goes straight into the screen. From the top mark, a walk right along the colour cells
        makes each pass's own station for port 0x1F0 (the colour cell 0xF0, the next character
        1), reads into the character cell, and puts the two back (0x07, 0). It stops on row 23
        column 0's colour after exactly 256 reads: 16 zero bytes on row 19, then the panel."""
        with p.when(file_mark):
            p.goto(colour[PANEL + 2, 79])
            p.scan(-2, lands_at=colour[TOP])
            p.goto(colour[TOP] + 2)
            with p.walk(2, lands_at=colour[PANEL + 3, 0],
                        writes=[(screen[TOP].addr + 2, screen[PANEL + 3, 0].addr)]) as at:
                p.assume(at, 0x07)
                p.assume(at + 1, 0)
                p.set(at, 0xF0)
                p.set(at + 1, 1)
                p.inp(Station(at - 1, 0x1F0, "file"))
                p.set(at, 0x07)
                p.set(at + 1, 0)

    @p.routine
    def echo():
        """After "echo " (its case made column 2's colour 8): the text after the space goes to row
        22, from column 0. It runs after the reply switch, whose two cells lie on row 22 too. The
        cursor's colour is made 0, so a walk right along the colour cells from column 7 stops on
        it and does not copy the '_'; each pass drains its character 334 cells left (row 22, seven
        columns further left) and leaves 1 in its place, so that wipe_line's walk does not stop
        early. Moving a value costs it times the distance (DESIGN.md rule 4): about 7,400 x86 per
        unit of a character's value, so about 700,000 for a letter (ISSUES 3.1)."""
        start = 2 + len("echo ")
        p.add(echo_flag, -0x07)
        with p.when(echo_flag):
            to_cursor()
            p.assume(cur + 1, 0x07)
            p.set(cur + 1, 0)                       # the walk's end
            p.goto(cur)
            p.scan(-2, lands_at=screen[24, 1])      # every character from column 2 is non-zero
            p.goto(colour[24, start])
            gap = screen[24, start].addr - screen[PANEL + 2, 0].addr
            with p.walk(2, lands_at=cur + 1, writes=[(screen[PANEL + 2, 0].addr, screen[PANEL + 3, 0].addr),
                                                     (screen[24, start].addr, HOME)]) as at:
                p.drain(at - 1, at - 1 - gap)
                p.set(at - 1, 1)
            p.set(cur + 1, 0x07)
            p.goto(cur)
            p.scan(-2, lands_at=screen[24, 1])
        p.add(echo_flag, 0x07)

    def shift(sign):
        """Every shifted column (match_plan()) moves by OFFSET, down (sign -1) before the switches
        and up (+1) after them: one loop of `passes` passes of `step`, counted on column 1's zero
        character, which is fewer bytes than a run of OFFSET '-' or '+' per column."""
        cols = sorted(plan.offsets)
        passes, step = plan.loop
        stop = screen[24, 1]
        p.assume(stop, 0)
        p.set(stop, passes)
        with p.loop(stop):
            p.add(stop, -1)
            for col in cols:
                p.add(screen[24, col], sign * step)

    def to_pad():
        """From row 24's left end to home's pad, by a scan right along row 24's characters: every
        one from column 2 on is a letter, the cursor or 0x60 (not 0) whenever no switch of the
        tree is using a column."""
        p.goto(screen[24, 2])
        p.scan(26, lands_at=pad)

    def from_pad():
        """Back: a scan left along the characters to column 1's zero."""
        p.goto(screen[24, 79])
        p.scan(-26, lands_at=screen[24, 1])

    @p.routine
    def run_line():
        """On Enter, in the line loop: wipe the panel, match the line. A line that needs no
        command's code (empty, clear, or no command: "?") is finished here, and the line loop
        goes on; for any other the line loop ends and the commands' code runs."""
        p.clear(waiting)
        p.assume(command_waits, 0x07)
        p.add(command_waits, 1)
        wipe_panel()
        match()
        p.forget(light)
        with p.when(light):
            p.clear(light)
            question()
            p.add(again, 1)
            p.add(command_waits, -1)
        p.add(light, 0x07)

    @p.routine
    def main_loop():
        """Three loops, nested by how often their code runs (ROADMAP.md milestone R1):

            [again                    the outer loop
                [again                the line loop: wipe the line; keys; run the line
                    [typing ...]      the key loop
                ]
                the commands' code    only after a command matched
            ]

        `again` (row 23 column 74's colour) is 0x07 while keys are read. At the line loop's
        end it is 0, or 1 when the line loop finished the line itself; the commands' code makes
        it 1 again, unless the command was halt or reboot. Esc leaves it 0 (and `alive` 0)."""
        p.set(alive, 1)
        p.assume(again, 0x07)
        p.set(again, 1)
        p.forget(again)
        with p.loop(again):
            p.forget(again)
            with p.loop(again):
                p.add(again, 0x07 - 1)
                wipe_line()                         # the line before (at boot: the empty line)
                p.assume(screen[24, 1], 0)
                p.forget(typing)
                p.add(typing, 1)
                p.forget(waiting)
                with p.loop(typing):
                    wait_key()
                    to_cursor()
                    key()
                    to_home()
                with p.when(waiting):               # Enter (not Esc)
                    run_line()
                p.add(again, -0x07)
            p.forget(command_waits)
            p.add(command_waits, -0x07)
            with p.when(command_waits):
                run_command()
            p.add(command_waits, 0x07)
        p.add(again, 0x07)
        # Esc took `alive` to 0; halt and reboot left it at 1, and their line is still to wipe
        p.forget(alive)
        with p.when(alive):
            from_pad()
            wipe_line()
            p.assume(screen[24, 1], 0)
            to_pad()

    to_screen()
    p.goto(pad)
    clear_home()
    title()
    clear_screen()
    layout()
    clock_station()
    say(TITLE + "\n")
    if probe is None:
        main_loop()
    elif probe:
        key_probe()
    return p
