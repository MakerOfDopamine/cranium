import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from kit import Program, KitError  # noqa: E402,F401
from sim import Sim  # noqa: E402

BASE = 0x17E00      # where the head starts: zero RAM, used as the work area in these tests


def cells(p, n, names="abcdefgh"):
    return [p.cell(BASE + i, names[i]) for i in range(n)]


def run_many(p, jobs, n=8, **sim_args):
    """Run the program once per job (a dict cell-offset -> starting value). Returns for each
    job (final values of the n work cells, result dict). Fails on any side-file check failure."""
    sim = Sim(p.code(), meta=p.sim_meta(), peek=[(BASE, n)], **sim_args)
    out = []
    for job, r in zip(jobs, sim.run_many([{BASE + k: v for k, v in job.items()} for job in jobs])):
        if r["failures"] or r["stop"] != "halt":
            raise AssertionError(f"job {job}: stop={r['stop']} failures={r['failures']}")
        out.append((r["peek"][0], r))
    return out
