# Application measurements

These programs cover three different kinds of work. They process bounded synthetic files. Use real application traces too before drawing conclusions about a production workload.

| Program | Timed input | Result |
| --- | --- | --- |
| [Order replay](../benchmarks/application/orders.ty) | 1,048,576 events, 4 MiB | Total traded value, weighted cancellations and remaining orders |
| [Speech features](../benchmarks/application/speech.ty) | 1,638,400 samples at 16 kHz, 102.4 seconds | Sum of frame energy, peak, zero crossings, voice activity and estimated noise |
| [Grid routes](../benchmarks/application/routes.ty) | Sixteen 256 × 256 grids, 1 MiB | Position-weighted shortest paths from each origin |
| [Grid frontiers](../benchmarks/application/frontier.ty) | The same sixteen grids | The same answer with one distance per breadth-first layer |
| [Generated fee rules](../benchmarks/application/pricing.ty) | 512 quotes across a selected number of rules | Total fees for all schedules |

## Run on a built checkout

Use fresh absolute output directories. The first command runs short checks for all four binary programs. The second builds and checks a generated program. These commands do not require a peer compiler.

```text
./bin/tachyon run tools/application-match.ty --production -- "$PWD/build/application-controls"
./bin/tachyon run tools/application-match.ty --production -- --pricing 512 "$PWD/build/pricing-controls"
```

To compare production binaries, provide a label and an absolute directory for each trusted set of executables. Every client runs with the caller's privileges. The runner does not impose a timeout.

```text
./bin/tachyon run tools/application-match.ty --production -- "$PWD/build/apps" Rust /absolute/path/to/rust
./bin/tachyon run tools/application-match.ty --production -- --frontier "$PWD/build/paths" Rust /absolute/path/to/rust
./bin/tachyon run tools/application-match.ty --production -- --pricing 2048 "$PWD/build/prices" Rust /absolute/path/to/rust
```

For the first command, name the executables `orders`, `speech` and `routes`. The second expects `frontier`. The last expects `pricing2048`. Each program takes standard input and writes exactly one decimal line. Use a distinct directory per client. A failed run or answer mismatch invalidates the whole comparison. Keep CSV data only when the runner succeeds.

The [runner](../tools/application-match.ty) builds Tachyon before timing. It checks each binary against small controls, warms up for three rounds, then times fifteen rounds rotating the first client. Three seeds alternate in the same order for every client. Each process gets the same generated input for its round. The total includes launch, file input, allocation, computation and output. An empty-input probe measures launch plus the shortest valid execution of each file-driven program. Report it separately. Subtracting two independent measurements can misrepresent computation time. The generated pricing runs use nonempty inputs only.

## Reproduce the fixture checks

The small input uses seed 7. Full inputs use seeds 251, 443 and 937. Before each order, sample or cell, replace the state with `state * 48271 % 2147483647`. Start over for each file. All arithmetic in these programs fits signed 64-bit integers for the accepted inputs.

- **Orders.** Read four bytes per order. Use the low byte for the symbol, bits 8 and above taken modulo six for the event, bits 19 through 23 for the depth and bits 23 through 30 for the quantity minus one. Events 0 and 1 add bids and asks. Events 2 and 3 cancel up to the requested size. Events 4 and 5 consume bids and asks from the best price down to the depth limit, discarding any remainder. Reject invalid codes, depths, truncated orders and oversize files. The independent check used a ledger keyed by symbol, side and level.
- **Speech.** Process little-endian signed 16-bit mono PCM in 160-sample frames. Every 45 frames start with 13 frames of noise. Add a triangular signal in the remaining frames. First differences and sign changes include the previous frame's final sample. Carry the activity decision for six frames after a trigger. The independent check used a history of trigger times and evaluated each whole frame.
- **Routes.** Nonzero cells are traversable. The border must be blocked. From row 1, column 1, visit each reachable cell once using four neighbours. Add its one-based row-major index times one plus its shortest distance. A blocked origin contributes zero. The independent check used sets of cells at each distance. The frontier variant keeps a single queue and accumulates weights for all cells at one distance before multiplying. Validate both variants on identical inputs.

## Scale the compiler input

The generator emits one function per rule, groups of 64 functions and one entry point. There are no external dependencies. Every fee rule is reachable. Use any multiple of 64 from 64 through 8,192 for generation. The runner has independent expected answers for 64, 512, 2,048 and 4,096 rules. Here is one manual build.

```text
./bin/tachyon benchmarks/application/pricing.ty --production -o build/generate
printf '2048\n' | ./build/generate > build/pricing2048.ty
./bin/tachyon build/pricing2048.ty --production -o build/pricing2048
printf '17\n65\n' | ./build/pricing2048
```

The last command prints `66115402`. Time only the third command when comparing compilation. Supply two decimal lines to the program, first the quote count from 1 through 8,192 and then a seed from 0 through 999,999. Every quote updates the seed with `(seed * 48271 + 1) % 1000000`. Use the new value as turnover. Each rule charges a different minimum plus an integer fee on positive excess over a threshold. These generated programs measure how a compiler handles dense, repetitive branches. They cannot predict build time for a project with dependencies, external libraries or incremental edits.

## Measurements before conditional helper inlining on Linux x86-64

These are median CPU milliseconds per invocation. Smaller is faster. The test host reported an AMD EPYC 7763. We pinned clients to one logical CPU. The programs ran on a shared system with other builds in progress. Absolute times varied substantially between runs. Each table includes Tachyon measurements collected alongside the corresponding peers. Avoid ratios across tables.

The client programs used GCC and G++ 14.2 with `-O3` and Rust 1.85.1 with `-C opt-level=3 -C overflow-checks=no`. The inputs and bounds keep the calculations in range. Both Tachyon builds used production mode. Earlier means [81bd8a5](https://github.com/VibhavTiwari/Tachyon/commit/81bd8a552acc4c1f2bf27e7984aacff97eba58f7). The candidate compiler's SHA-256 starts with `576e48bb50a71bb8`.

| Program | Earlier | Tachyon | C | C++ | Rust |
| --- | ---: | ---: | ---: | ---: | ---: |
| Order replay | 55.187 | 49.592 | 28.068 | 30.077 | 27.301 |
| Speech features | 26.126 | 25.410 | 11.927 | 13.545 | 11.915 |
| Grid routes | 92.638 | 34.165 | 33.414 | 24.963 | 21.797 |
| Grid frontiers | 25.816 | 26.072 | 16.441 | 23.858 | 20.232 |
| 512 rules | 2.387 | 2.396 | 2.164 | 3.897 | 2.473 |
| 2,048 rules | 65.110 | 55.533 | 6.133 | 10.715 | 8.724 |

We repeated the four file workloads after adding `-march=native` for C and C++ and `-C target-cpu=native` for Rust. Tachyon still used the same production compiler. All clients used the same algorithm for each row.

| Program | Earlier | Tachyon | C | C++ | Rust |
| --- | ---: | ---: | ---: | ---: | ---: |
| Order replay | 73.624 | 71.728 | 35.598 | 41.569 | 41.979 |
| Speech features | 22.908 | 24.271 | 6.846 | 11.368 | 9.780 |
| Grid routes | 41.902 | 23.748 | 18.298 | 16.461 | 18.764 |
| Grid frontiers | 19.916 | 17.024 | 13.195 | 14.936 | 15.643 |

The candidate was faster than the earlier build for grid routes in both comparisons. The other languages were faster on all four binary workloads in the CPU-specific run. The 2,048-rule program shows an especially large gap between compiler speed and execution speed.

### Clean builds

The table reports median CPU milliseconds to produce and link one executable after one discarded warmup, five measured compilations per cell. Every binary had to return the expected control. File generation and the execution check were outside the timing. The candidate was measured separately from the other compilers.

| Rules | Functions | Tachyon lines | Earlier | Tachyon | C | C++ | Rust |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 521 | 2,610 | 20.704 | 45.991 | 2,246.643 | 3,280.939 | 8,511.356 |
| 2,048 | 2,081 | 10,410 | 80.710 | 107.466 | 15,514.544 | 12,046.975 | 68,073.231 |

To check how much load affected the apparent difference between the two Tachyon builds, we repeated them in alternating order. After one warmup and ten measured builds the 512-rule program took 23.574 ms with the earlier compiler and 25.406 ms with the candidate. At 2,048 rules it took 75.897 and 75.095 ms respectively. This sample cannot establish that the candidate compiles faster.

### Single 4,096-rule build

For the 20,810-line Tachyon input with 4,161 functions, one clean build took 218.127 ms of CPU time. The earlier compiler took 130.786 ms. GCC and G++ took 17,787.199 and 29,735.306 ms. Each executable returned 132956226 for the 17-quote control with seed 65. The Rust build hit the 300-second elapsed-time limit under load. It has no comparable timing or runtime result.

We then ran the four available binaries for 15 measured rounds each. The median CPU times were 50.210 ms for earlier Tachyon, 53.019 ms for the candidate, 4.432 ms for C and 6.064 ms for C++. The candidate executable matched the separately compiled binary byte for byte. The 2,048 and 4,096 rule runs experienced different host loads. Do not use these numbers to estimate scaling across program sizes.

## Updated fee results after conditional helper inlining

The compiler can now replace calls to eligible small conditional helpers with their bodies. This removes a call on each rule evaluation. The final Linux compiler's SHA-256 starts with `a48e26215c1319fe`. It reproduces the same binaries for the four file workloads. The earlier fee timings above describe a different compiler.

We repeated the pricing comparison with the earlier release, the intermediate candidate and the updated compiler in the same rotation. Each cell is the median CPU time in milliseconds for 512 quotes, after three warmups and 15 measured runs. All 255 measured answers matched. The missing Rust executable remains excluded.

| Rules | Earlier | Intermediate | Updated | C | C++ | Rust |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 3.974 | 7.733 | 3.162 | 4.581 | 6.775 | 5.289 |
| 2,048 | 32.634 | 30.394 | 8.002 | 3.205 | 6.518 | 5.416 |
| 4,096 | 59.872 | 66.231 | 19.405 | 5.492 | 8.192 | unavailable |

The updated program took 71% less CPU time than the intermediate build at 4,096 rules. C and C++ still finished sooner at both larger sizes. The small program is especially sensitive to host load.

### Clean builds in the same rotation

We also rotated the three Tachyon compilers, discarding one warmup per cell and measuring nine builds. Each output matched its reference binary byte for byte. The table gives median CPU milliseconds. The 4,096-rule build took about 9% longer than the earlier release. These samples do not establish a consistent improvement in compilation speed.

| Rules | Earlier | Intermediate | Updated |
| ---: | ---: | ---: | ---: |
| 512 | 16.983 | 18.695 | 16.734 |
| 2,048 | 65.755 | 60.009 | 51.166 |
| 4,096 | 107.049 | 119.378 | 116.204 |

See the [integer and matrix comparison](runtime-comparison.md#repeated-comparisons) for shorter loops and specialised matrix controls.

## Paired compiler and runtime follow-up

This comparison builds the same fixtures with [the previous compiler](https://github.com/VibhavTiwari/Tachyon/commit/a47434200ecbf67fb2e95557c9cd2baca96c6c11) and [the updated compiler](https://github.com/VibhavTiwari/Tachyon/commit/bacb4bae0437e43e29f88fbac574a70faaa125a5). The shared host reported an Intel Xeon Platinum 8573C. Use only these paired results when comparing those two versions. Earlier sections used different hardware.

Client order rotated each round after three warmups. The second run reversed the client list and used a different logical CPU. Each cell gives the median child CPU time in milliseconds. The generated programs include startup and file I/O where applicable. GCC and G++ 14.2 used `-O3 -march=native`. Rust 1.85.1 used `-C opt-level=3 -C overflow-checks=no -C target-cpu=native` on bounded application inputs. All timed clients agreed on each answer. The Rust 4,096-rule build exceeded the 300-second elapsed limit, so there is no Rust runtime for that row.

| Workload | Earlier, run 1 | Updated, run 1 | Earlier, run 2 | Updated, run 2 | C, run 1 | C++, run 1 | Rust, run 1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Order replay | 39.728 | 38.456 | 47.211 | 45.827 | 26.929 | 29.179 | 27.740 |
| Speech features | 20.866 | 12.193 | 20.297 | 11.318 | 5.029 | 6.834 | 4.270 |
| Grid routes | 18.330 | 17.640 | 21.883 | 19.726 | 11.247 | 11.605 | 14.022 |
| Grid frontiers | 14.646 | 14.332 | 16.910 | 16.464 | 10.314 | 11.354 | 11.421 |
| 512 rules | 0.965 | 0.981 | 1.089 | 1.011 | 1.308 | 2.332 | 1.358 |
| 2,048 rules | 3.666 | 3.561 | 4.399 | 4.527 | 2.575 | 3.650 | 2.816 |
| 4,096 rules | 8.083 | 8.203 | 9.143 | 10.141 | 4.180 | 5.093 | unavailable |

There were 21 and 17 timed launches per application and client. The updated compiler reproduced all 14 timed integer, matrix and application binaries from the first run after the last change to literal parsing. Speech processing was faster in both runs. The large fee program took more CPU time in both, and the gap varied by run.

### Same-source clean compilation

We fed both compiler executables identical preframed production inputs with a fresh output file per invocation. This includes parsing, optimising, linking and writing the binary. It excludes source framing and the bootstrap driver. The compiler workload contains 63 source files and 22,003 lines from the previous revision. Each compiler produced deterministic output over 25 and 31 measured builds per input, respectively.

| Program | Earlier, run 1 | Updated, run 1 | Earlier, run 2 | Updated, run 2 |
| --- | ---: | ---: | ---: | ---: |
| Compiler | 107.238 | 85.593 | 114.296 | 89.139 |
| 512 rules | 9.689 | 8.001 | 10.236 | 9.487 |
| 2,048 rules | 29.760 | 25.995 | 39.851 | 33.182 |
| 4,096 rules | 62.981 | 54.429 | 74.434 | 71.569 |
| Orders | 1.004 | 0.936 | 1.113 | 0.998 |
| Speech | 0.845 | 0.958 | 1.032 | 1.074 |
| Routes | 0.971 | 0.868 | 1.323 | 1.143 |

The compiler workload used 20–22% less CPU time. Speech compilation took longer in both runs. Small inputs spend a larger fraction of their time on startup.

### Loops and integer matrices

The [six checked loops](runtime-comparison.md) had the lowest median with Tachyon in both runs, with 21 and 17 timed rounds. Checked Rust used `-C overflow-checks=yes`. The source loops benefit from specialised arithmetic rules already present in the previous release. See the [separate arithmetic experiment](binary-arithmetic.md) for the effect of the new loop rule alone.

The integer [matrix protocol](runtime-comparison.md#integer-products-and-specialised-controls) used 13 and 11 measured rounds per executable and size with three warmups, starting at seed 65. The ordinary matrix clients retained their original flags. The packed clients enable native CPU features. At side 512 the updated program was faster than the ordinary clients but slower than both specialised implementations.

| Side | Earlier, run 1 | Updated, run 1 | Earlier, run 2 | Updated, run 2 | Bounded Rust, run 1 | Packed C, run 1 | Packed C++, run 1 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 128 | 0.863 | 0.864 | 1.256 | 1.062 | 2.077 | 0.801 | 1.881 |
| 193 | 1.920 | 1.818 | 2.416 | 2.497 | 5.604 | 1.108 | 2.186 |
| 256 | 3.897 | 3.305 | 4.528 | 4.310 | 13.645 | 1.651 | 2.719 |
| 512 | 24.315 | 17.824 | 26.349 | 18.928 | 99.306 | 5.168 | 7.242 |
