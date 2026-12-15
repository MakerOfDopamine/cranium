# Searching for cheaper building blocks

`tools/search` looks for brainfuck that does the same job as one of the kit's building blocks for fewer x86 instructions. It reports what it finds, and also what it does not find.

```
python3 tools/search              # every task; tables, and build/search_results.json (about 15 minutes)
python3 tools/search clear when_b2
python3 tools/search --list       # the tasks and their contracts
python3 tools/search --table      # the tables again, from build/search_results.json
python3 -m unittest tests.test_search
```

## What it measures

**Cost** is x86 instructions executed by the boot sector, with the tables of `tools/sim` (`fastbf.c` copies them; `tests/test_search.py` checks the two agree on the kit's code, on every winner below and on 300 random programs). Not length.

**Objective** = own x86 cost (mean over the cases) + L × program bytes:

| L | where the code sits |
|---|---|
| 0 | run once, outside any loop |
| 5 | inside one loop, run on every pass (each byte is scanned again by the loop's `]`, 5 x86 per byte) |
| 100 | inside a loop but run on about one pass in ten, like the counter's carry: scanned about ten times per run, forwards when skipped and backwards by the loop |

Each task has two rankings: the best **never dearer** than the kit on any input (that gives a "Cheaper" verdict in `tools/compare`), and the best **in total** (often "Mixed": cheaper on some inputs, dearer on others).

**Correctness** is checked on every input: all 256 values of one input cell, all 65,536 pairs of two. A run that costs more than 4 × the kit's dearest case + 1,000 is stopped, which is how endless loops are rejected. That also drops any candidate that is that dear on even one input, so "best in total" means the best among candidates that never cost more than that.

**Contracts** come from the kit's code (`tasks.py` builds each reference with the kit itself). A task says which cells the code may test or change, which are zero on entry, what every cell holds at the end and where the head ends. A candidate that touches any other cell is rejected, so nothing can rely on a zero cell the kit's version does not need. `test()`'s and `when()`'s bodies are **holes**. A hole has the length of a real body (skipping it costs the scan), it is promised what the kit promises a body, and it may change what a body may change. The code after a hole may not test or change those cells.

**What is enumerated** is every program over `><+-[]` (and the holes) up to a length, at least the kit's own length (lengths count a hole as one symbol, so the kit's `test` with both bodies is 14 symbols and, with 2-byte bodies, 16 bytes), skipping only programs with an adjacent `+-`, `-+`, `<>`, `><`, `[]` or `][`, with brackets nested more than two deep, or with a run longer than the task allows. Some jobs are too long to enumerate: copy (19 bytes), monus (25), the counter's carry (28), constants (up to 128), and the walk (2,000+). For those the tool checks a **family** instead: every arrangement of drain loops for copy; every correct `test` shape the search found, with monus's bodies, for monus; every multiply loop for constants; every stride and starting offset for the walk. `switch` is not searched: the kit's two-case switch is already 32 symbols, far beyond what can be enumerated, and it is built from `when` and constants, which were searched. A family result says nothing about code outside the family.

## Results

Run on 15 Dec at commit df4724c (main). The full tables are at the end; this is the summary.

### Per task (main's kit)

| Task | The kit emits | Best found | x86 (mean) before → after | Bytes | Verdict (spec) |
|---|---|---|---|---|---|
| clear | `[-]` | never dearer: nothing cheaper. In total: `[+[+]]` (L=0), `[+]` (L=5, 100) | 5,352.1 → 5,094.3 | 3 → 6 | Mixed (`search_clear_peel.py`) |
| set N on a zero cell; known A to known B | a `+` or `-` run, cheaper side | L=0: nothing can be cheaper (proof in `constants.py`). L>0: the other side for d = 137..140 (L=5), 130..140 (L=100) | d=140, L=5: 1,960 → 1,856 per pass | 140 → 116 | Dearer run once; −5.3% per pass in a loop, worked out (`search_direction.py`) |
| drain, distance ±1, +2 | `[->+<]` | nothing cheaper (20,916 programs up to 10 bytes) | 9,927.2 | 6 | none |
| copy | `[->+>+<<]>>[-<<+>>]` | never dearer: nothing cheaper (128 correct drain-loop copies). In total: `[+>>+<<]>>[+<<+>+>]` | 27,234.7 → 26,724.7 | 19 → 19 | Mixed (`search_copy_up.py`) |
| when | `[{body}[-]]` | never dearer: nothing cheaper. In total: `[{body}[+]]` | 5,380.0 → 5,125.0 | 7 → 7 | not run: the same trade as clear |
| test, both bodies | `>+<[>-{then}]>[-{else}>]` | `[>{then}>+<]>-[+{else}>]`, never dearer (5.2 billion programs up to 14 symbols; 4 correct) | 112.0 → 111.99 (2 less when the cell is 0) | 16 → 16 | see the branch below |
| test, else only (the counter) | `>+<[>-]>[-{else}>]` | `[>>+<]>-[+{else}>]` (7.1 billion programs up to 15 symbols) | as above | 14 → 14 | Cheaper, on 1 case of 256 (below) |
| test, then only | `>+<[>-{then}]>[->]` | `[>{then}>+<]>-[+>]` | as above | 14 → 14 | |
| decrement and test (the counter's bump) | `->+<[>-]>[-{else}>]` | `-[>>+<]>-[+{else}>]` (1.5 billion up to 14 symbols); the same with a 140-byte body | 123.0 → 122.99 | 15 → 15 | Cheaper, on 1 case of 256 (below) |
| the counter's carry (L=100) | `<<<<---------->>>++++++++++>` | `++[-<<<<----->>>+++++>]` (multiply loop on the test's flag: it needs a zero cell the kit's runs do not, so it is like-for-like only where one is guaranteed, as in `test()`'s else-body) | 248 → 485 | 28 → 23 | Dearer as a snippet (`search_carry.py`); cheaper in the whole counter (below) |
| monus | `[->>+<[>-<->]>[->>+<]<<<]` | family (each `test` shape found, with monus's bodies, redundant moves removed): `[->[->>+<]>-[+>>+<]<<<]`, cheaper on all 65,536 pairs | 41,106.7 → 38,311.6 | 25 → 23 | Cheaper (below) |
| switch | built from `when` and constants | not searched (too long to enumerate; see above) | | | |

### Changes made on branches, waiting for a decision

None of these is on main. Each branch is on top of main, and its specs name the main commit before the change as the original. The spec files named in this section exist only on their branches.

**1. `kit.test()`** (branch `search/test-shape`). Two commits, kept apart because only the first is what the search found:

- *a. The shape the search found*, with the then-body on cell+1 as before. Same bytes, 2 x86 cheaper when the tested cell is zero, never dearer. On its own it gives the 2-x86 results below; monus barely changes, because the kit still emits the `>` to cell+1 and monus's then-body moves straight back.
- *b. A change made by hand*: the then-body starts on the tested cell. The kit emits every move itself, so for bodies made of kit operations this only drops moves that cancel (monus's `><`); the monus family above finds the same 23-byte monus by removing those moves. It is a contract change: a then-body written with `raw()` that assumes the head on cell+1 would break. No program has such a body.

Commit a (dd6e3a1), original de18db5 (main):

| Spec | Verdict (quoted) |
|---|---|
| `search_test_both.py` | The candidate is cheaper: 6.6% fewer x86 instructions summed over 256 cases, and never dearer. (181 → 169 per case, 22 → 20 bytes: with spare marked last, the then-body's moves run on to it instead of back) |
| `search_test_else.py` | The candidate is cheaper: 0.0% fewer x86 instructions summed over 256 cases, and never dearer. (2 x86 less on 1 case) |
| `search_dec_test.py` | The candidate is cheaper: 0.0% fewer x86 instructions summed over 256 cases, and never dearer. (2 x86 less on 1 case) |
| `search_monus.py` | The candidate is cheaper: 0.2% fewer x86 instructions summed over 65536 cases, and never dearer. |
| `search_counter_test.py` | The candidate is cheaper: 0.0% fewer x86 instructions, and never dearer. (289,947 → 289,921: 26 x86) |
| `search_hi_test.py` | Nothing was compared: the two versions are the same program, byte for byte. |

Commit b (6b4531b), original dd6e3a1 (commit a):

| Spec | Verdict (quoted) |
|---|---|
| `search_monus.py` | The candidate is cheaper: 6.6% fewer x86 instructions summed over 65536 cases, and never dearer. (25 → 23 bytes; together with a, 6.8% against main) |
| `search_test_both.py` | Nothing was compared: the two versions are the same program, byte for byte. |
| `search_counter_test.py` | Nothing was compared: the two versions are the same program, byte for byte. |

No program uses monus yet, so its 6.8% is a snippet number.

**2. The counter's carry as a loop** (branch `search/counter-carry`, commit 07776ac, original b3069ad). This is a change to `examples/counter.py`, not to the kit. The kit cannot make this choice itself, because it does not know how often a piece of code runs compared with how often it is scanned.

| Spec | Verdict (quoted) |
|---|---|
| `search_counter_carry.py` | The candidate is cheaper: 2.6% fewer x86 instructions, and never dearer. (289,947 → 282,346; 642 → 631 bytes) |
| `search_counter_carry_255.py` | The candidate is cheaper: 2.7% fewer x86 instructions, and never dearer. (611,776 → 595,409; 255 lines) |

**3. The walk to the screen** (branch `search/hi-walk`, commit 2d70d82, original df4724c). This is a change to `os/hi.py`: a stride of 2148 from `0x17E01`, landing on `0xB8589` (row 8, column 68's colour byte), 23 cells before "Hi".

| Spec | Verdict (quoted) |
|---|---|
| `search_hi_walk.py` | The candidate is cheaper: 3.4% fewer x86 instructions, and never dearer. (6,870,094 → 6,638,894; 2,167 → 2,387 bytes) |

Also checked: `tests/test_programs.py` on the branch boots it in QEMU and runs it in the simulator from QEMU's own memory, and both pass. `tools/qemu.py build/search_hi_walk.img` shows "Hi" on row 9. It is the same walk as before with other numbers, and its 3.4% costs 220 bytes, which takes "Hi" to 2,387 of the 2,400 the test allows. It tests no cell in the BIOS data at `0x9FC00–0x9FFFF` (it steps from `0x9FB2D` to `0xA0391`; the stride of 512 tests two cells there), so it relies only on zero RAM, the gap reading `0xFF` and colour bytes holding `0x07`, which ISSUES 3.2 records.

### Snippet specs on main (run at de18db5)

| Spec | Verdict (quoted) | Notes |
|---|---|---|
| `search_carry.py` | The candidate is dearer: 82.0% more x86 instructions summed over 256 cases, and never cheaper. | 32 → 27 bytes; worked out inside one loop: 428 → 643 per pass. It pays only where it is scanned far more often than run (the counter, above). |
| `search_direction.py` | The candidate is dearer: 1.2% more x86 instructions summed over 256 cases, and never cheaper. | worked out inside one loop: 1,960 → 1,856 per pass (−5.3%) |
| `search_copy_up.py` | Mixed: the candidate is cheaper in total (1.9% summed over 65536 cases), cheaper on 33280 cases, dearer on 32000, equal on 256. | dearer where src is small, the common case for real data (ISSUES 15.1) |
| `search_clear_peel.py` | Mixed: the candidate is cheaper in total (4.8% summed over 256 cases), cheaper on 131 cases, dearer on 125, equal on 0. | dearer for values below 128 (ISSUES 15.1) |

### Whole-program effect

| Program | Now | Best found | Change | How sure |
|---|---|---|---|---|
| "Hi" | 6,870,094 | 6,638,894 (walk branch) | −3.4% | verified (spec, QEMU boot) |
| "Hi", kit changes alone | 6,870,094 | 6,870,094 | none: "Hi" uses no test() | verified (`search_hi_test.py`) |
| counter | 289,947 | 289,921 (test() branch, commit a; b changes nothing here) | −26 x86 | verified |
| counter | 289,947 | 282,346 (carry branch) | −2.6% | verified |
| counter, both branches | 289,947 | about 282,320 | about −2.6% | estimate: the two changes touch different bytes and should add up; not run |

### Estimates (worked out, not run)

- **The walk's floor.** Every `>` inside a loop costs 5 to run and 5 to be scanned by the loop's `]`, so a walk costs about 10 x86 per cell: 6.56 million for the 655,872 cells. The walk found is 6.64 million. Only `>` outside any loop is cheaper (5 per cell), and each costs a byte of the 64 KiB program. With more program the best walks are: 4 KiB 6.60 million, 8 KiB 6.56 million, 32 KiB 6.42 million, 63.6 KiB 6.26 million (`walk.candidates`, walk plus the moves to row 9, without writing "Hi").
- **Where the counter's cost is.** Of its 289,947 x86, 75% is bracket scanning. Most of that is the main loop's `]` scanning a body of about 200 bytes on each of 120 passes, and `test()` skipping the carry code on nine passes in ten. Neither depends on which building block is used; both depend on how many bytes sit inside the loop. `show` (37,560) is the head walking 21 cells back on every pass, which is layout, a hand decision.

### Conclusion

The kit's building blocks are close to the cheapest brainfuck there is for their contracts, and the gain is small. Clear, drain, copy, `when` and constants are already optimal among never-dearer code. Clear, copy and `when` do have cheaper-in-total versions that count up instead of down, but they are dearer on about half the inputs (ISSUES 15.1). The one real kit gain is `test()`: the searched shape is never dearer, but worth 26 x86 to the counter; monus gains 6.8%, most of it from a hand change the search pointed to (then-body on the tested cell). The larger gains came from where code sits rather than what a block emits: a carry that is scanned more often than it runs (2.6% of the counter), and the walk's stride (3.4% of "Hi"). Most of what is left is bracket scanning, which only a change to the interpreter can remove (ISSUES 1.2.1, the user's decision).

## Files

| File | What |
|---|---|
| `fastbf.c` | the evaluator and the enumerator (built into `build/search_fastbf.so`) |
| `__init__.py` | `Task`, `Hole`, `evaluate`, `search`, and `sim_costs` (the same costs from `tools/sim`, for the tests) |
| `tasks.py` | the tasks and their contracts; `copy_family` |
| `constants.py` | constants: the lower bound, the direction table, multiply loops, the carry task |
| `walk.py` | the walk family; `build_hi`; `start_memory` (QEMU's memory at start, dumped once to `build/search_start.mem`) |
| `specs/` | `tools/compare` specs for every lead; `blocks.py` builds single blocks for before-and-after specs |

## Tables (python3 tools/search, 15 Dec)

The objective is mean x86 + L × bytes. "cheaper/dearer cases" counts inputs where the candidate's objective is below or above the kit's. "nothing cheaper" means the best is the kit's code or a reordering of it with the same cost.

```
== clear: kit.clear on a cell of unknown value
   cases: 256; programs tried: 732 (all up to 8 bytes), correct: 134
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   [-]                                    3    5352.1   10707     5352.1
   best, never dearer    nothing cheaper than the kit
   best in total         [+[+]]                                 6    5094.3   10194     5094.3        131/125
   L = 5
   kit                   [-]                                    3    5352.1   10707     5367.1
   best, never dearer    nothing cheaper than the kit
   best in total         [+]                                    3    5097.1   10197     5112.1        131/124
   L = 100
   kit                   [-]                                    3    5352.1   10707     5652.1
   best, never dearer    nothing cheaper than the kit
   best in total         [+]                                    3    5097.1   10197     5397.1        131/124 

== drain+1: kit.drain(src, dst) with dst +1 cells away; src and dst any value
   cases: 65,536; programs tried: 20,916 (all up to 10 bytes), correct: 72
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   [->+<]                                 6    9927.2   19872     9927.2
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit
   L = 5
   kit                   [->+<]                                 6    9927.2   19872     9957.2
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit
   L = 100
   kit                   [->+<]                                 6    9927.2   19872    10527.2
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit 

== drain-1: kit.drain(src, dst) with dst -1 cells away; src and dst any value
   cases: 65,536; programs tried: 20,916 (all up to 10 bytes), correct: 72
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   [-<+>]                                 6    9927.2   19872     9927.2
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit
   L = 5
   kit                   [-<+>]                                 6    9927.2   19872     9957.2
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit
   L = 100
   kit                   [-<+>]                                 6    9927.2   19872    10527.2
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit 

== drain+2: kit.drain(src, dst) with dst +2 cells away; src and dst any value
   cases: 65,536; programs tried: 37,080 (all up to 12 bytes), correct: 44
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   [->>+<<]                               8   12722.3   25472    12722.3
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit
   L = 5
   kit                   [->>+<<]                               8   12722.3   25472    12762.3
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit
   L = 100
   kit                   [->>+<<]                               8   12722.3   25472    13522.3
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit 

== test_both_b2: kit.test(cell, then, orelse), bodies of 2 bytes
   cases: 256; programs tried: 5,209,316,970 (all up to 14 bytes), correct: 4
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   >+<[>-{1}]>[-{2}>]                    16     112.0     112      112.0
   best, never dearer    [>{1}>+<]>-[+{2}>]                    16     112.0     112      112.0          1/0
   best in total         [>{1}>+<]>-[+{2}>]                    16     112.0     112      112.0          1/0
   L = 5
   kit                   >+<[>-{1}]>[-{2}>]                    16     112.0     112      192.0
   best, never dearer    [>{1}>+<]>-[+{2}>]                    16     112.0     112      192.0          1/0
   best in total         [>{1}>+<]>-[+{2}>]                    16     112.0     112      192.0          1/0
   L = 100
   kit                   >+<[>-{1}]>[-{2}>]                    16     112.0     112     1712.0
   best, never dearer    [>{1}>+<]>-[+{2}>]                    16     112.0     112     1712.0          1/0
   best in total         [>{1}>+<]>-[+{2}>]                    16     112.0     112     1712.0          1/0 

== test_else_b2: kit.test(cell, orelse=...), body of 2 bytes
   cases: 256; programs tried: 322,781,323 (all up to 13 bytes), correct: 4
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   >+<[>-]>[-{2}>]                       14     112.0     112      112.0
   best, never dearer    [>>+<]>-[+{2}>]                       14     112.0     112      112.0          1/0
   best in total         [>>+<]>-[+{2}>]                       14     112.0     112      112.0          1/0
   L = 5
   kit                   >+<[>-]>[-{2}>]                       14     112.0     112      182.0
   best, never dearer    [>>+<]>-[+{2}>]                       14     112.0     112      182.0          1/0
   best in total         [>>+<]>-[+{2}>]                       14     112.0     112      182.0          1/0
   L = 100
   kit                   >+<[>-]>[-{2}>]                       14     112.0     112     1512.0
   best, never dearer    [>>+<]>-[+{2}>]                       14     112.0     112     1512.0          1/0
   best in total         [>>+<]>-[+{2}>]                       14     112.0     112     1512.0          1/0 

== test_then_b2: kit.test(cell, then=...), body of 2 bytes
   cases: 256; programs tried: 322,781,323 (all up to 13 bytes), correct: 10
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   >+<[>-{1}]>[->]                       14     102.0     112      102.0
   best, never dearer    [>{1}>+<]>-[+>]                       14     102.0     110      102.0          1/0
   best in total         [>{1}>+<]>-[+>]                       14     102.0     110      102.0          1/0
   L = 5
   kit                   >+<[>-{1}]>[->]                       14     102.0     112      172.0
   best, never dearer    [>{1}>+<]>-[+>]                       14     102.0     110      172.0          1/0
   best in total         [>{1}>+<]>-[+>]                       14     102.0     110      172.0          1/0
   L = 100
   kit                   >+<[>-{1}]>[->]                       14     102.0     112     1502.0
   best, never dearer    [>{1}>+<]>-[+>]                       14     102.0     110     1502.0          1/0
   best in total         [>{1}>+<]>-[+>]                       14     102.0     110     1502.0          1/0 

== dec_test_b2: add(cell, -1) then kit.test(cell, orelse=...), body of 2 bytes (the counter's bump)
   cases: 256; programs tried: 1,523,007,243 (all up to 14 bytes), correct: 6
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   ->+<[>-]>[-{2}>]                      15     123.0     123      123.0
   best, never dearer    -[>>+<]>-[+{2}>]                      15     123.0     123      123.0          1/0
   best in total         -[>>+<]>-[+{2}>]                      15     123.0     123      123.0          1/0
   L = 5
   kit                   ->+<[>-]>[-{2}>]                      15     123.0     123      198.0
   best, never dearer    -[>>+<]>-[+{2}>]                      15     123.0     123      198.0          1/0
   best in total         -[>>+<]>-[+{2}>]                      15     123.0     123      198.0          1/0
   L = 100
   kit                   ->+<[>-]>[-{2}>]                      15     123.0     123     1623.0
   best, never dearer    -[>>+<]>-[+{2}>]                      15     123.0     123     1623.0          1/0
   best in total         -[>>+<]>-[+{2}>]                      15     123.0     123     1623.0          1/0 

== dec_test_b140: add(cell, -1) then kit.test(cell, orelse=...), body of 140 bytes (the counter's bump)
   cases: 256; programs tried: 1,523,007,243 (all up to 14 bytes), correct: 6
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   ->+<[>-]>[-{2}>]                     153     810.3     813      810.3
   best, never dearer    -[>>+<]>-[+{2}>]                     153     810.3     813      810.3          1/0
   best in total         -[>>+<]>-[+{2}>]                     153     810.3     813      810.3          1/0
   L = 5
   kit                   ->+<[>-]>[-{2}>]                     153     810.3     813     1575.3
   best, never dearer    -[>>+<]>-[+{2}>]                     153     810.3     813     1575.3          1/0
   best in total         -[>>+<]>-[+{2}>]                     153     810.3     813     1575.3          1/0
   L = 100
   kit                   ->+<[>-]>[-{2}>]                     153     810.3     813    16110.3
   best, never dearer    -[>>+<]>-[+{2}>]                     153     810.3     813    16110.3          1/0
   best in total         -[>>+<]>-[+{2}>]                     153     810.3     813    16110.3          1/0 

== when_b2: kit.when(cell), body of 2 bytes that may leave any value in the cell
   cases: 65,281; programs tried: 2,803 (all up to 8 bytes), correct: 12
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   [{1}[-]]                               7    5380.0   10735     5380.0
   best, never dearer    nothing cheaper than the kit
   best in total         [{1}[+]]                               7    5125.0   10225     5125.0      33405/31620
   L = 5
   kit                   [{1}[-]]                               7    5380.0   10735     5415.0
   best, never dearer    nothing cheaper than the kit
   best in total         [{1}[+]]                               7    5125.0   10225     5160.0      33405/31620
   L = 100
   kit                   [{1}[-]]                               7    5380.0   10735     6080.0
   best, never dearer    nothing cheaper than the kit
   best in total         [{1}[+]]                               7    5125.0   10225     5825.0      33405/31620 

== copy: kit.copy(src, dst, tmp): src, dst any; tmp zero
   cases: 65,536; family of candidates, correct: 128
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   [->+>+<<]>>[-<<+>>]                   19   27234.7   54519    27234.7
   best, never dearer    nothing cheaper than the kit
   best in total         [+>>+<<]>>[+<<+>+>]                   19   26724.7   28607    26724.7      33280/32000
   L = 5
   kit                   [->+>+<<]>>[-<<+>>]                   19   27234.7   54519    27329.7
   best, never dearer    nothing cheaper than the kit
   best in total         [+>>+<<]>>[+<<+>+>]                   19   26724.7   28607    26819.7      33280/32000
   L = 100
   kit                   [->+>+<<]>>[-<<+>>]                   19   27234.7   54519    29134.7
   best, never dearer    nothing cheaper than the kit
   best in total         [+>>+<<]>>[+<<+>+>]                   19   26724.7   28607    28624.7      33280/32000 

== carry: the counter's carry body: digit -= 10, left += 10 (left 0; flag, spare zero scratch)
   cases: 256; family of candidates, correct: 15,724
                         code                               bytes  mean x86     max  objective  cheaper/dearer cases
   L = 0
   kit                   <<<<---------->>>++++++++++>          28     248.0     248      248.0
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit
   L = 5
   kit                   <<<<---------->>>++++++++++>          28     248.0     248      388.0
   best, never dearer    nothing cheaper than the kit
   best in total         nothing cheaper than the kit
   L = 100
   kit                   <<<<---------->>>++++++++++>          28     248.0     248     3048.0
   best, never dearer    ++[-<<<<----->>>+++++>]               23     485.0     485     2785.0        256/0
   best in total         ++[-<<<<----->>>+++++>]               23     485.0     485     2785.0        256/0

== walk (program under 2,400 bytes): now k=1 s=512 6,865,788 x86; best k=1 s=2148 6,634,588 x86, 2387 bytes
   (walk and the moves to row 9; writing "Hi" adds 4,306 in both: 6,638,894 in the simulator)
```
