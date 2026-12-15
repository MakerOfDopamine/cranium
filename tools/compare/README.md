# Comparing an original with an improvement

`tools/compare` answers one question: is this new version of some brainfuck cheaper than the old one? This file is the procedure, written before any improvement exists so that it cannot be bent to suit one. The tool enforces what it can; the rest is on whoever runs it.

```
python3 tools/compare tools/compare/examples/clear.py
```

It prints a table, and writes `build/compare_<name>.json` (every number) and `build/compare_<name>.png` (charts).

## What is measured

**Cost is the number of x86 instructions the boot sector executes**, as counted by the simulator (`tools/sim`). That is the measure the rest of the project uses (ISSUES 1.2.1).

- The simulator is exact and repeatable: the same program and inputs always give the same count. So there is no noise, no averaging over repeated runs and no error bars.
- It is a model of `boot/boot.asm`. `tests/test_calibrate.py` checks its counts against QEMU. If the tests fail, no comparison means anything until they pass.
- Instructions are not seconds. On a real CPU some instructions take longer than others. Say "fewer instructions", not "faster", unless it has been timed.
- Program size in bytes is reported beside cost but is not the cost. Shorter code is often dearer (see the `set72` example).

## The rules

### 1. Same job first

No cost is reported unless both versions do the same thing on every input. The tool checks, for every case:

- both reach their halt (a run cut off by the instruction limit, or one that halts inside a bracket scan, is a failure);
- neither breaks a check from the kit's side file;
- both write the same bytes to the same ports, in the same order;
- the cells listed in `OBSERVE` end with the same values;
- the head ends on the same cell (unless the spec says `HEAD = False`).

The two versions may use different scratch cells, so the tool cannot guess what matters. **You must list the cells that matter in `OBSERVE`.** List everything later code would read: the result, and any cell the job promises to leave as it found it. If nothing is listed and nothing is written to a port, the tool refuses.

If the versions differ, the tool says where, writes no costs and draws no chart.

**Same starting assumptions.** The checks above are about how a run ends. A version can also need something at the start that the other does not: in the `set72` example the loop version needs the cell to its right to be zero, and the 72 `+` version does not care. The simulator starts with zero memory, so this never shows by itself. State in `WHAT` what both versions may assume at the start. If only one version needs a cell to be zero, either the job really guarantees it (say so), or add cases where that cell is not zero; the version that relied on it will then fail the checks, as it should.

### 2. A fresh baseline

The original is built and run in the same go as the candidate: same simulator, same starting memory, same inputs. Never compare against a number from an earlier run, a commit message or a document. Those may come from a different kit, simulator or program.

- If the improvement is a change to the kit or to a program, the original is the same program built from the last commit before the change, named by its hash: `compare.at_commit("ff22dfd", "os/hi.py")`. The candidate is the files on disk: `compare.load_program("os/hi.py")`.
- Name the commit by its hash, not as `HEAD`. Once the improvement is committed, `HEAD` is the improvement, and the comparison would be of the new version against itself. If that ever happens the verdict says so ("the two versions are the same program, byte for byte").
- The simulator used is always the one on disk, for both. This tool does not compare two versions of the interpreter (`boot/boot.asm`); that needs both cost tables and is a different job.

### 3. The inputs are fixed before looking

Decide the cases (`CASES`) before running the candidate, and keep them when the result disappoints.

- Where the input is one cell, run all 256 values. For two cells, all 65,536 pairs is feasible.
- Where that is not possible, say in the spec which inputs were chosen and why.
- For a program that reads ports (keys), a case may carry its own `inputs` (`{"name": ..., "inputs": {port: bytes}}`): one case per script, run on both versions alike. `specs/os_cases.py` holds the OS's scripts, fixed before any candidate.
- Every case counts once in the total. That is an assumption: if in real use the cell nearly always holds a small number, a total over all 256 values misleads. Either choose cases that match real use and say so, or report the split and let the reader decide. The `clear` example shows this: its total says "4.7% cheaper", but the candidate is far dearer for small values.

### 4. Show everything

- Report the total, and the least, middle and greatest case.
- Always report how many cases got dearer, and the worst of them. The per-case chart shows every case, sorted.
- Report absolute numbers with every percentage. "50% cheaper" of 200 instructions is 100 instructions.

### 5. Context

A piece of code does not cost the same everywhere.

- **Inside a loop, size costs.** Each pass of a loop ends with a `]` that scans back over the whole body: about 5 x86 instructions per byte, per pass, for every loop the code sits inside. For a spec with `KIND = "snippet"` the tool works out "own cost plus being scanned over once". That is arithmetic for one loop, one level deep, with the code run on every pass. It is labelled "worked out, not run".
- **A part is not the whole.** Halving a routine that is 0.2% of the program saves 0.1%. When the claim is about a program, compare the whole program before and after (rule 2) and read the per-routine panel, which also shows whether a gain in one routine was paid for in another.
- **A snippet result is a lead, not a result.** Before changing the kit because a snippet won, put the snippet in the kit and compare a real program before and after.

### 6. The verdict

The wording is fixed in the code (`_verdict`) and is one of:

| Verdict | Means |
|---|---|
| Not comparable | The versions do not do the same job. No costs. |
| Nothing was compared | The two versions are the same bytes (see rule 2). |
| No difference | Equal on every case. |
| Cheaper | Lower total, and not dearer on any case. |
| Dearer | Higher total, and not cheaper on any case. |
| Mixed | Cheaper on some cases and dearer on others. The total and the counts are given; which matters is a judgment about real use (rule 3). |

"Better" is not a verdict. Cheaper in instructions can still be worse: longer, harder to read, or relying on something fragile.

### 7. What the simulator cannot see

The simulator starts from memory as measured under QEMU's SeaBIOS (zero RAM, a blank screen). Code that depends on what the BIOS leaves in memory, such as the walk to the screen (ISSUES 3.2), can pass here and fail on a machine. For such code, also boot the candidate with `tools/qemu.py` before believing the result.

### 8. Keep the evidence

The result file records the commit, whether there were uncommitted changes, and hashes of the simulator, the boot sector, the kit, the spec and both programs. When quoting a result, give the spec file and the commit so it can be re-run. A result from a tree with uncommitted or untracked files cannot be reproduced by anyone else, and its caption says so. To quote a result: commit the change and the spec, then re-run with the original still named by its hash (rule 2).

## The charts

Drawn from the result file only (`python3 tools/compare --chart-from build/compare_<name>.json` redraws one without running anything).

- Every axis is linear and starts at zero. No cut or logarithmic axes: they make small differences look large or large ones small.
- One unit per panel. Instructions and bytes are never on the same axis.
- Dark surface, monospace type. The original is always blue, the candidate always orange. The dim end of a bar is the part spent matching brackets.
- Every bar carries its number, and the candidate's bar its percentage change.
- The per-case panel shows candidate minus original for every case, sorted: above the line the candidate is dearer.
- The caption carries the commit, the date, the spec and where each version came from.
- The colours are the first two of the dataviz reference palette in its dark-surface steps, which is checked for colour-blind readers. I could not re-run that check here (it needs `node`, which is not installed). Nothing depends on colour alone: every bar is also named on the axis.

## Writing a spec

A spec is a Python file; the fields are listed at the top of `tools/compare/__init__.py`. Two demonstrations are in `examples/`. They show the method and are not findings about the kit:

- `set72.py`: 72 `+` against a multiply loop a third of the size. The short one costs more than twice as much.
- `clear.py`: `[-]` against `[+]` on all 256 values. A "mixed" result, where the total alone would mislead.

## Checklist before saying "this is cheaper"

1. `python3 -m unittest` passes.
2. `OBSERVE` lists every cell later code depends on.
3. The cases were chosen before the run and cover real use.
4. The original was built in this run (rule 2), not remembered.
5. The verdict is "Cheaper", or it is "Mixed" and the dearer cases are stated and argued.
6. For a kit change: a whole program was compared, not only the snippet.
7. For code that depends on BIOS memory: it was booted in QEMU too.
8. Both versions may assume the same things at the start, and `WHAT` says what.
9. The work is committed, the original is named by its hash, and the quoted result names the spec and the commit.
