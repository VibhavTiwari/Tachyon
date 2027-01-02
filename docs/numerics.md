# Numerical kernels and training

The [numerics project](../experimental/numerics/src/main.ty) runs locally on the CPU. Its small, fixed networks test computations that a speech encoder would need. They have no vocabulary or speech training data.

```text
./bin/tachyon test experimental/numerics --dev
./bin/tachyon test experimental/numerics --production
./bin/tachyon run experimental/numerics --production -- check
./bin/tachyon run experimental/numerics --production -- benchmark
```

## Packed matrices

[pack_codes](../experimental/numerics/src/packed.ty) accepts signed INT4 or INT8 values in row-major order. The first INT4 value occupies the low nibble. Odd sizes leave the final high nibble unused. The logical count excludes padding. Column selections retain the backing bytes and use offsets and strides in cells. Use one scale and zero point per matrix or one pair per row. Scales must be within 10⁻¹² to 10¹². Quantisation divides by the scale, rounds ties to even, adds the zero point and rejects out-of-range codes.

`project(a, b, bias, tile, divisor, max_cells)` calculates A times the transpose of B. It subtracts zero points before multiplying. Bias uses integer accumulator units. A zero divisor returns biased integers. A positive divisor folds ReLU, division with ties to even and saturation to 127 into the output store. Input and output matrices have at most 4,194,304 cells each. The additional output budget limits logical cells. Accumulation uses signed 64-bit arithmetic and checks the biased result against signed 32-bit bounds before activation. The result list stores machine words.

Checks cover all 272 codes, strides, odd sizes, six output tile sizes and the boundary between 131,071 and 131,072 products of −128 by −128. When the tile, output rows and output columns each reach eight and the inner dimension reaches 16, the kernel decodes panels of up to 64 × 512 values. It reuses them across output cells. Smaller jobs use a direct loop. Both paths apply the same bias, rounding and saturation rules.

`project_parallel(a, b, bias, tile, divisor, max_cells, workers)` partitions output rows across one to eight local processes. Choose at most one per row. One runs directly in the caller. With two or more, the first request reserves the process’s shared workspace for nine control words and the output cells. A later request that needs more space returns an error. Start with the largest result when reusing a process. Every process must finish successfully and mark its rows complete. A failure discards the entire output. Use `./bin/tachyon run experimental/numerics --production -- parallel` to compare worker counts and check recovery after overflow.

[Compressed sparse rows](../experimental/numerics/src/sparse.ty) require sorted unique column indices and nonzero integer values. A row can be empty. The example checks a 3 × 64 matrix against an independent dense dot product with multi-limb signed accumulation. Absolute error was zero. The sparse numerical payload uses 112 bytes including offsets, against 1,536 dense bytes, excluding object headers and the common input vector. The reference can return a decimal result larger than a machine word, including 2¹²⁸.

## Compare dense, sparse and mixed-precision matrix products

Run `./bin/tachyon run experimental/numerics --production -- matrix`. The [matrix module](../experimental/numerics/src/matrix.ty) provides three operations.

- `dense_mv(rows, cols, a, x)` multiplies a row-major matrix by one vector. The dense matrix can hold up to 4,194,304 cells. Every input must be an integer between −1,000,000 and 1,000,000, keeping even the largest possible dot product within a signed 64-bit word.
- `compress_rows(rows, cols, a)` converts the same matrix to canonical sparse rows for `sparse_mv`. It preserves empty rows.
- `mixed_mv(a, x, max_rows)` uses packed INT4 or INT8 weights, an INT8 input row, integer accumulation and Float64 rescaling. Each operand has a zero point and a scale. Weight calibration can vary per row. It rejects incompatible shapes, insufficient output budgets and products outside the checked accumulator range.

A 33 × 65 matrix with 384 nonzero entries has an empty first row and an odd final packed nibble. The test checks every row against independent multi-limb integer arithmetic. For the packed cases the signed dot product is divided by exactly 64 or 128. Both x86-64 Linux modes produced the following results.

| Representation | Matrix bytes | Vector bytes | Maximum absolute error |
| --- | ---: | ---: | ---: |
| Dense integer | 17,160 | 520 | 0 |
| Compressed sparse rows | 6,416 | 520 | 0 |
| Packed INT4 × INT8 | 1,601 | 81 | 0 |
| Packed INT8 × INT8 | 2,673 | 81 | 0 |

These counts include index arrays and calibration parameters. They exclude object and allocator overhead, output and scratch space. The chosen scales are exactly representable in binary. Other scales can introduce rounding, and quantising real-valued inputs can further change the result.

## Differentiate and resume training

[backward](../experimental/numerics/src/reverse.ty) differentiates the last scalar output with respect to the inputs. The tape accepts addition, subtraction, multiplication, ReLU and simulated INT8 clipping. Reused operands accumulate multiple contributions. ReLU uses derivative zero at zero. The INT8 surrogate passes gradients only inside its clip interval. At most 65,536 scalar slots are allowed. Inputs, results and accumulated gradients must stay within ±10¹².

The 14 active and inactive branch comparisons against finite differences had maximum absolute error 6.30 × 10⁻¹⁰ or less on Linux x86-64. The test threshold is 10⁻⁷. The simulated quantiser uses a surrogate derivative and is excluded from the finite-difference comparison.

Choose a fresh path in a private directory.

```text
./bin/tachyon run experimental/numerics --production -- train build/step32.txt
./bin/tachyon run experimental/numerics --production -- resume build/step32.txt
```

[Training](../experimental/numerics/src/training.ty) fits 2x + 3y + 1 using a four-parameter network. Two local processes split each 16-example batch when supported. Each example contributes integer gradients in units of 2⁻²⁰. Only the parent updates momentum and weights after both workers finish. Unsupported hosts use serial computation. The file contains the parameters, momentum, random state, cursor, step and a checksum for accidental corruption. Use trusted files. The checksum does not authenticate a model.

The Linux checkpoint test interrupts a child twice on update 33. First it exits after writing only part of a gradient shard. On the second pass it writes the complete shard and the completion marker, then exits with status 29. Both failed attempts leave the saved state untouched. Each retry restores the weights, momentum, random state, cursor and step. The serial and resumed states must match exactly. A separate `train` and `resume` run in both modes matched serial updates 33 and 96 exactly, including optimiser state. Final mean squared error on 64 held-out midpoints was 8.07466445 × 10⁻⁷ in both modes. The prediction at (0.5, 0.75) was 4.2495618841 against 4.25. Arbitrary tensor differentiation, cross-device training, activation recomputation and speech accuracy remain untested.

## Fixed binary frame service

```text
./bin/tachyon run experimental/numerics --production -- frames cpu <frames.bin >scores.bin
```

Each 16-byte frame holds signed INT8 values. The [service](../experimental/numerics/src/frame.ty) emits four unsigned bytes per frame. A partial frame exits with status 2 without emitting that frame. Metal and NVIDIA requests fail unless followed by `--allow-cpu`. Only the CPU is implemented.

The fixed projection sizes are 16 → 8 → 8 → 4. The 144-byte workspace holds 112 bytes of packed weights and two 16-byte activation slots. The kernel reuses a slot only after its last read. It makes no per-frame heap allocations. The workspace excludes the executable, stack, process and I/O buffers.

Use `timed-frames 1000` instead of `frames cpu` to require completion of each CPU projection within 1,000 μs. Supply an integer from 1 to 1,000,000 μs. The timer starts after the full frame arrives. If the monotonic clock fails or the projection takes too long, the service exits with status 3 before writing the late result. Earlier complete scores remain valid. The timer excludes input and output waits. It detects a miss after computation and cannot guarantee a hard deadline.

For a contention test on x86-64 Linux, the executable and a busy process shared one CPU. Three benchmark runs per mode each encoded 100,000 synthetic frames with an 8 MiB address-space limit per encoder. The benchmark records the maximum observed projection time and counts projections over 1 ms.

| Mode | Largest observed interval | Over 1 ms out of 300,000 |
| --- | ---: | ---: |
| Development | 26,460 μs | 137 |
| Production | 8,747 μs | 106 |

Both modes produced 100,000 matching scores for zero input frames under a 100,000 μs budget and stopped before publishing the first result under a 1 μs budget in this run. The benchmark measures CPU projections. Physical-device transport, hard real-time scheduling and M5 hardware remain untested.

## Bounded PCM stream and synthetic controls

The [CPU classifier](../experimental/numerics/src/voice.ty) separates synthetic periodic waves from two kinds of noise. It tests a training and inference path using short audio frames. It has no microphone input, vocabulary or labelled speech data.

```text
./bin/tachyon run experimental/numerics --production -- voices
./bin/tachyon run experimental/numerics --production -- detect <samples.pcm >decisions.bin
```

Each input frame contains 160 mono samples of signed little-endian PCM16 at 8 kHz, or 20 ms. Supply raw samples without a container header. The classifier removes the mean and measures normalised correlation between adjacent samples using bounded integer arithmetic. It sets its decision threshold halfway between two training centroids. Both commands train locally on 64 pairs generated from fixed seeds.

The held-out set uses separate seeds, unseen wave periods and stronger noise. Both Linux modes computed a threshold of 4,858 / 10,000. Of 96 noisy triangular waves, 90 passed. Of 96 white or filtered noise frames, none passed. These results describe only the generated data. Real speech, silence detection under changing conditions, transcription and device latency remain untested.

`classify(samples, threshold)` accepts one to eight complete frames and returns one decision per frame. Invalid samples or a partial frame fail the whole batch. The `detect` command reads a single frame at a time, reuses a 320-byte input workspace and emits one binary byte, 1 for a score above the threshold or 0 otherwise. The workspace figure excludes temporary lists, training, stack and runtime storage. The command stops after 4,096 frames. A truncated final frame or input beyond the cap returns status 2. Earlier complete frames remain on the output stream. Close standard input to signal completion.

## Native matrix products

In production, `Float32` and `Float64` matrix multiplication on x86-64 and Arm64 uses two 128-bit accumulators when the right input has consecutive columns. One left value feeds eight single-precision or four double-precision columns. The loop follows the actual row and column strides. Short tails, mapped views and unsupported layouts use the scalar implementation. Development builds retain the scalar path.

Each lane multiplies and adds separately in the original order. This preserves per-operation rounding. Infinity or NaN in a product or running sum stays nonfinite through later additions. A check across both accumulators rejects a nonfinite lane before either vector is stored. The [regression cases](../tests-native/tensors.cases) include cancellation, separate rounding, a transposed input, an odd tail and overflow in the last lane.

For dense `Int` products with at least four rows, four columns and two terms, Vulcan can use four 64-bit SIMD lanes. A scan first checks that every input fits signed 16 bits. The inner dimension must fit 31 bits. Every partial sum then has magnitude below 2⁶¹. Arm64 widens before accumulating. SSE2 offsets each signed product by 2³¹ and starts the accumulator at minus the total offset. An out-of-range input falls back to checked scalar arithmetic, preserving valid large values and intermediate overflow errors.

For at least 16 rows, columns and terms, the same scan can prove a tighter bound. Flip the bits of each negative input and leave positive inputs unchanged. For each matrix take the bitwise OR of the resulting values and add one. These bounds cover the magnitudes of all inputs, including −32,768. If both bounds multiplied by the inner dimension fit a signed 32-bit integer, every partial sum and every pair of products also fits.

Vulcan can then accumulate 16 columns in parallel. A 3,840-byte stack buffer holds up to 120 terms of the right matrix at a time. SSE2 combines two terms at once. NEON widens signed halfwords during multiplication. The final odd term reads only one input and a short final panel recomputes overlapping columns from zero. Stored results remain ordinary signed 64-bit integers. Insufficient stack space or an inconclusive bound keeps the four-column implementation.

On x86-64 Linux the first qualifying product checks the CPU for AVX2 and the operating system for XMM and YMM state support. The process caches the result. When both checks pass, four rows share each packed pair of inputs. Eight 256-bit registers accumulate 64 output cells. Intermediate blocks keep signed 32-bit totals in the new output panel until the final block widens them to ordinary `Int` cells. Remaining rows and machines without AVX2 keep the SSE2 implementation. The same magnitude proof gates both paths.

## Share a flat list

For a flat list with word-sized elements, `tensor(values)` retains the list and stores only a one-axis descriptor. A later update sees that both the tensor and the list reference the same storage, so the original tensor keeps its values. The list lives until the last view goes away. Nested lists and conversions to packed cell widths still materialise a payload.

## Index a tensor without a temporary list

The compiler passes up to six scalar indices directly to the runtime. For example, a `strict fn` can read `t.at(row, col)` without allocating a list. The reader checks rank and then bounds before accessing a cell. It preserves view mappings, narrow cell loads and ownership of a selected object. Longer index sequences and dynamic lists such as `t.at(indices)` still use the general path.

In production loops the compiler can inline a two-coordinate `Int` read. The shape and both indices must pass their usual checks. Only a contiguous word-sized tensor without a mapping can take the direct load. A transposed or remapped tensor returns to the shared reader after the bounds checks.

## Elementwise addition

Production x86-64 and Arm64 builds add eight contiguous `Float32` or four contiguous `Float64` elements at a time. Both inputs must have identical shapes and plain row-major storage. Each lane keeps its original precision. A nonfinite result fails the operation before that group is written. Remaining elements, views with index maps and development builds use the checked scalar loop. Programs without a reachable floating-point tensor addition omit these kernels.
