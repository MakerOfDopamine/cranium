#!/usr/bin/env python3
"""Build Cranium's disk image.

    tools/build.py                 build os/hi.py (the default program) into build/disk.img
    tools/build.py os/other.py     build another kit program
    tools/build.py prog.b -o x     build a plain brainfuck file into build/x.img

A kit program is a Python file with a function build() that returns a kit.Program. A program
that reads ports (the keyboard) may also set SIM_INPUTS = {port: bytes}: what ',' reads in the
simulator runs below (the profile and --report). Without it every ',' reads 0xFF, and a
program that waits for a key spins until the instruction limit. It may also set DISK_TAIL =
bytes: what goes on the disk after the 64 KiB program, from sector 129 on (whole sectors of 512
bytes), for a program that reads the disk through its ports (ISSUES 1.1.2.3). The boot sector
still loads only the 64 KiB after itself.
Next to the image this writes what the viewer (tools/viewer) looks for:
    <name>.map       the boot sector's labels (from nasm)
    <name>.bf.json   which registers hold the brainfuck instruction pointer and the head
and for kit programs
    <name>.b         the brainfuck program exactly as it is on the disk
    <name>.lst.json  names for it: which routine each byte belongs to, the program line (and
                     kit operation) that emitted it, where the head is expected to be, the
                     cell values the code relies on, and the names of the cells it uses
    <name>.prof.json what one run in the simulator cost (tools/sim): per program byte, how
                     often it was fetched and its x86 instructions; per routine; port output.
                     The run stops at the halt, or after PROFILE_MAX x86 instructions
"""
import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

PROGRAM_MAX = 0x10000 - 1     # at least one 0x00 must follow the program inside the 64 KiB load
BF_JSON = {"ip": "DS:SI", "head": "ES:DI", "fetch": "bf_fetch", "program": "0x7E00"}


class BuildError(Exception):
    pass


def check_program(code: bytes):
    if b"\0" in code:
        raise BuildError(f"the program has a 0x00 byte at offset {code.index(0)}; "
                         "0x00 halts the machine (DESIGN.md)")
    if len(code) > PROGRAM_MAX:
        raise BuildError(f"the program is {len(code)} bytes; the boot sector loads 64 KiB "
                         f"and needs a 0x00 after the program, so the limit is {PROGRAM_MAX}")


def load_kit_module(path):
    spec = importlib.util.spec_from_file_location("cranium_program", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "build"):
        raise BuildError(f"{path} has no build() function")
    return mod


def load_kit_program(path):
    return load_kit_module(path).build()


def sim_inputs(mod):
    """The program's test inputs for the simulator ({port: bytes}), if it names any."""
    return dict(getattr(mod, "SIM_INPUTS", None) or {})


SECTOR = 512


def disk_tail(mod):
    """What the program puts on the disk after itself (bytes), if anything."""
    tail = bytes(getattr(mod, "DISK_TAIL", None) or b"")
    if len(tail) % SECTOR:
        raise BuildError(f"DISK_TAIL is {len(tail)} bytes, not whole sectors of {SECTOR}")
    return tail


def build_image(code: bytes, name="disk", outdir=None, listing=None, tail=b""):
    """Assemble boot sector + program into <outdir>/<name>.img, then append `tail` (whole
    sectors: the disk from sector 129 on). Returns the image path."""
    outdir = outdir or os.path.join(ROOT, "build")
    os.makedirs(outdir, exist_ok=True)
    check_program(code)
    base = os.path.join(outdir, name)
    with open(base + ".b", "wb") as f:
        f.write(code)
    inc = base + ".map.inc"
    with open(inc, "w") as f:
        f.write(f"[map all {base}.map]\n")
    r = subprocess.run(["nasm", "-f", "bin", "-P", inc, f"-DPROGRAM='{base}.b'",
                        os.path.join(ROOT, "boot", "boot.asm"), "-o", base + ".img"],
                       capture_output=True, text=True)
    os.remove(inc)
    if r.returncode:
        raise BuildError("nasm failed:\n" + r.stderr)
    if tail:
        if len(tail) % SECTOR:
            raise BuildError(f"the disk tail is {len(tail)} bytes, not whole sectors of {SECTOR}")
        with open(base + ".img", "ab") as f:
            f.write(tail)
    with open(base + ".bf.json", "w") as f:
        json.dump(BF_JSON, f, indent=2)
        f.write("\n")
    # The kit's side files belong to one program: say which (the viewer checks), and never leave
    # an older program's files next to a new image.
    for ext in (".lst.json", ".prof.json"):
        if os.path.exists(base + ext):
            os.remove(base + ext)
    if listing is not None:
        with open(base + ".lst.json", "w") as f:
            json.dump({**listing, "program_sha1": hashlib.sha1(code).hexdigest()}, f)
    return base + ".img"


PROFILE_MAX = 200_000_000


def write_profile(prog, path, inputs=None):
    """Run the program in the simulator (with inputs {port: bytes} for ',') and write what it
    cost, for the viewer."""
    from kit.report import simulate
    r = simulate(prog, profile=True, max_x86=PROFILE_MAX, inputs=inputs)
    keep = ("stop", "x86", "x86_scan", "scanned", "fetch", "routines", "out", "profile", "failures")
    with open(path, "w") as f:
        json.dump({**{k: r[k] for k in keep}, "max_x86": PROFILE_MAX,
                   "inputs": {str(port): bytes(data).hex() for port, data in (inputs or {}).items()},
                   "program_sha1": hashlib.sha1(prog.code()).hexdigest()}, f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", default=os.path.join(ROOT, "os", "hi.py"))
    ap.add_argument("-o", "--name", default="disk", help="output name inside build/ (default: disk)")
    ap.add_argument("--report", action="store_true", help="run the program in the simulator and print its cost report")
    args = ap.parse_args()
    try:
        inputs, tail = None, b""
        if args.source.endswith(".py"):
            mod = load_kit_module(args.source)
            prog, inputs, tail = mod.build(), sim_inputs(mod), disk_tail(mod)
            code, listing = prog.code(), prog.listing()
        else:
            prog, listing = None, None
            code = open(args.source, "rb").read()
        img = build_image(code, args.name, listing=listing, tail=tail)
        if prog is not None:
            write_profile(prog, os.path.splitext(img)[0] + ".prof.json", inputs)
    except BuildError as e:
        sys.exit(f"build failed: {e}")
    print(f"{img}: boot sector + {len(code)} bytes of brainfuck" +
          (f", then {len(tail) // SECTOR} sectors of data" if tail else ""))
    if args.report and prog is not None:
        from kit.report import run_report
        if inputs:
            print("simulator inputs: " + ", ".join(f"port {port:#x}: {len(data)} bytes" for port, data in inputs.items()))
        print(run_report(prog, inputs=inputs))


if __name__ == "__main__":
    main()
