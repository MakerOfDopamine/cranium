"""Python side of the Cranium simulator (tools/sim/sim.c).

    from sim import Sim
    s = Sim(code)                       # code: bytes of brainfuck
    r = s.run()                         # one run from the boot state
    r = s.run({0x17E00: 5})             # ... with some cells set first
    rs = s.run_many([{...}, {...}])     # many runs in one go (fast)

Each result is a dict: stop ("halt", "halt-in-scan" or "limit"), ip, head, x86 (instructions
the boot sector would execute), x86_scan (the part spent matching brackets), scanned (bytes
looked at by bracket scans), fetch (count per instruction), routines ([x86, x86_scan] per
routine id), out ([port, value] pairs written with '.'), peek (the cell ranges asked for) and
failures (side-file checks that did not hold).
"""
import json
import os
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BIN = os.path.join(ROOT, "build", "sim")
SRC = os.path.join(HERE, "sim.c")


def ensure_built():
    if not os.path.isfile(BIN) or os.path.getmtime(BIN) < os.path.getmtime(SRC):
        os.makedirs(os.path.dirname(BIN), exist_ok=True)
        subprocess.run(["cc", "-O2", "-Wall", "-o", BIN, SRC], check=True)
    return BIN


class Sim:
    def __init__(self, code, meta=None, mem=None, peek=(), inputs=None, max_x86=None, profile=False):
        """meta: side-file text for the simulator (kit.Program.sim_meta()); mem: path of a
        1 MiB memory dump to start from; peek: [(addr, len)]; inputs: {port: bytes} for ','."""
        self.code = bytes(code)
        self.meta, self.mem, self.peek = meta, mem, list(peek)
        self.inputs, self.max_x86, self.profile = inputs or {}, max_x86, profile

    def run(self, cells=None):
        return self.run_many([cells or {}])[0]

    def run_many(self, jobs):
        ensure_built()
        with tempfile.TemporaryDirectory(prefix="cranium-sim-") as tmp:
            prog = os.path.join(tmp, "prog.b")
            with open(prog, "wb") as f:
                f.write(self.code)
            cmd = [BIN, prog]
            if self.meta:
                meta = os.path.join(tmp, "meta")
                with open(meta, "w") as f:
                    f.write(self.meta)
                cmd += ["--meta", meta]
            if self.mem:
                cmd += ["--mem", self.mem]
            if self.max_x86:
                cmd += ["--max", str(self.max_x86)]
            if self.profile:
                cmd += ["--profile"]
            for addr, n in self.peek:
                cmd += ["--peek", f"{addr}:{n}"]
            for port, data in self.inputs.items():
                cmd += ["--in", f"{port}:{bytes(data).hex()}"]
            text = "".join(" ".join(f"{a}={v}" for a, v in job.items()) + "\n" for job in jobs)
            r = subprocess.run(cmd, input=text, capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError(f"simulator failed: {r.stderr.strip()}")
        return [json.loads(line) for line in r.stdout.splitlines()]
