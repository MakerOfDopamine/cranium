# Cranium design

An OS written in native brainfuck. The only x86 is the BIOS (not ours) and a brainfuck interpreter that lives in the boot sector.

## Decided

- **x86 footprint:** the 512-byte boot sector only. It loads the brainfuck program from the disk sectors that follow, runs `cli`, and starts interpreting. There is no second stage. It loads a fixed 64 KiB (128 sectors) in a single BIOS disk read; brainfuck can load more itself later through the disk ports.
- **CPU mode:** real mode (16-bit). Address space is 1 MB, of which about 600 KB is usable RAM.
- **Tape = physical memory.** Each cell is one byte of RAM at its real address, with 8-bit wrapping. Memory-mapped hardware, such as the VGA text buffer at `0xB8000`, is written with ordinary `+`/`-`.
- **One tape, two pointers:** there is a single tape (physical memory). The instruction pointer reads code from it; the head reads and writes data on it. Both are CPU registers in the interpreter, so there is no separate scratch tape. "Code" and "scratch" are just regions of the same memory, kept apart by convention.
- **Program on tape:** the brainfuck program sits in memory and may modify itself. It is loaded at `0x7E00`, directly after the boot sector.
- **Head start:** just past the end of the loaded program.
- **No memory protection:** the head can overwrite anything, including the IVT, BIOS data and the interpreter. This is intended.
- **Interrupts off:** after loading, brainfuck polls hardware itself. There is no timer, so there is no preemptive multitasking.
- **`.` and `,` are raw port I/O:** `.` writes the current cell to the 16-bit port number held in the next two cells to the right; `,` reads that port into the current cell. The port number is stored low byte first (x86 native order): for `0x3F8`, the cell right of the head holds `0xF8` and the next holds `0x03`.
- **Segment crossing:** the interpreter moves the segment register when the head crosses a 64 KiB boundary.
- **Halt:** a `0x00` byte under the instruction pointer stops the machine completely (`cli; hlt`). Every other non-brainfuck byte is skipped as a comment. The build tool rejects programs containing `0x00` and pads the end with zeros. A bracket scan that reaches `0x00` also halts, so a running-off-the-end or unmatched `[` stops cleanly.
- **Bracket matching:** scanned at runtime, because code can change. Revisit if performance is untenable (ISSUES 1.2.1).

## Pending

- Nothing open.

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
