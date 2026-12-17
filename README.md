# Cranium

An operating system written in brainfuck. The only x86 is a brainfuck interpreter in the 512-byte boot sector; everything else runs as brainfuck on the bare (virtual) machine. See `DESIGN.md`.

`os/hi.py` boots and writes "Hi" on the screen. The OS itself, `os/cranium.py`, is built milestone by milestone as `ROADMAP.md` lays out: so far it clears the screen, lets you type a line (Backspace works) and runs it as a command: `help`, `ver`, `clear`, `time`, `mem`, `halt`, `reboot`, `echo` with an argument (`echo hello` shows `hello`), `ls` and `cat` for read-only files on the disk (`cat readme`), and `calc` (`calc 2+3*4` shows `14`). Esc also halts. The banner also goes to the debug port and the first serial port.

```
tools/build.py --report     # build/disk.img from os/hi.py, with a cost report
tools/qemu.py               # boot it in QEMU without a window and print the screen
tools/build.py os/cranium.py -o cranium --report   # the OS and its files, as build/cranium.img
tools/qemu.py build/cranium.img --keys h,e,l,p,ret,esc    # boot it and type "help", Enter, Esc
tools/qemu.py build/cranium.img --keys l,s,ret,esc        # list the files on its disk
python3 -m unittest         # all tests (about two minutes)
```

Needs `nasm`, `qemu-system-i386`, `python3` and a C compiler.

- `boot/boot.asm`: the boot sector (the interpreter).
- `tools/kit/`: the Python library the brainfuck is written with.
- `tools/sim/`: a simulator that counts what a program costs.
- `tools/compare/`: compares an original with a candidate improvement, fairly; its README is the procedure.
- `os/`: the OS's brainfuck, as kit programs. `examples/`: small kit programs to read.
- `ISSUES.md`: known problems. `OPEN-QUESTIONS.md`: decisions waiting for review.
