# 1: No CPU runs brainfuck natively, so something in x86 has to execute it [Progress]

The BIOS only loads and jumps to x86 machine code, so "native brainfuck" needs an x86 brainfuck interpreter.
Decided: the interpreter is the only acceptable x86, and it goes in the boot sector. The boot sector has 510 usable bytes; the interpreter is about 60–100 bytes and the BIOS disk load about 20 more, so it fits.

## 1.1: Plain brainfuck has no way to reach hardware [Resolved]

x86 has no "write to screen" instruction. Hardware is reached through memory-mapped I/O (e.g. VGA text at `0xB8000`) and port I/O (`in`/`out`: keyboard `0x60`, IDE `0x1F0–0x1F7`, serial `0x3F8`).
Decided: the tape is physical memory, which handles memory-mapped I/O. `.`/`,` become raw port out/in, with the port number in the two cells to the right of the head.

### 1.1.1: Port-level keyboard reads conflict with the BIOS keyboard interrupt [Resolved]

If interrupts stay on, the BIOS IRQ1 handler consumes bytes from port `0x60` before brainfuck can read them. Decided: the boot sector runs `cli` after loading the program, and brainfuck polls the hardware. No timer interrupts, so no preemptive multitasking.

## 1.2: "Memory as tape" needs a concrete definition [Resolved]

Decided: the program is stored on the tape; real mode (16-bit); 8-bit wrapping cells; tape = the 1 MB real-mode address space. The program loads at `0x7E00`, right after the boot sector, and the head starts just past the program's end. See `DESIGN.md`.

### 1.2.1: Program-on-tape forces runtime bracket matching [Open]

Code can modify itself, so `[`/`]` cannot be pre-matched; every jump scans for its partner. This is slow, but it is also the smallest interpreter.
Deferred: keep the runtime scan and measure. If performance is untenable, change the design.

### 1.2.2: The head can overwrite the IVT, BIOS data and the interpreter itself [Resolved]

With tape = raw memory there is no protection. Low memory (IVT `0x0000`, BDA `0x0400`) and the interpreter at `0x7C00` can all be clobbered. Accepted by the user as intended behaviour; brainfuck code must stay clear of these areas.

### 1.2.3: The head moving past 64 KiB needs segment handling [Resolved]

In real mode an offset register only spans 64 KiB. The interpreter must bump the segment register when the head crosses a boundary (a few bytes); the alternative is "unreal mode", a few dozen bytes.
Decided: bump the segment register on boundary crossings.

## 1.3: Halt condition is undecided [Resolved]

Decided: a `0x00` byte under the *instruction pointer* (not the data head) halts the machine completely (`cli; hlt`). The build tool rejects programs containing `0x00` and pads the end with zeros. A bracket scan that hits `0x00` also halts.

# 2: Toolchain is not installed [Resolved]

Needs `qemu-system-x86` and `nasm`. Installing requires sudo, so the user must run `sudo apt install -y qemu-system-x86 nasm`. An earlier attempt failed because the user's apt update setup was broken. After the user fixed it, NASM 2.16.01 and QEMU 8.2.2 (`qemu-system-i386`, `qemu-system-x86_64`) are installed and run.

# 3: Brainfuck has no indirect addressing [Open]

There is no "go to the address stored in this cell". Following a pointer means a loop that walks the head there cell by cell, so every OS data structure (process tables, file system, buffers) pays this cost. This is probably the hardest part of the whole OS design.
Policy: look for a pure-brainfuck approach first; if none is workable, loosen the constraints.

# 4: The assembly viewer has no access control [Open]

Low priority. The live viewer (`tools/viewer/`) serves its web page to the whole home network with no password, and anyone who can open it can control the QEMU virtual machine and read its memory. The user accepted this for now because nobody else uses the network. QEMU's own debug port must still listen on localhost only; the viewer is the only door in.

# 5: The assembly viewer disassembles linearly, so data inside code can show as instructions [Open]

Low priority. x86 can't be decoded backwards, and the viewer can't tell code from data on its own, so it decodes bytes in order from a known start. In the BIOS this is now mostly solved: the symbol files mark data (tables, strings, the option ROM header), and unnamed memory is shown as bytes. In the user's own boot sector or program, only zero padding, the `55 AA` boot signature and zero-terminated text are recognised; other data mixed into code still shows up as nonsense instructions. A fix would follow jumps from the entry point to find the code (recursive descent), or read data markers from the map file.

# 6: Cranium's build should write a symbol map for the assembly viewer [Open]

The viewer shows labels (`call print` instead of `call 0x4f`) only if a nasm map file sits next to the disk image: `disk.img` → `disk.map`. When the build tool is written, it should assemble the boot sector with a pre-included `[map all <image>.map]`, as `tools/viewer/run.sh` does for its test sector. The viewer assumes byte N of the image is at physical `0x7C00 + N`, which matches the load layout in `DESIGN.md`.

## 6.1: Cranium's build should also write a brainfuck settings file for the viewer's brainfuck view [Open]

The viewer's brainfuck view only appears for a disk image with a settings file next to it: `disk.img` → `disk.bf.json`. The file says which registers hold the brainfuck instruction pointer and the head (e.g. `DS:SI` and `ES:DI`) and names the interpreter's fetch point: a label in the map file where the instruction-pointer register points exactly at the next brainfuck instruction. `DESIGN.md` says both pointers are CPU registers but not which ones, so the real interpreter has to declare them this way, or the viewer has to learn them another way. The format is in `tools/viewer/bf.py`; the throwaway test interpreter's file is `tools/viewer/test/bf-boot.bf.json`.

# 7: The assembly viewer's "Run to boot sector" can run forever in a rare case [Open]

Low priority. The button is disabled once the CPU has been seen at 0x7C00, but the viewer only notices that at a stop. If the boot sector has already started but every stop since then landed elsewhere (for example Pause landing in the timer interrupt handler), the button stays enabled and pressing it runs until Pause.

# 8: Decisions made in the assembly viewer while the user was away need review [Open]

`tools/viewer/OPEN-QUESTIONS.md` lists the choices made during the overnight review rounds (protected-mode address display, one Start/Reset button, NASM-style text, unnamed memory shown as bytes, memory above 1 MiB, and others). Each says what was picked; the user should confirm or change them. Its second part lists the decisions made while building the first prototype of the brainfuck view (15 Dec), including that the viewer still running on port 8765 since before that work needs a restart to show it.

# 9: The viewer's own repo tracks `nohup.out`, a server log [Open]

Low priority. `tools/viewer/nohup.out` (committed before the brainfuck view) is a log from running the viewer in the background; it holds the machine's home-network address. It should probably be removed from the viewer repo and ignored. The viewer repo is never pushed, so nothing has leaked.

# 10: Brainfuck stepping in the viewer is slow over long stretches [Open]

Low priority. To step brainfuck, the viewer stops the CPU at the interpreter's fetch point for every byte the interpreter reads (about 2,000 bytes a second), and checks each one. Stepping over a long comment, or running to a far instruction, can take seconds to minutes; it gives up after 200,000 bytes. Making it fast needs the check done inside QEMU (a conditional breakpoint) or help from the interpreter.
