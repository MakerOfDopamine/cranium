# 1: No CPU runs brainfuck natively, so something in x86 has to execute it [Open]

The BIOS only loads and jumps to x86 machine code. "Native brainfuck" therefore needs an x86 brainfuck interpreter or JIT. That makes the minimal x86 the bootloader *plus* a BF virtual machine, not the bootloader alone. Still to decide: how much the VM does (pure interpreter, or interpreter plus a JIT), and whether it fits in the 512-byte boot sector or needs a second stage.

## 1.1: Plain brainfuck has no way to reach hardware [Open]

Plain BF has only `+-<>[].,`. It cannot do port I/O (`in`/`out`), handle interrupts, read the disk, write to VGA memory or switch CPU modes. Every OS feature needs a bridge, and each choice puts more logic in x86:
- Memory-mapped tape: VGA text buffer, device registers and so on appear at fixed tape addresses.
- `.`/`,` as an I/O bus: a protocol over output and input bytes, e.g. a command byte followed by arguments.
- Extra opcodes: this stops being brainfuck.

## 1.2: "Memory as tape" needs a concrete definition [Open]

Questions to settle: cell width (8/16/32-bit), wrapping behaviour, CPU mode (real mode gives about 640 KiB; protected or long mode needs setup code in x86), what happens when the head moves left of cell 0, and whether the program is stored in the tape (self-modifying, so it can load other programs) or kept apart from it.

# 2: Toolchain is not installed [Open]

`qemu-system-i386`/`qemu-system-x86_64` and an assembler such as `nasm` are not on this machine, so nothing can be booted or tested yet.
