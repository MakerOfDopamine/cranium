"""python3 tools/search [TASK ...] [--list] [--K N]       (see tools/search/__init__.py)

Runs the searches and prints one table per task. Writes build/search_results.json.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import search  # noqa: E402
from search import constants, show, tasks, walk  # noqa: E402


def family_result(task, fam, Ls=search.LS):
    """The same result shape as Task.search, for a family of candidates checked one by one."""
    ref, refbytes = task.ref_costs()
    out = {"task": task.name, "what": task.what, "tried": None, "correct": len(fam), "n_cases": len(task.cases),
           "Ls": Ls, "kit": task.describe(task.ref, ref, refbytes, ref, refbytes, Ls), "family": True}
    for L in Ls:
        rows = [task.describe(c, costs, nb, ref, refbytes, Ls) for c, costs, nb in fam]
        rows.sort(key=lambda d: (d[f"L{L}"]["objective"], d["bytes"]))
        out.setdefault("total", {})[L] = rows[:8]
        out.setdefault("never_dearer", {})[L] = [d for d in rows if d[f"L{L}"]["dearer"] == 0][:8]
    return out


def jobs():
    """name -> function returning a result dict."""
    j = {t.name: (lambda t=t: t.search()) for t in tasks.tasks()}
    j["copy"] = lambda: family_result(tasks.copy(), tasks.copy_family(_capped(tasks.copy())))
    j["monus"] = lambda: family_result(tasks.monus(), [f[:3] for f in tasks.monus_family(_capped(tasks.monus()))])
    j["carry"] = lambda: family_result(constants.carry_task(),
                                       constants.loop_family(_capped(constants.carry_task()), {1: -10, 4: 10}, [5, 6]))
    return j


def _capped(task):
    ref, _ = task.ref_costs()
    task.set_cap(task.cap_factor * max(ref) + 1000)
    return task


def table(r):
    k = r["kit"]
    lines = [f"== {r['task']}: {r['what']}",
             f"   cases: {r['n_cases']:,}; " + (f"programs tried: {r['tried']:,} (all up to {r['maxlen']} bytes), "
                                                f"correct: {r['correct']:,}" if r.get("tried") is not None else
                                                f"family of candidates, correct: {r['correct']:,}"),
             f"   {'':22}{'code':34}{'bytes':>6}{'mean x86':>10}{'max':>8}{'objective':>11}{'cheaper/dearer cases':>22}"]
    for L in r["Ls"]:
        lines.append(f"   L = {L}")
        o = k[f"L{L}"]
        lines.append(f"   {'kit':22}{k['code']:34}{k['bytes']:>6}{k['mean']:>10.1f}{k['max']:>8}{o['objective']:>11.1f}")
        rows = []
        for kind, label in (("never_dearer", "best, never dearer"), ("total", "best in total")):
            got = r[kind][str(L)] if str(L) in r[kind] else r[kind].get(L)
            best = got[0] if got else None
            if best is None or best[f"L{L}"]["objective"] >= k[f"L{L}"]["objective"] and not best[f"L{L}"]["cheaper"]:
                lines.append(f"   {label:22}nothing cheaper than the kit")
                continue
            rows.append((label, best))
        for label, d in rows:
            o = d[f"L{L}"]
            lines.append(f"   {label:22}{d['code']:34}{d['bytes']:>6}{d['mean']:>10.1f}{d['max']:>8}"
                         f"{o['objective']:>11.1f}{o['cheaper']:>11}/{o['dearer']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--table", action="store_true", help="print the tables from build/search_results.json; search nothing")
    args = ap.parse_args()
    j = jobs()
    if args.table:
        with open(os.path.join(search.ROOT, "build", "search_results.json")) as f:
            saved = json.load(f)
        for name, r in saved.items():
            if isinstance(r, dict) and "kit" in r and (not args.names or name in args.names):
                print(table(r), "\n")
        return
    if args.list:
        for t in tasks.tasks() + [tasks.copy(), tasks.monus(), constants.carry_task()]:
            print(f"{t.name:16} {t.what}\n{'':16} allowed cells {t.allowed}, zero on entry {list(t.zero)}, "
                  f"head {t.h0} -> {t.hend}, kit: {show(t.ref)}")
        return
    results = {}
    for name in args.names or list(j):
        t0 = time.time()
        r = j[name]()
        r["seconds"] = round(time.time() - t0, 1)
        results[name] = r
        print(table(r), f"\n   ({r['seconds']} s)\n", flush=True)
    if not args.names:
        results["direction"] = {str(L): rows for L, rows in constants.direction_table().items()}
        c = walk.candidates(walk.start_memory(), max_bytes=2399)
        results["walk"] = c[:20]
        cur = next(d for d in c if d["k"] == 1 and d["s"] == 512)
        print(f"== walk (program under 2,400 bytes): now k=1 s=512 {cur['x86']:,} x86; best k={c[0]['k']} s={c[0]['s']} "
              f"{c[0]['x86']:,} x86, {c[0]['bytes']} bytes")
    path = os.path.join(search.ROOT, "build", "search_results" + ("" if not args.names else "_" + "_".join(args.names)) + ".json")
    with open(path, "w") as f:
        json.dump(results, f, indent=1)
    print("numbers:", path)


if __name__ == "__main__":
    main()
