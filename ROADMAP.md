# Cranium roadmap

Written overnight on 16 Dec as a plan for the next builder. Nothing in it is built yet, except "Hi".

**Status (later on 16 Dec):** milestones 1 to 8 are built, as `os/cranium.py`, with tests in `tests/test_cranium.py`. Where the build differs from this plan is listed in `OPEN-QUESTIONS.md`, "Overnight 16 Dec: the OS build".

A normal hobby OS grows in a known order: print text, clear the screen, read the keyboard, echo keys, edit a line, run commands, read the clock, and so on. This file puts those steps in order for Cranium, least complex first. Each step says what you see, which hardware it touches, how it fits brainfuck's prices, how it is tested, and when it is done.

Numbers marked **measured** were measured tonight, in the simulator or in QEMU, with throwaway probe programs. Numbers marked **estimate** are worked out, not run. Facts marked **from memory** are not checked.

## The path in one look

| # | Milestone | You see | When |
|---|---|---|---|
| 0 | Boot and "Hi" | "Hi" on row 9 | done |
| 1 | Banner | a title line on the screen, and a line on the debug port | tonight |
| 2 | Clear the screen, lay out the work area | the BIOS text is gone; a title, a prompt and a cursor | tonight |
| 3 | Key probe | the cursor changes colour at each key press and release | tonight |
| 4 | Echo | typed letters appear at the cursor | tonight |
| 5 | Line editing | Backspace deletes; Enter empties the line and answers "ok" | tonight |
| 6 | Shell | `help`, `ver`, `clear`, `halt`, `reboot` | tonight if time allows |
| 7 | Clock | `time` shows hh:mm:ss from the hardware clock | next |
| 8 | Memory size and serial port | `mem` shows the RAM size; the banner also goes to COM1 | next |
| 9 | Beep | the PC speaker sounds | later |
| 10 | A terminal that scrolls | output moves up the screen | later, needs a decision |
| 11 | A small store in RAM | save and recall a line of text | later, needs the kit to grow |
| 12 | Loading from disk; tasks | data from the disk; more than one job at a time | later, needs your decisions |

Tonight's target is milestones 1 to 5. Milestone 6 is the stretch goal. Milestone 4 (with Backspace) was tried as a throwaway prototype tonight. It works in the simulator, and in QEMU with keys sent by `sendkey` (three runs of three: `hello bf` + `x` + Backspace + `19` + Shift-a + Esc left `>` `hello bf19a_` on row 24). So 1 to 5 are realistic. Its core is in the appendix.

None of tonight's milestones changes `boot/boot.asm`, the "Decided" list in `DESIGN.md`, or the open choices in ISSUES 1.1.2 and 1.2.1.

## Facts measured tonight

All in QEMU 8.2.2 with SeaBIOS, with small probe programs that read a port and send the byte to the debug port (`0xE9`), the same way ISSUES 1.1.2 was measured.

| Fact | Value |
|---|---|
| Keyboard status port `0x64`, no key waiting | `0x1C` |
| Keyboard status port `0x64`, a byte waiting | `0x1D` |
| Reading `0x60` with nothing waiting | gives the last byte again (`0xFA` right after boot) |
| Polling works with interrupts off | yes |
| Scancodes (press / release) | `a` 1E/9E, `b` 30/B0, `1` 02/82, Enter 1C/9C, Backspace 0E/8E, Space 39/B9, left Shift 2A/AA, Esc 01/81. This is "scancode set 1": release = press + `0x80` |
| Keys sent as soon as QEMU starts | the first was lost, the next three arrived (one run; the BIOS reads the keyboard while it boots). Keys sent after the program was ready all arrived |
| Memory after the visible screen (`0xB8FA0–0xBFFFF`) | every character cell is `0x20`, every colour cell is `0x07`. Not zero |
| Clock chip (CMOS): write a register number to `0x70`, read `0x71` | seconds = register 0, minutes = 2, hours = 4, day 7, month 8, year 9. Values are BCD: `0x34` means 34. Register `0x0B` reads `0x02` (24-hour, BCD) |
| CMOS memory size | registers `0x15/0x16` = 640 (KB of low memory); `0x17/0x18` = `0x3C00` KB above 1 MB with `-m 16` |
| Serial port COM1 (`0x3F8`) | bytes written with `.` arrive with no set-up (QEMU `-serial file:...`) |
| Writing `0xFE` to port `0x64` | resets the machine. With `-no-reboot`, QEMU exits |
| QEMU's speed on this host | about 2 billion x86 instructions a second (a 700-million-instruction program took 0.3 s). Rough |

Not checked, from memory: the PC speaker ports (milestone 9), the VGA scroll registers (milestone 10), the keyboard controller holding at most about 8 unread keys, and that real hardware needs the serial port set up before use.

## The design every milestone shares

`DESIGN.md` says not to build a normal computer on the tape. A normal OS keeps a cursor variable, a key buffer, a scancode table and a scrolling screen. Each of those is expensive in brainfuck. This plan replaces them:

1. **A fixed screen, no scrolling.** Moving one line of text up one row costs about 3,600 x86 per unit of every character (value × distance, 160 cells). That is about 14 million for one 40-letter line (estimate). So tonight the screen is a form with fixed places: a title row, a reply panel, an input row. Scrolling is milestone 10.
2. **"Home" sits right after the screen.** The OS's working cells start at `0xB8FA0`, the first cell after row 24. The input line is row 24. So the work cells are at most 160 cells from the text being typed.
3. **The cursor is not a number. It is a place the head finds by scanning.** The typed text is a run of non-zero cells that ends at the cursor. `kit.scan` walks along it. No counter is kept or carried.
4. **The keyboard port is read straight into the screen.** A port station is three cells side by side (data, port low, port high). On row 24 the cells are character, colour, character, colour. So the three cells "colour of the cursor cell, next character, next colour" can be a station for port `0x60` if the next cell holds character `0x60` and colour `0x00`. Colour `0x00` is black on black, so that `0x60` is never seen. The whole empty part of the row is laid out like this once.
5. **No scancode table.** One `kit.switch` on the scancode. Each case adds a small number to the cursor cell, which already holds `_` (95): `a` is +2, `z` is +27. The letter is made where it is shown.
6. **A tiny wait loop.** Waiting for a key is a 51-byte loop at home. The big key-handling code is outside it, so idle polling does not pay for scanning it.
7. **Commands are recognised from the line's letters on fixed cells,** with `kit.switch`. Reading a letter destroys it, which is fine: the line is wiped after Enter anyway. (Built first by the first letters only; since 17 Dec by the whole word, OPEN-QUESTIONS 31.)

### The screen map (from milestone 2 on)

| Rows | Use |
|---|---|
| 0 | title |
| 1–19 | free |
| 20–22 | reply panel (command output) |
| 23 | column 0's colour cell is 0: the end mark for wiping the panel. The rest is free (clock later) |
| 24 | input row: `>` in column 0, a zero character in column 1 (a stop mark), text from column 2 |
| after the screen, `0xB8FA0` on | home |

Row 24 while typing "hi" (`c` is the cursor's character cell):

```
col:    0     1     2     3     4     5    ...
char:   >    0x00   h     i     _    0x60  0x60 ...
colour: 07    07    07    07    07    00    00  ...
                                c    c+2
```

- The cursor shows as `_`.
- The key station is `c+1` (data), `c+2` (port low, `0x60`), `c+3` (port high, 0).
- After a letter is typed: `c` holds the letter, `c+2` goes from `0x60` to `_` (one `-`), `c+3` goes from 0 to 7. The next cell along is already a station. Nothing else moves.

Home, suggested (all cleared to zero first; they start as `0x20`/`0x07`):

| Cell | Use |
|---|---|
| `0xB8FA0` | landing pad, always 0. The scan back from the cursor stops here |
| `0xB8FA1` | always 0. End mark for the clear-screen loop |
| `+2, +3, +4` | status station: data, `0x64`, `0x00`. Also used for reboot |
| `+5` | wait flag |
| `+6` | "alive": the main loop runs while this is not 0 |
| `+7` | "Enter was pressed" |
| `+8 …` | debug-port station (`0xE9`), later stations and counters |

The prototype kept the first cells of home zero because flags at `c+5` and `c+7` reach into home when the cursor is near the end of the row. Keep that in mind when moving home cells.

### What the main loop costs

Every pass of a loop ends with a `]` that scans back over the whole body: 5 x86 per byte. Every skipped `when` or `switch` body is scanned forwards too. So one pass of the main loop costs about **10 x86 per byte of main loop**, whatever key was pressed.

Measured on the prototype (main loop 2.8 KB, 37 keys known):

| Thing | Cost |
|---|---|
| One idle poll (no key) | 354 x86 (corrected 16 Dec: 707; the prototype's run halted after half the polls it divided by) |
| One key, press and release | about 73,000 x86 (about 40 microseconds in QEMU) |
| Whole boot to first prompt | 7.15 million, of which the walk to the screen is 6.87 million |

Budget: keep the main loop under 16 KB tonight (about 160,000 x86 per key byte, estimate). Put everything that runs once (the walk, clearing, building stations, the banner) before the loop.

### Rules for testing a program that waits for keys

The simulator's `,` has one queue of bytes per port (`--in PORT:HEX`, or `Sim(inputs={port: bytes})`). It has no keyboard inside it. When a queue is empty, `,` gives `0xFF` for ever. So:

- Feed both ports in step: for each key byte, one `0x1D` on port `0x64` and the scancode on port `0x60`. Put `0x1C` bytes before a `0x1D` to act out idle polls.
- **Every interactive program needs a way to halt,** from milestone 3 on. The tests in `tests/test_programs.py`, `tools/compare` and `tools/qemu.py` all wait for the halt. Tonight: Esc clears "alive", the loop ends, the program runs into its `0x00` and halts. Every test's input ends with Esc (`0x01`).
- Without that Esc, the `0xFF` tail reads as "a byte is waiting", then as scancode `0xFF`, which is a key release and is ignored. The program spins until the instruction limit. That is what `tools/build.py --report` does today for such a program (it has no inputs): it stops at the limit and the report is of the spinning. A small change is needed: let a program name its test inputs (for example a module-level `SIM_INPUTS`) and have `build.py` and `kit.report` pass them on.
- The simulator checks the head's address only for cells with a fixed address. Code written relative to the cursor is **not** checked. A mistake there showed up in the prototype only as wrong colours on the row. So every test must peek the row's characters **and** colours, and home.
- QEMU has the final word on hardware. `tools/qemu.py` cannot press keys today. Needed: `boot(image, keys=[...])` that waits until the program has written a "ready" byte to the debug port (QEMU writes it to the `-debugcon` file at once), then sends `sendkey a`, `sendkey ret`, `sendkey esc` and so on through the monitor it already has open, about 0.2 s apart. Keys sent before "ready" may be lost (see the table above). The last key must be the halting one, so the existing wait for `hlt` still works. The prototype was driven exactly this way.

## Milestone 1: banner (tonight)

**You see:** "Cranium" and a version on a screen row, under the BIOS text. `tools/qemu.py` also prints a line from the debug port.

**Hardware:** screen memory at `0xB8000` (two cells per character: the character, then its colour). Debug port `0xE9` (QEMU only).

**Cost model and design:**
- A new program, `os/cranium.py`. Leave `os/hi.py` and its tests alone. Build with `tools/build.py os/cranium.py -o cranium` (a running viewer has `build/disk.img` open).
- The walk to the screen is `os/hi.py`'s. Then one `p.set(cell, ord(ch))` per character. Each screen cell is its own cell, so every character is a fresh `+` run. A cell holding a space costs 42 × 32 to clear first.
- The debug-port line is `examples/hello_port.py`: one station, each character reached from the last. Its last byte is the "ready" mark for milestone 3's tests.
- Kit operations: `stride_walk`, `frame`, `set`, `station`, `build_station`, `out`. Nothing missing.

**Tests:** simulator: the row's text, the bytes on port `0xE9`. QEMU: `screen_text()` and `debug_out`, as the "Hi" test does.

**Cost:** measured on a 46-character line: about 107,000 x86 and 95 bytes per character on an uncleared row; 66,000 x86 once the cells are known to be zero (milestone 2).

**Done when:** both tests pass. Left out: colours, more than one line.

## Milestone 2: clear the screen and lay out the work area (tonight)

**You see:** the BIOS messages are gone. Row 0 has the title. Row 24 shows `>` and a `_` cursor.

**Hardware:** screen memory only.

**Cost model and design:**
- Go from `0xB8001` to home with a straight run of `>` (3,999 bytes, run once, outside any loop). Clear the home cells. Come back with a straight run of `<`.
- Clear with a loop that walks: on a colour cell, `[<[-]>>>]`. It zeroes the character to the left and steps to the next colour cell. Colour cells are `0x07`, so the loop keeps going. It stops on the zero at `0xB8FA1`. A zero character shows as a blank.
- **Danger:** this loop must run rightwards and must have that zero in place. Leftwards it would enter `0xA0000–0xB7FFF`, which ignores writes, and `[-]` there never ends.
- Then lay out row 24: `>`, the zero in column 1, `_`, and the walking loop `[[-]<[-]++…(96)…>>>]` from column 3's colour cell, which makes every later cell `0x60` with colour 0.
- The kit cannot write a loop that ends on another cell (ISSUES 3.3). Use `p.raw(code, lands_at=...)` and say where it lands. The simulator checks the landing, because the landing cell has a fixed address.
- After a raw loop the kit knows nothing about the cells it wrote. Tell it with `p.assume(cell, 0)` before writing text there; then `set` emits only the `+` run.
- Write the banner after the clear.

**Tests:** simulator, started from a QEMU memory dump as `tests/test_programs.py` already does for "Hi" (the simulator's own start screen has no BIOS text): all 2,000 characters, row 24's characters and colours, home cells zero. QEMU: `screen_text()`.

**Cost:** measured: the clear is 2.9 million x86 from a blank screen, 3.1 million from QEMU's real screen, and about 8 KB of program (nearly all of it the two straight runs). Laying out row 24: about 250,000 (measured with the prototype's set-up).

**Done when:** tests pass in both. Left out: a `clear` command (milestone 6 wipes the panel only).

## Milestone 3: key probe (tonight)

**You see:** the `_` cursor on row 24 changes colour at each key press and each release: the raw scancode lands in its colour cell. After 16 key bytes (8 keys) the machine halts.

**Hardware:** keyboard controller. Status port `0x64`: `0x1C` idle, `0x1D` when a byte waits (measured). Data port `0x60`. Interrupts are off, so the program polls (ISSUES 1.1.1).

**Cost model and design:**
- The wait loop, at home: read the status into the station's data cell, subtract 28 (`0x1C`), and leave the loop if the result is not zero (`kit.when`). Testing "bit 0" the proper way means halving a number, which costs thousands. Subtracting the idle value costs 28 `-`. It relies on the idle value being exactly `0x1C`. Any other value reads as "a byte waits", and port `0x60` is then read with nothing new in it. It gives the last byte again. That is usually a key release, which is ignored, so the likely failure is a busy loop; but if the last byte was a press, the letter would repeat. Measured in QEMU only.
- The probe uses the station milestone 2 already laid: the cursor's colour cell (row 24 column 2, at a fixed address for now) is the data cell, and the next cell holds `0x60` and 0. `,` reads the key straight into the picture. Nothing is moved, and no cursor-relative code is needed yet.
- A countdown at home (as `examples/counter.py`'s "lines to go") ends the loop after 16 bytes. That is the halt path for this milestone; no key is recognised yet.
- Kit operations: `loop`, `when`, `inp`, `set`, `add`. Nothing missing.
- Also in this milestone: the `keys=` option for `tools/qemu.py` and a test helper that turns a list of scancodes into the two input queues (see "Rules for testing").

**Tests:** simulator: build with a countdown of 1, 2, 3 and check the colour cell holds the 1st, 2nd, 3rd byte fed. Feed idle `0x1C` bytes too. QEMU: send 8 keys, wait for the halt, check the cell holds the last key's release code.

**Cost:** 354 x86 per idle poll (measured on the prototype's wait loop; corrected 16 Dec: 707). Main loop about 400 bytes (estimate).

**Done when:** tests pass in both, and the QEMU test is reliable over several runs. Left out: knowing which key it was.

## Milestone 4: echo (tonight)

**You see:** typing `hello world` shows it on row 24 after the `>`, with a `_` cursor that moves. Esc halts the machine.

**Hardware:** as milestone 3.

**Cost model and design** (this is the prototype; it worked):
- One pass of the main loop: wait at home; move left to row 24 column 0's colour cell (a fixed 159 `<`); `p.scan(2, lands_at=cur + 3)` runs right along the colour cells (text and cursor are `0x07`) and stops on the first zero, which is the port-high cell `c+3`. `cur` is `Cell("cur", 0)`: a place found at run time.
- `,` reads the scancode into `c+1`. `p.switch(cur + 1, cur + 5, cases)`: 26 letters, 10 digits and space each do `add(cur, ord(ch) - 95)`, `add(cur + 2, -1)`, `add(cur + 3, 7)`. After the switch `c+1` is 0; add 7 to make it the normal colour again.
- Key releases and unknown keys match no case. The switch clears them (42 x86 per unit left) and nothing happens.
- Going home: from `c+4`, `p.scan(2, lands_at=pad)` runs right along the `0x60` characters to the zero pad.
- Esc must reach "alive" at home, which is not at a fixed distance from the cursor. Its case scans home, clears "alive", and scans back (it lands on `c+1`, which is 0 inside a case). About 180 bytes, once.
- Things the kit made hard (the prototype's workarounds, until the kit is fixed):
  - After `p.scan` inside a loop, write `p.forget(x); p.assume(x, 0)` for the landing cell, or closing the loop fails.
  - Do not write `p.right(target - p.head.addr)` straight after an `add`: the pending `+` run is emitted first and moves the head. Call `p.right(0)` first. A `p.goto(cell)` in the kit would remove this trap.
  - `switch` clears its cell at the end, so a case cannot leave its answer in that cell. That is why the scancode is read into the colour cell and the letter built in the character cell beside it.

**Tests:** simulator: type strings, end with Esc, check row 24's characters and colours and that home is unchanged. Include a string of 60 letters. QEMU: `sendkey` the same, read the row.

**Cost (measured):** key-handling code 2.56 KB; main loop 2.8 KB; 73,000 x86 per key (press and release); each of the 37 cases adds about 51 bytes. While typing, 75% of the x86 instructions are bracket scanning.

**Done when:** tests pass in both. Left out: capitals and Shift, punctuation, key repeat, and a limit on line length. **The line holds 75 characters. The 76th breaks the OS** (measured on the prototype: the flag cells at `c+5` and `c+7` reach into home and wipe the status station). That needs an issue (see the end).

## Milestone 5: line editing (tonight)

**You see:** Backspace removes the last letter. On an empty line it does nothing. Enter empties the line and row 22 says `ok`.

**Hardware:** as milestone 3. Scancodes `0x0E` (Backspace) and `0x1C` (Enter).

**Cost model and design:**
- Backspace is local to the cursor, and was in the prototype:
  `when(cur - 2)`: (there is a letter) `add(cur, 1)` turns `_` into `0x60`, and a mark is set in `c+3`. `when` leaves `c-2` zero. Then `when(cur + 3)`: `add(cur - 2, 95)` makes it the cursor, and sets a second mark in `c+7`. After the switch, the usual +7 on `c+1` is undone when `c+7` is set, so the old cursor cell ends black.
  On an empty line `c-2` is the zero in column 1, so nothing runs. That zero is the whole "is the line empty?" test.
- Enter cannot do its work at the cursor. Its case scans home, sets "Enter was pressed", and scans back, like Esc (about 180 bytes). After the key code, at home: `when(entered)` runs the line.
- Running the line, for now: write `ok` on row 22, then wipe the input row. Wipe = go to the cursor by the scan, then a walking loop leftwards from the cursor's character cell: `[[-]++…(96)…>[-]<<<]`. It turns each cell into an empty one and stops on the zero in column 1. Then make column 2 the cursor again. Use `p.raw(..., lands_at=<column 1>)`.
- Line length: still not limited (see milestone 4).

**Tests:** simulator: the prototype's case `backspace backspace a b backspace c backspace×4 z` must leave `>` `z` `_`; Enter leaves an empty line and `ok`; Enter on an empty line. QEMU: one typed line with a Backspace and an Enter.

**Cost:** Backspace about 6,000 x86 extra (estimate: one `[-]` on a letter). Wiping a full line about 420,000 (estimate: 5,500 per letter). Main loop about 3.5 KB (estimate).

**Done when:** tests pass in both. Left out: moving the cursor left and right, insert, history.

## Milestone 6: shell (stretch for tonight)

**You see:** type `help` and Enter: the panel lists the commands. `ver` shows the version. `clear` empties the panel. `halt` stops the machine. `reboot` restarts it. Anything else answers `?`.

**Hardware:** reboot writes `0xFE` to port `0x64` (measured: QEMU resets). Halt is the interpreter's own halt.

**Cost model and design:**
- No string comparing. Comparing costs about 340 x86 per unit and needs copies. Instead, on Enter, `switch` on the line's first letter at its fixed address (row 24 column 2). The switch's flag is the zero cell in column 1, right beside it. `h` is shared by `help` and `halt`, so that case switches on the second letter, with the first letter's cell (now 0) as its flag. So a command is known by its first one or two letters: `hxyz` runs `help`. Checking whole words is left out. *(Changed 17 Dec, OPEN-QUESTIONS 31: a command is now its whole word, matched by a switch per column built from a table of words; see `os/cranium.py`.)*
- A switch leaves its cell zero: the first letter's, and for `h` the second letter's too. Put a non-zero value back in every cell a switch used up before the wipe loop of milestone 5. Otherwise the wipe stops early, and not where `raw(lands_at=...)` says.
- Before a reply, wipe the panel with a walking loop that stops on the zero colour cell at row 23 column 0. Then `assume` the cells zero and `set` the text: about 95 bytes and 900 x86 per character (measured in milestone 1's form).
- Reply text sits in the main loop, so each byte of it costs about 10 x86 on every key byte. Keep all replies under about 100 characters in total tonight (about 9 KB).
- `halt` clears "alive". `reboot` puts `0xFE` in the status station's data cell and does `out`; then it clears "alive" too, so the simulator run ends.
- Kit operations: `switch`, `when`, `set`, `assume`, `out`, `raw`.

**Tests:** simulator: each command, checking the panel text, the port write `[0x64, 0xFE]` for reboot, and the halt. QEMU: `help` and `halt` by `sendkey`. For `reboot`, QEMU exits by itself under `-no-reboot`; `qemu.boot` must cope with the process ending (today it would write to a closed pipe).

**Cost (estimate):** main loop about 14 KB; about 140,000 x86 per key byte (70 microseconds).

**Done when:** all five commands work in both. Left out: arguments, `echo` (copying 20 typed letters up two rows, 320 cells, costs about 14 million x86 by value × distance, estimate; it can be added as a lesson in that cost), whole-word matching.

## Milestone 7: clock

**You see:** `time` shows `12:34:50`.

**Hardware (measured):** write the register number to port `0x70`, read port `0x71`. Seconds 0, minutes 2, hours 4, each in BCD (`0x34` is "34").

**Design:** a temporary station on the panel row, next to the digits: write the register number, `out`, add 1 to the port-low cell (`0x70` becomes `0x71`), `inp`. Then count the byte down. Each unit adds 1 to the "ones" digit cell (which starts as `0`) and takes 1 from a countdown of 16; when that reaches zero, take 16 off the ones digit and add 1 to the tens digit. This is `examples/counter.py`'s carry with 16 in place of 10. BCD never shows a digit past 9. Working cells sit on the screen with colour 0, so they are not seen.

**Tests:** simulator: feed port `0x71` the three bytes in the order read, check the text and the writes to `0x70`. The simulator cannot tell whether the right register was asked for, only QEMU can: boot with `-rtc base=2026-03-04T12:34:50` and check hours and minutes.

**Cost (estimate):** up to 89 units per byte at about 150 x86: 15,000 per byte, 45,000 in all.

**Done when:** it matches QEMU's clock. Left out: a clock that ticks by itself (that puts work in the wait loop), the date, the chip's "update in progress" bit.

## Milestone 8: memory size and serial port

**You see:** `mem` shows `3C00` (KB above 1 MB, in hex). The banner also appears on the serial port.

**Hardware (measured):** CMOS registers `0x17/0x18`. COM1 data port `0x3F8`.

**Design:** the clock's countdown again, for a full byte: a hex digit needs a second step from `9` to `A` (+7), so each digit keeps two countdowns. Decimal is left out: it needs division. Serial is one more station at home and `hello_port.py`'s way of sending text. `tools/qemu.py` needs `-serial file:` beside `-debugcon`.

**Tests:** simulator with fed bytes; QEMU with `-m 16` and `-m 32`.

**Done when:** both match. Left out: setting up the serial chip (real hardware needs it, from memory), serial input.

## Milestone 9: beep

**You see (hear):** `beep` sounds the speaker for a moment.

**Hardware (from memory, not checked):** port `0x43` gets `0xB6`; port `0x42` gets the tone divisor, low byte then high byte; port `0x61` bits 0 and 1 switch the speaker on. There is no timer, so the length of the beep is a counted loop.

**Tests:** simulator: the port writes, in order. QEMU has no sound without a display, so this cannot be proved automatically. First step: a probe.

## Milestones 10 to 12: later, and they need you

- **10, scrolling.** Moving text is the wrong tool (see "A fixed screen"). Two candidates. (a) Page mode: when the panel is full, wipe it and start at the top. Cheap and plain. (b) Hardware scrolling: the VGA card can be told which memory address is the top of the screen (ports `0x3D4/0x3D5`, registers `0x0C/0x0D`, from memory, not checked). Scrolling is then two port writes, but home and the input row must move with the window, and `tools/qemu.py` must learn where the window is.
- **11, a store in RAM.** A row of fixed-size slots that the head walks along. This is the first real data structure. It needs the kit to express loops that move the head (ISSUES 3.3), with its checks, not `raw`.
- **12, disk and tasks.** Reading the disk is blocked on ISSUES 1.1.2 (every other byte is lost). Tasks cannot be pre-empted (no interrupts); they would be blocks in the main loop that each do one small step, and every block is scanned on every pass, so this is tied to ISSUES 1.2.1.

## Decisions that are yours

Tonight's milestones do not wait for any of these.

1. **A fixed-form screen instead of a scrolling terminal.** I chose it because of the cost of moving text. Is that the OS you want to see? (Milestone 10 has the alternatives.)
2. **Commands known by their first one or two letters.** Fine for now, or should whole words be checked?
3. **The idle keyboard status is hard-coded as `0x1C`.** Measured in QEMU only. Another machine may differ. A test of bit 0 alone would cost about ten times more per poll (estimate).
4. **May the builder add to the kit overnight?** Wanted: `goto(cell)`; a loop that walks (ISSUES 3.3); `scan` recording its landing properly inside a loop; a `switch` whose cases may write the switched cell. The plan works without them, using `raw()` and the workarounds listed in milestone 4.
5. **May `DESIGN.md` gain a section on the screen map and home?** Not the "Decided" list; a new section. `DESIGN.md` also says working cells "can live" after the screen; it should say they start as `0x20`/`0x07`, not zero.
6. **`tools/build.py` builds `os/hi.py` by default,** and a running viewer has `build/disk.img` open. Should the default become the new OS, and when?
7. **Bracket scanning (ISSUES 1.2.1).** With this plan a 14 KB main loop costs about 140,000 x86 per key, about 70 microseconds in QEMU. That is not untenable. It is still 75% of what the prototype executes while typing (measured). Your threshold is still yours to set.
8. **Disk half-bytes (ISSUES 1.1.2)** before milestone 12.
9. **Shift, capitals and punctuation** are left out tonight. Wanted soon, or later?
10. **Line length.** Should a full line refuse keys, or run itself? Tonight it is simply not guarded.

## Where `tools/compare` and `tools/search` will help

The hot code is the main loop of milestones 4 to 6. In order of likely gain:

1. **The scancode switch** (2.5 KB, scanned on every key byte, each case run rarely). Try: the order of cases; the cursor glyph (another start value changes every case's `+` run); digits as one case with arithmetic (digits 1–9 are scancodes 2–10 in order); dropping the release codes before the switch. Compare whole programs over a fixed set of typed lines.
2. **Reply text** (most of the main loop's bytes in milestone 6). It is rarely run and always scanned, which is `tools/search`'s "L = 100" case: shorter code wins even if it runs slower. Multiply loops for characters, or building text from neighbouring cells, may beat straight `+` runs here (ISSUES 16.3 is the same effect).
3. **The wait loop** (run most often). 354 x86 per poll (corrected 16 Dec: 707), most of it the 28 `-`. Small enough for `tools/search` to enumerate.
4. **The trip to the cursor and back** (159 `<`, two scans). Compare against a scan from the right, or the input row placed elsewhere.
5. **The clear-screen loop** (3 million x86, once). `[<[-]>>>]` against a version that knows blanks are `0x20`.
6. **The walk to the screen** is still 96% of boot (ISSUES 3.2.1 is waiting for you).

Specs need cases chosen before looking (`tools/compare/README.md`, rule 3): a fixed list of typed lines, including an idle stretch, short and long lines, Backspace and each command. ISSUES 15 (no weights per case) matters here: idle polls and letter keys are far more common than Enter.

## Issues to file in `ISSUES.md`

This plan was written under orders to change no other file, so these are listed here for whoever commits it:

- The kit's `scan` (and `stride_walk`) set the landing cell's value without recording a write, so a `loop` around them fails its check unless the cell is forgotten and assumed again. (Under 3.3.)
- `p.right(n)` emits a pending `+`/`-` run before moving, so an `n` worked out from `p.head` beforehand is wrong. There is no `goto(cell)`. (Under 3.3.)
- The simulator cannot check head positions for cells found at run time, so cursor-relative code is unchecked. (Under 3.3.)
- `switch` cannot leave a result in the switched cell. (Under 3.)
- `tools/qemu.py` cannot press keys; keys sent before the program is ready are lost. (New.)
- `tools/build.py --report` and the profile run an interactive program with no input, to the limit. (New.)
- The input line has no length limit; the 76th character breaks home. (New, once milestone 4 exists.)
- ISSUES 1.2 still says the head starts "just past the program's end"; `DESIGN.md` says `0x17E00`.
- `DESIGN.md` does not say that memory after the screen starts as `0x20`/`0x07`.
- The idle status value `0x1C` is measured under QEMU only. (New, once milestone 3 exists.)

## Appendix: the prototype's core

This is the part of the throwaway prototype that milestones 4 and 5 can start from. It ran as shown. `ROW` is row 24's first cell (`0xB8F00`), `PAD` is `0xB8FA0`, `CUR` is `ord("_")`, `LETTERS` maps scancodes to characters (`0x1E: "a"`, ...). Home and row 24 are already laid out as milestone 2 describes.

```python
pad   = p.cell(PAD, "pad")
st    = p.station(PAD + 2, 0x64, "status")
w     = p.cell(PAD + 5, "wait")
alive = p.cell(PAD + 6, "alive")
cur   = Cell("cur", 0)                    # from kit import Cell, Station

@p.routine
def wait_key():
    p.set(w, 1)
    with p.loop(w):
        p.inp(st)
        p.sub(st.data, 0x1C)              # idle status, measured
        with p.when(st.data):
            p.add(w, -1)

@p.routine
def to_cursor():
    p.right(p.cell(ROW + 1).addr - p.head.addr)
    p.scan(2, lands_at=cur + 3)
    p.forget(cur + 3); p.assume(cur + 3, 0)       # the kit workaround
    p.assume(cur + 2, 0x60); p.assume(cur + 5, 0); p.assume(cur + 7, 0)
    for k in (0, 1, -2, -1):
        p.forget(cur + k)

@p.routine
def go_home():
    p.right((cur + 4).off - p.head.off)
    p.scan(2, lands_at=pad)
    p.forget(pad); p.assume(pad, 0)

@p.routine
def key():
    p.inp(Station(cur + 1, 0x60, "key"))
    def typed(ch):
        def body():
            p.add(cur, ord(ch) - CUR)
            p.add(cur + 2, -1)
            p.add(cur + 3, 7)
        return body
    def backspace():
        with p.when(cur - 2):
            p.add(cur, 1)
            p.add(cur + 3, 1)
        with p.when(cur + 3):
            p.add(cur - 2, CUR)
            p.add(cur + 7, 1)
    def esc():
        go_home()
        p.add(alive, -1)
        p.right(0)                                # emit the pending '-' before measuring
        p.right(p.cell(ROW + 1).addr - p.head.addr)
        p.scan(2, lands_at=cur + 1)
        p.forget(cur + 1); p.assume(cur + 1, 0)
    cases = {sc: typed(ch) for sc, ch in LETTERS.items()}
    cases[0x0E] = backspace
    cases[0x01] = esc
    p.switch(cur + 1, cur + 5, cases)
    p.add(cur + 1, 7)
    with p.when(cur + 7):
        p.add(cur + 1, -7)

p.forget(st.data)
with p.loop(alive):
    wait_key()
    to_cursor()
    key()
    go_home()
```

Laying out the rest of row 24, from column 3's colour cell: `p.raw("[[-]<[-]" + "+" * 0x60 + ">>>]", lands_at=p.cell(PAD + 1))`.

Simulator inputs for a list of scancode bytes `keys`: `Sim(code, meta=..., inputs={0x64: b"\x1d" * len(keys), 0x60: bytes(keys)}, peek=[(ROW, 160), (PAD, 16)])`. The list ends with `0x01` (Esc).

Pressing keys in QEMU, inside a loop like `qemu.boot`'s, once the `-debugcon` file holds the ready byte:

```python
for k in ["h", "e", "l", "l", "o", "spc", "backspace", "ret", "esc"]:
    ask("sendkey " + k)
    time.sleep(0.2)
```
