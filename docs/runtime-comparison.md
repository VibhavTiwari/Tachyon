# Measuring checked integer programs

Use the [six programs](../benchmarks/integer) to compare compilers on the same inputs. The [runner](../tools/runtime-match.ty) builds Tachyon in production mode. It excludes compilation from the timing. Running it without peer executables checks one small, known answer for every program.

```text
./bin/tachyon run tools/runtime-match.ty --production -- "$PWD/build/controls"
./bin/tachyon run tools/runtime-match.ty --production -- "$PWD/build/match" Rust /absolute/path/to/rust C /absolute/path/to/c
```

Pick a new output directory each time. Use only trusted clients. The runner starts each program with the caller's privileges and has no timeout. A directory must contain an executable for each row below. Each program reads two decimal integers on separate lines, the count and seed. Write only the signed decimal answer and a newline. A failed launch, nonzero status or different answer invalidates the run. Keep the CSV only after the runner exits successfully.

## Building a matching client

Start with signed 64-bit values `x = seed` and `y = 17`. Count `i` from zero up to but excluding the count. Apply the two columns in order. Then print `x + y`. Keep overflow checks and use integer remainder with truncation toward zero. Leave the input and output inside the timed process.

| Executable | Starting count | Assign to x | Assign to y | Answer for 17, 65 |
| --- | ---: | --- | --- | ---: |
| modular | 10,000,000 | `(x * 48271 + 1) % 2147483647` | unchanged | 1678550821 |
| quadratic | 10,000,000 | `(x * x + i) % 1000000007` | unchanged | 85019550 |
| coupled | 10,000,000 | `(x + y) % 65536` | `(y + i) % 65536` | 1187 |
| walk | 10,000,000 | `x + i` | `x - y` with the new x | 321 |
| cubes | 60,000 | `x + i * i * i` | `y + i * i` | 20074 |
| while | 3,000,000 | `x - y` | `y + i` | -751 |

For each workload, check the small answer first. Then run rounds 0 through 32, subtracting 17 times the round number from the starting count and adding the round number to 65 for the seed. Every client gets the same pair. The starting client rotates each round. The runner produces a separate reference answer from Tachyon before each round, discards the first two rounds and reports [child CPU time](files.md) in microseconds. Agreement on a finite set of inputs cannot prove equivalence.

## One Linux run

Median milliseconds of process CPU per invocation, including startup and input/output. Smaller is faster. These are 31 observations per cell from one shared x86-64 Linux environment reporting an AMD EPYC 7763, pinned to one logical CPU. Every measured output agreed. The earlier Tachyon build was [a1f6a89](https://github.com/VibhavTiwari/Tachyon/commit/a1f6a897bc69bf525e1143e3bcb6fb81b6b327cc). The current build used the compiler sources at [c1da5a1](https://github.com/VibhavTiwari/Tachyon/commit/c1da5a128affc38cb32942399dd5aaf9c2658053).

| Program | Earlier | Tachyon | C | C++ | Rust | Blood | Lean | Erlang |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| modular | 0.191 | 0.202 | 65.826 | 65.333 | 74.671 | 74.772 | 74.122 | 411.305 |
| quadratic | 71.524 | 65.351 | 60.859 | 54.123 | 65.817 | 61.006 | 67.940 | 746.211 |
| coupled | 69.732 | 29.115 | 29.418 | 28.368 | 26.237 | 26.758 | 31.266 | 378.532 |
| walk | 19.038 | 9.272 | 9.941 | 10.188 | 10.419 | 10.206 | 11.114 | 335.808 |
| cubes | 0.374 | 0.356 | 1.304 | 1.204 | 1.524 | 1.226 | 6.415 | 303.022 |
| while | 7.755 | 4.911 | 3.860 | 3.769 | 3.623 | 3.425 | 8.737 | 332.240 |

- Both Tachyon versions used `--production`. GCC and G++ 14.2 used `-O3` with overflow builtins for additions, subtractions and multiplications in the calculations. Rust 1.85.1 used `-C opt-level=3 -C overflow-checks=yes`.
- Blood 0.0.30 used `--offline --release --opt 3` and signed 64-bit integers. Lean 4.18.0 used `Int64`, tail recursion and `leanc -O3`. Lean's fixed-width operations can wrap. Erlang/OTP 27 used tail recursion, arbitrary-precision integers, compiled BEAM modules and `+S 1:1 -noshell`. These inputs stay in range. The Erlang figures include a fresh VM launch per sample, which is a poor proxy for a running service.
- The modular case already used repeated squaring to skip most iterations in the earlier compiler. That result depends on recognising this particular recurrence. Process startup accounts for a large part of short runs, including cubes. Small differences on a shared host are inconclusive.
- The coupled and walk loops benefit from keeping several values in registers. The while loop improved but still trailed the checked Rust and C implementations. See [Vulcan](vulcan.md#several-live-values-in-one-loop) for the limits of this pass.

These numbers describe six integer programs. They cannot rank whole languages, compare compile times or predict application throughput, tail latency, matrix performance or energy use. Repeat the comparison on the intended hardware and measure a representative application separately.

## Test allocation and integer matrix multiplication

```text
./bin/tachyon run tools/runtime-match.ty --production -- --matrix "$PWD/build/matrix-control"
./bin/tachyon run tools/runtime-match.ty --production -- --matrix "$PWD/build/matrix" Rust /absolute/path/to/rust
```

Put an executable named `product` in each peer directory. The [program](../benchmarks/matrix/product.ty) reads a square side length and seed. It allocates two matrices, fills them from the input, multiplies them and checksums every output element. The control for size 17 and seed 65 is 678606. For each size the runner measures 11 rounds after two warmups, with seeds 65 to 77 inclusive. The CSV's iterations column gives the side length. A separate calculation splits the weight of each cell into row and column terms. It checks the result without forming the output matrix.

One Linux run used the same host, compiler versions and optimisation levels as the integer comparison. It shuffled the order on each round instead of rotating, with all programs pinned to one logical CPU. The table shows median CPU milliseconds including process launch, input, allocation, calculation, checksum and output. The C, C++ and Rust programs used single-threaded row updates with the shared dimension in the middle loop. No program used an external matrix library.

| Side | Earlier | Tachyon | C checked | C++ checked | Rust checked | C bounded | C++ bounded | Rust bounded |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 128 | 3.290 | 3.196 | 4.776 | 4.782 | 5.209 | 2.908 | 2.781 | 3.249 |
| 193 | 8.129 | 8.150 | 12.727 | 12.441 | 12.857 | 6.505 | 6.454 | 6.803 |
| 256 | 18.846 | 18.238 | 30.658 | 32.540 | 27.962 | 16.211 | 15.091 | 14.218 |

The checked peers check each multiply and add in the product and checksum for overflow. The bounded versions omit those checks. Their inputs guarantee safety here. The side is at most 512, the absolute values of the inputs are at most 8 and 9, and the weighted sum stays below 1.27 quadrillion in magnitude. Tachyon's production kernel checks bounds before selecting a fast path. Compare both sets of columns. The matrix timings changed little between the two Tachyon versions. These tests say nothing about floating-point kernels or GPU workloads.
