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
