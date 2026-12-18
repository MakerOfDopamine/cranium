# Cranium design

An OS written in native brainfuck. The only x86 is the BIOS (not ours) and a brainfuck interpreter that lives in the boot sector.

## Decided

- **x86 footprint:** the 512-byte boot sector only. It loads the brainfuck program from the disk sectors that follow, runs `cli`, and starts interpreting. There is no second stage. It loads a fixed 64 KiB (128 sectors) in a single BIOS disk read; brainfuck can load more itself later through the disk ports.
- **CPU mode:** real mode (16-bit). Address space is 1 MB, of which about 600 KB is usable RAM.
- **Tape = physical memory.** Each cell is one byte of RAM at its real address, with 8-bit wrapping. Memory-mapped hardware, such as the VGA text buffer at `0xB8000`, is written with ordinary `+`/`-`.
- **One tape, two pointers:** there is a single tape (physical memory). The instruction pointer reads code from it; the head reads and writes data on it. Both are CPU registers in the interpreter, so there is no separate scratch tape. "Code" and "scratch" are just regions of the same memory, kept apart by convention.
- **Program on tape:** the brainfuck program sits in memory and may modify itself. It is loaded at `0x7E00`, directly after the boot sector.
- **Head start:** `0x17E00`, the first cell after the 64 KiB the boot sector loads. (Chosen when the boot sector was written; "just past the loaded program" could also have meant "after the program's first `0x00`". A fixed address is simpler in x86, keeps the head off the code, and lets the build know every address. See `OPEN-QUESTIONS.md`.)
- **No memory protection:** the head can overwrite anything, including the IVT, BIOS data and the interpreter. This is intended.
- **Interrupts off:** after loading, brainfuck polls hardware itself. There is no timer, so there is no preemptive multitasking.
- **`.` and `,` are raw port I/O:** `.` writes the current cell to the 16-bit port number held in the next two cells to the right; `,` reads that port into the current cell. The port number is stored low byte first (x86 native order): for `0x3F8`, the cell right of the head holds `0xF8` and the next holds `0x03`.
- **Segment crossing:** the interpreter moves the segment register when the head crosses a 64 KiB boundary.
- **Halt:** a `0x00` byte under the instruction pointer stops the machine completely (`cli; hlt`). Every other non-brainfuck byte is skipped as a comment. The build tool rejects programs containing `0x00` and pads the end with zeros. A bracket scan that reaches `0x00` also halts, so a running-off-the-end or unmatched `[` stops cleanly.
- **Bracket matching:** scanned at runtime, because code can change. Revisit if performance is untenable (ISSUES 1.2.1, which has the first measurements).

## Pending

- Nothing open.

## Writing brainfuck for Cranium

Cranium's brainfuck is not compiled from a C-like language. A compiler of that kind builds a normal computer on the tape (registers, a stack, pointers) and then pays brainfuck's prices for every step of it. Instead, the code is designed by hand around what this interpreter makes cheap and expensive, with a Python library, **the kit** (`tools/kit/`), that emits the brainfuck, checks it and measures it.

### What things cost

The unit is one x86 instruction executed by the boot sector. `tools/sim` counts them exactly; `tests/test_calibrate.py` checks its counts against QEMU.

| Brainfuck | Cost | Why |
|---|---|---|
| `>` `<` `+` `-` | 5, 7, 9, 11 | fetch, then one compare per instruction tried, in that order |
| `[` entered, `]` leaving | 13, 15 | |
| `.` `,` | 19, 21 | |
| any other byte (a comment) | 19 | it fails every compare |
| `]` jumping back | 26 + 5 per byte of loop body | brackets are matched by scanning (ISSUES 1.2.1) |
| `[` skipping | about 22 + 5 per byte skipped | the same scan, forwards |

The rules that follow:

1. **No comments or spaces in the program on disk.** Each would cost as much as two real instructions. Names live in a side file, `build/<name>.lst.json`.
2. **A loop pays for its length on every pass, and a skipped `if` pays for its body.** Small hot loops are cheap; rarely-run code inside a hot loop is not. There are no calls, so shared code is repeated wherever it is used. The usual compiler trick of one big loop that dispatches to numbered blocks would scan most of the program on every step; the kit has nothing like it.
3. **Moving the head costs per cell.** Where data sits decides how fast the code is.
4. **Moving a value costs value × distance**: 56 + 22 per cell, for every unit of the value. Carrying the letter `a` (97) ten cells costs about 27,000. So values are made where they are used: by `+` runs on the spot, or by `,` reading a port straight into the cell that needs it.
5. **Arithmetic counts one by one.** Clearing an unknown cell costs 42 per unit. Reading a value destroys it; a copy is two moves. Comparing two numbers costs about 340 per unit. Testing a cell for zero without changing it costs about 100 flat, if the two cells to its right are kept zero (`kit.test`).
6. **Constants are straight runs of `+` or `-`** (at most 128, going round the wrap), not the short multiplication loops brainfuck is known for: those are slower to run. Better still, start from the value the cell already holds.
7. **A port needs three cells side by side** (`data, port low, port high`), built once and left standing: a "station".

How this changes a design, in `examples/counter.py` (prints 000, 001, 002, ...): the number is kept as its three printed characters, each in the data cell of its own port station, so printing moves nothing and converts nothing; a second cell per digit counts down to the carry, because "is it zero?" is cheap and "is it past 9?" is not.

### The kit

`tools/kit/__init__.py` documents every operation. In short, you choose where cells live and which way the head goes, and the kit:

- emits all `<` and `>` itself, so it always knows where the head is. Loops end where they began. The head moves by a data-dependent amount only inside a travel primitive that states where it lands;
- tracks what each cell is known to hold while building, to skip needless clearing, reach constants from the current value, and reject code that would only be right on a loop's first pass;
- records which routine each byte belongs to, so `tools/build.py --report` shows what each routine costs and how much of that is bracket scanning;
- writes what the code relies on (the head being at an address, a cell holding a value) to the side file. The simulator checks all of it on every run.

### Reaching the screen

The head starts at `0x17E00` and the screen is at `0xB8000`: 655,872 cells, more `>` than fit in the program. Measured in QEMU when the interpreter starts: `0x17E00–0x9FBFF` is all zero; `0x9FC00–0x9FFFF` is BIOS data; `0xA0000–0xB7FFF` reads `0xFF` and ignores writes; in `0xB8000–0xBFFFF` every colour byte is `0x07`, and the character bytes hold the BIOS's boot messages on rows 0, 3 and 7.

So `os/hi.py` walks: one step right onto odd addresses, then in strides of 512 until the cell under the head holds `0x07`. That is `0xB8001`, the first colour byte (655,872 = 1281 × 512). Each tested cell is put back as it was. The walk costs 6.9 million x86 instructions, once. Memory past the visible screen (`0xB8FA0–0xBFFFF`) keeps what is written to it, so the OS's working cells can live there, next to the screen. It does not start as zero: like the screen, every character cell there holds `0x20` and every colour cell `0x07` (measured in QEMU), so the OS clears the cells it uses first. `os/cranium.py` walks in strides of 4399 instead and lands on `0xB8F8B`, row 24 column 69's colour, next to home where it goes first (ISSUES 3.2.1.1).

### The screen and home

`os/cranium.py` (the OS, built milestone by milestone as `ROADMAP.md` says) does not scroll: moving a line of text costs its value times the distance (rule 4). The screen is a form with fixed places, and the OS's own cells ("home") sit right after it, at most 160 cells from the text being typed.

| Place | Use |
|---|---|
| row 0 | title |
| rows 1–19 | free; row 19 column 63's colour cell is 0: the top mark, where scans left along the panel's colour cells stop |
| rows 20–22 | reply panel |
| row 23 | column 0's colour cell is 0: the end mark for wiping the panel. Column 1's character is 1 while a disk sector waits to be shown. Columns 45–47: `calc`'s answer; columns 48–53 its working cells (the colour cells of 48–50 are 0, black on black; column 48's is also where `wipe_panel` lands on its way back from the top mark). Columns 54–57: the memory size (`mem`). Columns 59–66: the clock chip's station and counters, black on black. Columns 72–79: the clock (`time`); the colour cells of 74–79 (`0x07` at rest, as they show) are the loops' cells and the commands' flags while a line runs (milestone R1, below) |
| row 24 | input: `>` in column 0, a zero character in column 1 (the stop mark; 1 from Enter until the line loop finds it; its colour cell, `0x07` at rest, holds the reply's number while a line runs), text from column 2 (column 2's colour cell, `0x07` at rest, is 8 while an `echo` waits for the reply to be written) |
| `0xB8FA0` on | home |

Every cell of row 24 after the cursor holds character `0x60` and colour 0 (black on black, so nothing shows). So the cursor's colour cell and the two cells after it are always a station for port `0x60`, the keyboard: `,` reads a key straight into the picture. The cursor is not a number: it is the first colour cell on row 24 that is 0, found by a scan.

The keyboard is polled, not interrupt-driven. At boot, before the first poll, the OS writes `0xAE` (enable the keyboard) and `0xA7` (disable the mouse port) to the controller's port `0x64`. On an 8042 that sets status bit 3 and keeps mouse bytes out, so the status reads `0x1C` with nothing waiting and `0x1D` with a key byte waiting (measured in QEMU), and the wait polls until it reads exactly `0x1D`. A controller that ignored the commands and shows other values would leave the shell waiting for ever (ISSUES 19, 19.1).

| Home cell | Use |
|---|---|
| `0xB8FA0` | landing pad, always 0: scans from the input row stop here |
| `+1` | always 0: the end mark of the clearing walk at boot |
| `+2, +3, +4` | keyboard status station (`0x64`); also used for reboot |
| `+5` | unused (the wait flag until the exact wait, ISSUES 19.1) |
| `+6` | alive: 1 while the shell runs; Esc takes it to 0 (until milestone R1 the outer loop's cell) |
| `+7` | unused since milestone R1 (was "Enter was pressed"; Enter now marks row 24 column 1) |
| `+8, +9, +10` | debug-port station (`0xE9`) |
| `+11` | typing: the key loop runs while it is not 0; the key probe's countdown in its own build |
| `+12, +13, +14` | first serial port's station (`0x3F8`) |

Around the cursor's character cell `c` on row 24: `c+1` (its colour) is where the key is read; `c+2`, `c+3` are the station's port (`0x60`, 0), and `c+3` is also the scancode switch's flag; `c+5` marks "Backspace moved the cursor back"; `c+6` is `0x60`, or home's pad when the line is full; `c+7` marks "a letter was typed" (set before the switch, taken off by every case that is not a letter). The comments at the top of `os/cranium.py` explain how each key is handled there.

Row 24's first cells also carry what a line asks for, set by the command tree's cases (milestones 9 and 10): column 0's character (`>`) has 2 taken off for `ls` and 1 for `cat`, so that with `>` taken off it is the disk sector to read first (254, the listing; 255, the table); column 0's colour is 8 for `calc`; column 2's colour is 8 for `echo` and for `cat` (for `cat` it is the "look the name up" flag, and the disk code sets it back to 7). Row 23 column 1's character is 1 while a sector waits on the disk to be read into the panel.

`calc` (milestone 11) pulls its expression through one cell, the window (row 24 column 7, the argument's first character): each step runs one switch on the window, then a walk along the colour cells moves every character from column 8 to the cursor one column left. Its numbers (the sum, the product, the number being typed, flags) live in the word's own cells, columns 1 to 7, right beside the window, and are set back to non-zero when it is done. The answer (0 to 255) is drained to row 23 and counted down into three digit cells, as the clock's digits are. Every operator needs a number after it (`2*-3` and `1+` answer `?`); only the first number may be left out, and is then 0 (`-3` is 253). Column 2's colour (`r`, a spare of the product) carries "the last character was an operator" from one step to the next, and the prompt's colour cell (1 while `calc` runs) is cleared when an operator lacks its number (ISSUES 27).

### Three loops (milestone R1)

The interpreter has no jump: the instruction pointer gets past code only by running it or by a bracket scan, 5 x86 per byte either way, and a `]` that loops scans its whole body back. Code after a loop's `]` costs nothing while that loop goes round. So the shell's main loop is three loops, nested by how often their code runs (`main_loop()`; `ROADMAP.md`, "Room to grow"):

| Loop | Its cell | What is in it | What runs it |
|---|---|---|---|
| the key loop | home `+11` (`typing`) | the key code | every key byte |
| the line loop | row 23 column 74's colour (`again`) | the key loop; the line's wipe; on Enter the panel's wipe, the tree and the `?` reply | every line; it goes round again by itself after an empty line, `clear` or no command |
| the outer loop | the same cell | the line loop; then the commands' code (`run_command()`) | a line that matched a command; then the line loop again |

A key byte scans only the key loop, an empty line or an unknown word only the line loop, and only a command scans the commands' code: code added for commands costs a key and an empty line nothing (measured with `build(filler=n)`, which the tests use). The tree stays in the line loop: each word adds about 125 bytes there (ISSUES 1.2.1.1.15).

Both outer loops end at row 24's start, where the tree runs. Enter's case makes column 1's zero character 1 on its way back to the cursor (where its scan stops anyway, so the key loop is the same size and cost as before); the line loop then walks there from home, and runs the line if it finds the mark (Esc leaves it 0). The tree's cases only set flags: `light` (row 23 column 79's colour) is 1 while it runs and 0 once a command matched; `time` and `mem` (columns 78, 77), halt and reboot (column 76: 8 and 9) and `command_waits` (column 75) are 8 when their code is to run. They are all `0x07` again before a key is read. Each pass of the line loop starts by wiping the line before (at boot: the empty line), then walks home for the keys. halt and reboot end both loops (reboot's `0xFE` to port `0x64` is written in the commands' code); after the loops, `alive` still 1 means halt or reboot, and their line is wiped there, in code no Enter scans.

### Files

The disk after the program holds read-only files, which the build appends (`DISK_TAIL` in `os/cranium.py`; `tools/build.py`). Each sector holds 256 useful bytes, the low byte of each 16-bit word (ISSUES 1.1.2).

| Sector | Contents |
|---|---|
| 0 | boot sector |
| 1–128 | the program |
| 129–253 | files, one sector each: 16 zero bytes, then three lines of 80 characters, padded with zeros |
| 254 | the listing that `ls` shows (written by the build from the table) |
| 255 | the table: 16 entries of 16 bytes: the name as the input row shows it when typed (1 to 7 characters, `_`, then `` ` `` up to 8 bytes), the start sector, the length in sectors (1), 6 zero bytes |

A read is the command (`0x1F2` = 1, `0x1F4`, `0x1F5` = 0, `0x1F6` = `0xE0`, `0x1F3` = the sector, `0x1F7` = `0x20`), a wait until the status port `0x1F7` reads exactly `0x58` (data waiting; measured in QEMU), then 256 `,` on port `0x1F0`; a sector is always read to its end, since a new command is ignored until it is (ISSUES 1.1.2.2). The bytes are read straight into the cells that use them: `cat` reads the table at row 24, comparing each entry's name with the typed name in place, and then the file's sector straight into the screen, from row 19 column 64 (after the top mark) to the end of row 22: 16 zero bytes, then the three lines. The station for port `0x1F0` is made in each pass of that walk and taken down again (the colour cell becomes `0xF0`, the next character 1), since a standing one would show.

On Enter the line is matched against a table of command words (`commands` in `os/cranium.py`), whole words only: a switch per column, nested like a tree, with the column before as each switch's flag. Columns where several switches can run are shifted down by `0x5F` first (the cursor becomes 0, `a` 2), so the switches count from small numbers, and back afterwards. Adding a command is one entry in that table. The matched case leaves its reply's number in column 1's colour cell and sets its command's flags; the tree runs in the line loop, the commands' code after it (milestone R1, "Three loops" above). For a command, one drain moves the reply's number to the panel and one switch there writes the reply; the line loop writes `?` itself.

### Tools

| Command | What it does |
|---|---|
| `tools/build.py [program.py] [--report]` | builds `build/disk.img` (default program `os/hi.py`) with the files the viewer reads |
| `tools/build.py os/cranium.py -o cranium --report` | builds the OS as `build/cranium.img` |
| `tools/qemu.py [image] [--keys a,b,ret,esc]` | boots it without a window, presses the keys once the program is ready, waits for the halt, prints the screen |
| `python3 -m unittest` | all tests (about two minutes; some boot QEMU) |
| `python3 tools/compare spec.py` | compares an original with a candidate improvement: same job first, then cost, with charts. The rules are in `tools/compare/README.md` |
| `tools/viewer/run.sh "$PWD/build/disk.img"` | the viewer, on the real image (it needs the full path) |

## Every limit the OS has today

Each number was read from the code or the tests on 19 Dec (the file is named), not from memory. "Where from" is one of: **hardware** (the PC or QEMU), **boot sector** (`boot/boot.asm`, which changes only by the user's decision), **design** (a choice in `os/cranium.py` or the kit), **test** (a budget a test enforces). "To lift" is an estimate, not a measurement.

### The program

| Limit | Number | Where from | To lift |
|---|---|---|---|
| The loops' bytes | the key loop under 2,700 (2,316 used); the line loop under 8,192 (5,657); the outer loop, the commands' code with the line loop, under 32,768 (15,812); the whole program at most 61,439 (29,318). The 16 KB test is gone (milestone R1) | test (`Room` in `tests/test_cranium.py`; `LOOP_SPANS` in `os/cranium.py` measures them) | Cheap: budgets, not hardware. A third loop (`ROADMAP.md` milestone R2) when the commands' code nears its limit |
| The whole program | at most 65,535 bytes (64 KiB less the one `0x00` that must follow it); 29,318 used (28,654 before milestone R1), of which 13,027 run once at boot | boot sector (one BIOS read of 128 sectors to `0x7E00`); `PROGRAM_MAX` in `tools/build.py`; `PROG_MAX` in `tools/sim/sim.c` | Dear: the instruction pointer is `DS:SI` with `DS` fixed, so it cannot leave these 64 KiB, and the head starts right after them. Needs a new boot sector (`OPEN-QUESTIONS.md` 64) |
| No `0x00` in the program | a `0x00` under the instruction pointer halts; a bracket scan that meets one halts too | boot sector | Not wanted: it is how the machine stops |
| The interpreter | 512 bytes, 280 free | hardware (a boot sector) | Dear: a second stage is ruled out in "Decided" |
| Cost of a loop or a skipped block | 5 x86 per byte, each time (brackets are matched by scanning) | boot sector (ISSUES 1.2.1) | Dear (a new bracket scheme). The layout works round it |
| Calls | none: shared code is written out again wherever it is used | brainfuck | Not liftable |
| Cells | 8 bits, wrapping at 256 | boot sector (`inc byte`, `dec byte`) | Dear; numbers wider than 255 take several cells each |
| Interrupts, timer | none: every device is polled, nothing ticks | boot sector (`cli`) | Dear |

### The tape (memory)

| Limit | Number | Where from | To lift |
|---|---|---|---|
| Tape | the first megabyte; the head wraps from `0xFFFFF` to 0 | hardware (real mode) | Dear |
| Head start | `0x17E00`: 655,872 cells before the screen; the walk there costs 6.6 million x86 of the 8.2 million of a boot (simulator, 19 Dec) | boot sector | Dear (`boot.asm`); a longer stride would save about 3% (ISSUES 3.2.1) |
| Zero RAM | `0x17E00–0x9FBFF` starts as zero; its near end is about 103,000 cells from home; `0x9FC00–0x9FFFF` is BIOS data | hardware (measured in QEMU) | Usable now, but far: the head has to walk there |
| The hole | `0xA0000–0xB7FFF` reads `0xFF` and ignores writes | hardware (measured in QEMU) | Not liftable |
| Screen memory | `0xB8000–0xB8F9F`: 2,000 characters, each with a colour cell | hardware (VGA text mode) | Not liftable |
| Working cells by the screen | `0xB8FA0–0xBFFFF`: 28,768 cells that keep what is written; they start as `0x20`/`0x07`, not zero | hardware (measured in QEMU) | Cheap: clear what is used |
| Home | 15 cells from `0xB8FA0` (`HOME_CELLS`), two unused (`+5`, and `+7` since milestone R1) | design | Cheap: more cells are cleared at boot, 42 x86 per unit each |
| Port stations | three cells side by side, not across a 64 KiB boundary | boot sector (ISSUES 1.1.3); the kit refuses | Not needed: there is no boundary near the screen |
| Moving a value | 56 + 22 per cell of distance, for every unit of the value | brainfuck (ISSUES 3.1) | Not liftable: data is laid out beside its use |

### The screen and the input line

| Limit | Number | Where from | To lift |
|---|---|---|---|
| Screen | 80 × 25 text, colour `0x07` | hardware (the mode the BIOS leaves) | Dear |
| Fixed rows, no scrolling | title row 0; panel rows 20–22; row 23 for the clock, `mem`, `calc`; input row 24; rows 1–19 unused (but for the top mark on row 19) | design (moving text costs value × distance) | Medium: page mode, or hardware scrolling (`ROADMAP.md` milestone 13) |
| A reply | one panel row (row 22); `help`'s line may be 74 characters and is 52 (`reply_col` must stay under 80) | design | Cheap: `help` from the disk (`OPEN-QUESTIONS.md` 40) or a second row |
| Reply numbers | each reply's number is carried to the panel one unit at a time, about 4,650 x86 per unit (worked out: 56 + 22 per cell over 209 cells); 4 replies now | design (ISSUES 3.1.3) | Cheap while there are few |
| Input line | 75 characters (`LINE_MAX`, columns 2 to 76); more are refused without a sign | design (flags reach three cells past the cursor) | Medium |
| Keys | 26 letters, 10 digits, space, `+ - *` (keypad; main `-`; `=` types `+`): 40 characters. Backspace, Enter, Esc. No Shift, capitals, punctuation, arrows, or key repeat handling of its own | design (each key is a case in the key loop: about 40 bytes, about 400 x86 on every key byte) | Medium: Shift needs a state cell and a second set of cases |
| Keyboard | PS/2 controller at ports `0x60`/`0x64`, scancode set 1, status exactly `0x1D` | hardware; measured in QEMU only (ISSUES 19) | Unknown without a real machine |

### Commands

| Limit | Number | Where from | To lift |
|---|---|---|---|
| Command words | 11, in one table; a line is a command only as its whole word; each word adds about 125 bytes to the tree, which is in the line loop that every Enter scans (measured) | design | Cheap per word; the tree's size is the cost (ISSUES 1.2.1.1.15) |
| Arguments | one, after exactly one space, starting at a fixed column (7 for `echo` and `calc`, 6 for `cat`) | design | Medium |
| `echo` | about 7,400 x86 per unit of every character (a full line: about 62 million) | design (ISSUES 3.1.1) | Medium |
| `calc` | numbers 0 to 255, wrapping; `+ - *` (and `x`), `*` first; no division, parentheses or spaces; an operator needs a number after it | design (8-bit cells) | Medium to dear: wider numbers are arithmetic over several cells |
| `mem` | 4 hex digits: KB above 1 MB from the clock chip's registers `0x18`, `0x17`, so at most `FFFF` (64 MB); no label | hardware (the registers) and design | Cheap for a label; dear for decimal |
| `time` | hh:mm:ss, only if the chip is in BCD, 24-hour mode (register B `0x02`, `0x03`, `0x0A` or `0x0B`); it does not tick | design (ISSUES 24) | Medium |

### Files

| Limit | Number | Where from | To lift |
|---|---|---|---|
| File table | 16 entries of 16 bytes, one sector (255) | design | Medium: a second table sector |
| Names | 1 to 7 characters, lower-case letters and digits | design (8 compared cells, with the cursor) | Cheap to shorten, medium to lengthen |
| A file | one sector: 3 lines of 80 printable ASCII characters | design (the panel's three rows; a wait is needed between sectors) | Medium: needs a place to show more |
| Sectors | files 129–253; 254 is the listing `ls` shows, written by the build; 255 the table. The sector number is one byte (`0x1F4` and `0x1F5` get 0) | design | Medium |
| Half of each disk word is lost | 256 useful bytes per 512-byte sector | boot sector (`,` reads 8 bits of a 16-bit port; ISSUES 1.1.2) | Dear (`boot.asm`), or another device |
| Read-only | nothing writes to the disk; writing through `.` is untested | design | Unknown: untested |
| Drive | the first IDE drive at ports `0x1F0–0x1F7`, status exactly `0x58`; no disk or an error status hangs `ls` and `cat` | design (ISSUES 1.1.2.5) | Medium |
| Serial port | the banner goes to COM1 with no set-up; nothing is read from it | design (ISSUES 22) | Cheap |

### Budgets the tests enforce

All in `tests/test_cranium.py`, in the simulator, as x86 instructions (the difference between two runs unless it says "boot"), or bytes. "Now" is after milestone R1 and its step-3 optimisations (19 Dec, 09205b5; before R1 in brackets where it changed).

| What | Limit | Now (19 Dec) |
|---|---|---|
| The whole program, bytes | at most 61,439 (`PROGRAM_MAX` less 4,096) | 29,318 (28,654) |
| The key loop, bytes | under 2,700 | 2,316 |
| The line loop, bytes | under 8,192 | 5,657 |
| The outer loop (the commands' code and the line loop), bytes | under 32,768 | 15,812 (15,624: the outer loop then held everything) |
| With 4,096 bytes of filler among the commands: a letter, and Enter on an empty line | exactly as without | equal |
| Boot, then Esc | 8,500,000 | 8,177,100 (8,172,260) |
| A letter, press and release | 75,000 (90,000 before R1; 300,000 in the older tests) | 67,029 |
| Backspace | 300,000 | 69,472 |
| Enter on an empty line | 200,000 (300,000 before R1) | 154,178 (266,507) |
| Enter on a word that is no command (`zz`) | 220,000 | 175,957 (280,627) |
| Enter with `ver`, the cheapest command | 520,000 | 312,615 (320,056) |
| Enter on a line of 1 or of 20 letters | 1,000,000 | |
| Enter with `help` | 600,000 | 472,485 (479,926) |
| Enter with `time` | 1,000,000 | 698,088 (705,506) |
| Enter with `mem`, `FFFF` | 2,500,000 | |
| Enter with `ls`; with `cat readme` | 700,000; 2,500,000 | 539,933; 1,876,181 (547,380; 1,883,628) |
| Enter with `calc 2+3*4`; `calc 200-45*3` | 700,000; 4,000,000 | 515,400; 3,401,993 (522,845; 3,409,438) |
| `echo`, per unit of a character | between 7,000 and 7,800 | |
| A poll that finds the drive busy | exactly 1,460 | |
| The key probe: boot; one key byte | 10,500,000; 5,000 | |

## Real-mode memory map (reference)

| Range | Contents |
|---|---|
| `0x00000–0x003FF` | Interrupt vector table |
| `0x00400–0x004FF` | BIOS data area |
| `0x00500–0x07BFF` | Free |
| `0x07C00–0x07DFF` | Boot sector (the interpreter) |
| `0x07E00–0x7FFFF` | Free: brainfuck program, then working tape |
| `0x80000–0x9FFFF` | Free, but the top may be the extended BIOS data area |
| `0xA0000–0xBFFFF` | Video memory (text mode at `0xB8000`) |
| `0xC0000–0xFFFFF` | ROMs / BIOS |

## First milestone (done)

Boot in QEMU; the boot sector loads a brainfuck program that writes "Hi" to the screen. `tools/build.py && tools/qemu.py` shows it on screen row 9.
