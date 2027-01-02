# Vulcan measurements

A production build can inline a small arithmetic helper, drop an unused input routine and reduce a weighted byte loop in groups of 16. The tests below check that these changes preserve values, errors and evaluation order.

## Checked scalar operations

The constant evaluator and optimizer share signed 64-bit overflow rules. A failing constant declaration is a source error. An ordinary expression that might trap stays in the binary so an unselected branch remains safe. A one-input integer helper can inline up to three operations along a single path with literal siblings. Duplicating an effectful argument is forbidden. Two-input helpers must preserve evaluation order.

The [implementation audit](audit.md#performance-sample) compares the new optimizer with the preceding revision, including small workloads that got slower. The worker benchmark keeps a mutable local in each helper so the optimizer still has separate functions to distribute.

## Checked data processing

All the following changes are automatic in eligible production programs. They add no syntax or tuning flags.

- **Register allocation.** A small scalar function without returning calls can reuse the same register for disjoint lifetimes. All operands of one expression overlap. Values needed on a later loop iteration stay live across the back edge. Functions with more than 48 slots or 16 loops retain the weighted allocation plan. A call that returns still has distinct places to save live registers.
- **Conditions.** An integer comparison can select either of its two existing operands directly. Compound loop conditions branch as soon as the result is known. A skipped call or division is never evaluated.
- **Workspace.** A matching load and store can share the address check when intervening arithmetic cannot modify the index or the workspace. Separate word loads from one row can share endpoint checks. Mixed byte and 16-bit loads require consecutive addresses. x86-64 sparse scans inspect eight words at a time using SSE2, with scalar handling at boundaries. They restart after processing each nonzero value.
- **Records and lists.** A flat immutable record with up to 32 integer fields can use its field slots if every use is a direct projection. Escaping, captured or reassigned records retain their owner. A simple append loop may fill an allocated segment after the first ordinary iteration. Each list must own its storage exclusively. Growth and checked arithmetic retain their original order.
- **Piecewise sums.** A group contains 16 to 256 consecutive additions of nonnegative terms to one integer. Each term has a nonnegative base plus a positive multiple of the input above a nonnegative threshold, divided by a common positive integer greater than one. The compiler checks that the constants fit the table. For a bounded product below 2³⁰ it can use an exact integer reciprocal on SSE2 or NEON. Larger inputs keep checked scalar products. Nonnegative additions make every overflowing prefix detectable in the final sum.
- **Signed audio.** ARM64 NEON and Linux x86-64 SSE2 can combine peak magnitude, sign changes and squared differences on signed little-endian 16-bit samples. The previous sample, address span and length must be safe. The compiler runs any incomplete block with individual checks. Windows x86-64 keeps the scalar path for these reductions.
- **Matrices.** On Linux x86-64 with compatible AVX-512 VNNI hardware and OS support, eligible dense integer products can pack input rows and partial sums into private result storage. The compiler uses this path only when the values and intermediate sums fit. Other layouts, widths and processors retain their existing kernels.

## Expression registers

For a checked integer expression such as `(a*b + c*d) + (e*f + g*h)`, Vulcan keeps a completed product or partial sum in a register while it evaluates the next term. An input which is just a literal or a local may be read later if the intervening computation cannot change it. When both sides can trap, the left side still runs first.

A function consisting of one such expression can read up to eight inputs directly from the calling convention. The compiler preserves the first argument before reusing the result register and has four temporary registers available. Inside a larger function, up to two scratch registers are available for a call-free right operand. The planner examines at most twelve levels of arithmetic. Expressions that exceed the available registers or involve other operations retain the normal evaluation path.

## Integer loops

The production compiler recognises a single assignment to an existing `Int` in a range. In an ascending `until` loop, it can also keep the running value in a register when both arms of an `if` add to or subtract from the same variable. Only the chosen arm runs its checked arithmetic. The start and limit must be literals or plain integer locals, and the step must be 1 or −1. The pass skips loops that need worker accounting, execute other statements or could call user code. It runs on the Arm64 and x86-64 backends. Other loops keep the original lowering.

- **Registers.** Load the range inputs once. Keep the index and accumulator in registers. Test inclusive end points before advancing so even the last representable integer is safe. Products, additions and subtractions keep their overflow checks.
- **Conditional updates.** Suppose a loop subtracts `d` at or above a pivot `p` and adds `u` below it. For positive `d` and `u`, the interval `[p-d, p+u)` is invariant. Subtracting its lower bound transforms either update into addition of `u` modulo the interval width. The compiler guards both endpoints, the initial value, the count and a maximum width of 3,037,000,499. If any check fails, the ordinary checked loop runs. For other simple branches, fixed ranges of at least 32 iterations may run two or four updates per back edge. Each update still checks the selected arm in order.
- **Sums.** With a fixed or runtime count `N`, a `0 until N` or `1 to N` loop can sum an invariant value or multiples of the index. The corresponding index totals are `N * (N - 1) / 2` and `N * (N + 1) / 2`. For runtime counts, an unsigned product followed by a logical shift gives an exact factor through 2³² and 2³² − 1 respectively. Nonpositive counts skip the update. Larger triangular sums use the original loop. For an invariant multiplier, all terms have one sign. If the total fits, so do the individual products. Checking the final addition or subtraction covers every running total because the sequence is monotone. When the total alone would overflow, run the original checked loop. A negative starting value could still make the result fit.
- **Remainders.** For `x = (x * a + b) % d` over `0 until count`, the constants must satisfy `a >= 1`, `b >= 0` and `2 <= d < 2^62`. A runtime check requires `0 <= x < d`. Subtraction with a nonpositive seed uses its magnitude and restores the sign. The unsigned guard rejects the magnitude of the minimum integer. Failed guards restart at the original seed. An empty range never changes the seed.

### Why the remainder shortcut is safe

Let `MAX` be the largest signed 64-bit integer. Before multiplying anything, check that `a <= (MAX - b) / limit`. For powers of two the limit is `d - 1`. For all other divisors it is `2*d - 1`. This covers the original operations and the larger temporary values described below.

For a fixed count of at least two and `d <= 3037000499`, Vulcan combines the multiplier and offset by repeated squaring in at most 63 rounds. Each composition reduces both coefficients modulo `d`. Even the largest intermediate fits because `d*d <= MAX`. The seed still comes from the program.

For a positive runtime count, the same bound permits binary composition at execution time. Each bit selects whether to apply the current map, then the compiler-generated code squares that map for the next bit. The loop takes at most 63 rounds even if the input count is very large. A divisor computed from invariant integer locals, a sum or a difference can use this path when runtime guards establish `2 <= d <= 3037000499` and `(d - 1) * a + b <= MAX`. A failed guard returns to the checked loop, including when the divisor expression would overflow. Zero iterations skip the division entirely.

If only the constant divisor bound is available, the generated loop uses one of three rules.

1. For a power of two, keep the low bits.
2. For `d = 2^k - 1`, add the low k bits to the remaining high bits. Since `2^k` has remainder one, this preserves the remainder. Use this rule only when the high part is strictly below `d`.
3. For other divisors, multiply the intermediate value by `2 * floor(2^63 / d)` and take the high half of the product. This estimates the quotient. The value is smaller than `2^63`, so rounding the reciprocal down loses less than one unit of quotient. The estimated quotient is exact or one too small.

The last two rules keep a value in `[0, 2*d)` with the correct remainder. A single subtraction on exit, when needed, returns it to `[0, d)`. No other statement can observe an intermediate value. The [regression cases](../tests-native/vulcan_p4.cases) cover negative inputs, empty loops, cancellation and overflow on both early and later turns.

## Testing rewrite decisions

The [rewrite tests](../tests-native/gates/src/rewrites.ty) run with the ownership checks. They build temporary, instrumented compilers from the same sources as the installed compiler. Each control must produce the same exit status, standard output and error output in development and production. The test then changes one rule in a private compiler and requires an observable difference. A compiler build failure or a crashed test process fails the check.

The 22 changes cover branch selection, discarded results, early returns, loop removal, constant substitution, statement links, block folding, numeric and Boolean shortcuts, literal text, comparisons, unary operators, traps and scalar inlining. In particular, the tests check that an argument with effects runs exactly once, two arguments retain their order and a discarded list returns to zero live allocations. The source cases also check dead input helpers and the lifetime of text on reachable paths.

These tests can expose a wrong rule for a specific input. Only the [symbolic checks](proofs.md) establish results for whole input ranges. A change to a rewrite site must update its test.

## Earlier timing results

These are samples from a shared Linux 6.18 x86-64 host. Each row uses 30 launches per configuration with warm filesystem caches. Each pair gives the median and 95th percentile in milliseconds. The 95th percentile is the 29th fastest run. The baseline is [a1e143d](https://github.com/VibhavTiwari/Tachyon/commit/a1e143d6a0bdb8c0c04477809ad5e5062e7dabfa). The compiler used for this benchmark had SHA-256 `b5cd4dbba1a815d7355e4878ea9ba1c5f4c3ce4fdf03a9a4a30b705079a648f5`.

| Production workload | Baseline (ms) | Updated (ms) |
| --- | ---: | ---: |
| Clean build of 514 functions | 42.5 / 130 | 45.5 / 203 |
| Rebuild after changing one function | 271 / 766 | 247 / 450 |
| Nested calls inside a loop | 63.5 / 111 | 33.5 / 65 |
| Sum ten million integers | 28.5 / 65 | 29.5 / 64 |
| Fill and sum a tensor | 31.5 / 106 | 34.5 / 110 |

The comparison alternated the order of the two compilers on successive trials. Each compiler had a separate cache. Every rebuilt program matched its clean build. The edit reused 513 functions. A clean build was still much quicker on this workload.

The nested loop benefited from inlining. Clean builds and the other two run times had slower medians in this sample. Comparing the sum and tensor executables byte by byte found one changed byte per file, in the stack limit. Host load varied enough to make small differences inconclusive. Repeat on a quiet machine before using the figures to predict another project's performance.

Run `./bin/tachyon bench` for the 514-function build, edit, sum and tensor workloads. Run `./bin/tachyon bench-workers` for the worker comparison and nested loop.

## One or four workers

The two-module projects below use a fresh incremental cache for every production build. The compiler parses and checks once. Four workers then share the checked program and split function generation. Every result matched a clean single-process build. The timer measures the highest resident memory reported for an individual process, so a four-worker job can use more total memory.

| Functions | Workers | Median (ms) | 95th percentile (ms) | Peak per process (MiB) |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 1 | 109 | 224 | 2 |
| 10 | 4 | 120 | 186 | 2 |
| 1,026 | 1 | 196 | 473 | 5 |
| 1,026 | 4 | 300.5 | 406 | 6 |

One worker had the lower median in both cases. Extra processes and transfer of the checked program still cost time. Parallel builds remain optional. The checked program never enters the persistent cache. Above 64 MiB the process that checked the program finishes the build directly.

## Calls, registers and runtime size

The nested loop adds twice the loop index to an accumulator ten million times. Both modes produced 100,000,010,000,000. A separate development versus production run measured 132.5 / 177 ms and 34 / 49 ms respectively. Both executables occupied 9,108 bytes after alignment.

Counting ARM64 call sites and stack-relative scalar loads and stores in the same loop program gives the following static counts. They exclude the common startup and result-printing calls. These counts describe the instructions in the binary. They are independent of the Linux x86-64 run times.

| Mode | Calls | Loads | Stores |
| --- | ---: | ---: | ---: |
| Development | 2 | 13 | 11 |
| Previous production | 2 | 9 | 8 |
| Updated production | 0 | 0 | 0 |

Vulcan limits this inlining to a single checked integer operation. A two-input helper must use both inputs exactly once in their original order. Reusing a single input twice requires a simple scalar value. A read-only parameter prevents inlining and frame reuse. Invalid indices, arithmetic overflow and effects in both arguments have dedicated tests.

On Linux x86-64, `fn main() { 42 }` produces 9,108 bytes in production. Adding `fn unused() { input() }` increased the previous image to 21,608 bytes. It now stays byte-identical to the original 9,108-byte program. A live input example that prints the line and compares it with a literal remained 21,632 bytes.

## Correctness and limits

- [Source cases](../tests-native/vulcan.cases) cover weighted byte addition, subtraction, tails, overlapping read-only slices, arithmetic overflow, ordered floating-point results and calls with up to 16 inputs. The vector path only accepts monotone integer updates. A negative, variable or overly large multiplier keeps the original loop.
- [Backend checks](../tests-native/gates/src/backend.ty) exercise a function with 1,400 local slots and 20,000 nested calls. A separate overflow case verifies that excessive recursion stops at the stack guard. Command-line programs have a 768 KiB stack budget. The iOS object keeps its 512 KiB budget.
- `./bin/tachyon run tests-native/gates --production -- backend "$PWD" "$PWD/build/backend-stress" --stress` generated a 34 MiB source file. Its token reservation crossed 1 GiB and its 17 MiB literal exceeded both the old 16 MiB image limit and the ARM64 near-address range. The Linux x86-64 executable occupied 17,834,936 bytes. It printed the first literal and the exact length of the second. The ordinary and requested four-worker builds matched. The latter took the single-process fallback for a large checked program.
- The [shared instruction prototype](../compiler/machine.ty) keeps direct calls and literal references symbolic until each CPU backend lowers them. A comparison during development used the same compiler with the previous relocation path, before adding the new test cases. All 879 source fixtures across two modes and seven targets matched. That includes 9,870 generated images and 2,436 rejections with matching diagnostics. This comparison verified emitted bytes without testing other devices.
- The shared layer stays limited to these two operations. It removes the ARM64 short-address limit from x86-64 and RISC-V relocation handling. ARM64 uses a short branch through a nearby address calculation only for distant literals. Most arithmetic still uses the existing instruction forms. A wider replacement needs separate evidence.

### Several live values in one loop

See [the six-program comparison](runtime-comparison.md) for inputs, per-workload timings and instructions for running external peers.

The production compiler can keep up to five integer slots in registers across a straight-line loop. A range snapshots its start and end once. A while condition reads its current inputs at every test. In either case, the body can update several dependent values, leaving a later statement free to use the result of an earlier one. The compiler keeps the original overflow and division checks in evaluation order. Variables declared in the loop need no writeback.

The [register pass](../compiler/loop_registers.ty) handles unit positive and negative range steps and simple integer comparisons in while loops. It accepts up to sixteen assignments with bounded arithmetic trees. Unsupported control flow, extra live values, calls, scheduled execution and unsupported targets use the ordinary lowering path. This is local register allocation. Values that span arbitrary calls and control-flow joins still use the function frame.

### Summarise dependent updates

For a forward range starting at zero, or a while loop with a final unit increment, Vulcan can summarise two dependent integer assignments. Consider a loop that adds each index to a total and then subtracts a running value from that total. The second update sees the new total.

The [finite difference pass](../compiler/differences.ty) represents one iteration by a matrix on two values, a constant and the first three powers of the index. It tries one step and two steps. For a step matrix M it computes D = M − I and requires a power of D through degree five to vanish exactly. The binomial expansion then gives the final values in a bounded number of operations. A two-step summary has a separate odd tail.

Before emitting this path the compiler bounds every source intermediate, including subexpressions that cancel later. Entry checks guard the initial values, counter and trip count. The original checked loop handles other inputs. Empty loops preserve both original values. A separate rule permits nonnegative updates reduced by the same power of two. Only the generated binomial calculation may shorten its counter by whole periods.

### Delay remainder correction

For a polynomial such as `x = (x*x+i)%d`, the compiler checks nonnegative coefficients and every intermediate over the wider interval from zero through `2*d-1`. A high product using a constant reciprocal gives a quotient at most one too small. Each iteration can retain that wider representative because addition and multiplication preserve the remainder. The final subtraction restores the ordinary result. Other inputs take the checked path. A data-dependent chain of squares still requires one step per iteration.

### Allocate scalar locals across a function

For a scalar function that outgrows the five-register leaf path, [the frame allocator](../compiler/registers.ty) weights reads and writes by loop nesting. A selected local keeps one location across branches and loop backedges. It uses a stack home across function calls. The estimate charges for both the save and restore before choosing a register. Five locals can stay in registers at once. Managed values, scheduler checkpoints and unsupported runtime operations retain conventional frames. This pass works per function. It does not compute interference across the entire call graph.

### Inline small guarded helpers

Vulcan can turn one early return followed by scalar work into a conditional expression inside the caller. It evaluates every argument once, from left to right, before testing the guard. Each inlined argument has its own slot. The pass allows at most four parameters, 32 helper nodes and 32 new slots per caller. It rejects managed arguments, additional returns, user calls in the helper and unsupported effects. The expanded expression participates in incremental compilation.

For a conditional helper with one plain integer parameter, a caller can pass a local slot directly. The test runs once and only the chosen arm executes. The caller can expand up to 128 such choices. Branch bodies are limited to small checked scalar expressions.

### Read two bytes and compare signed samples

In production mode, ARM64 and x86-64 can combine two adjacent byte reads into one little-endian halfword load. The [byte-pair pass](../compiler/octet_pair.ty) accepts a plain local index and the same index plus one. Both positions are checked before the load, even on the last byte of a workspace. The first check rejects negative indices and proves that adding one cannot overflow.

```tachyon
fn signed_sample(i: Int) -> Int {
    let word = octet(i) + 256 * octet(i + 1)
    if word < 32768 { word } else { word - 65536 }
}
```

This function reads a signed 16-bit sample at a byte offset. The caller supplies a workspace containing both bytes. A standalone call can use the paired load. Inside eligible loops, [scalar selection](../compiler/select.ty) can also replace the conditional subtraction with a register selection. It requires a nonnegative threshold and a nonnegative subtrahend. This proves that the selected subtraction fits in a signed integer.

For absolute values, the last subtraction still checks for overflow at the minimum integer. For a counter that increments when two integers have different signs, an exclusive OR gives a high bit of exactly zero or one. Adding this bit preserves the overflow check and leaves an unchanged counter at its maximum value when the signs match.

Loop additions, subtractions and comparisons against nonnegative literals through 4,095 can encode the literal directly in the instruction. Signed overflow still follows the same error path. Other expressions retain ordinary evaluation and branch ordering.

See [the binary arithmetic experiment](binary-arithmetic.md) for signed division by positive literal constants inside loops and the [paired measurements](application-benchmarks.md#paired-compiler-and-runtime-follow-up) for build and runtime comparisons.
