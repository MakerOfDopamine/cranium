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
| row 23 | column 0's colour cell is 0: the end mark for wiping the panel. Column 1's character is 1 while a disk sector waits to be shown. Columns 45–47: `calc`'s answer; columns 48–53 its working cells (the colour cells of 48–50 are 0, black on black; column 48's is also where `wipe_panel` lands on its way back from the top mark). Columns 54–57: the memory size (`mem`). Columns 59–66: the clock chip's station and counters, black on black. Columns 72–79: the clock (`time`) |
| row 24 | input: `>` in column 0, a zero character in column 1 (the stop mark; its colour cell, `0x07` at rest, holds the reply's number while a line runs), text from column 2 (column 2's colour cell, `0x07` at rest, is 8 while an `echo` waits for the reply to be written) |
| `0xB8FA0` on | home |

Every cell of row 24 after the cursor holds character `0x60` and colour 0 (black on black, so nothing shows). So the cursor's colour cell and the two cells after it are always a station for port `0x60`, the keyboard: `,` reads a key straight into the picture. The cursor is not a number: it is the first colour cell on row 24 that is 0, found by a scan.

The keyboard is polled, not interrupt-driven. At boot, before the first poll, the OS writes `0xAE` (enable the keyboard) and `0xA7` (disable the mouse port) to the controller's port `0x64`. On an 8042 that sets status bit 3 and keeps mouse bytes out, so the status reads `0x1C` with nothing waiting and `0x1D` with a key byte waiting (measured in QEMU), and the wait polls until it reads exactly `0x1D`. A controller that ignored the commands and shows other values would leave the shell waiting for ever (ISSUES 19, 19.1).

| Home cell | Use |
|---|---|
| `0xB8FA0` | landing pad, always 0: scans from the input row stop here |
| `+1` | always 0: the end mark of the clearing walk at boot |
| `+2, +3, +4` | keyboard status station (`0x64`); also used for reboot |
| `+5` | unused (the wait flag until the exact wait, ISSUES 19.1) |
| `+6` | alive: the shell's outer loop runs while it is not 0 |
| `+7` | Enter was pressed |
| `+8, +9, +10` | debug-port station (`0xE9`) |
| `+11` | typing: the shell's inner (key) loop runs while it is not 0; the key probe's countdown in its own build |
| `+12, +13, +14` | first serial port's station (`0x3F8`) |

Around the cursor's character cell `c` on row 24: `c+1` (its colour) is where the key is read; `c+2`, `c+3` are the station's port (`0x60`, 0), and `c+3` is also the scancode switch's flag; `c+5` marks "Backspace moved the cursor back"; `c+6` is `0x60`, or home's pad when the line is full; `c+7` marks "a letter was typed" (set before the switch, taken off by every case that is not a letter). The comments at the top of `os/cranium.py` explain how each key is handled there.

Row 24's first cells also carry what a line asks for, set by the command tree's cases (milestones 9 and 10): column 0's character (`>`) has 2 taken off for `ls` and 1 for `cat`, so that with `>` taken off it is the disk sector to read first (254, the listing; 255, the table); column 0's colour is 8 for `calc`; column 2's colour is 8 for `echo` and for `cat` (for `cat` it is the "look the name up" flag, and the disk code sets it back to 7). Row 23 column 1's character is 1 while a sector waits on the disk to be read into the panel.

`calc` (milestone 11) pulls its expression through one cell, the window (row 24 column 7, the argument's first character): each step runs one switch on the window, then a walk along the colour cells moves every character from column 8 to the cursor one column left. Its numbers (the sum, the product, the number being typed, flags) live in the word's own cells, columns 1 to 7, right beside the window, and are set back to non-zero when it is done. The answer (0 to 255) is drained to row 23 and counted down into three digit cells, as the clock's digits are. Every operator needs a number after it (`2*-3` and `1+` answer `?`); only the first number may be left out, and is then 0 (`-3` is 253). Column 2's colour (`r`, a spare of the product) carries "the last character was an operator" from one step to the next, and the prompt's colour cell (1 while `calc` runs) is cleared when an operator lacks its number (ISSUES 27).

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

On Enter the line is matched against a table of command words (`commands` in `os/cranium.py`), whole words only: a switch per column, nested like a tree, with the column before as each switch's flag. Columns where several switches can run are shifted down by `0x5F` first (the cursor becomes 0, `a` 2), so the switches count from small numbers, and back afterwards. Adding a command is one entry in that table. The matched case leaves its reply's number in column 1's colour cell; one drain moves it to the panel and one switch there writes the reply.

### Tools

| Command | What it does |
|---|---|
| `tools/build.py [program.py] [--report]` | builds `build/disk.img` (default program `os/hi.py`) with the files the viewer reads |
| `tools/build.py os/cranium.py -o cranium --report` | builds the OS as `build/cranium.img` |
| `tools/qemu.py [image] [--keys a,b,ret,esc]` | boots it without a window, presses the keys once the program is ready, waits for the halt, prints the screen |
| `python3 -m unittest` | all tests (about two minutes; some boot QEMU) |
| `python3 tools/compare spec.py` | compares an original with a candidate improvement: same job first, then cost, with charts. The rules are in `tools/compare/README.md` |
| `tools/viewer/run.sh "$PWD/build/disk.img"` | the viewer, on the real image (it needs the full path) |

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
