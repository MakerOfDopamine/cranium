# Cranium roadmap

Written overnight on 16 Dec as a plan for the next builder. Nothing in it was built then, except "Hi".

**Status (later on 16 Dec):** milestones 1 to 8 are built, as `os/cranium.py`, with tests in `tests/test_cranium.py`. Where the build differs from this plan is listed in `OPEN-QUESTIONS.md`, "Overnight 16 Dec: the OS build".

**Status (17 Dec, overnight):** the plan for the next three milestones was added: 9 (arguments), 10 (files) and 11 (`calc`), in the part "Overnight 17 Dec: arguments, files, calc" after milestone 8. None of them is built. The four milestones that were 9 to 12 are now 12 to 15 (the disk half of the old 12 is the new 10).

**Status (18 Dec, overnight):** milestones 9 (`echo`, with the two room-making changes first), 10 (`ls`, `cat`) and 11 (`calc`) are built, within the 16 KB test (233 bytes to spare, no reserve used). Where the build differs from the plan is in `OPEN-QUESTIONS.md` from item 50 on.

A normal hobby OS grows in a known order: print text, clear the screen, read the keyboard, echo keys, edit a line, run commands, read the clock, and so on. This file puts those steps in order for Cranium, least complex first. Each step says what you see, which hardware it touches, how it fits brainfuck's prices, how it is tested, and when it is done.

Numbers marked **measured** were measured tonight, in the simulator or in QEMU, with throwaway probe programs. Numbers marked **estimate** are worked out, not run. Facts marked **from memory** are not checked.

## The path in one look

| # | Milestone | You see | State |
|---|---|---|---|
| 0 | Boot and "Hi" | "Hi" on row 9 | built |
| 1 | Banner | a title line on the screen, and a line on the debug port | built (16 Dec) |
| 2 | Clear the screen, lay out the work area | the BIOS text is gone; a title, a prompt and a cursor | built (16 Dec) |
| 3 | Key probe | the cursor changes colour at each key press and release | built (16 Dec) |
| 4 | Echo | typed letters appear at the cursor | built (16 Dec) |
| 5 | Line editing | Backspace deletes; Enter empties the line and answers "ok" | built (16 Dec) |
| 6 | Shell | `help`, `ver`, `clear`, `halt`, `reboot` | built (16 Dec) |
| 7 | Clock | `time` shows hh:mm:ss from the hardware clock | built (16 Dec) |
| 8 | Memory size and serial port | `mem` shows the RAM size; the banner also goes to COM1 | built (16 Dec) |
| 9 | Arguments | `echo hello` shows `hello` on the panel | built (18 Dec) |
| 10 | Files | `ls` lists the files on the disk; `cat readme` shows one | built (18 Dec) |
| 11 | `calc` | `calc 2+3*4` shows `14` | built (18 Dec) |
| 12 | Beep (was 9) | the PC speaker sounds | later |
| 13 | A terminal that scrolls (was 10) | output moves up the screen | later, needs a decision |
| 14 | A small store in RAM (was 11) | save and recall a line of text | later, needs the kit to grow |
| 15 | Tasks; writing to the disk (was 12) | more than one job at a time | later, needs your decisions |

"Tonight" in milestones 1 to 8 below means 16 Dec. That night's target was milestones 1 to 5. Milestone 6 is the stretch goal. Milestone 4 (with Backspace) was tried as a throwaway prototype tonight. It works in the simulator, and in QEMU with keys sent by `sendkey` (three runs of three: `hello bf` + `x` + Backspace + `19` + Shift-a + Esc left `>` `hello bf19a_` on row 24). So 1 to 5 are realistic. Its core is in appendix 1.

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

Not checked, from memory: the PC speaker ports (milestone 12), the VGA scroll registers (milestone 13), the keyboard controller holding at most about 8 unread keys, and that real hardware needs the serial port set up before use.

## The design every milestone shares

`DESIGN.md` says not to build a normal computer on the tape. A normal OS keeps a cursor variable, a key buffer, a scancode table and a scrolling screen. Each of those is expensive in brainfuck. This plan replaces them:

1. **A fixed screen, no scrolling.** Moving one line of text up one row costs about 3,600 x86 per unit of every character (value × distance, 160 cells). That is about 14 million for one 40-letter line (estimate). So tonight the screen is a form with fixed places: a title row, a reply panel, an input row. Scrolling is milestone 13.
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

## Overnight 17 Dec: arguments, files, calc (milestones 9 to 11)

Written overnight on 17 Dec as the plan for the next builder. Nothing in this part is built. You approved the order: arguments, then a read-only file table on the disk with `ls` and `cat`, then `calc`. An optimiser and a scripting language are left out.

Numbers marked **measured** were measured tonight, in QEMU 8.2.2 or in the simulator, with throwaway programs. Numbers marked **estimate** are worked out, not run. The prototypes' cores are in the second appendix.

### Facts measured tonight

The disk, with a brainfuck probe that reads ports and sends each byte to the debug port (`0xE9`), on an image with three sectors added after the program:

| Fact | Value |
|---|---|
| A disk read from brainfuck through ports `0x1F2`–`0x1F7` | works under QEMU's IDE. Write 1 to `0x1F2` (sectors), the sector number to `0x1F3`, 0 to `0x1F4` and `0x1F5`, `0xE0` to `0x1F6`, `0x20` to `0x1F7` (the read command). Then 256 `,` on port `0x1F0` |
| What each `,` on `0x1F0` gives | the low byte of the next 16-bit word (ISSUES 1.1.2, measured again): 256 useful bytes per sector, at the even offsets |
| Status port `0x1F7` | `0x50` idle; `0xD0` busy, just after the command; `0x58` while data waits; `0x50` again after the 256th word |
| Reading `0x1F0` before the status is `0x58` | gives `0x00`, and the data then arrives late: in one run the first 5 reads were 0 and the whole sector was shifted by 5. So the status must be waited for (ISSUES 1.1.2.1) |
| A two-sector read (2 in `0x1F2`) | the drive is busy again between the sectors: 8 reads gave 0 there. A wait is needed before each sector |
| A new command after only 10 of the 256 words | is ignored: the status stays `0x58` and the old sector's words keep coming. Every sector must be read to its end (ISSUES 1.1.2.2) |
| Sectors past the program (129, 130) | read correctly once the image file is made longer. `tools/build.py` cannot do that today (ISSUES 1.1.2.3) |
| Reading a sector straight into screen cells | works: 3 runs of 3 in QEMU showed a 3-line file on rows 20 to 22 (prototype `dump.py`) |
| Cost of that read | 614,057 x86 for the 256 bytes, with the status checked before every byte (simulator; about 0.3 ms in QEMU). One more poll that finds the drive busy costs 1,460. The six port writes of the command cost 3,414 x86 and 316 bytes |

The simulator's costs were not checked against QEMU's instruction count for these programs (`tools/qemu.py --count` logs every instruction, and each run walks to the screen first, 7 million instructions).

Keys, with a probe that sends each key byte to the debug port:

| Key (QEMU's `sendkey` name) | Bytes |
|---|---|
| keypad `+` (`kp_add`) | `4E` / `CE` |
| keypad `-` (`kp_subtract`) | `4A` / `CA` |
| keypad `*` (`kp_multiply`) | `37` / `B7` |
| keypad `/` (`kp_divide`) | `E0 35` / `E0 B5`: the shell drops it, as every `0xE0` key |
| `-` (`minus`) | `0C` / `8C` |
| `=` (`equal`) | `0D` / `8D` |
| `/` (`slash`) | `35` / `B5` |
| Shift and `8` (`shift-8`) | `2A 09 89 AA`: Shift is a key of its own, and the shell has no Shift |

The OS as it stands (measured on `os/cranium.py` at 431b39e):

| Thing | Bytes |
|---|---|
| Whole program | 23,843 |
| Boot code (run once; `BOOT_BYTES`) | 11,925 |
| The rest, which `tests/test_cranium.py` keeps under 16,384 | 11,918. So **4,466 bytes are free** |
| The key loop inside it (`wait_key`, `to_cursor`, `key`, `advance`, `to_home`) | about 2,300 |
| Adding the four words `echo`, `ls`, `cat`, `calc` to the table, doing nothing | 722 (372 in the tree, 350 for the longer `help` line) |

### How hard is a disk read, and what "files" will be

A disk read is not hard. It is six port writes, one wait and 256 `,`. The hard part of files in brainfuck is not the disk. It is getting each byte to the cell that needs it (`DESIGN.md` rule 4), and the disk port does that for free: `,` puts the byte under the head, wherever the head is. So the plan reads the disk **straight into the picture**, as the keyboard is read.

The alternatives, and why they lose:

| Way | Verdict |
|---|---|
| File text as code in the program (like the replies) | A reply costs about 25 bytes of program per character (measured: 1,308 bytes for 4 replies). A 240-character file would be about 6,000 bytes; 4,466 are free. And text compiled into the OS is not a file |
| File bytes in the 64 KiB the boot sector loads, after the program | They would sit at `0x17E00` and below, 650,000 cells from the screen. Carrying one character there costs its value × the distance: about 1.4 billion x86, 0.7 s (estimate, 100 × 22 × 650,000). The gap below the screen ignores writes, so a counter cannot cross it at all |
| File bytes placed after the screen (near home) at boot | They can only get there by code (25 bytes of program each) or by a disk read. If the disk is read anyway, reading it at `cat` time into the cells that show it moves nothing |
| File names as a switch in the OS (the command tree, continued after `cat `) | Works with what exists, and is smaller for 2 or 3 files. But each name costs program bytes (about 150 to 250, estimate), and the table would be code, not data on the disk. Kept as the fallback if the lookup below does not fit |
| **A table and files in disk sectors, read through the ports** | Chosen. Files cost no program bytes. The table is data: adding a file changes the disk, not the OS |

What it costs to be honest about it: the name typed after `cat` must be compared with names read from the disk. That is the one expensive part (1,451 bytes in the prototype). Everything else is small.

**The disk, as the build writes it** (each sector holds 256 useful bytes, at the even offsets; the odd bytes are 0):

| Sector | Contents |
|---|---|
| 0 | boot sector |
| 1–128 | the program (as now) |
| 129 | the file table: 16 entries of 16 bytes. Name (8 bytes), start sector (1), length in sectors (1; always 1 for now), 6 zero bytes. An unused entry is all zero |
| 130–253 | files, one sector each |
| 254 | reserved for the `help` text (see the budget below) |
| 255 | the listing: a file the build makes from the table, which `ls` shows |

- **A name** is 1 to 7 of the characters the keyboard types (lower-case letters and digits). In the table it is stored as the input row shows it when typed: the name, then `0x5F` (the cursor), then `0x60` up to 8 bytes. So "the typed name equals the entry" is 8 equal cells, and `cat read` cannot match `readme`.
- **A file sector** is 16 zero bytes, then 240 characters: three lines of 80, each padded with zeros (a zero shows as a blank). The 16 zero bytes land on row 19, columns 64 to 79, so that the read ends exactly on the panel's end mark after 256 bytes, with no counter. The build refuses a file with more than 3 lines or a line over 80 characters.
- **The listing** has the same shape. `ls` is "show sector 255". The OS does not walk the table to list it; the build does. (Decision 4.)

### The 16 KB limit comes first

`tests/test_cranium.py` keeps the program without its boot code under 16,384 bytes. 4,466 are free. The three milestones need about 5,800 (estimate, from the prototypes' measured sizes):

| Part | Bytes | How known |
|---|---|---|
| The four words in the table and in `help` | 722 | measured |
| Three "space, then an argument" cases in the tree | 270 | estimate |
| `echo`: the walk that moves the text up | 760 | estimate (2 × 334 cells of travel inside the loop) |
| Disk: clearing and restoring the cells it borrows | 176 | measured (prototype) |
| Disk: the command | 316 | measured (prototype) |
| Disk: the wait, and the loop that runs it once or twice | 160 | estimate |
| Disk: the name lookup | 1,275 | measured (prototype) |
| Disk: showing the sector on the panel | 300 | estimate (the walk itself measured: 150 with a status check per byte) |
| `calc`: reading the expression, working it out, showing the number | 1,524 | measured (prototype), plus 100 for blank leading zeros (estimate) |
| `calc`: five more keys in the key loop | 125 | estimate |
| Flags and the action switch | 100 | estimate |
| **Total** | **about 5,800** | |

So room has to be made first. Two changes to the existing code, both tried tonight on a copy of `os/cranium.py`. Checked there: the program's own inputs run to the halt with no failed check, and rows 22 and 24 end the same. Not checked: the whole screen, the other tests, QEMU.

| Change | Bytes | x86 |
|---|---|---|
| **A top mark.** Row 19 column 63's colour cell is set to 0 at boot (that one cell can then show nothing). `wipe_panel` goes to row 24 and finds the panel by a scan left along the colour cells to that mark, where it went 647 cells in a straight run | 472 fewer (measured, with the mark at column 79) | at most 7,500 more per Enter (measured: 52,311 more over the whole run of the program's own inputs, 7 Enters; that includes setting the mark at boot) |
| **The column shift as a loop.** `command()` takes `0x5F` off four columns before the tree and adds it back after: 760 bytes of `-` and `+`. One loop of 19 passes of 5, counted on column 1's zero, does all four columns | 674 fewer (measured) | 10,600 more per Enter (measured: 74,064 over 7 Enters) |

Both are dearer to run and are done for their bytes; the limit is on bytes. After them 5,612 bytes are free, against about 5,800 needed. That is too close to promise. So there is a reserve, in this order, each used only when the test would otherwise fail:

1. Tune the lookup's layout (the station nearer the name: about 150 fewer, estimate).
2. **`help` shows sector 254** instead of writing its line from code: about 1,030 fewer (680 measured for today's line, plus the 350 the four new words add). `help` then needs the disk, and its line appears on row 20.
3. Names of 5 characters (6 compared cells): about 300 fewer (estimate).

The builder measures the free bytes after every step and does not change the limit in the test. Whether the limit should stay as it is is yours to say (decision 1): its reason was the cost of every key byte, and since ISSUES 1.2.1.1.1 a key byte scans only the key loop, about 2,300 bytes.

Everything in milestones 9 to 11 except five new keys sits outside the key loop. A letter's cost changes only by those keys: about 1,250 x86 more per key byte (estimate, 10 per byte). Enter gets dearer by about 10 x86 for each byte added outside the key loop: about 56,000 more for an empty line when all three are built (estimate; 202,369 today).

### How a line with an argument is run (shared by 9, 10 and 11)

A command's word has a fixed length, so its argument starts at a fixed column: column 7 for `echo ` and `calc `, column 6 for `cat `. "Splitting the line" is therefore one more case in the tree: after the word's last letter, a space. No text is moved.

The order inside `command()` becomes:

1. Shift the columns down, run the tree, shift them back (the back shift moves up from the end of `command()`). A case of the tree only sets numbers; it does no work, because inside the tree four columns hold shifted values and used-up cells.
2. **The action switch**, at row 24, on the action number: `ls`, `cat`, `calc`. All letters are back as typed. The word's own cells (columns 2 to 5 or 6) hold nothing worth keeping, and are the work cells.
3. The reply's number is drained to the panel and the reply switch writes the reply, as now.
4. **After the reply:** the file is shown if a read is waiting (the head passes row 23 on its way back), and `echo` copies its text. They come after the reply switch because both write on cells that switch uses.
5. `wipe_line`, as now. So every borrowed cell must be back in order by then: characters from column 2 to the cursor not zero, their colours not zero, the colour after the cursor's zero.

New cells. None are at home; home stays as it is.

| Cell | At rest | Use |
|---|---|---|
| row 19 column 63, colour | 0, set at boot | the top mark: scans left along the colours stop here |
| row 24 column 0, colour (the `>`'s) | 7 | 7 + the action number while a line runs (`ls` 1, `cat` 2, `calc` 3); the action switch counts it down and it is set back to 7 |
| row 24 column 1, character (the stop mark) | 0 | also the counter of the shift loop, and the action switch's flag. It holds 1 inside an action: a scan that ends on it cannot be used there |
| row 24 column 2, colour | 7 | 8 while an `echo` waits for the reply to be done |
| row 23 column 1, character | 0 | 1 while a file waits to be shown (set by the reply switch's case) |

Rules for the new words (decision 3):

- A command that takes an argument needs exactly one space after its word. The word alone (`echo`, `cat`, `calc`, no space) answers `?`.
- The word and a space with nothing after it: `echo ` empties the panel; `cat ` answers `?` (no file has an empty name); `calc ` shows `0`.
- A command that takes none still refuses anything after its word: `help ` and `reboot now` answer `?`, as the tests check today.
- A second space is part of the argument.

## Milestone 9: arguments (`echo`)

**You see:** `echo hello world` and Enter: row 22 shows `hello world`. `echo ` alone empties the panel. Everything else is as before.

**Hardware:** none new.

**Cost model and design:**
- First the two room-making changes above, each compared with `tools/compare` against the commit before it on the fixed key scripts (`specs/os_cases.py`), as the earlier changes were. Expect "Dearer": they are applied for bytes, and the report must say so.
- Then the argument cases in the tree. `commands` gains a mark for "takes an argument". For such a word the case for the cursor is left out and a case for the space (`0x20`, less the column's offset if it is shifted) is added. It sets the action number, or for `echo` the flag in column 2's colour, and takes the reply's number to 0.
- `echo`, after the reply switch: find the cursor (`to_cursor`), set its colour cell to 0, come back, and walk right along the colour cells from column 7. The walk stops on the cursor's colour, so the `_` is not copied. Each pass drains the character to the cell 334 to its left (row 22, 7 columns to the left: the text starts at column 0) and sets the drained cell to 1, so that `wipe_line` does not stop early. Then the cursor's colour is 7 again.
- The walk is `p.walk(2, lands_at=cur + 1)` with `p.drain(at - 1, at - 335)` in it. Nothing new is needed from the kit.

**Cells:** the table above. The text goes from row 24 column 7 + j to row 22 column j.

**Tests:** simulator: `echo hello world 42`; `echo ` with nothing; `echo` alone, `echox`, `help `, `reboot now` (all `?`); a full line (70 characters of argument: the text passes the reply switch's cells on row 22, which is why `echo` runs after it); a second command after `echo`; the whole screen and home compared, as every test does. QEMU: `e,c,h,o,spc,h,i,ret,esc` by `sendkey`, row 22 reads `hi`.

**Cost (estimate):** about 7,400 x86 per unit of each character (56 + 22 × 334): 740,000 for a letter, 14 million for `hello world 42` (7 ms in QEMU), 52 million for a full line. About 1,000 bytes with its word.

**Done when:** the tests pass in both, and the 16 KB test passes without change.

**Risks:**
- The offset of a shifted column. The space after `cat` is in column 5 and after `echo` and `calc` in column 6, both shifted. The case value must be `0x20 - 0x5F`, which the switch reaches by counting down a long way: about 83 bytes for each such case (estimate).
- Tests that hold exact costs (an idle poll, a letter, Enter) will change with the room-making changes. They are to be measured again and changed with a note, not loosened.

## Milestone 10: files (`ls`, `cat`)

**You see:** `ls` shows the names of the files on the panel. `cat readme` shows the file's three lines on rows 20 to 22. `cat nosuch` answers `?`.

**Hardware (measured, see the table above):** the IDE disk's ports. The command goes to `0x1F2`–`0x1F7`; the status is read from `0x1F7`; the data comes from `0x1F0`.

**Cost model and design:**
- **The station is borrowed, not built.** A station for `0x1F0` needs `0xF0` and `0x01` in the two cells after the data cell. On screen cells both would show, so no station stands anywhere. At row 24 the cells of the word are free once the tree has run: data is column 2's character, the port's low byte column 2's colour, the high byte column 3's character. They are cleared, used and put back.
- **One block reads the disk, once or twice.** `ls` sets a sector cell to 255. `cat` sets it to 129 and sets a "look the name up" flag. The block is a loop on the sector cell: send the command for that sector; wait until the status is exactly `0x58` (the keyboard wait's shape); then, if the flag is set, run the lookup, which reads all 256 bytes and leaves the file's sector in the sector cell, or 0. So the loop runs once for `ls`, twice for a file that exists, and once for one that does not. When a read is left waiting, the reply's number becomes the "file" number.
- **The lookup** (prototype `lookup2.py`, in the simulator: 10 names tried, all right, the typed name and its colours left as they were). 16 passes, one per entry. For each of the 8 name cells: `,` reads the entry's byte into the data cell `x`; `x` is drained into the name cell (subtracting) and into a spare cell `T`; the name cell is drained into `x` and `T`. Now `x` holds typed − entry, `T` holds the typed character again, and the name cell is 0. If `x` is not zero the entry is a miss. `T` is drained back into the name cell. After the 8 cells, `,` reads the start sector: it is added to the sector cell unless the entry was a miss. Seven more `,` finish the entry. 16 × 16 = 256, so the sector is read to its end with no counter of its own.
- **Showing the sector.** The reply switch's "file" case only sets a mark on row 23 column 1 (the switch's own two cells lie on row 22, where the file's text goes, so the read cannot be inside the case). After the switch, if the mark is set: go to row 22 column 79's colour, scan left to the top mark, step to row 19 column 64, and walk right. Each pass makes its own station (the colour cell becomes `0xF0`, the next character 1), reads with `,` into the character cell, and puts the two cells back (7 and 0). The walk stops on row 23 column 0's colour, after exactly 256 reads: 16 on row 19, 240 on the panel.
- The wait happens once, at row 24, before anything is read. The prototype's walk checked the status before every byte instead (150 bytes, 2,400 x86 per byte); that shape is the one to use when files grow past one sector, because the drive is busy again between sectors.
- `tools/build.py`: a program may name what follows the 64 KiB on the disk (for example a module-level `DISK_TAIL` of bytes, as `SIM_INPUTS` is named today), and the build appends it after nasm has run. `boot/boot.asm` is not changed. `os/cranium.py` gets the files (a dict of name to text) and a function that lays out sectors 129 to 255.

**Cells** (row 24, while the disk block runs; all put back to non-zero before `wipe_line`):

| Cell | Use |
|---|---|
| column 2 character, colour; column 3 character | the station: data `x`, port low, port high |
| column 3 colour | `T`, the spare cell of the lookup |
| column 4 character | miss |
| column 4 colour | entries to go |
| column 5 character | the sector cell |
| column 5 colour | the lookup flag |
| columns 6 to 13, characters | the typed name (kept); their colours are not touched |
| row 19 columns 64 to 79 | where a sector's first 16 bytes land (zeros) |
| row 23 column 1, character | the "show the file" mark |

**Tests:** simulator: the two queues are fed in step, `0x58` on port `0x1F7` for each read (with `0xD0` bytes before it to act out a busy drive) and the sector's 256 useful bytes on port `0x1F0`; a helper builds them from the same files the image gets. Checked: the panel's text; the whole screen and home; the port writes, which name the sector asked for (`[0x1F3, 131]`: the simulator records every `.`). Cases: `ls`; each file; a name that is a prefix of a file's; a file's name with a letter more; 7 letters; `cat ` with nothing after it and `cat` with no space (both `?`); `cat` twice in a row; `time` and `help` after `cat`. QEMU: `cat readme` and `ls` by `sendkey` on an image with files, three runs each (the busy time is real time there); `cat nosuch`.

**Cost:** the lookup 11.7 million x86 (measured in the prototype; 6 ms in QEMU). The command 3,414 (measured). Showing a sector about 130,000 without the per-byte status check (estimate; 614,057 measured with it). About 2,700 bytes with its two words (see the budget table).

**Done when:** the tests pass in both, three QEMU runs in a row, and the 16 KB test passes without change.

**Risks:**
- **A machine with no disk at these ports hangs.** The wait polls until it reads `0x58`, and Esc is not looked at meanwhile (ISSUES 1.1.2.5; the keyboard has the same kind of risk, ISSUES 19). QEMU started as `tools/qemu.py` starts it is fine.
- The status values and "a read with no data gives 0" are QEMU's, measured once.
- The simulator has no disk: it cannot know that the bytes it is fed belong to the sector asked for (ISSUES 1.1.2.4). Only the QEMU test proves a whole `cat`.
- **No whole `cat` has run anywhere yet.** In QEMU: the command, and one sector read into the picture with the status checked before every byte. In the simulator only: the lookup. Never run: the wait once at row 24 followed by 256 reads with no further check, two commands in a row with the lookup between them, and the read on the panel without its per-byte check.
- Code relative to the walk's cell is not checked by the simulator (ISSUES 3.3.3): compare every cell of rows 19 to 24.
- The lookup is 11.7 million x86 because every byte is drained three times over 8 to 22 cells. It is not noticeable, and it is the largest single piece of new code. The cheaper shape (a test that keeps the cell, 1,067 bytes and 3.2 million x86 in prototype `lookup.py`) needs the name's colour cells at 0, and they cannot be put back afterwards without knowing where the cursor is.

**Left out:** files longer than one sector; writing; `ls` made by the OS from the table; capitals and punctuation in names; a file's length in bytes.

## Milestone 11: `calc`

**You see:** `calc 2+3*4` and Enter: row 23 shows `14` at columns 45 to 47. `calc 2+a` answers `?`.

**Hardware:** the keyboard. Five more keys type characters: keypad `+`, `-`, `*`, and the main `-` and `=` keys (`=` types `+`: it is the same key, and there is no Shift). `x` also means "times" inside `calc`, for keyboards without a keypad: `2x3` is `6`. (Decision 6. The prototype had no case for `x`; it is one more case, like `*`'s.)

**Cost model and design** (prototype `calc.py`, in the simulator: 13 expressions, all right, the row left in order):
- **The expression is pulled through one cell; the machine does not move.** The window is row 24 column 7, the argument's first cell. Each step runs one `switch` on the window (digits, `+`, `-`, `*`, the cursor, anything else), then moves every character from column 8 to the cursor one column left, with a walk along the colour cells. The line gets one shorter each step, and stays a correct line: the old cursor cell becomes an empty one (`0x60`, colour 0). When the window holds the cursor, the expression is done. This costs moves (about 5,000 x86 per character per step), and needs no code per column.
- **The machine is the word's cells**, columns 2 to 6, right beside the window: 12 cells with column 1's character and column 7's colour.
- **Precedence without a stack:** three numbers. `num` is the number being typed, `term` the product so far, `acc` the sum so far. A digit `d`: `num = num × 10 + d`. `*`: `term = term × num`, `num = 0`. `+`, `-` and the end: the same, then `acc = acc + term`, and `term` starts again at 1. After a `-` it starts at 255 instead: cells wrap at 256, so multiplying by 255 subtracts. The switch's cases only set flags and the digit; the work is written once, after the switch.
- **The answer** is drained to row 23 (about 60 cells; the panel is 330 cells away and would cost about 550 bytes more) and counted down into three digit cells there, as the clock's digits are, with 10 in place of 16. Leading zeros are left blank. Like the clock, it stays until the next `calc`.

**Numbers:** 0 to 255, and everything wraps at 256: `100+100+100` is `44`, `3-5` is `254`. No parentheses, no division, no spaces, no sign before a number. (Decision 5.)

**Cells** (row 24; all put back before `wipe_line`):

| Cell | Use |
|---|---|
| column 1 character | "ended well" |
| column 2: character, colour | `acc`, the product being built |
| column 3: character, colour | a spare for copies, `num` |
| column 4: character, colour | `term`, "a `-` was read" |
| column 5: character, colour | "add the term", "an operator was read" |
| column 6: character, colour | the digit read, "go on" (the loop's cell) |
| column 7: character, colour | the window, the switch's flag |
| row 23 columns 45 to 47 | the answer; columns 48 to 51: the two countdowns and the number, black on black. Their colour cells start as `0x07` and are set to 0 at boot, as the clock's are (`test()` needs the two cells after a countdown at 0). The prototype ran on zero RAM and did not try this |

**Tests:** simulator: the 13 expressions of the prototype (`2+3*4`, `7`, an empty one (`calc `, which shows `0`), `10*10+5`, `255`, `9-4`, `2*3*4+5*6-1`, `100+100+100`, `3-5`, `12*12`, `2+x`, `200-45*3`, `15*17`; with `x` as "times" the error case becomes `2+a`, and `2x3` is added), each with the whole screen and home compared; a 60-character expression; `calc` then `time` then `calc`. The key bytes come from `scancodes()`, which learns the five keys. QEMU: `c,a,l,c,spc,2,kp_add,3,kp_multiply,4,ret,esc`.

**Cost (measured in the prototype, simulator):** `2+3*4` 199,187 x86; `12*12` 619,971; `200-45*3` 3,038,963 (the dearest tried: a product started at 255 runs its loop 255 times). 1,524 bytes without the keys, the word and blank leading zeros; about 2,050 with them (estimate).

**Done when:** the tests pass in both and the 16 KB test passes without change, with the reserve if needed.

**Risks:**
- This is the milestone the limit is most likely to stop. If it does not fit after reserve 2, it waits for decision 1.
- Five more cases in the key loop make every key byte about 1,250 x86 dearer (estimate), `calc` or not.
- A `-` right after `*` gives a wrong answer, not `?` (`2*-3` is `253`). *(18 Dec: now `?`, as is any operator with no number after it; only the first number may be left out, and is then 0. ISSUES 27.)*

## Kit and tool additions for 9 to 11

The prototypes used only what the kit has, plus one reach into its insides.

| Addition | Needed by | Note |
|---|---|---|
| `tools/build.py`: bytes after the 64 KiB program (`DISK_TAIL`) | 10 | ISSUES 1.1.2.3 |
| `tests`: a helper that makes the two disk queues for a list of sector reads | 10 | beside `key_inputs` in `os/cranium.py` |
| `scancodes()` and `qemu_keys()`: the five new keys | 11 | `kp_add`, `kp_subtract`, `kp_multiply`, `minus`, `equal` |
| `Program.if_nonzero(cell, then)`: run `then` if the cell is not 0 and keep its value, with the cells on both sides at 0 (`[` then `>]<[<]`, 7 bytes) | 11, for blank leading zeros | cheaper than `test()`, which needs the two cells to the right and has an else branch. Not needed if leading zeros are shown |
| nothing for moving loops | | `walk` and `scan` were enough for all three prototypes |

## Decisions for the user (17 Dec)

They mirror `OPEN-QUESTIONS.md`, "Overnight 17 Dec: arguments, files, calc". Each has a default, so the builder does not wait.

1. **The 16 KB limit.** Default: it stays, and room is made (the two changes, then the reserve). Its reason has gone since the key loop was split off; a limit on the key loop would let the rest grow.
2. **`help` from the disk** if the bytes run out. Default: yes, as reserve 2, only when needed.
3. **Argument rules:** one space; `echo`, `cat` or `calc` with no space answers `?`; `echo ` empties the panel, `cat ` answers `?`, `calc ` shows `0`; `help ` still answers `?`.
4. **`ls` shows a listing the build wrote**, not one the OS makes from the table. Default: the build's.
5. **`calc`'s numbers:** 0 to 255, wrapping, no division or parentheses. Default: as said.
6. **`calc`'s keys:** keypad `+ - *`, the main `-`, `=` for `+`, `x` for times. Default: as said.
7. **Where things show:** `echo` on row 22; a file on rows 20 to 22; `calc`'s answer on row 23, columns 45 to 47, where it stays like the clock.
8. **One file is one sector:** 3 lines of 80. Default: yes for now.
9. **A missing disk hangs `ls` and `cat`.** Default: accepted, as for the keyboard.
10. **The milestones were renumbered:** beep, scrolling, the store in RAM and tasks are now 12 to 15.

## Milestone 12: beep (was 9)

**You see (hear):** `beep` sounds the speaker for a moment.

**Hardware (from memory, not checked):** port `0x43` gets `0xB6`; port `0x42` gets the tone divisor, low byte then high byte; port `0x61` bits 0 and 1 switch the speaker on. There is no timer, so the length of the beep is a counted loop.

**Tests:** simulator: the port writes, in order. QEMU has no sound without a display, so this cannot be proved automatically. First step: a probe.

## Milestones 13 to 15: later, and they need you (were 10 to 12)

- **13, scrolling.** Moving text is the wrong tool (see "A fixed screen"). Two candidates. (a) Page mode: when the panel is full, wipe it and start at the top. Cheap and plain. (b) Hardware scrolling: the VGA card can be told which memory address is the top of the screen (ports `0x3D4/0x3D5`, registers `0x0C/0x0D`, from memory, not checked). Scrolling is then two port writes, but home and the input row must move with the window, and `tools/qemu.py` must learn where the window is.
- **14, a store in RAM.** A row of fixed-size slots that the head walks along. This is the first real data structure. It needs the kit to express loops that move the head (ISSUES 3.3), with its checks, not `raw`.
- **15, tasks and disk writes.** Reading the disk is milestone 10 now (you accepted one useful byte per two disk bytes, ISSUES 1.1.2). Writing through `.` is untested. Tasks cannot be pre-empted (no interrupts); they would be blocks in the main loop that each do one small step, and every block is scanned on every pass, so this is tied to ISSUES 1.2.1.

## Decisions that are yours (16 Dec)

Tonight's milestones do not wait for any of these.

1. **A fixed-form screen instead of a scrolling terminal.** I chose it because of the cost of moving text. Is that the OS you want to see? (Milestone 13 has the alternatives.)
2. **Commands known by their first one or two letters.** Fine for now, or should whole words be checked?
3. **The idle keyboard status is hard-coded as `0x1C`.** Measured in QEMU only. Another machine may differ. A test of bit 0 alone would cost about ten times more per poll (estimate).
4. **May the builder add to the kit overnight?** Wanted: `goto(cell)`; a loop that walks (ISSUES 3.3); `scan` recording its landing properly inside a loop; a `switch` whose cases may write the switched cell. The plan works without them, using `raw()` and the workarounds listed in milestone 4.
5. **May `DESIGN.md` gain a section on the screen map and home?** Not the "Decided" list; a new section. `DESIGN.md` also says working cells "can live" after the screen; it should say they start as `0x20`/`0x07`, not zero.
6. **`tools/build.py` builds `os/hi.py` by default,** and a running viewer has `build/disk.img` open. Should the default become the new OS, and when?
7. **Bracket scanning (ISSUES 1.2.1).** With this plan a 14 KB main loop costs about 140,000 x86 per key, about 70 microseconds in QEMU. That is not untenable. It is still 75% of what the prototype executes while typing (measured). Your threshold is still yours to set.
8. **Disk half-bytes (ISSUES 1.1.2)** before the disk is read (then milestone 12, now 10).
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

## Appendix 1: the 16 Dec prototype's core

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

## Appendix 2: the 17 Dec prototypes' cores

Throwaway code, not in the repo. Each ran as shown: the disk read in QEMU, the other two in the simulator on cells laid out like row 24. `screen` and `colour` are `os/cranium.py`'s frames.

The command for one sector, on three cells `x`, `x + 1`, `x + 2` that hold 0 (316 bytes for sector 130):

```python
lo, hi = x + 1, x + 2
p.set(hi, 1)
def wr(reg, v):
    p.set(lo, reg & 0xFF); p.set(x, v); p.out(Station(x, reg))
wr(0x1F4, 0); wr(0x1F5, 0); wr(0x1F2, 1); wr(0x1F6, 0xE0); wr(0x1F3, lba); wr(0x1F7, 0x20)
p.set(x, 0); p.set(lo, 0); p.set(hi, 0)
```

A sector into the picture, with the status checked before every byte. The top mark is row 19 column 63's colour; the end mark row 23 column 0's:

```python
p.goto(colour[23, 0] - 2)
p.scan(-2, lands_at=colour[19, 63])
p.goto(colour[19, 64])
with p.walk(2, lands_at=colour[23, 0], writes=[(screen[19, 64].addr, screen[23, 0].addr)]) as at:
    X = at - 1                                   # the character cell that gets the byte
    p.assume(at, 7); p.assume(at + 1, 0); p.assume(X, 0)
    p.set(at, 0xF7); p.set(at + 1, 1)            # a station for the status port
    p.add(X, 1)
    with p.loop(X):                              # until the status is exactly 0x58
        p.inp(Station(X, 0x1F7)); p.add(X, -0x58)
    p.set(at, 0xF0)                              # now for the data port
    p.inp(Station(X, 0x1F0))
    p.set(at, 7); p.set(at + 1, 0)
```

The lookup. `x` is the station's data cell (the port cells hold `0xF0`, 1), `T`, `miss`, `cnt` and `sec` are cells beside it, `A` the 8 cells of the typed name:

```python
p.set(cnt, 16)
with p.loop(cnt):
    p.add(cnt, -1)
    for a in A:
        p.inp(disk)
        p.drain(x, [(a, -1), (T, 1)])
        p.drain(a, [x, T])                       # x = typed - entry, T = typed, a = 0
        with p.when(x):
            p.add(miss, 1)
        p.drain(T, a)
    p.inp(disk)                                  # the start sector
    with p.when(miss):
        p.clear(x)
    p.drain(x, sec)
    for _ in range(7):
        p.inp(disk)
```

`calc`: one step, and the move of the line. `W` is the window, `flag` its colour cell, `go` the loop's cell; a digit's case is `p.add(dig, d); p.add(go, 1)`, an operator's sets `go`, `f_op` and perhaps `f_add` and `f_sub`, the cursor's sets `f_op`, `f_add` and "ended well":

```python
p.switch(W, flag, cases)
with p.when(f_op):                               # term = term * num; num = 0
    with p.loop(term):
        p.add(term, -1)
        p.drain(num, [tmp, r])
        p.drain(tmp, num)
    p.clear(num)
    p.drain(r, term)
with p.when(f_add):
    p.drain(term, acc)
    p.add(term, 1)
with p.when(f_sub):
    p.add(term, -2)                              # 255: the next product is subtracted
p.drain(num, [(tmp, 10)])
p.drain(tmp, num)
p.drain(dig, num)

Z = Cell("after", 0)                             # the colour cell after the cursor's
p.goto(colour[24, 8])
with p.walk(2, lands_at=Z) as at:
    p.drain(at - 1, at - 3)                      # each character one column left
p.assume(Z - 3, 0); p.set(Z - 3, 0x60)           # the old cursor cell is an empty one
p.assume(Z - 2, 7); p.set(Z - 2, 0)
p.goto(Z - 4)
p.scan(-2, lands_at=flag)                        # back along the colours to the window's (0)
```
