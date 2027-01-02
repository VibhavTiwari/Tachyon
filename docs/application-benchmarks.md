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
