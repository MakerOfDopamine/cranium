"""Cost reports: run a kit program in the simulator and say what each routine costs."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sim import Sim  # noqa: E402


def simulate(prog, cells=None, **sim_args):
    """Run the program in the simulator with its side file. Returns the result dict."""
    return Sim(prog.code(), meta=prog.sim_meta(), **sim_args).run(cells)


def run_report(prog, result=None, **sim_args):
    """A table: one line per routine with its code size, how often it is inlined and the x86
    instructions it cost in this run (and how many of those were bracket scans)."""
    r = result or simulate(prog, **sim_args)
    rows = []
    for (name, size, calls), (x86, scan) in zip(prog.routines(), r["routines"]):
        if size or x86:
            rows.append((name, size, calls, x86, scan))
    rows.sort(key=lambda row: -row[3])
    total = r["x86"] or 1
    w = max(len(row[0]) for row in rows + [("routine",)])
    out = [f"{'routine':{w}}  {'bytes':>6}  {'inlined':>7}  {'x86 instructions':>16}  {'share':>6}  {'bracket scans':>13}"]
    for name, size, calls, x86, scan in rows:
        out.append(f"{name:{w}}  {size:6}  {calls:7}  {x86:16,}  {100 * x86 / total:5.1f}%  {scan:13,}")
    out.append(f"{'total':{w}}  {len(prog.code()):6}  {'':7}  {r['x86']:16,}  {'':6}  {r['x86_scan']:13,}")
    out.append(f"stopped by: {r['stop']}; bracket scanning is {100 * r['x86_scan'] / total:.1f}% of all instructions; "
               f"fetched {sum(r['fetch'].values()):,} brainfuck instructions")
    for f in r["failures"]:
        out.append(f"CHECK FAILED: {f}")
    return "\n".join(out)
