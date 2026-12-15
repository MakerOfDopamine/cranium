#!/usr/bin/env python3
"""Run a Cranium disk image in QEMU without a window.

    tools/qemu.py                    boot build/disk.img, wait for it to halt, print the screen
    tools/qemu.py build/x.img        the same for another image
    tools/qemu.py --dump mem.bin     also save the first megabyte of memory to a file
    tools/qemu.py --count            also count the x86 instructions the interpreter executed
                                     (slow: QEMU logs every instruction; short programs only)

As a library: boot(image, ...) returns a Result with the memory dump, the time taken and the
instruction count. The disk image is never written to (-snapshot).
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QEMU = "qemu-system-i386"
MEM = 0x100000


class Result:
    def __init__(self):
        self.halted = False       # the CPU reached hlt inside the boot sector
        self.eip = None
        self.seconds = None       # from starting QEMU to seeing it halted (includes the BIOS)
        self.mem = None           # bytes: the first megabyte, taken after the halt (or timeout)
        self.insns = None         # x86 instructions executed from bf_fetch to hlt (with count=True)
        self.debug_out = b""      # bytes the program wrote to port 0xE9

    def screen_text(self):
        """The 25 screen rows as text (characters only)."""
        rows = []
        for r in range(25):
            row = self.mem[0xB8000 + r * 160:0xB8000 + (r + 1) * 160:2]
            rows.append(row.decode("cp437").replace("\0", " ").rstrip())
        return rows


def _labels(image):
    """Label addresses from the nasm map file next to the image."""
    out = {}
    path = os.path.splitext(image)[0] + ".map"
    if os.path.isfile(path):
        with open(path) as f:
            for line in f:
                m = re.match(r"\s*([0-9A-F]+)\s+([0-9A-F]+)\s+(\S+)\s*$", line)
                if m:
                    out[m.group(3)] = int(m.group(1), 16)
    return out


def boot(image, timeout=60.0, count=False, extra=()):
    """Boot the image and wait until the CPU halts in the boot sector (or the timeout)."""
    res = Result()
    tmp = tempfile.mkdtemp(prefix="cranium-qemu-")
    dump, log, dbg = (os.path.join(tmp, n) for n in ("mem.bin", "exec.log", "e9.out"))
    cmd = [QEMU, "-display", "none", "-monitor", "stdio", "-snapshot", "-no-reboot", "-m", "16",
           "-drive", f"format=raw,file={image},if=ide,index=0,media=disk",
           "-debugcon", f"file:{dbg}"]
    if count:
        cmd += ["-accel", "tcg,one-insn-per-tb=on", "-d", "exec,nochain", "-D", log]
    cmd += list(extra)
    t0 = time.time()
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    os.set_blocking(p.stdout.fileno(), False)
    buf = b""

    def ask(text, wait=0.05):
        nonlocal buf
        buf = b""
        p.stdin.write(text.encode() + b"\n")
        p.stdin.flush()
        end = time.time() + 2.0
        while time.time() < end:
            time.sleep(wait)
            chunk = p.stdout.read()
            if chunk:
                buf += chunk
                if buf.rstrip().endswith(b"(qemu)"):
                    break
        return buf

    try:
        while time.time() - t0 < timeout:
            out = ask("info registers")
            m = re.search(rb"EIP=([0-9a-f]{8}).*?HLT=(\d)", out, re.S)
            if m and m.group(2) == b"1" and 0x7C00 <= int(m.group(1), 16) < 0x7E00:
                res.halted, res.eip = True, int(m.group(1), 16)
                break
            if m:
                res.eip = int(m.group(1), 16)
            if p.poll() is not None:
                break
            time.sleep(0.05)
        res.seconds = time.time() - t0
        ask(f'pmemsave 0 {MEM:#x} "{dump}"', wait=0.1)
        ask("quit")
    finally:
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        p.stdin.close()
        p.stdout.close()
    if os.path.isfile(dump):
        with open(dump, "rb") as f:
            res.mem = f.read()
    if os.path.isfile(dbg):
        with open(dbg, "rb") as f:
            res.debug_out = f.read()
    if count and os.path.isfile(log):
        res.insns = _count(log, _labels(image))
    for f in (dump, log, dbg):
        if os.path.isfile(f):
            os.remove(f)
    os.rmdir(tmp)
    return res


def _count(log, labels):
    """Instructions executed from the first arrival at bf_fetch up to and including hlt."""
    fetch = labels.get("bf_fetch")
    halt = labels.get("halt")
    if fetch is None or halt is None:
        raise RuntimeError("no map file with bf_fetch and halt next to the image")
    hlt_pc = halt + 1                      # halt: cli (1 byte), then hlt
    n, started = 0, False
    pat = re.compile(r"Trace \d+: \S+ \[[0-9a-f]+/([0-9a-f]+)/")
    with open(log, errors="replace") as f:
        for line in f:
            m = pat.search(line)
            if not m:
                continue
            pc = int(m.group(1), 16)
            if not started:
                if pc != fetch:
                    continue
                started = True
            if 0x7C00 <= pc < 0x7E00:
                n += 1
                if pc == hlt_pc:
                    break
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", nargs="?", default=os.path.join(ROOT, "build", "disk.img"))
    ap.add_argument("--dump", help="save the first megabyte of memory here")
    ap.add_argument("--count", action="store_true")
    ap.add_argument("--timeout", type=float, default=60.0)
    args = ap.parse_args()
    r = boot(args.image, timeout=args.timeout, count=args.count)
    print(f"halted: {r.halted} (EIP {r.eip:#x}) after {r.seconds:.2f} s including the BIOS")
    if r.insns is not None:
        print(f"x86 instructions from bf_fetch to hlt: {r.insns}")
    if r.debug_out:
        print(f"port 0xE9 output: {r.debug_out!r}")
    if r.mem:
        for i, row in enumerate(r.screen_text()):
            if row:
                print(f"screen row {i:2}: {row}")
        if args.dump:
            with open(args.dump, "wb") as f:
                f.write(r.mem)
    sys.exit(0 if r.halted else 1)


if __name__ == "__main__":
    main()
