"""Compare two versions of a piece of brainfuck: the original and a candidate improvement.

    python3 tools/compare tools/compare/examples/set72.py

The rules this follows, and why, are in tools/compare/README.md. In short: both versions are
built and run in the same go, on the same declared inputs, in the same simulator; nothing about
cost is reported unless they behave the same on every input; and every input is shown, not
just the ones the candidate wins.

A comparison is a Python file (a "spec") with:

    WHAT = "one line: the job both versions do"
    def original():  ...        # returns a kit.Program, brainfuck as str/bytes, or at_commit(...)
    def candidate(): ...
    OBSERVE = [(address, length), ...]     # the cells that must end up the same
    CASES = [{"name": "...", "cells": {address: value}}, ...]   # optional; default: one run from boot
    INPUTS = {port: bytes}                 # optional: what ',' reads
                                           # (a case may add "inputs": {port: bytes} of its own,
                                           # for programs that read keys: one case per script)
    KIND = "snippet"                       # optional: also work out the cost inside a loop
    HEAD = False                           # optional: allow the head to end in different places
    MAX_X86 = 2_000_000                    # optional: stop a run after this many x86 instructions

It writes build/compare_<name>.json (every number) and build/compare_<name>.png (charts drawn
from that file only).
"""
import datetime
import hashlib
import importlib.util
import json
import os
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from sim import Sim  # noqa: E402

HALT_X86 = 21            # what the final 0x00 costs (tools/sim/sim.c, C_HALT); the same for both
SIDES = ("original", "candidate")


class CompareError(Exception):
    pass


class Built:
    """A program ready to run: its bytes, the kit's side file if any, and its routines."""

    def __init__(self, code, meta=None, routines=(), source="given as brainfuck"):
        self.code, self.meta, self.source = bytes(code), meta, source
        self.routines = [(n, b) for n, b in routines]       # (name, bytes of code), by routine id


def as_built(x):
    if isinstance(x, Built):
        return x
    if isinstance(x, str):
        x = x.encode()
    if isinstance(x, (bytes, bytearray)):
        return Built(x)
    if hasattr(x, "code") and hasattr(x, "sim_meta"):
        return Built(x.code(), x.sim_meta(), [(n, b) for n, b, _ in x.routines()], "built by the kit in this run")
    raise CompareError(f"an option must be a kit Program, brainfuck text or at_commit(...); got {type(x).__name__}")


_AT_COMMIT = """
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("prog", sys.argv[1])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
p = m.build(**json.loads(sys.argv[2]))
print(json.dumps({"code": p.code().hex(), "meta": p.sim_meta(), "routines": [[n, b] for n, b, _ in p.routines()]}))
"""


def at_commit(rev, path, **build_args):
    """The kit program `path` (relative to the repo) as commit `rev` builds it, with that
    commit's kit. Use this for the original when the improvement is a change to the kit or to
    the program itself: the old version is rebuilt now, never read from an old result."""
    sha = subprocess.run(["git", "-C", ROOT, "rev-parse", "--verify", rev + "^{commit}"],
                         capture_output=True, text=True)
    if sha.returncode:
        raise CompareError(f"no such commit: {rev}")
    sha = sha.stdout.strip()
    with tempfile.TemporaryDirectory(prefix="cranium-compare-") as tmp:
        tar = subprocess.run(["git", "-C", ROOT, "archive", sha], capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=tar, check=True)
        r = subprocess.run([sys.executable, "-c", _AT_COMMIT, os.path.join(tmp, path), json.dumps(build_args)],
                           capture_output=True, text=True, cwd=tmp)
        if r.returncode:
            raise CompareError(f"building {path} at {rev} failed:\n{r.stderr.strip()}")
    d = json.loads(r.stdout)
    return Built(bytes.fromhex(d["code"]), d["meta"], d["routines"], f"{path} at commit {sha[:7]}")


def load_program(path, **build_args):
    """The kit program `path` (relative to the repo) as the files on disk build it now."""
    full = os.path.join(ROOT, path)
    spec = importlib.util.spec_from_file_location("compare_prog_" + hashlib.sha1(full.encode()).hexdigest()[:8], full)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    b = as_built(m.build(**build_args))
    b.source = f"{path} as on disk now"
    return b


def load_spec(path):
    spec = importlib.util.spec_from_file_location("compare_spec", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for need in ("WHAT", "original", "candidate"):
        if not hasattr(m, need):
            raise CompareError(f"{path}: the spec must define {need}")
    return {
        "name": getattr(m, "NAME", os.path.splitext(os.path.basename(path))[0]),
        "what": m.WHAT, "original": m.original, "candidate": m.candidate,
        "observe": list(getattr(m, "OBSERVE", [])), "cases": list(getattr(m, "CASES", [{}])),
        "inputs": dict(getattr(m, "INPUTS", {})), "kind": getattr(m, "KIND", "program"),
        "head": getattr(m, "HEAD", True), "max_x86": getattr(m, "MAX_X86", None), "spec_file": path,
    }


def scan_weight(code):
    """x86 instructions a ']' of an enclosing loop spends scanning back over this code, once."""
    return sum(8 if b == 0x5D else 6 if b > 0x5B else 5 for b in code)


def _sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except OSError:
        return None


def provenance(spec_file=None):
    def git(*a):
        r = subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    changed = git("status", "--porcelain")      # untracked files count: nobody else has them
    return {
        "date": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "commit": git("rev-parse", "HEAD"),
        "uncommitted_changes": bool(changed),
        "sha1": {"tools/sim/sim.c": _sha(os.path.join(TOOLS, "sim", "sim.c")),
                 "boot/boot.asm": _sha(os.path.join(ROOT, "boot", "boot.asm")),
                 "tools/kit/__init__.py": _sha(os.path.join(TOOLS, "kit", "__init__.py")),
                 "spec": _sha(spec_file) if spec_file else None},
        "spec_file": os.path.relpath(spec_file, ROOT) if spec_file else None,
    }


def _case_name(case, i):
    if case.get("name"):
        return str(case["name"])
    cells = case.get("cells") or {}
    return ", ".join(f"0x{a:X}={v}" for a, v in cells.items()) if cells else ("from boot" if i == 0 else f"case {i}")


def compare(spec):
    """Run a comparison. `spec` is the dict load_spec returns (or one built by hand with the
    same keys; only what, original and candidate are required). Returns the result dict."""
    spec = {"name": "comparison", "observe": [], "cases": [{}], "inputs": {}, "kind": "program",
            "head": True, "max_x86": None, "spec_file": None, **spec}
    cases = spec["cases"] or [{}]
    built = {s: as_built(spec[s]()) for s in SIDES}
    def run_side(b):
        if not any(c.get("inputs") for c in cases):
            return Sim(b.code, meta=b.meta, peek=spec["observe"], inputs=spec["inputs"], max_x86=spec["max_x86"]) \
                .run_many([c.get("cells") or {} for c in cases])
        # a case with its own inputs: one simulator run per case, same inputs for both sides
        return [Sim(b.code, meta=b.meta, peek=spec["observe"], inputs={**spec["inputs"], **(c.get("inputs") or {})},
                    max_x86=spec["max_x86"]).run(c.get("cells") or {}) for c in cases]
    runs = {s: run_side(b) for s, b in built.items()}
    names = [_case_name(c, i) for i, c in enumerate(cases)]

    # 1. Do they do the same job? Nothing about cost is worked out until this passes.
    diffs, seen = [], False
    for name, a, b in zip(names, runs["original"], runs["candidate"]):
        for side, r in (("original", a), ("candidate", b)):
            if r["stop"] != "halt":
                diffs.append(f"{name}: the {side} did not reach its halt (stopped by: {r['stop']})")
            for f in r["failures"]:
                diffs.append(f"{name}: the {side} broke one of its own checks: {f}")
        if a["out"] != b["out"]:
            diffs.append(f"{name}: port output differs ({len(a['out'])} bytes from the original, {len(b['out'])} from the candidate)")
        for (addr, _), pa, pb in zip(spec["observe"], a["peek"], b["peek"]):
            for k, (x, y) in enumerate(zip(pa, pb)):
                if x != y:
                    diffs.append(f"{name}: cell 0x{addr + k:X} ends as {x} in the original and {y} in the candidate")
        if spec["head"] and a["head"] != b["head"]:
            diffs.append(f"{name}: the head ends at 0x{a['head']:X} in the original and 0x{b['head']:X} in the candidate")
        seen = seen or bool(a["out"]) or bool(b["out"])
    if not spec["observe"] and not seen:
        diffs.append("nothing to judge by: the spec lists no OBSERVE cells and neither version wrote to a port")

    result = {
        "name": spec["name"], "what": spec["what"], "kind": spec["kind"], "n_cases": len(cases),
        "observe": [list(o) for o in spec["observe"]], "head_must_match": bool(spec["head"]),
        "provenance": provenance(spec["spec_file"]),
        "options": {s: {"source": b.source, "bytes": len(b.code), "sha1": hashlib.sha1(b.code).hexdigest()}
                    for s, b in built.items()},
        "equivalent": not diffs, "differences": diffs[:50], "n_differences": len(diffs),
    }
    if diffs:
        result["verdict"] = {"code": "not-equivalent",
                             "text": "Not comparable: the two versions do not do the same job, so no costs are reported."}
        return result

    # 2. Costs, for every case.
    for s, b in built.items():
        xs = [r["x86"] for r in runs[s]]
        o = result["options"][s]
        o.update(x86=sum(xs), x86_scan=sum(r["x86_scan"] for r in runs[s]),
                 fetched=sum(sum(r["fetch"].values()) for r in runs[s]),
                 per_case={"min": min(xs), "median": statistics.median(xs), "max": max(xs)},
                 scan_weight=scan_weight(b.code))
        o["in_loop_per_pass"] = o["x86"] / len(xs) - HALT_X86 + o["scan_weight"]
        by_name = {}
        for i, (n, size) in enumerate(b.routines):
            e = by_name.setdefault(n, [0, 0, 0])
            e[0] += size
            for r in runs[s]:
                if i < len(r["routines"]):
                    e[1] += r["routines"][i][0]
                    e[2] += r["routines"][i][1]
        o["routines"] = {n: e for n, e in by_name.items() if e[0] or e[1]}
    result["cases"] = [{"name": n, "original": [a["x86"], a["x86_scan"]], "candidate": [b["x86"], b["x86_scan"]]}
                       for n, a, b in zip(names, runs["original"], runs["candidate"])]
    d = [c["candidate"][0] - c["original"][0] for c in result["cases"]]
    result["case_counts"] = {"cheaper": sum(x < 0 for x in d), "same": sum(x == 0 for x in d), "dearer": sum(x > 0 for x in d)}
    result["verdict"] = _verdict(result)
    return result


def _verdict(r):
    """The rule, fixed here before any comparison is run (README.md, "The verdict")."""
    a, b, n = r["options"]["original"]["x86"], r["options"]["candidate"]["x86"], r["case_counts"]
    pct = f"{abs(b - a) / a * 100:.1f}%" if a else "n/a"
    over = "" if r["n_cases"] == 1 else f" summed over {r['n_cases']} cases"
    if r["options"]["original"]["sha1"] == r["options"]["candidate"]["sha1"]:
        return {"code": "identical", "text": "Nothing was compared: the two versions are the same program, byte for byte."}
    if b == a and not n["dearer"] and not n["cheaper"]:
        return {"code": "same", "text": "No difference in cost."}
    if b < a and not n["dearer"]:
        return {"code": "cheaper", "text": f"The candidate is cheaper: {pct} fewer x86 instructions{over}, and never dearer."}
    if b > a and not n["cheaper"]:
        return {"code": "dearer", "text": f"The candidate is dearer: {pct} more x86 instructions{over}, and never cheaper."}
    which = "cheaper" if b < a else "dearer" if b > a else "equal"
    return {"code": "mixed", "text": f"Mixed: the candidate is {which} in total ({pct}{over}), "
            f"cheaper on {n['cheaper']} cases, dearer on {n['dearer']}, equal on {n['same']}."}


def text_report(r):
    """Every number of the comparison as plain text (the charts' table twin)."""
    out = [r["what"], r["verdict"]["text"], ""]
    if not r["equivalent"]:
        out += [f"  - {d}" for d in r["differences"]]
        if r["n_differences"] > len(r["differences"]):
            out.append(f"  ... and {r['n_differences'] - len(r['differences'])} more")
        return "\n".join(out)
    o, c = r["options"]["original"], r["options"]["candidate"]

    def row(label, x, y, pct=True):
        ch = f"{(y - x) / x * 100:+.1f}%" if pct and x else ""
        return f"{label:34}{x:>16,.0f}{y:>16,.0f}{y - x:>+16,.0f}{ch:>10}"
    out.append(f"{'':34}{'original':>16}{'candidate':>16}{'difference':>16}{'change':>10}")
    out.append(row(f"x86 instructions ({r['n_cases']} case{'s' if r['n_cases'] != 1 else ''})", o["x86"], c["x86"]))
    out.append(row("  of which bracket scanning", o["x86_scan"], c["x86_scan"]))
    out.append(row("brainfuck instructions fetched", o["fetched"], c["fetched"]))
    out.append(row("program bytes", o["bytes"], c["bytes"]))
    if r["n_cases"] > 1:
        for k in ("min", "median", "max"):
            out.append(row(f"x86 per case: {k}", o["per_case"][k], c["per_case"][k]))
        n = r["case_counts"]
        out.append(f"cases where the candidate is cheaper / equal / dearer: {n['cheaper']} / {n['same']} / {n['dearer']}")
    if r["kind"] == "snippet":
        out.append(row("inside a loop, per pass (worked out)", o["in_loop_per_pass"], c["in_loop_per_pass"]))
    names = list(o["routines"]) + [n for n in c["routines"] if n not in o["routines"]]
    if len(names) > 1:
        out += ["", "per routine (x86 instructions; bytes of code in brackets):"]
        for n in names:
            x, y = o["routines"].get(n, [0, 0, 0]), c["routines"].get(n, [0, 0, 0])
            out.append(row(f"  {n} [{x[0]} -> {y[0]}]", x[1], y[1]))
    worst = sorted(r["cases"], key=lambda k: k["original"][0] - k["candidate"][0])[:5]
    worst = [k for k in worst if k["candidate"][0] > k["original"][0]]
    if worst and r["n_cases"] > 1:
        out += ["", "cases where the candidate is dearer (worst first, at most 5):"]
        out += [row(f"  {k['name']}", k["original"][0], k["candidate"][0]) for k in worst]
    p = r["provenance"]
    out += ["", f"commit {str(p['commit'])[:7]}{' + uncommitted or untracked files' if p['uncommitted_changes'] else ''}; "
            f"original: {o['source']}; candidate: {c['source']}"]
    return "\n".join(out)


def run(spec_file, outdir=None, chart=True):
    """Run the spec, write build/compare_<name>.json and (if comparable) the .png. Returns
    (result, json path, png path or None)."""
    r = compare(load_spec(os.path.abspath(spec_file)))
    outdir = outdir or os.path.join(ROOT, "build")
    os.makedirs(outdir, exist_ok=True)
    base = os.path.join(outdir, "compare_" + r["name"])
    with open(base + ".json", "w") as f:
        json.dump(r, f)
    png = None
    if os.path.exists(base + ".png"):
        os.remove(base + ".png")             # never leave an older comparison's chart next to new numbers
    if chart and r["equivalent"]:
        from compare.plot import draw
        with open(base + ".json") as f:      # the chart is drawn from the file, not from memory
            png = draw(json.load(f), base + ".png")
    return r, base + ".json", png
