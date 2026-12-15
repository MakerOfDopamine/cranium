# Cranium

An operating system written in brainfuck. The only x86 is a brainfuck interpreter in the 512-byte boot sector; everything else runs as brainfuck on the bare (virtual) machine. See `DESIGN.md`.

So far it boots and writes "Hi" on the screen (`os/hi.py`). The OS itself, `os/cranium.py`, is being built milestone by milestone as `ROADMAP.md` lays out.

```
tools/build.py --report     # build/disk.img from os/hi.py, with a cost report
tools/qemu.py               # boot it in QEMU without a window and print the screen
tools/build.py os/cranium.py -o cranium --report   # the OS, as build/cranium.img
tools/qemu.py build/cranium.img
python3 -m unittest         # all tests (about a minute)
```

Needs `nasm`, `qemu-system-i386`, `python3` and a C compiler.

- `boot/boot.asm`: the boot sector (the interpreter).
- `tools/kit/`: the Python library the brainfuck is written with.
- `tools/sim/`: a simulator that counts what a program costs.
- `tools/compare/`: compares an original with a candidate improvement, fairly; its README is the procedure.
- `os/`: the OS's brainfuck, as kit programs. `examples/`: small kit programs to read.
- `ISSUES.md`: known problems. `OPEN-QUESTIONS.md`: decisions waiting for review.
