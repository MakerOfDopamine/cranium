"""python3 tools/compare SPEC.py [--no-chart]     (see tools/compare/README.md)"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import compare  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=compare.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", help="the comparison to run (a Python file; see above)")
    ap.add_argument("--no-chart", action="store_true", help="write the numbers only")
    ap.add_argument("--chart-from", action="store_true", help="SPEC is a compare_<name>.json: redraw its chart, run nothing")
    args = ap.parse_args()
    if args.chart_from:
        import json
        from compare.plot import draw
        with open(args.spec) as f:
            print(draw(json.load(f), os.path.splitext(args.spec)[0] + ".png"))
        return
    try:
        r, js, png = compare.run(args.spec, chart=not args.no_chart)
    except compare.CompareError as e:
        sys.exit(f"compare: {e}")
    print(compare.text_report(r))
    print(f"\nnumbers: {js}" + (f"\nchart:   {png}" if png else ""))
    sys.exit(0 if r["equivalent"] else 2)


if __name__ == "__main__":
    main()
