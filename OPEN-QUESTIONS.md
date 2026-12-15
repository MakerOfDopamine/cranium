# Open questions

Decisions made without you while building the boot sector, the kit and "Hi" (15 Dec). Each says what I picked; tell me if you want another option. (The viewer has its own list in `tools/viewer/OPEN-QUESTIONS.md`.)

## Needs your decision

1. **Bracket scanning is already the biggest cost (ISSUES 1.2.1).** It is 49% of everything "Hi" executes and 75% of the counter example. You said to measure first and change the design if it is untenable. It is not untenable yet, but it grows with program size. The boot sector has 280 bytes free, so a faster bracket scheme might fit there. I changed nothing and set no threshold for "untenable": that line is yours to draw. Say if you want me to look into a faster scheme.
2. **Disk reads through `,` lose every other byte (ISSUES 1.1.2).** Measured, not guessed. Loading from disk in brainfuck still works if data is stored one useful byte per two disk bytes. The alternatives change the design (another device, or a 16-bit `,`).

## What I picked

3. **The head starts at `0x17E00`**, the first cell after the 64 KiB the boot sector loads. The viewer's test interpreter started it after the program's first `0x00` instead. A fixed address needs less x86, keeps the head away from the code, and lets the kit know every address at build time. `DESIGN.md` is updated.
4. **The disk image is still program, then zeros.** I considered letting the image carry ready-made data cells after the program. They would sit 650,000 cells from the screen, where moving them costs too much to be useful, so I left the design alone.
5. **The program on disk has no comments, spaces or newlines.** Each would cost 19 x86 instructions per pass. Names are in `build/<name>.lst.json`, which the viewer does not read yet (ISSUES 11).
6. **Compare order in the boot sector is `> < + - [ ] . ,`**, my guess at how often each runs. Earlier ones are cheaper (5, 7, 9, 11, ...). It should be re-ordered once there is real OS code to count.
7. **"Hi" is on screen row 9**, below the BIOS's boot messages, which are left as they are. Clearing the screen first would be 2,000 cells of work that nothing needs yet.
8. **The walk to the screen trusts what the BIOS leaves in memory** (zero RAM, colour byte `0x07`; ISSUES 3.2). Measured under QEMU's SeaBIOS and the viewer's SeaBIOS build only.
9. **The kit is a Python library, not a language** (as you chose). Loops are `with p.loop(cell):` blocks. It refuses a loop whose body was written assuming a cell value that the body itself changes, and tells you to call `forget()` first; that is deliberate, since such code is right on the first pass and wrong after.
10. **Kit limits:** no loop that ends on a different cell than it began (ISSUES 3.3), and no automatic choice of where cells go. Layout is by hand, guided by the cost report.
11. **Two example programs** in `examples/` (text to the debug port; a decimal counter). They are tests and reading material for how the kit is meant to be used, not part of the OS.
12. **`build/` is ignored by git.** Everything in it is rebuilt by `tools/build.py`; the simulator binary is compiled there on first use (needs `cc`).
13. **`tools/qemu.py --count`** makes QEMU log every instruction to a temporary file. Fine for short programs (the tests); a long run would write gigabytes.
14. **Viewer check.** I ran a third viewer on port 8767 with `build/disk.img`, checked through its API that the labels, the brainfuck panel, brainfuck stepping, the halt and "Hi" in screen memory all work, and stopped it. Your instances on 8765 and 8766 were not touched. To see it yourself, from the repo folder: `PORT=8767 tools/viewer/run.sh "$PWD/build/disk.img"` (the script needs the full path).
15. **Commit trailers.** Commits are authored by you (MakerOfDopamine) and end with a `Co-Authored-By: Claude` line and a session link, as this tool's settings ask. The viewer's list raised the same point (its item 13); say if you want them gone.
16. **The "do not build the boot sector yet" note** in my saved memory is removed, since you lifted the hold.

## Overnight 16 Dec: the OS build

Milestones 1 to 6 of `ROADMAP.md` were built overnight as `os/cranium.py` (build it with `tools/build.py os/cranium.py -o cranium`). The roadmap's own questions were answered for the night as you were told in the brief (kit additions allowed, a new `DESIGN.md` section, `os/hi.py` stays the default build, a full line refuses letters, the roadmap's choices for the screen, commands, idle status and no Shift). These are the further choices I made. Each is easy to undo.

17. **The line holds 75 characters (columns 2 to 76); the 76th letter is refused.** The cursor stops at column 77. A letter's case only adds to the cursor's cell and marks a cell; afterwards the cursor moves on only if the cell three columns on is not home's pad, otherwise the letter is taken back. Backspace, Enter and Esc still work on a full line. Nothing is shown when a letter is refused.
18. **Enter on an empty line empties the panel**, the same as `clear`. The roadmap left it open. The panel is wiped once on every Enter, before the command runs, rather than in each command's code (it would cost about 800 bytes per command in the main loop).
19. **Replies:** `help` lists `help ver clear halt reboot` on row 22 (one line); `ver` shows `Cranium 0.1` (the version number 0.1 is my pick); `halt` writes `halted` and stops; `reboot` writes nothing (the machine resets at once); anything else, including a line starting with a space or a digit, answers `?`.
20. **Reply text is written as short code, not straight runs.** Spaces are not written at all (the wiped cell's 0 shows as a blank), and the letters of a reply are made by one loop that adds a base to all of them at once, then a short run each. `DESIGN.md` rule 6 says straight runs are cheaper to *run*, and they are; but this code sits inside the main loop, where every byte is scanned on every key and the code runs only on Enter (the `tools/search` "L = 100" case). It cut the replies from 5,827 to 2,583 bytes and a letter's cost from 275,602 to 210,758 x86 (measured). Should this become a kit operation (`p.text(cells, s)`)?
21. **The title is written before the screen is cleared,** and the clearing walk starts just after it. The roadmap said to write the banner after the clear; doing it first saves about 8,000 bytes of straight `<`/`>` runs (run once).
22. **Kit additions (your answer to the roadmap's question 4):** `goto(cell)`, `walk(stride, lands_at)` for loops that move, and `scan`/`stride_walk` recording their landing as a write. One is a change of meaning: a scan that lands in another run-time frame than the head was in now forgets everything known about that frame (the cursor may have moved since it was last found). The old programs are byte-identical (`tools/compare/specs/kit_walk_*.py`, a new folder for such specs). Not added: a `switch` whose cases may write the switched cell (ISSUES 3.4); it was not needed.
23. **The roadmap's idle-poll figure was wrong:** 707 x86, not 354 (the prototype's Esc halted the run after half the polls it divided by). I corrected it in `ROADMAP.md`'s table with a note.
24. **Milestone 3's key probe is kept** as `build(probe=n)` (it shows raw scancodes in the cursor's colour, a hardware check), rather than deleted when echo replaced it.
25. **`tools/qemu.py` exits with status 1 when QEMU ends by itself** (a reset, e.g. after `reboot`), as for any run that did not halt. A crash that triple-faults looks the same.
26. **Not done, a lead:** the replies still pay for the trip from row 24 to row 22 and back in every command's code (about 3 KB of the 9.6 KB main loop). A command's case could instead leave a small code number by the input row, moved once to the panel with a `drain`, and a second switch there would write the text. Estimated 2 KB smaller, so about 20,000 x86 less per letter. Untested.
