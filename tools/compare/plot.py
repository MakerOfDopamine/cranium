"""Charts for a comparison, drawn only from the numbers in its result file.

Rules (README.md, "The charts"): every axis is linear and starts at zero; one unit per panel;
the original is always blue and the candidate always orange, on a dark surface; every bar carries its number; the
per-case panel shows all cases, sorted, so losses cannot hide; the caption says which commit
and inputs the picture is of.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

# A terminal look: dark surface, monospace type. The colours are slots 1 and 2 of the dataviz
# reference palette in their dark-surface steps, each with a dimmer step for "the part of this
# bar that is bracket scanning".
COL = {"original": "#338ced", "candidate": "#e76624"}
LIGHT = {"original": "#1c4a80", "candidate": "#7d3a18"}
BG, INK, INK2, GRID, AXIS, GREY = "#0d1117", "#e6edf3", "#8b949e", "#21262d", "#3d444d", "#6e7681"
TAG = {"cheaper": "CHEAPER", "dearer": "DEARER", "mixed": "MIXED", "same": "NO DIFFERENCE", "identical": "NOTHING COMPARED"}
matplotlib.rcParams["font.family"] = "monospace"
matplotlib.rcParams["font.monospace"] = ["DejaVu Sans Mono", "monospace"]
SIDES = ("original", "candidate")


def _num(x):
    return f"{x:,.0f}"


def _pct(a, b):
    return f"{(b - a) / a * 100:+.1f}%" if a else ""


def _style(ax, title, note=None):
    ax.set_title("// " + title, loc="left", fontsize=10.5, color=INK, fontweight="bold", pad=18 if note else 8)
    ax.set_facecolor(BG)
    if note:
        ax.text(0, 1.02, note, transform=ax.transAxes, fontsize=8, color=INK2, va="bottom")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.set_axisbelow(True)


def _hbars(ax, rows, unit):
    """rows: [(label, side, value, light part of value, text after the number)]; first row on top."""
    top = max((v for _, _, v, _, _ in rows), default=0) or 1
    for i, (label, side, v, light, extra) in enumerate(rows):
        y = len(rows) - 1 - i
        ax.barh(y, v - light, height=0.56, color=COL[side], edgecolor=BG, linewidth=1.5)
        if light:
            ax.barh(y, light, left=v - light, height=0.56, color=LIGHT[side], edgecolor=BG, linewidth=1.5)
        ax.text(v + top * 0.012, y, _num(v) + (f"   {extra}" if extra else ""), va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in reversed(rows)], color=INK)
    ax.set_xlim(0, top * 1.3)
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=8, integer=True))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: _num(x)))
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_xlabel(unit, fontsize=9, color=INK2)


def draw(r, path):
    """Draw the charts for result dict `r` (as read from compare_<name>.json) into `path`."""
    if not r.get("equivalent"):
        raise ValueError("no chart: the two versions do not do the same job, so there are no costs to draw")
    o, c = r["options"]["original"], r["options"]["candidate"]
    n = r["n_cases"]
    routines = list(o["routines"]) + [k for k in c["routines"] if k not in o["routines"]]
    panels = ["total", "bytes"] + (["loop"] if r["kind"] == "snippet" else []) \
        + (["routines"] if len(routines) > 1 else []) + (["cases"] if n > 1 else [])
    heights = {"total": 1.5, "bytes": 1.5, "loop": 1.5, "routines": 0.5 + 0.62 * len(routines), "cases": 3.0}
    hs = [heights[p] for p in panels]
    fig, axes = plt.subplots(len(panels), 1, figsize=(10.5, sum(hs) + 0.95 * len(panels) + 1.6),
                             gridspec_kw={"height_ratios": hs}, squeeze=False)
    fig.patch.set_facecolor(BG)
    ax = dict(zip(panels, axes[:, 0]))

    _style(ax["total"], "x86 instructions executed" + (f", summed over all {n} cases" if n > 1 else ""),
           "The dim end of each bar is the part spent matching brackets.")
    _hbars(ax["total"], [("original", "original", o["x86"], o["x86_scan"], ""),
                         ("candidate", "candidate", c["x86"], c["x86_scan"], _pct(o["x86"], c["x86"]))], "x86 instructions")

    _style(ax["bytes"], "Size of the code",
           "Size is not cost. Inside a loop, every byte makes each pass dearer.")
    _hbars(ax["bytes"], [("original", "original", o["bytes"], 0, ""),
                         ("candidate", "candidate", c["bytes"], 0, _pct(o["bytes"], c["bytes"]))], "bytes of brainfuck")

    if "loop" in ax:
        _style(ax["loop"], "If this code sat inside a loop: cost per pass (worked out, not run)",
               "Its own cost" + (" (average over the cases)" if n > 1 else "")
               + " plus, dim, what the loop's ] pays to scan back over it once.")
        _hbars(ax["loop"], [("original", "original", o["in_loop_per_pass"], o["scan_weight"], ""),
                            ("candidate", "candidate", c["in_loop_per_pass"], c["scan_weight"],
                             _pct(o["in_loop_per_pass"], c["in_loop_per_pass"]))], "x86 instructions per pass")

    if "routines" in ax:
        a = ax["routines"]
        _style(a, "Where the cost is, by routine" + (f" (summed over all {n} cases)" if n > 1 else ""),
               "Blue: original. Orange: candidate. Sorted by the original's cost.")
        routines.sort(key=lambda k: -o["routines"].get(k, [0, 0, 0])[1])
        top = max(max(o["routines"].get(k, [0, 0])[1], c["routines"].get(k, [0, 0])[1]) for k in routines) or 1
        for i, k in enumerate(routines):
            y = len(routines) - 1 - i
            x0, x1 = o["routines"].get(k, [0, 0, 0])[1], c["routines"].get(k, [0, 0, 0])[1]
            a.barh(y + 0.19, x0, height=0.34, color=COL["original"], edgecolor=BG, linewidth=1.5)
            a.barh(y - 0.19, x1, height=0.34, color=COL["candidate"], edgecolor=BG, linewidth=1.5)
            a.text(x0 + top * 0.012, y + 0.19, _num(x0), va="center", fontsize=8.5, color=INK)
            a.text(x1 + top * 0.012, y - 0.19, _num(x1) + "   " + _pct(x0, x1), va="center", fontsize=8.5, color=INK)
        a.set_yticks(range(len(routines)))
        a.set_yticklabels(list(reversed(routines)), color=INK)
        a.set_xlim(0, top * 1.3)
        a.set_ylim(-0.6, len(routines) - 0.4)
        a.xaxis.set_major_locator(MaxNLocator(nbins=8, integer=True))
        a.xaxis.set_major_formatter(FuncFormatter(lambda x, _: _num(x)))
        a.grid(axis="x", color=GRID, linewidth=0.8)
        a.set_xlabel("x86 instructions", fontsize=9, color=INK2)

    if "cases" in ax:
        a = ax["cases"]
        cc = r["case_counts"]
        _style(a, "Every case: candidate minus original",
               f"Above the line the candidate is dearer ({cc['dearer']} cases); below it, cheaper ({cc['cheaper']}); "
               f"on it, equal ({cc['same']}). Sorted, all {n} shown.")
        cases = sorted(r["cases"], key=lambda k: k["candidate"][0] - k["original"][0])
        d = [k["candidate"][0] - k["original"][0] for k in cases]
        if n <= 48:
            a.bar(range(n), d, width=0.7, color=GREY, edgecolor=BG, linewidth=1)
        else:
            a.fill_between(range(n), d, 0, step="mid", color=GREY, linewidth=0)
        a.axhline(0, color=INK, linewidth=0.8)
        if n <= 16:
            a.set_xticks(range(n))
            a.set_xticklabels([k["name"] for k in cases], rotation=30 if n > 6 else 0, ha="right" if n > 6 else "center")
        else:
            a.set_xticks([])
            a.set_xlabel(f"the {n} cases, from the candidate's best (\"{cases[0]['name']}\") "
                         f"to its worst (\"{cases[-1]['name']}\")", fontsize=9, color=INK2)
        span = max(max(d), 0) - min(min(d), 0) or 1
        a.set_ylim(min(min(d), 0) - span * 0.12, max(max(d), 0) + span * 0.12)
        a.set_xlim(-0.8, n - 0.2)
        a.text(0, d[0] - span * 0.02, _num(d[0]) if d[0] else "0", ha="left", va="top", fontsize=8.5, color=INK)
        a.text(n - 1, d[-1] + span * 0.02, f"{d[-1]:+,.0f}" if d[-1] else "0", ha="right", va="bottom", fontsize=8.5, color=INK)
        a.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:+,.0f}" if x else "0"))
        a.grid(axis="y", color=GRID, linewidth=0.8)
        a.set_ylabel("x86 instructions", fontsize=9, color=INK2)

    p = r["provenance"]
    fig.suptitle("$ compare " + r["name"], x=0.02, y=0.995, ha="left", va="top", fontsize=9, color=INK2)
    fig.text(0.02, 1 - 0.36 / fig.get_figheight(), r["what"], ha="left", va="top", fontsize=12.5, fontweight="bold", color=INK)
    tag = TAG.get(r["verdict"]["code"], r["verdict"]["code"].upper())
    verdict = fig.text(0.02, 1 - 0.74 / fig.get_figheight(), f"[{tag}]", ha="left", va="top", fontsize=9.5, fontweight="bold", color=INK)
    fig.canvas.draw()
    x = verdict.get_window_extent().x1 / fig.bbox.width + 0.012
    fig.text(x, 1 - 0.74 / fig.get_figheight(), r["verdict"]["text"], ha="left", va="top", fontsize=9.5, color=INK, wrap=True)
    cap = (f"Commit {str(p['commit'])[:7]}{' plus uncommitted or untracked files' if p['uncommitted_changes'] else ''}, {p['date'][:10]}. "
           f"{n} case{'s' if n != 1 else ''} from {p['spec_file'] or 'a spec built in code'}. "
           f"Original: {o['source']}. Candidate: {c['source']}.\n"
           "Costs are x86 instructions counted by tools/sim (a model of boot/boot.asm, checked against QEMU by the tests). "
           "They are not seconds.")
    fig.text(0.02, 0.012, cap, ha="left", va="bottom", fontsize=7, color=INK2, wrap=True)
    fig.tight_layout(rect=(0, 0.75 / fig.get_figheight(), 1, 1 - 1.15 / fig.get_figheight()), h_pad=2.2)
    fig.savefig(path, dpi=130, facecolor=BG)
    plt.close(fig)
    return path
