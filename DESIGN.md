# Cranium design

An OS written in native brainfuck. The only x86 is the BIOS (not ours) and a brainfuck interpreter that lives in the boot sector.

## Decided

- **x86 footprint:** the 512-byte boot sector only. It loads the brainfuck program from the disk sectors that follow, runs `cli`, and starts interpreting. There is no second stage.
- **CPU mode:** real mode (16-bit). Address space is 1 MB, of which about 600 KB is usable RAM.
- **Tape = physical memory.** Each cell is one byte of RAM at its real address, with 8-bit wrapping. Memory-mapped hardware, such as the VGA text buffer at `0xB8000`, is written with ordinary `+`/`-`.
- **Program on tape:** the brainfuck program sits in memory and may modify itself. It is loaded at `0x7E00`, directly after the boot sector.
- **Head start:** just past the end of the loaded program.
- **No memory protection:** the head can overwrite anything, including the IVT, BIOS data and the interpreter. This is intended.
- **Interrupts off:** after loading, brainfuck polls hardware itself. There is no timer, so there is no preemptive multitasking.
- **Bracket matching:** scanned at runtime, because code can change. Revisit if performance is untenable (ISSUES 1.2.1).

## Pending

- **Meaning of `.` and `,`** (ISSUES 1.1): raw port I/O, or the standard print/read meaning.
- **Crossing 64 KiB segment boundaries** (ISSUES 1.2.3).
- **Halt condition:** proposed, a `0x00` byte in the instruction stream halts. Every other non-brainfuck byte is skipped as a comment.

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

## First milestone

Boot in QEMU; the boot sector loads a brainfuck program that writes "Hi" to the screen.
