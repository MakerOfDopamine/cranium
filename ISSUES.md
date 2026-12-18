# 1: No CPU runs brainfuck natively, so something in x86 has to execute it [Progress]

The BIOS only loads and jumps to x86 machine code, so "native brainfuck" needs an x86 brainfuck interpreter.
Decided: the interpreter is the only acceptable x86, and it goes in the boot sector. The boot sector has 510 usable bytes; the interpreter is about 60–100 bytes and the BIOS disk load about 20 more, so it fits.
Built: `boot/boot.asm`. Loader and interpreter take 230 of the 510 bytes. Still open below: 1.1.2, 1.1.3 and 1.2.1.

## 1.1: Plain brainfuck has no way to reach hardware [Resolved]

x86 has no "write to screen" instruction. Hardware is reached through memory-mapped I/O (e.g. VGA text at `0xB8000`) and port I/O (`in`/`out`: keyboard `0x60`, IDE `0x1F0–0x1F7`, serial `0x3F8`).
Decided: the tape is physical memory, which handles memory-mapped I/O. `.`/`,` become raw port out/in, with the port number in the two cells to the right of the head.

### 1.1.1: Port-level keyboard reads conflict with the BIOS keyboard interrupt [Resolved]

If interrupts stay on, the BIOS IRQ1 handler consumes bytes from port `0x60` before brainfuck can read them. Decided: the boot sector runs `cli` after loading the program, and brainfuck polls the hardware. No timer interrupts, so no preemptive multitasking.

### 1.1.2: Reading the disk through `,` gets only every other byte [Progress]

`,` reads 8 bits, but the IDE disk's data port (`0x1F0`) hands out 16 bits at a time. Measured in QEMU with a brainfuck probe (read sector 0, send the bytes to the debug port): each `,` returns the low byte of the next 16-bit word and the high byte is lost. Sector 0 starts `EA 05 7C 00 00 31 C0 8E`; the probe read `EA 7C 00 C0`.
So brainfuck can load from disk as `DESIGN.md` plans, but only data stored one useful byte per two disk bytes. Writing through `.` is untested and probably has the mirror problem. Other choices: a device with a byte-wide data port (floppy controller, serial port), or a word-wide `,`/`.` in the interpreter. Not needed until Cranium loads something from disk.

Decided (17 Dec, the user): data stored one useful byte per two disk bytes is acceptable. `ROADMAP.md` milestone 10 plans the file table and `ls`/`cat` on that. Measured again in QEMU (17 Dec, throwaway probes): a read of one sector from brainfuck works, for sector 0 and for sectors past the program; sector 0 again read `EA 7C 00 C0`. Not built yet. Writing is still untested.
Built (18 Dec, milestone 10): `ls` and `cat` read sectors 254, 255 and 129 on, stored one useful byte per word, in QEMU (`tests/test_cranium.py`, `Files`; 20 runs of 20 of `cat readme` in a batch). Writing is still untested.

#### 1.1.2.1: Disk data must be waited for: read too early, port `0x1F0` gives `0x00` and the sector arrives shifted [Resolved]

Measured in QEMU (17 Dec): the status port `0x1F7` reads `0x50` idle, `0xD0` (busy) for a while after the read command `0x20`, `0x58` while data waits, and `0x50` after the 256th word. Reading `0x1F0` while the status is not `0x58` gives `0x00` and takes nothing: in one run the first 5 reads gave 0 and the sector's bytes followed, 5 places late. In a two-sector read the drive is busy again between the sectors (8 reads gave 0 there). How long it is busy is real time in QEMU, so a program without the wait can pass by luck. Planned (`ROADMAP.md` milestone 10): poll until the status is exactly `0x58` before a sector's first byte. The values are QEMU's only.
Done (18 Dec): `disk_pass()` in `os/cranium.py` polls port `0x1F7` until it reads exactly `0x58` after each read command, at row 24, before any byte is read (1,460 x86 per poll that finds the drive busy, simulator). The table's bytes are then read at once by the lookup, and a file's bytes later, after the reply switch, with no further check. The values are still QEMU's only (1.1.2.5).

#### 1.1.2.2: A new disk command is ignored until all 256 words of the sector are read [Resolved]

Measured in QEMU (17 Dec): after 10 of the 256 reads, a read command for another sector changed nothing: the status stayed `0x58` and the old sector's words kept coming. So a file cannot be left half read; milestone 10 lays sectors out so that every read takes exactly 256 bytes.
Built that way (18 Dec): the lookup reads 16 entries of 16 bytes, and the walk into the panel reads 16 bytes on row 19 and 240 on rows 20 to 22. `cat` twice in a row and `cat` after a name that is not a file work in QEMU and in the simulator.

#### 1.1.2.3: `tools/build.py` cannot put anything on the disk after the 64 KiB program [Resolved]

`boot/boot.asm` fixes the image at 129 sectors (the boot sector and the program, padded). Files need sectors after them. Planned: a program names the bytes that follow (`DISK_TAIL`, as it names `SIM_INPUTS`) and `tools/build.py` appends them after nasm has run; the boot sector does not change. The probes did this by hand.
Done (18 Dec): a kit program may set `DISK_TAIL` (bytes, whole sectors); `tools/build.py` appends it to the image after nasm has run, and `build_image(..., tail=...)` takes it directly. Without it the image is as before: `os/hi.py` and both examples build to the same bytes (checked by sha1), and the default build is unchanged. `tests/test_programs.py` checks the layout.

#### 1.1.2.4: The simulator has no disk: it cannot tell whether the bytes fed belong to the sector asked for [Open]

Its `,` has one queue of bytes per port. A test feeds port `0x1F7` (status) and port `0x1F0` (data) in step and can check the port writes that name the sector, but a program that asked for the wrong sector at the wrong time would still read the bytes the test fed. Only a QEMU run proves a whole read. An empty queue reads `0xFF` for ever, so a status wait with nothing fed runs to the instruction limit.

#### 1.1.2.5: With no disk at ports `0x1F0`–`0x1F7` the planned wait would never end [Open]

The wait of milestone 10 polls until the status is exactly `0x58`. A machine with no IDE disk there (or one that shows other status values) would hang in `ls` and `cat`, and Esc is not looked at meanwhile. The same kind of risk as the keyboard's (19). Not built yet; accepted as the default in `OPEN-QUESTIONS.md` 47.
Built as planned (18 Dec): the wait in `disk_pass()` polls for exactly `0x58`; with no disk, `ls` and `cat` hang.
Measured (18 Dec, simulator, the overnight test pass): the same holds for a drive that reports an error. With the error bit set (`0x51`, `0x21`, `0x01`) for ever, `cat readme` runs to the instruction limit; such values fed before `0x58`, and 2,000 busy polls, change nothing (`tests/test_cranium.py`, `Files.test_a_slow_drive_and_other_status_values`). Not changed: a way out (Esc, or giving up after an error) costs bytes in the wait, and 233 are free.

### 1.1.3: `.` and `,` read the port number wrongly at a 64 KiB boundary [Open]

Low priority. The boot sector reads the port number as one 16-bit word at head+1. If the head is at offset `0xFFFE` or `0xFFFF` of a 64 KiB block, that word wraps inside the block instead of continuing into the next. Fixing it costs boot-sector bytes and a little speed on every `.`/`,`. For now the kit refuses to place a port station there (`Program.station`).

## 1.2: "Memory as tape" needs a concrete definition [Resolved]

Decided: the program is stored on the tape; real mode (16-bit); 8-bit wrapping cells; tape = the 1 MB real-mode address space. The program loads at `0x7E00`, right after the boot sector, and the head starts just past the program's end. See `DESIGN.md`. (Corrected, see 1.2.4: the head starts at `0x17E00`.)

### 1.2.1: Program-on-tape forces runtime bracket matching [Open]

Code can modify itself, so `[`/`]` cannot be pre-matched; every jump scans for its partner. This is slow, but it is also the smallest interpreter.
Deferred: keep the runtime scan and measure. If performance is untenable, change the design.
Measured (15 Dec, `tools/build.py --report`): a `]` that jumps back costs 26 x86 instructions plus 5 per byte of loop body; a plain `+` costs 9. Bracket scanning is 49% of all instructions executed by "Hi" (`os/hi.py`) and 75% of `examples/counter.py`, a small program with a 210-byte main loop. So scanning is already the largest single cost, and it grows with program size: an OS main loop of 20 KiB would cost about 100,000 instructions per pass before doing anything.
Not untenable yet ("Hi" boots in well under a second), but this is the number to watch. The boot sector has 280 bytes free, so a faster scheme that still copes with code changing itself may fit; that is a design change for the user to decide.

#### 1.2.1.1: In the shell, a letter costs 210,758 x86, about two thirds of it bracket scanning [Progress]

Measured on `os/cranium.py` at milestone 6 (16 Dec, simulator): the main loop is 9,613 bytes, and every key byte pays to scan most of it twice (the `]` of the main loop scans back over all of it; the skipped Enter code is scanned forwards). A letter (press and release) costs 210,758 x86, an idle poll 707, Enter with `help` 362,092. In the simulator's run of the program's own inputs, bracket scanning is 61% of everything executed, and 29% of everything is the main loop's one `]`. That is about 0.1 ms per key in QEMU (estimate, at about 2 billion x86 a second), not noticeable yet, but it grows with every command added. A cheaper bracket scheme (this issue's parent) or a smaller loop (`OPEN-QUESTIONS.md` 26) would cut it.
At milestone 8 (`time`, `mem`): the main loop is 12,163 bytes and a letter costs 262,406 x86 (measured).
After the media-key fix (ISSUES 23) and the changes below (16 Dec, all measured in the simulator with `tools/compare` against the commit before each): a letter costs 67,106 x86 (271,662 before them), Backspace 69,543, Enter on an empty line 193,317 (304,422), Enter running `help` 343,505 (454,610), boot to the first key 8,141,078 (10,005,449). The inner key loop is about 3 KB. What is left of a letter is still mostly bracket scanning: the inner loop's `]` and the switch skipping the cases it does not take.
At milestone 11 (18 Dec, simulator): a letter costs 68,586 x86 (64,846 before it, unchanged by milestones 9 and 10, which added nothing to the key loop). The five keys that type `+`, `-` and `*` add 203 bytes to the key switch (`key` 1,684 → 1,887), about 1,870 x86 more per key byte against the plan's estimate of 1,250. Backspace 71,023.

##### 1.2.1.1.1: The command code sat inside the loop that every key byte runs [Resolved]

Every key byte paid to scan the code that only Enter runs: forwards when `when(entered)` skipped it, and backwards at the main loop's `]`. Fixed (16 Dec, 5752df3): the main loop is two loops. The inner one handles key bytes, and Enter and Esc end it (their cases also zero a home cell, `typing`, which reuses the key probe's counter cell); the outer one runs the line and starts the inner one again. Measured with `tools/compare/specs/os_nested_loop.py` (original 2fe61bb, candidate 5752df3, the 23 key scripts of `specs/os_cases.py`): "Mixed", 15.9% fewer x86 summed over the scripts, cheaper on 22, dearer on 1 (boot then Esc, by 306). A letter (press and release) costs 92,944 x86 instead of 271,662; Enter running `help` 365,808 instead of 454,610; an idle poll is unchanged (707). 50 more bytes.

##### 1.2.1.1.2: Enter and Esc came back from home by 159 `<`, three times in the key loop [Resolved]

The cases that go home (Esc, Enter, keypad Enter) came back to row 24's start in a straight run, code that every key byte scans. Fixed (16 Dec, e26d71e): they scan left along the characters to column 1's zero, then right to the cursor: 456 bytes fewer, dearer only when they run. Spec `tools/compare/specs/os_way_back.py`: "Mixed", cheaper on 22 of 23 scripts, dearer on boot-then-Esc by 1,238 x86. A letter 92,944 → 83,860.

##### 1.2.1.1.3: The key switch's flag was four cells from the key [Resolved]

Every level of the scancode switch moved to its flag at c+5 and back, and every case body moved five cells to the cursor and back. Fixed (16 Dec, 5865f7e): the flag is c+3, the station's high byte (0 when the switch starts); Backspace's mark moved to c+5, and the `0xE0` case sets c+3 back to 0 while it reads. Spec `os_switch_flag.py`: "Cheaper", never dearer; 164 bytes fewer; a letter 83,860 → 80,292.

##### 1.2.1.1.4: Each of the 37 letter cases marked "a letter was typed" [Resolved]

Fixed (16 Dec, a18ffc1): c+7 is set once before the switch and the five other paths (Esc, Enter, Backspace, `0xE0`, the default) take it off. Spec `os_letter_mark.py`: "Cheaper", never dearer; 293 bytes fewer; a letter 80,292 → 74,458.

##### 1.2.1.1.5: A digit's case was a run of 38 to 47 `-`, a space's 63 [Resolved]

The case code is scanned on every key byte and runs only when its key is pressed (`tools/search`'s "L = 100" case). Fixed (16 Dec, debcaec): where it is shorter, a case makes its character with a multiply loop counted on c+1 (the switched cell, 0 inside a case and 0 again when the loop ends), `letter_loop()` in `os/cranium.py`. Spec `os_letter_loops.py`: "Cheaper", never dearer; 382 bytes fewer; a letter 74,458 → 67,106, and every key tried (`a`, `0`, space, `5`, `z`, `q`, `m`) is cheaper.

##### 1.2.1.1.6: Every key byte travels from home to the cursor and back [Open]

Of a key byte's cost (31,686 x86 for a press of `a`, measured at debcaec in the simulator), `to_cursor` and `to_home` are 4,741: 159 `<`, a scan right to the cursor and a scan right to home. Waiting for the key at the cursor instead (the cursor's station can poll port `0x64` by adding 4 to its port cell, as the `0xE0` case does) would drop both, and the inner loop's code with them. But the inner loop would then have to end each pass on a cell found again near the cursor (it moves by -2, 0 or +2), which the kit cannot express (ISSUES 3.3), and Enter and Esc would need another way to end it. Estimate: about 10,000 x86 less per letter (both trips, twice, and a few hundred bytes less to scan). Not tried.

##### 1.2.1.1.7: Key releases go through the whole switch [Open]

Half of all key bytes are releases (`0x80` and up), and each counts down past every case to the default: 3,734 x86 more than a press of `a` (measured at debcaec: 35,420 against 31,686), most of it `key`. The roadmap suggested dropping releases before the switch. There is no cheap test for "128 or more" in brainfuck (a countdown costs about 20 x86 per unit). Reading port `0x60` twice (at home to filter, then at the cursor) would rely on the controller giving the same byte again, which QEMU does (`ROADMAP.md`, measured), but the simulator's port queue cannot model, so it could not be compared fairly. Not tried.

##### 1.2.1.1.8: The replies still pay for the trip from row 24 to the panel in every command's code [Resolved]

`OPEN-QUESTIONS.md` 26. Since 1.2.1.1.1 this code is outside the key loop, so it no longer costs anything per letter; it costs only on Enter (the outer loop's `]` and the command switch skipping it: Enter on an empty line is 193,317 x86, of which `main_loop` 71,146 and `command` 39,912 are nearly all scanning). Moving a code number from row 24 to the panel with a `drain` costs about 56 + 22 per cell per unit (ISSUES 3.1), about 7,000 x86 per unit for the 324 cells, which eats much of the gain. Not tried.
Tried and applied (17 Dec, 5bfbec2; the user said "test it"): the matched case leaves the reply's number in column 1's colour cell, one drain moves it to row 22 column 40 and one switch there writes the text. Spec `tools/compare/specs/os_reply_codes.py` (original cecb09c, the 38 key scripts): "Mixed", cheaper on 37, dearer only on `halt` by 9,351 (paid once, as the machine stops); 914 bytes fewer; Enter on an empty line 210,876 → 202,369 x86, `help` 363,535 → 360,508, `ver` 2,413 dearer. Figures in `OPEN-QUESTIONS.md` 26.

##### 1.2.1.1.9: The 16 KB limit leaves 4,466 bytes, and arguments, files and `calc` need about 5,800 [Resolved]

`tests/test_cranium.py` keeps the program without its boot code under 16,384 bytes; it is 11,918 (17 Dec, 431b39e). The limit was set when every key byte scanned all of that code. Since 1.2.1.1.1 a key byte scans only the key loop (about 2,300 bytes), and the rest costs about 10 x86 per byte on each Enter. `ROADMAP.md` ("The 16 KB limit comes first") sizes milestones 9 to 11 at about 5,800 bytes from prototypes, and makes room without touching the limit: a top mark so that `wipe_panel` finds the panel by a scan (472 bytes fewer, 7,500 x86 more per Enter) and the column shift of `command()` as a loop (674 fewer, 10,600 more per Enter), both measured on a copy of `os/cranium.py`, neither applied. That leaves 5,612, so a reserve is planned too (`help`'s text read from the disk, about 1,030 fewer). Whether the limit should instead be on the key loop is the user's decision (`OPEN-QUESTIONS.md` 39).
Both changes applied (18 Dec), each compared with `tools/compare` against the commit before it on the 42 key scripts of `specs/os_cases.py` (CASES, WORD_SAME, WORD_CHANGED, CLOCK_B), all measured in the simulator:
- The top mark (75651cb, spec `os_top_mark.py`, original a2c50b6): "Dearer", 0.2% summed, dearer on all 42 (Enter on an empty line 203,173 → 214,123 x86, +10,950; boot-then-Esc +3,131, the mark set at boot). 624 bytes fewer outside the boot code (11,918 → 11,294), not the 472 measured for the plan's version: `wipe_panel` also scans left along row 24's characters to column 1 before the fixed step to row 22 column 79, which is 152 bytes fewer than a straight run from home and about 2,000 x86 dearer per Enter (measured on a copy: the straight run gives 472 bytes and +8,907). The spec leaves the one cell changed by design (row 19 column 63's colour) out of `OBSERVE`. Setting the mark at boot costs 1,035 boot bytes (the head goes to row 19 and back), which the limit does not count.
- The shift as a loop (471b36c, spec `os_shift_loop.py`, original 75651cb): "Mixed", 0.1% dearer summed; cheaper on the 12 scripts without Enter (less code for the outer loop to skip), dearer on 30 by about 10,100 x86 per Enter. 674 bytes fewer (11,294 → 10,620), as measured for the plan.
So 5,764 bytes are free before milestone 9's own code (plan: 5,612).
Milestones 9 to 11 then took 5,531 bytes (measured: `echo` and its word 1,060, files 2,289, `calc` with its five keys and word 2,182), so they fit with 233 bytes to spare (16,151 of 16,384) and none of the reserve was used. That is little: the next command will need the reserve (`help` from the disk, `OPEN-QUESTIONS.md` 40) or the user's decision 1 (`OPEN-QUESTIONS.md` 39). Measured costs: `OPEN-QUESTIONS.md` 55.

##### 1.2.1.1.10: Three runs of about 95 `+` sat in the key loop [Resolved]

Found by the optimisation pass of 18 Dec (byte count of each case of the key switch, at 3b4a7a8): Backspace's case was 167 bytes, 95 of them the `+` run that makes the cursor's `_`, and `advance()` (346 bytes) held two more: the 0x60 put back three cells on after every letter (96 `+`) and the `_` put back when a full line refuses a letter (95 `+`). Every byte of the key loop is scanned on every key byte (twice per letter), and these run rarely or cheaply. Fixed: each is a short loop counted on a cell that is 0 there (the switched cell c+1 inside Backspace's case, c+3 after the switch), chosen for the fewest bytes as the letter cases' loops are (`letter_loop()`, which now counts the distance between the two cells). Spec `tools/compare/specs/os_key_runs.py` (original 3b4a7a8, 69 scripts): "Cheaper", 0.2% summed, never dearer; 187 bytes fewer (488 free under the 16 KB test). Measured (simulator): a letter 68,586 → 67,029 x86, Backspace 71,023 → 69,472, a letter refused on a full line 74,566 → 73,021, Enter on an empty line 282,761 → 279,057.

##### 1.2.1.1.11: Every Enter scanned the whole panel to find the top mark, then walked back over it [Resolved]

`wipe_panel()` (since 1.2.1.1.9) went from row 22 column 79's colour left to the top mark by a scan (256 steps), then cleared the characters with a walk right that stopped on row 23 column 0: 46,790 x86 on every Enter (simulator, at 1e26e38), of which the scan was about 12,800. Fixed (18 Dec): the walk clears going left and stops on the top mark, and the head comes back by a scan right in strides of 10 cells, which tests only colour cells that are 0x07 (the panel's, and row 23's columns 3 to 43) and lands on row 23 column 48's colour, 0 at rest (calc's countdown cell, `clock_station()`), 61 steps. `command()` starts 96 cells nearer from there. Spec `tools/compare/specs/os_wipe_back.py` (original d297426, 69 scripts): "Cheaper", never dearer; 82 bytes fewer (570 free under the 16 KB test). Measured (simulator): Enter on an empty line 279,057 → 268,329 x86. It relies on row 23 column 48's colour being 0 whenever a line runs (it is, except inside `show_answer()`, which runs later in the same Enter and clears it); a stride of 34 cells to column 49's colour was 1,100 x86 cheaper per Enter and 46 bytes longer.

##### 1.2.1.1.12: `digits()` is written five times, 2,060 bytes outside the key loop [Open]

Measured (18 Dec, at 1eb3acc): `time` writes its three fields and `mem` its two each with its own copy of `digits()` (329 to 507 bytes each: moves between the clock chip's station, the counters on row 23 and the digit cells), 13% of the code outside the key loop, scanned on every Enter (about 10 x86 a byte). Tried for `time`: one loop of three passes (the counter, row 23 column 61's character, gives the register 4, 2, 0), each pass moving the fields shown so far one field left and counting the next register into the seconds' cells with the one `digits()`. 463 bytes fewer, and every Enter about 4,600 x86 cheaper, but `tools/compare/specs/os_clock_loop.py` (original 1eb3acc, candidate 6f22ddc on the local branch `opt/clock-loop`, 69 scripts) says "Mixed": cheaper on 66, dearer on the 3 that run `time` with a valid register B, by up to 104,191 x86 (moving the digits, about 50 units each, six cells at a time). Not applied: `time` is used. Counting the digits from 0 and adding '0' at the end would make the moves about 5 times cheaper, but `time` would still be dearer than now (estimate), since the unrolled code is the cheapest to run. It is the largest saving of bytes found (with `mem`, about 850, estimate) if the 16 KB limit needs it (`OPEN-QUESTIONS.md` 39, 59).

##### 1.2.1.1.13: Switches deep in the command tree started with runs of 63 to 140 `+` or `-` [Resolved]

A switch counts its cell from 0 down to its smallest case first. The columns after 6 are not shifted (`match_plan()`), so the switches at the ends of `clear` and `reboot` began with 95 `-` or 140 `+`, and the one-case switches after `cat`, `calc` and `echo` (the space, which the shift makes 193) with 63 `+`. They run only on lines that get that far, and are scanned on every Enter. Fixed (18 Dec): the switch's flag cell (the column before, 0 there) counts a short loop for that first count where it is fewer bytes (`letter_loop()`), and the cases count from the smallest. The root switch (column 2, run on every Enter) is left as it was, and so are the two on the way to the end of `reboot`: that line ends the machine, so it never gets the outer loop's scan back, and with them the candidate was "Mixed", dearer only on a script that types `reboot` alone (by 1,702 x86), 169 bytes more saved. Spec `tools/compare/specs/os_node_lead.py` (original 1eb3acc, 69 scripts): "Cheaper", never dearer; 187 bytes fewer (757 free under the 16 KB test). Measured (simulator): Enter on an empty line 268,329 → 266,507 x86. Also tried and not applied: the reply switch's two cells moved from row 22 columns 55 and 56 onto spaces of the `help` line, nearer the replies' text: 220 to 250 bytes more, not fewer.

##### 1.2.1.1.14: The 16 KB test limits bytes, and every byte outside the key loop costs 10 x86 on every Enter [Resolved]

The test's budget (16,384 bytes outside the boot code; 15,627 used) is not what costs. Measured (19 Dec, simulator, a copy of `os/cranium.py` at 15fb3f0 with a block of filler code that never runs added to `command()`, at 1,024, 4,096, 16,384 and 32,768 bytes): a letter stays at 67,029 x86 whatever the size; every Enter, whatever the line, costs 10.0 x86 more per byte added (an empty line 266,507 → 276,818 → 307,538 → 430,418 → 594,258); boot-then-Esc 5.0 per byte. Of an Enter on an empty line today, 202,193 of the 266,507 x86 are bracket scanning: the outer loop's `]` scans back over all 15,624 bytes (`main_loop`, 93,429), and the command switch skips every body it does not run (`command`, 74,128).
So under today's layout a program that filled the 64 KiB would make every Enter, even on an empty line, cost about 635,000 x86 (estimate; 594,258 measured at 61,427 bytes).
A layout that does not charge every Enter for every command was prototyped (19 Dec, scratchpad only, nothing applied): the loops are nested by how often their code runs. The key loop is as now. Around it a line loop holds what every Enter needs (the panel's wipe, the tree, the `?` reply, the line's wipe), and it goes round again by itself after an empty line, `clear` or an unknown word. The commands' code sits after that loop's `]`, inside the outer loop, and runs only when a command matched. The same job on all 69 scripts of `tools/compare/specs/os_cases.py` (whole screen, home, port output, final head). Measured: an empty line 266,507 → 173,508 x86, an unknown word 280,627 → 191,545, `clear` 294,484 → 201,485, a letter unchanged; every command's Enter about 15,100 dearer (`help` 479,926 → 495,036, `ver` 320,056 → 335,166), because the prototype is 1,429 bytes longer. With 32,768 bytes of filler among the commands the empty line still costs 173,508 and `help` 822,787. A third ring (code after the outer loop's `]`, inside one more loop) was measured too: 32,768 bytes of filler there cost the commands of the second ring nothing (`help` 500,632 with and without), and a command placed there 10 x86 per byte of all three rings.
By the rule of `OPEN-QUESTIONS.md` 59 that is "Mixed" with dearer cases that happen in use, so applying it is the user's decision (`OPEN-QUESTIONS.md` 61). The plan and the tests that replace the 16 KB one are in `ROADMAP.md`, "Room to grow".
Resolved (19 Dec, milestone R1, built by the default of `OPEN-QUESTIONS.md` 61): the three loops are in `os/cranium.py`, byte-tuned (`OPEN-QUESTIONS.md` 68), and the 16 KB test is replaced by limits on each loop's bytes and on what runs them (`Room` in `tests/test_cranium.py`). Measured (simulator, spec `tools/compare/specs/os_rings.py` against a1ee292, same job on all 69 scripts): at 5c7266d an empty line 266,507 → 160,815 x86, an unknown word 280,627 → 182,594, every command about 800 cheaper (`help` 479,926 → 479,122), a letter unchanged; boot-then-Esc 9,695 dearer and reboot about 12,000, once each: "Mixed". With 1.2.1.1.14.1 and .2 (09205b5): an empty line 154,178, an unknown word 175,957, every command about 7,400 cheaper than before R1 (`help` 472,485), boot-then-Esc 4,840 dearer and "reboot alone" 1,088: "Mixed", cheaper on 51 scripts, dearer on 18. With 4,096 bytes of filler among the commands a letter and an empty Enter cost exactly the same (a test).

###### 1.2.1.1.14.1: R1's first pass of the line loop wiped a cursor the boot had just written [Resolved]

Since R1 the line loop wipes the line at the start of each pass, so at boot it wipes the empty line: the walk counts column 2's `_` (95) down with `[-]`, after the layout had counted it up with 95 `+`. Fixed (19 Dec, step 3 of R1): the layout leaves 1 there (one `+`, one pass of `[-]`), and the wipe writes the cursor; the key probe's build, which has no line loop, still writes `_`. Spec `tools/compare/specs/os_boot_cursor.py` (original 6912945, 69 scripts): "Cheaper", never dearer; every script 4,794 x86 cheaper (boot-then-Esc 8,181,955 → 8,177,161), 94 bytes fewer (boot code). Measured (simulator).

###### 1.2.1.1.14.2: The panel's wipe, which every Enter runs, went one character a pass [Resolved]

Found while testing R1 (19 Dec): of an empty line's 160,815 x86, `wipe_panel` took 32,920. Its walk cleared one character a pass (256 passes, each paying the `]` and the moves), its way back scanned 5 columns a step (61 steps), and since R1 it started with 163 straight `<` from row 24 column 1. Fixed (19 Dec, step 3 of R1): the walk clears 8 characters a pass (32 passes, the same cells), the way back goes 20 columns a step (15 steps, the same landing; no zero colour on the way), and the way there is a scan along row 23's colour cells 27 columns a step from column 1's (23 bytes for 163). Spec `tools/compare/specs/os_panel_strides.py` (original 55e76eb, 69 scripts): "Cheaper", never dearer; every Enter 6,637 x86 cheaper (an empty line 160,815 → 154,178), boot-then-Esc 61, 17 bytes fewer. Measured (simulator). Other strides were measured too (scratchpad, simulator): 16 characters a pass with the way back 15 columns a step is 286 x86 cheaper per Enter still, but 30 bytes longer, which makes boot-then-Esc 174 dearer than this (Esc skips the bytes once): "Mixed", so not applied.

##### 1.2.1.1.15: Each command word adds about 125 bytes to the tree, which every Enter scans [Open]

The tree of switches that matches a line (`node()` in `os/cranium.py`) is the one part of a command that cannot move out of the every-Enter path. Measured (19 Dec, words with an empty case added to a copy of `os/cranium.py`): 117 to 135 bytes a word (`zap` 117, `hold` 126, `date` 126; eight words 975), so about 1,250 x86 on every Enter per word, also on an empty line. At 11 words that is small (the tree and its shifts are 2,925 bytes in the 19 Dec prototype). At 40 words it would be about 3,600 bytes more, 36,000 x86 per Enter (estimate). Not tried: matching only the first letter in the line loop and the rest of the word in the commands' ring, which would cost an unknown word one more ring.

### 1.2.2: The head can overwrite the IVT, BIOS data and the interpreter itself [Resolved]

With tape = raw memory there is no protection. Low memory (IVT `0x0000`, BDA `0x0400`) and the interpreter at `0x7C00` can all be clobbered. Accepted by the user as intended behaviour; brainfuck code must stay clear of these areas.

### 1.2.3: The head moving past 64 KiB needs segment handling [Resolved]

In real mode an offset register only spans 64 KiB. The interpreter must bump the segment register when the head crosses a boundary (a few bytes); the alternative is "unreal mode", a few dozen bytes.
Decided: bump the segment register on boundary crossings.

### 1.2.4: This file said the head starts "just past the program's end"; `DESIGN.md` says `0x17E00` [Resolved]

`DESIGN.md` and `boot/boot.asm` are right: the head starts at `0x17E00`, the first cell after the 64 KiB the boot sector loads (`OPEN-QUESTIONS.md` item 3). 1.2's text now says so too. Found by the roadmap (16 Dec).

## 1.3: Halt condition is undecided [Resolved]

Decided: a `0x00` byte under the *instruction pointer* (not the data head) halts the machine completely (`cli; hlt`). The build tool rejects programs containing `0x00` and pads the end with zeros. A bracket scan that hits `0x00` also halts.

## 1.4: The program cannot be larger than the 64 KiB the boot sector loads [Open]

The boot sector reads 128 sectors after itself to `0x7E00` in one BIOS call, and the instruction pointer is `DS:SI` with `DS` fixed at `0x07E0`, so brainfuck code can only run inside those 64 KiB (`tools/build.py` allows 65,535 bytes: a `0x00` must follow the program). The head starts at `0x17E00`, the first cell after them, and `tools/sim/sim.c` has the same size built in (`PROG_MAX`). The program is 28,654 bytes (19 Dec), so 36,881 are free. Anything past that needs a change to `boot/boot.asm`, which is the user's decision (`OPEN-QUESTIONS.md` 64); it is not planned.

### 1.4.1: Code that runs once at boot takes 13,027 of the 64 KiB [Open]

Measured (19 Dec, `tools/build.py os/cranium.py -o cranium --report`): `title` 4,949 bytes, `to_screen` 4,430 (one stride of 4,399 `>`), `layout` 1,793, `say` 959, `clock_station` 424, the rest 472. It runs once, so it was written for few x86, not few bytes (straight runs, `OPEN-QUESTIONS.md` 21). Nothing needs the bytes now. When the 64 KiB get tight, this is the first place to look: a shorter stride or a walk in two stages, and the title written by scans instead of runs, might give back about 6,000 bytes for a dearer boot (estimate, not tried).

# 2: Toolchain is not installed [Resolved]

Needs `qemu-system-x86` and `nasm`. Installing requires sudo, so the user must run `sudo apt install -y qemu-system-x86 nasm`. An earlier attempt failed because the user's apt update setup was broken. After the user fixed it, NASM 2.16.01 and QEMU 8.2.2 (`qemu-system-i386`, `qemu-system-x86_64`) are installed and run.

# 3: Brainfuck has no indirect addressing [Open]

There is no "go to the address stored in this cell". Following a pointer means a loop that walks the head there cell by cell, so every OS data structure (process tables, file system, buffers) pays this cost. This is probably the hardest part of the whole OS design.
Policy: look for a pure-brainfuck approach first; if none is workable, loosen the constraints.
Approach taken (15 Dec): don't emulate pointers at all. Code is written around brainfuck's real costs with the kit (`tools/kit/`; `DESIGN.md`, "Writing brainfuck for Cranium"): data is laid out next to where it is used, structures are walked with a cursor, and values are created in place instead of being carried. Proven so far only on "Hi" and two small examples.

## 3.1: Moving a value costs value × distance [Open]

A move loop runs once per unit of the value, and each pass walks to the destination and back: 56 + 22 per cell of distance, per unit (measured). Moving one typical character 10 cells costs about 27,000 x86 instructions; 1,000 cells, about 2 million. There is no cheap way to carry data across the tape, so every design has to put the source of a value next to its use (for example, read a port directly into the cell that needs the byte). This will shape the keyboard, screen and file code.

### 3.1.1: `echo` moves each character's whole value 334 cells: about 7,400 x86 per unit, 713,000 for an `a` [Open]

Measured (18 Dec, simulator, `os/cranium.py` at milestone 9): Enter on `echo a` costs 713,463 x86 more than on `echo ` (7,355 per unit of `a`'s 97); `echo hello world 42` 9,277,198 more (7,422 per unit); 70 `x` 62,331,774 (about 31 ms in QEMU at about 2 billion x86 a second, an estimate). As the plan estimated (`ROADMAP.md` milestone 9: 56 + 22 × 334 per unit), not worse. A cheaper shape exists and was not tried (the plan said to build its shape): every character the keyboard types is at least 32 (a space), so each pass could add 32 to the row-22 cell with a run of `+` and take 32 off the character before the drain. Letters would move 65 to 90 units instead of 97 to 122 (about 237,000 x86 less per character, estimate) for about 64 more bytes in the walk's body. Moving the value in chunks of 16 after a division by 16 would move about a fifth of the units, for a division per character (about 100 x86 per unit, estimate) and more bytes.
Measured (18 Dec, optimisation pass, at 1eb3acc, on a copy): the shape is not 64 bytes but 732, because the 32 has to be added at the destination, 334 cells away, which is a second trip of 668 `<` and `>` per pass on top of the drain's. `echo hello world 42` 9,576,166 → 6,388,926 x86 (33% less), but Enter on any line 7,320 dearer (the bytes are scanned on every Enter), and the program 162 bytes over the 16 KB test. Not applied. Halving the moves another way (two units per trip) needs the character's parity first, which costs a loop over its value.

### 3.1.2: `cat`'s lookup drained every name byte three times, for every entry: 9.1 million x86 [Resolved]

Found by the optimisation pass of 18 Dec (simulator profile at 82cd7c5): `cat readme` cost 9,744,947 x86 on Enter, 9.1 million of it the lookup, and `cat nosuch` nearly as much (9,510,757), so the cost went on compares that could no longer matter: the 13 all-zero entries, and the bytes after an entry had already missed. Each of the 128 name bytes was moved three times (out of the name cell, the difference back into x, the spare back), about 100 units each over 6 to 22 cells. Fixed: a byte is compared only while its entry still matches (a flag in column 2's character, then its colour, in turn, since a `when` uses its cell up), and a compare is two drains: the name cell out of the byte just read (x = entry - typed) and into the spare, then the spare back. A byte not compared stays in x and the next `,` reads over it, so all 256 bytes are still read (ISSUES 1.1.2.2). Spec `tools/compare/specs/os_lookup.py` (original 82cd7c5, the 69 scripts of `os_cases.py` including the new `ARGS_FILES_CALC`): "Cheaper", 8.9% fewer x86 summed, never dearer; the lookup 81.0 million → 10.0 million summed over the scripts; 136 bytes fewer (301 free under the 16 KB test). Measured (simulator): `cat readme` 9,744,947 → 1,904,413 x86, `cat nosuch` 9,510,757 → 1,200,792, Enter on an empty line 284,085 → 282,761 (fewer bytes to scan).

### 3.1.3: A reply's number is carried to the panel one unit at a time: about 4,650 x86 per unit [Open]

The matched command leaves its reply's number by the input row and one `drain` moves it to row 22 (ISSUES 1.2.1.1.8). The number grows with the table: `?` is 1, `help` 2, `ver` 3, `halted` 4, a file 5, and each unit costs about 4,650 x86 (worked out, not measured alone: 56 + 22 per cell over the 209 cells between the two, the loop's `]` included; `OPEN-QUESTIONS.md` 35 measured `halt`, number 4, 9,351 dearer than writing its reply in place). With 30 replies the last would pay about 140,000 x86 for its number alone (estimate). Not a problem at 5. Ways out when it is: the commonest replies get the smallest numbers; or the number is switched on by the input row and only a flag set by a scan's landing place goes to the panel.

## 3.2: The head must cross 650,000 cells, some of them not RAM, to reach the screen [Resolved]

The head starts at `0x17E00`, the screen is at `0xB8000`, and `0xA0000–0xB7FFF` reads `0xFF` and ignores writes, so a counter cannot be carried across. Solved with a stride walk to a landmark (`kit.stride_walk`, used by `os/hi.py`): steps of 512 until the cell holds `0x07`, the screen's first colour byte. It relies on what the BIOS leaves in memory (measured under QEMU's SeaBIOS and the viewer's own build): zero RAM, and no `0x07` on any tested cell before the screen. The simulator checks the landing on every run; another BIOS or machine would need re-measuring. A warm reset (QEMU's `system_reset`) was checked too: SeaBIOS hands over zeroed RAM again and programs run the same.

### 3.2.1: A longer stride makes the walk 3.4% cheaper [Open]

`tools/search` (`walk.candidates`) tried every stride from 256 to 2,399 and every number of plain `>` before it, followed on a QEMU memory dump. The cheapest that keeps "Hi" under the 2,400 bytes `tests/test_programs.py` allows is a stride of 2148 from `0x17E01`, landing on `0xB8589` (row 8's colour byte, 23 cells before "Hi"): 6,638,894 x86 against 6,870,094 ("Cheaper", 3.4%; spec `tools/search/specs/search_hi_walk.py` on branch `search/hi-walk`, commit 2d70d82), for 220 more bytes (2,387). It boots in QEMU. It tests no cell of the BIOS data at `0x9FC00–0x9FFFF` (the stride of 512 tests two), so it needs nothing beyond what this issue already records. Waiting for the user's decision.
A walk cannot do much better: every `>` run inside a loop costs 5 to run and 5 to be scanned by the loop's `]`, so about 10 per cell is the floor (6.56 million for the whole distance); only `>` outside any loop costs 5, and those take a byte each of the 64 KiB program. With 63.6 KiB of program the best walk costs 6.26 million (worked out, not run).

#### 3.2.1.1: `os/cranium.py` walks in strides of 4399 [Resolved]

The shell does not need to land on row 0: it goes home first. `tools/search`'s walk family with home as the target (16 Dec) finds a stride of 4399 from `0x17E01`, landing on `0xB8F8B` (row 24, column 69's colour, 21 cells before home), the cheapest walk with no more bytes than the stride of 512. It tests no cell of the BIOS data (the stride of 512 tests `0x9FC01` and `0x9FE01`, which hold 0 under SeaBIOS), but that is luck of QEMU's layout, not something the walk can rely on: where the BIOS data sits, and what the strides land on there, are SeaBIOS's under `-m 16`, measured once. Like every walk it relies on what this issue records (zero RAM, the gap reading `0xFF`, colour bytes `0x07`), which is QEMU's SeaBIOS, measured; another BIOS needs re-measuring. Applied (90dbc5b): spec `tools/compare/specs/os_walk.py`, "Cheaper", never dearer, 266,461 x86 less per boot and 91 bytes fewer; it boots in QEMU and runs in the simulator from QEMU's own memory (`tests/test_cranium.py`). Checked by hand in QEMU without `-no-reboot` (16 Dec): after `reboot` the BIOS repaints the screen, the walk lands again (on a cell the OS had set to 0 before the reset) and the shell works (`help`, typing, Esc). There is no automated test of a warm reset: `tools/qemu.py` always passes `-no-reboot`. `os/hi.py` is unchanged (3.2.1 still waits for you).

### 3.2.2: `DESIGN.md` did not say that memory after the screen starts as `0x20`/`0x07` [Resolved]

It said working cells "can live" after the screen (`0xB8FA0` on), which reads as if they start as zero. Measured in QEMU: every character cell there is `0x20` and every colour cell `0x07`, like the screen. Fixed (16 Dec): `DESIGN.md` says so, and `os/cranium.py` clears the home cells it uses at boot.

## 3.3: The kit cannot yet express a loop that ends on a different cell than it began [Progress]

Walking along an array (each pass one record further) is the brainfuck way to visit data, but the kit's `loop` always returns the head to where it started, and its known-value tracking assumes fixed cells. For now such code needs `Program.raw`, which the kit does not check. Needed before real OS data structures.
Progress (16 Dec): `Program.walk(stride, lands_at)` is a loop that moves `stride` cells per pass, with the body written relative to the pass's own cell. The landing is checked by the simulator when it is a fixed address. The body is checked only as far as the kit can: every pass starts knowing nothing about its cells, and it cannot reach fixed cells. Still missing: walks that carry a value along, and records of more than one cell's width with known contents (the store in RAM of `ROADMAP.md`, milestone 14 since 17 Dec; it was 11).

### 3.3.1: `scan` and `stride_walk` set the landing cell without recording a write [Resolved]

Inside a loop, code after the scan that relied on the landing cell being zero made the loop's check fail, unless the cell was forgotten and assumed again (the prototype in `ROADMAP.md` did that). Fixed (16 Dec): the landing is recorded as a write. Also, a scan that lands in another run-time frame than the head was in forgets everything known about that frame, because the place has been found again and may have moved (the cursor after a key). `os/hi.py` and the examples are the same bytes as before (specs `tools/compare/specs/kit_walk_*.py`, against 3a340db).

### 3.3.2: `p.right(n)` emits a pending `+`/`-` run first, so an `n` worked out from `p.head` beforehand is wrong [Resolved]

There was no way to say "go to this cell". Fixed (16 Dec): `Program.goto(cell)`.

### 3.3.3: The simulator cannot check the head's position for cells found at run time [Open]

The side file records head positions and cell values only for fixed addresses. Code written relative to a scanned place (the cursor on the input row) is unchecked: a wrong offset shows up only as wrong cells somewhere. `tests/test_cranium.py` therefore checks every cell of the input row and of home after each run.

## 3.4: `switch` cannot leave a result in the switched cell [Open]

The switch counts its cell down through nested `when`s on that cell, so a case body runs while the cell is zero, and anything it writes there would make the enclosing `when` loop again (the kit undoes it instead). So a case cannot answer in the cell it was asked about. `os/cranium.py` works round it by reading the scancode into the cursor's colour cell and making the letter in the character cell beside it. A switch whose cases may write the cell would need a different shape (the cases run after the countdown has finished). Not needed yet.

# 4: The assembly viewer has no access control [Open]

Low priority. The live viewer (`tools/viewer/`) serves its web page to the whole home network with no password, and anyone who can open it can control the QEMU virtual machine and read its memory. The user accepted this for now because nobody else uses the network. QEMU's own debug port must still listen on localhost only; the viewer is the only door in.

# 5: The assembly viewer disassembles linearly, so data inside code can show as instructions [Open]

Low priority. x86 can't be decoded backwards, and the viewer can't tell code from data on its own, so it decodes bytes in order from a known start. In the BIOS this is now mostly solved: the symbol files mark data (tables, strings, the option ROM header), and unnamed memory is shown as bytes. In the user's own boot sector or program, only zero padding, the `55 AA` boot signature and zero-terminated text are recognised; other data mixed into code still shows up as nonsense instructions. A fix would follow jumps from the entry point to find the code (recursive descent), or read data markers from the map file.

# 6: Cranium's build should write a symbol map for the assembly viewer [Resolved]

The viewer shows labels (`call print` instead of `call 0x4f`) only if a nasm map file sits next to the disk image: `disk.img` → `disk.map`. When the build tool is written, it should assemble the boot sector with a pre-included `[map all <image>.map]`, as `tools/viewer/run.sh` does for its test sector. The viewer assumes byte N of the image is at physical `0x7C00 + N`, which matches the load layout in `DESIGN.md`.
Done: `tools/build.py` writes `build/<name>.map`; the viewer shows the boot sector's labels on the real image.

## 6.1: Cranium's build should also write a brainfuck settings file for the viewer's brainfuck view [Resolved]

The viewer's brainfuck view only appears for a disk image with a settings file next to it: `disk.img` → `disk.bf.json`. The file says which registers hold the brainfuck instruction pointer and the head (e.g. `DS:SI` and `ES:DI`) and names the interpreter's fetch point: a label in the map file where the instruction-pointer register points exactly at the next brainfuck instruction. `DESIGN.md` says both pointers are CPU registers but not which ones, so the real interpreter has to declare them this way, or the viewer has to learn them another way. The format is in `tools/viewer/bf.py`; the throwaway test interpreter's file is `tools/viewer/test/bf-boot.bf.json`.
Done: `tools/build.py` writes `build/<name>.bf.json`. The real interpreter uses the same registers and label as the test one (`DS:SI`, `ES:DI`, `bf_fetch`), and the brainfuck view works on the real image.

# 7: The assembly viewer's "Run to boot sector" can run forever in a rare case [Open]

Low priority. The button is disabled once the CPU has been seen at 0x7C00, but the viewer only notices that at a stop. If the boot sector has already started but every stop since then landed elsewhere (for example Pause landing in the timer interrupt handler), the button stays enabled and pressing it runs until Pause.

# 8: Decisions made in the assembly viewer while the user was away need review [Open]

`tools/viewer/OPEN-QUESTIONS.md` lists the choices made during the overnight review rounds (protected-mode address display, one Start/Reset button, NASM-style text, unnamed memory shown as bytes, memory above 1 MiB, and others). Each says what was picked; the user should confirm or change them. Its later parts list the decisions made while building the first prototype of the brainfuck view (15 Dec, overnight) and the brainfuck page that replaced it (15 Dec, afternoon: items 16-26).

# 9: The viewer's own repo tracks `nohup.out`, a server log [Open]

Low priority. `tools/viewer/nohup.out` (committed before the brainfuck view) is a log from running the viewer in the background; it holds the machine's home-network address. It should probably be removed from the viewer repo and ignored. The viewer repo is never pushed, so nothing has leaked.

# 10: Brainfuck stepping in the viewer is slow over long stretches [Resolved]

Low priority. To step brainfuck, the viewer stops the CPU at the interpreter's fetch point for every byte the interpreter reads (about 2,000 bytes a second), and checks each one. Stepping over a long comment, or running to a far instruction, can take seconds to minutes; it gives up after 200,000 bytes. Making it fast needs the check done inside QEMU (a conditional breakpoint) or help from the interpreter.

Resolved (15 Dec): "run to here" and the brainfuck page's coarse steps now put a QEMU watchpoint on the target byte, so the CPU stops only when something reads it; the 6.8-million-instruction walk to the screen takes a fraction of a second. Still slow: a single Step over many comment bytes (each one stops the CPU), which Cranium's comment-free programs don't have.

# 11: The program on disk has no comments, and the viewer cannot show names for it yet [Resolved]

A comment byte costs 19 x86 instructions every time the instruction pointer passes it (more than any `+ - < >`), so the build emits bare brainfuck. The names are in a side file next to the image, `build/<name>.lst.json`: which routine each program byte belongs to, where the head should be at each byte, and the cell values the code relies on. The viewer's brainfuck view does not read it, so there the program is an unlabelled stream of `+-<>[]`. Teaching the viewer to show routine names (and to flag a head that is not where the side file says) would make it far more useful for debugging.

Resolved (15 Dec): the side file now also records the program line (and kit operation) behind every byte and the names of the cells the code uses, and the viewer's brainfuck page (`tools/viewer/static/bf.html`) lays the program out by routine and statement with those names, and flags a head that is not where the side file expects it.

# 12: The viewer's brainfuck page shows port output only from the simulated run [Open]

"What it has done" shows the screen and the kit's named cells live, but the bytes the program sends with `.` (and reads with `,`) only as the simulator's run recorded them at build time, not as the machine does them. A live log needs the viewer to stop at the interpreter's `out`/`in` instructions (a breakpoint there, read DX and AL, go on), which costs a stop per port access.

# 13: The viewer has no automated tests [Open]

Low priority. The kit, simulator and build tool have tests; `tools/viewer/` is checked only by hand and by review rounds. Its stale side-file check, the brainfuck page's sections and step targets, and the watchpoint run-to are not covered.

# 14: The comparison tool cannot compare two versions of the interpreter [Open]

`tools/compare` runs both versions in the one simulator on disk, so it can compare two pieces of brainfuck but not two boot sectors. A faster bracket scheme (ISSUES 1.2.1) is the most likely interpreter change, and judging it needs the old and the new cost tables side by side. Until then such a change has to be measured by hand, under the same rules (`tools/compare/README.md`).

# 15: Every case counts once in a comparison's total [Open]

A `tools/compare` spec cannot say that some inputs are more common than others. Where real use is uneven (a cell that usually holds a small number), the total can point the wrong way; the per-case chart and the "mixed" verdict show it, but the reader has to notice. Weights per case would fix it once there is real OS code to take the weights from.

## 15.1: Counting a cell up is cheaper over all 256 values, and dearer for small ones [Open]

`tools/search` finds that for `clear`, `when` and `copy` the code that is cheapest in total over every value counts up through 256 (`[+]`, `[+[+]]`, `[+>>+<<]>>[+<<+>+>]`) instead of down: 1.9% to 4.8% cheaper in total ("Mixed" verdicts, specs `tools/search/specs/search_clear_peel.py` and `search_copy_up.py`), and dearer on about half the values, the small ones. Whether that pays depends on what the cells really hold, which is this issue. Not adopted.

# 16: The kit's building blocks were not known to be the cheapest brainfuck for their jobs [Progress]

`tools/search` (15 Dec) checks every program up to the kit's own length for clear, drain, `test` (all forms) and `when`, and families of longer ones for copy, constants and the walk, against contracts taken from the kit's code, on every input. Results and tables: `tools/search/README.md`. The kit's code is the cheapest for clear, drain, copy, `when` and constants outside loops; the gains found are below.

## 16.1: `test()` has a shape that is never dearer [Resolved]

The search found `[ > then > + < ] > - [ + else > ]` instead of `>+< [ > - then ] > [ - else > ]`: same bytes, 2 x86 cheaper when the cell is zero, never dearer; 26 x86 of the counter's 289,947. Separately, by hand: starting the then-body on the tested cell instead of cell+1 drops moves that cancel, which makes `monus` 6.8% cheaper and 2 bytes shorter (never dearer, all 65,536 pairs; the search's monus family reaches the same code by removing those moves). That is a change to `test()`'s contract that a `raw()` then-body could notice. Branch `search/test-shape`, two commits (dd6e3a1 the shape, 6b4531b the then-body), specs `tools/search/specs/search_{test_both,test_else,dec_test,monus,counter_test,hi_test}.py`.
Resolved (15 Dec): both commits merged into main at the user's go-ahead.

## 16.2: The counter's carry is cheaper as a loop on the test's flag [Resolved]

A change to `examples/counter.py`, not the kit: digit -= 10 and left += 10 as two passes of a loop on `left+1` (zero in `test()`'s else-body). Dearer to run, 5 bytes shorter, and the carry is scanned on every pass but run on one in ten: the whole counter is 2.6% cheaper ("Cheaper"; 2.7% for 255 lines). Branch `search/counter-carry` (commit 07776ac), specs `tools/search/specs/search_counter_carry{,_255}.py`.
Resolved (15 Dec): merged into main at the user's go-ahead. With 16.1 the counter costs 282,320 x86 (was 289,947), measured after the merge.
The kit cannot make this choice itself: it does not know how often code runs compared with how often it is scanned.

## 16.3: Inside a loop the kit picks `+` or `-` for a constant as if the code ran once [Open]

For adding d, the kit picks `+` when 9d <= 11(256 - d). Inside a loop each byte is also scanned on every pass, and for d = 137..140 (one loop) or 130..140 (rarely run code) the shorter `-` run is cheaper (spec `tools/search/specs/search_direction.py`: dearer run once, 5.3% cheaper per pass inside a loop). Neither program adds such a constant inside a loop, so nothing changes today. Low priority.

# 17: `tools/compare` names its output after the spec, so it cannot use the `search_` prefix for `build/` [Resolved]

Files go to `build/compare_<NAME>.*`. The search's specs set `NAME = "search_<task>"`, so they write `build/compare_search_*` and never overwrite the examples' results. Accepted by the user (15 Dec).

# 18: `tools/qemu.py` cannot press keys, and keys pressed before the program is ready are lost [Resolved]

The tests wait for the halt and read memory; nothing could type. Measured on the roadmap's prototype: keys sent as soon as QEMU starts are partly lost (the BIOS reads the keyboard while it boots). Fixed (16 Dec): `qemu.boot(image, keys=[...])` presses keys with the monitor's `sendkey` once the program has written a ready byte (by default a newline) to the debug port, and `tools/qemu.py --keys a,b,ret,esc` does the same from the command line. QEMU exiting by itself (a reset under `-no-reboot`) no longer breaks it: `Result.exited` is set. The key probe's QEMU test passed 10 runs out of 10.

# 19: The keyboard's idle status `0x1C` is measured under QEMU only [Progress]

`os/cranium.py` waits for a key by reading port `0x64` and subtracting `0x1C`, the value QEMU's keyboard controller gives when no byte waits (`0x1D` when one does). Anything else reads as "a byte waits"; port `0x60` then gives the last byte again (usually a key release, ignored), so on a machine with another idle value the likely failure is a busy loop, and a repeated letter if the last byte was a press. Testing bit 0 alone would cost about ten times more per poll (estimate). It costs 707 x86 per poll as it is (measured; the roadmap's 354 was the prototype's figure divided by twice the polls that ran).
Since 17 Dec (0e8f899, the user's approval): at boot, before the first poll, the OS writes command `0xAE` (enable the keyboard) and then `0xA7` (disable the mouse port) to port `0x64`. On an 8042 a write to `0x64` sets status bit 3 ("the last write was a command"), so the idle status is `0x1C` whatever the BIOS wrote last (a BIOS that set the keyboard LEDs through `0x60` leaves `0x14`), and with the mouse port off its bytes (status `0x3D`) cannot come. Measured in QEMU with a small kit program: `0x1C` idle and `0x1D` with a key waiting, with and without the commands (QEMU's BIOS already leaves bit 3 set); typing works after them (the QEMU tests). No wait for status bit 1 (the controller's input buffer full) before each write: at boot the BIOS has finished with the controller, and a bit test costs a loop counting the status down; if a command were lost, the keyboard and mouse stay as the BIOS left them. Cost: 180 more bytes, run once; boot 1,818 x86 dearer (measured in the simulator, 8,144,315 → 8,146,133). Still open: no real 8042 has been tried.

## 19.1: Waiting for exactly `0x1D` would make an idle poll 28% cheaper [Resolved]

A `,`, 29 `-` and a loop on the result (`,-----------------------------[,-----------------------------]`) polls until the status is exactly `0x1D`: 510 x86 per idle poll instead of 707 (measured in the simulator, 16 Dec, on QEMU's two values only), and 12 bytes fewer. It is not the same job: any other status (another machine's idle value, a mouse byte's `0x3D`) would wait for ever, where the code today reads a byte at once. So `tools/compare` cannot call it equivalent on all inputs, and it was not applied. Spec `tools/compare/specs/os_wait.py` (candidate on branch `search/os-wait`, 9fece13; the 23 key scripts plus two cases with other status values, fixed before the run): "Not comparable", on the case where the controller's idle value is `0x14` (the candidate waits for ever). Worth deciding together with this issue. An idle poll's cost only sets how often the keyboard is looked at; nothing waits on it.
Applied (17 Dec, fc1257b), on top of the boot's commands (19), which make `0x1C`/`0x1D` the values to expect on an 8042. Spec `tools/compare/specs/os_wait.py`, rewritten for the new assumption (original 0e8f899, candidate fc1257b, the 38 key scripts of `os_cases.py`; the old `0x3D` and `0x14` cases are left out and the spec says why): "Mixed", 0.02% fewer x86 in total; cheaper on 3 (an idle poll 707 → 516 x86, measured, so "a with 50 idle polls" is 29,514 cheaper and the session 71,709), dearer on 35 by 48 x86 (re-run at 0fad7db with the 4 `CLOCK_B` scripts added: cheaper on 4, dearer on 38, same pattern) per key byte that is already waiting at the first poll (the scripts with no idle polls). In use a person types far slower than the shell polls, so nearly every key byte comes after many idle polls; the dearer case needs bytes arriving back to back. 12 more bytes. What changes: a controller that ignored the commands (idle `0x14`, ready `0x15`) now leaves the shell polling for ever with no key read (it looks hung, Esc included); before, it read port `0x60` on every poll and took the last byte again and again. Neither worked there.

# 20: `tools/build.py --report` and the profile ran an interactive program with no input, to the instruction limit [Resolved]

The simulator's `,` reads `0xFF` once a port's queue is empty, so a program waiting for keys either spins until the limit or reads `0xFF` as a key. Fixed (16 Dec): a kit program may set `SIM_INPUTS = {port: bytes}`; `tools/build.py` passes them to the profile run and to `--report`, says so in the report, and records them in `<name>.prof.json`.

# 21: The input line had no length limit; the 76th character broke home [Resolved]

On the roadmap's prototype, flag cells a few cells right of the cursor reached into home once the line held 76 characters, and wiped the keyboard status station. Fixed in `os/cranium.py` from the start (16 Dec; the user's choice for tonight: a full line refuses letters): a letter's case only marks a cell, and afterwards the cursor moves on only if the cell three columns on is not home's pad. Otherwise the letter is taken back and the `_` restored. The line holds 75 characters (columns 2 to 76), and the highest cell any flag uses is home's second cell, which is otherwise always 0. Tested with 74, 75, 76 and 80 letters: the row and home are as expected.

# 22: The OS sends to the first serial port without setting it up [Open]

`os/cranium.py` writes its banner to COM1 (port `0x3F8`) with no set-up of the serial chip (speed, data bits, FIFO). QEMU accepts the bytes as they are (measured: `tools/qemu.py` now saves them with `-serial file:`). Real hardware probably needs the chip's registers written first (from memory, not checked). Cheap to add when there is a real machine to test on: a few more port writes at boot.

# 23: Media keys typed letters in the shell [Resolved]

Keys outside the typewriter keys send `0xE0` and then a second byte, and for some keys that byte is a letter's: volume up is `0xE0 0x30` (`b`), mute `0xE0 0x20` (`d`), volume down `0xE0 0x2E` (`c`), and next track, previous track, play, stop, calculator and the browser's home key likewise. `os/cranium.py` ignored the `0xE0` and took the second byte as a key. Found on 16 Dec by sweeping every `0xE0 xx` in the simulator and confirmed in QEMU (`volumeup`, `audiomute`, `volumedown` typed `bdc`). Keypad Enter (`0xE0 0x1C`) worked as Enter by the same accident.
Fixed (16 Dec): `0xE0` is a case of the key switch. It waits for the next byte in the cursor's own station (made a station for port `0x64` for the wait) and drops it, except `0x1C`, keypad Enter, which does what Enter does (`OPEN-QUESTIONS.md` 32). *Since 17 Dec (5518134, the user's choice in `OPEN-QUESTIONS.md` 32): keypad Enter is dropped too, like every other `0xE0` key; 115 bytes fewer and a letter 67,106 → 64,746 x86 (measured, `tools/compare/specs/os_keypad_enter.py`: "Cheaper", never dearer, on the 37 scripts without keypad Enter).* `0x20` is added to the key byte before the switch, so `0xE0` is counted down as 0, the first case, instead of past all the others. Cost (measured, simulator): 421 more bytes in the main loop, and a letter costs 271,662 x86 instead of 262,406. Tests: `tests/test_cranium.py` `ExtendedKeys` (all 256 second bytes; QEMU with the media keys), and `Model`, random key sequences against a model written from the keyboard's side.

# 24: `time` trusts the clock chip to be in BCD, 24-hour mode [Resolved]

Low priority. `time` shows each nibble of the chip's bytes as a digit. QEMU's chip is in BCD, 24-hour mode, as most BIOSes leave it. In binary mode, or in 12-hour mode (bit 7 of the hours marks PM), the time would show wrong: `0x92` (2 PM in 12-hour mode) as `92`, a binary 59 (`0x3B`) as `3;`. Checked on all 256 values per register in the simulator (`OddSequences.test_time_shows_any_byte_as_two_nibbles`); nothing breaks, the digits are just wrong. Reading status register B (`0x0B`) would tell the modes apart.
Checked (17 Dec): under QEMU register B reads `0x02` (measured: write `0x0B` to port `0x70`, read `0x71`, in a small kit program): bit 1 set (24-hour), bit 2 clear (BCD), no interrupts, not in "set" mode. Register A read `0x26`, D `0x80` (battery good). Fixed (17 Dec): `time` reads B first and shows the time only if B is `0x02`, `0x03`, `0x0A` or `0x0B` (bits 0 and 3, daylight saving and square wave, do not change the format); any other value answers `?` and reads nothing more. That is cautious: a chip in the right mode with an interrupt bit set also answers `?`. B is only read, never written (on a real PC it is battery-backed, and changing the mode without converting the stored time would corrupt the clock). Cost (measured in the simulator against 160e157): 298 bytes, outside the key loop, so a letter is unchanged; every Enter about 3,064 x86 dearer (`help` 360,508 → 363,572), boot-then-Esc 1,532. Tests: `Clock.test_time_only_in_bcd_24_hour_mode` (all 256 values of B), and the `Model` test with random B values.

# 25: The boot cleared each blank character with 32 loop passes [Resolved]

`clear_screen` cleared every character cell after the title with `[-]`, and nearly all of them hold a blank (`0x20`) at boot: 32 passes each, 2.84 million x86 for the screen. Fixed (16 Dec, 7031331): 32 `-` first, then `[-]`, which finds 0 and does nothing; any other character still ends 0. Spec `tools/compare/specs/os_clear.py` (the 23 key scripts, QEMU's own start screen and a screen of every byte value, fixed before the run): "Mixed", cheaper on 24 of 25; dearer only on the screen of every byte value, by 979,262 (a 0 there takes 224 passes instead of none), which no BIOS leaves. Boot to Esc: 9,740,532 → 8,145,194 x86; from QEMU's start screen 9,969,054 → 8,370,176. 32 more bytes, run once. The roadmap's item 5.

# 26: Commands were known by their first letter: any line starting with `r` rebooted [Resolved]

`os/cranium.py` ran a command by its line's first letter (two for `help` and `halt`): `r` rebooted, `ti` showed the time, `helpx` ran `help` (`OPEN-QUESTIONS.md` 31; the roadmap's choice for the first night). The user chose whole words. Fixed (17 Dec, b5d2326): a line is a command only if it is exactly the word (no trailing space), matched by a switch per column built from a table of words, with one shared `?` for every miss. Columns where 3 or more switches can run are shifted down by `0x5F` first, which roughly halves the added bytes against a working sketch without the shift (1,298 instead of 3,028). A letter costs the same (the command code is outside the key loop); Enter about 17,500 to 20,000 x86 more (measured; figures in `OPEN-QUESTIONS.md` 31). Tests: `Shell.test_whole_words_only` (every command; every proper prefix, one-letter extension, swapped pair and trailing space answers `?` and does nothing else) and the `Model` test with the new rule.

# 27: `calc` gives a wrong answer, not "?", for a `-` right after `*` [Resolved]

Planned so (`ROADMAP.md` milestone 11, risks). `-` ends the product so far like `+` does and starts the next one at 255, so a `-` that follows `*` or `x` multiplies by the empty number 0 first: `2*-3` shows 253 (that is 0 - 3), where 2 × -3 wraps to 250. A `-` at the start works (`-3` shows 253, which is -3 wrapped), as does `+` at the start or end (`+` shows 0, `1+` shows 1). Telling "an operator right after an operator" apart costs a flag and a case or two (about 50 bytes, estimate), and 233 bytes are free.
Decided and fixed (18 Dec, the overnight test pass): a bug. The roadmap's rule is "no sign before a number" (decision 5), so `2*-3` must not show a number; and the same empty number made `1**2` show 0, `1--2` 255, `2*+3` 3, `2*` 0 and `1+` 1, all without a word. Rule now: every operator needs a number after it; only the first number may be left out, and is then 0, as for `calc ` alone (which shows 0, decision 3). So `2*-3`, `1**2`, `1+`, `2*`, `+`, `-` and `2+x` answer `?`; `-3` is still 253 and `*3` is 0. Unary minus is not added: it would need the same flag and more code to negate the next number. How: column 2's colour (`r`, a spare of the product, 0 between steps) carries "the last character was an operator" to the next step, where it is drained into `tmp`; an operator or the end that finds it set clears the prompt's colour cell (the `when` that runs `calc`, 1 until then), and the answer is shown only if that cell is still 1. Measured (simulator, against df64e70, direct runs: a behaviour change, so `tools/compare` would say "Not comparable"): 68 bytes more outside the key loop (165 free under the 16 KB test), Enter about 728 x86 dearer on every line (284,085 on an empty one), `calc 2+3*4` 539,114 (+4,090), `calc 200-45*3` 3,425,707 (+5,986), a letter unchanged. Tests: `Calc.EXPRESSIONS` and the test model (`calc_value`). `OPEN-QUESTIONS.md` 58.

# 28: One run of the whole suite failed once, on one test that was not identified [Open]

18 Dec, during the optimisation pass: `python3 -m unittest` on a tree that held the candidate of 1.2.1.1.13 (later committed as 6966863) ended `FAILED (failures=1, skipped=1)` after 181 tests. The output was cut to its last lines, so the test is not known. Simulator measurements (`figs.py` in the scratchpad, one process) ran beside it. Every module run alone right after passed, and so did the whole suite four times after (on that tree, at 6966863 and at eecf76f), and the 17 QEMU tests (`-k qemu -k no_gap`) five times in a row with a simulator measurement beside them each time. A test that depends on real time is the likeliest (`Clock.test_in_qemu` reads the clock chip's seconds), but that is a guess. Next time, keep the suite's whole output.

# 29: `help`'s line must fit one panel row: 74 characters, 52 used [Open]

`help` writes one line on row 22, and the reply's number sits 5 columns past the longest reply (`reply_col` in `os/cranium.py`, which raises past column 79). So `HELP` may be 74 characters; it is 52 with 11 words, and about four more words fit. This limit comes before any limit on bytes. Ways out: `help` shown from a disk sector, three rows (`OPEN-QUESTIONS.md` 40); or a second row written from code.
