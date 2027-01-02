# Arithmetic around a binary base

The [experiment](../benchmarks/arithmetic/bases.ty) compares ordinary integer arithmetic with three ideas from the [Vidaara arithmetic course](https://vidaara.org/tutorials/vedic-math). It replaces decimal places with groups of bits. The compiler uses a separate, exact reciprocal method for eligible loops. No syntax, integer widths or error rules change.

## Try it

Run from a built checkout. Supply a method, iteration count and seed on separate lines.

```text
./bin/tachyon test benchmarks/arithmetic/bases.ty --production
./bin/tachyon benchmarks/arithmetic/bases.ty --production -o build/bases
printf '8\n10000000\n251\n' | ./build/bases
```

Method 0 runs the 65,536-pair check and needs no more input. Methods 1 through 7 reuse a page of 2,048 runtime-generated operands. The same loop overhead and input preparation are included in each timing. Method 8 measures a chain in which each result feeds the next iteration.

| Method | Calculation |
| ---: | --- |
| 1 | Multiply two integers directly. |
| 2 | Set B to 65,536. With u = a − B and v = b − B, compute B(a + v) + uv. |
| 3 | Split each input at bit 8 and combine its four cross products. |
| 4 | Square an integer directly. |
| 5 | Square using B(a + u) + u². |
| 6 | Divide a nonnegative integer by 65,535. |
| 7 | With n = hi × B + lo, add a carry to hi if hi + lo reaches B − 1. |
| 8 | Starting at zero, update x to (9,973x + i) / 10,000. |

The product identities are exact over mathematical integers. A checked program can fail if a new intermediate exceeds its allowed range. The experiment uses bounded inputs. Method 7 requires 0 ≤ n < (B − 1)² so there can be at most one carry. None of these product or carry formulas is a blanket rewrite in Vulcan.

## What ships

The [constant divisor pass](../compiler/divisor.ty) operates inside production loops on supported ARM64 and x86-64 targets. For a positive literal d greater than one it can replace division with a shift or a high-half multiply, shift and sign adjustment. The corresponding remainder is x − qd, or a biased mask for powers of two. A variable divisor, zero, a negative literal or a different target retains the existing path. Numerator operations still execute with their original overflow checks.

For d that is not a power of two, the compiler tracks the gap between a multiple of d and a power of two. This adapts the idea of working with the distance to a base. Multiplication by a scaled reciprocal is an established compiler technique.

1. Start with m = ceil(2⁶³/d), g = md − 2⁶³ and k = 0. Use the quotient and remainder of the largest signed integer to avoid constructing a positive 2⁶³ in an Int.
2. Double the base. If g ≥ d − g, use 2m − 1 and g − (d − g). Otherwise double m and g. Increment k. This preserves md = 2^(63+k) + g and 0 < g < d.
3. Stop at the first k ≥ 1 with g ≤ 2^k. This occurs by k = ceil(log₂ d), so the multiplier fits an unsigned word. If its signed interpretation is negative, add x to the signed high product to recover the correct high half.
4. For x ≥ 0 the approximation exceeds x/d by strictly less than 1/d. The distance to the next integer is at least 1/d. Taking the floor gives the quotient. For x < 0 it undershoots by a positive amount at most 1/d. Its floor is exactly one below truncation towards zero, including for exact multiples. Add one for a negative dividend.

This argument covers signed 64-bit division by the stated constants. It is a mathematical justification of the transformation. It does not verify the complete machine-code generator or floating-point arithmetic.

## Measurements

The following medians are child CPU milliseconds on a shared Linux x86-64 Intel Xeon Platinum 8573C. Clients ran on a single logical CPU per experiment. Each method used three warmups and 23 measured launches, varying the seed and rotating the first client. Methods 1 through 7 used 2.5 million iterations. Method 8 used 10 million.

The comparison below uses the same compiler source in both columns, with just the loop division change removed from the first build. Both include the other compiler improvements. The reference calculation used arbitrary-precision integers.

| Operation | Division pass disabled | Enabled |
| --- | ---: | ---: |
| Direct multiply | 6.771 | 7.338 |
| Near-base multiply | 10.991 | 11.497 |
| Crosswise multiply | 16.908 | 17.023 |
| Direct square | 5.449 | 5.333 |
| Near-base square | 8.602 | 8.306 |
| Division by 65,535 | 9.934 | 6.371 |
| Explicit one-carry formula | 8.106 | 8.295 |
| Repeated scaling | 79.332 | 39.765 |

The winning strategy depended on the operation. Direct multiplication and squaring were cheaper than expanding the products. The scaled reciprocal nearly halved the time for the dependent division chain. The multiplication rows also show the amount of variation to expect on this host. A prototype that expanded all positive literal divisions grew a generated 4,096-rule binary from 554,088 to 656,488 bytes. Restricting expansion to loops restored its original size.

The [regression cases](../tests-native/constant_division.cases) reconstruct 49,152 quotient and remainder pairs. A separate comparison exercised 1,520 divisors and 104 signed inputs per divisor, including both endpoints and neighbours of exact multiples. All 316,160 results matched the same independent reference on Linux x86-64 and emulated Linux ARM64 in both modes. Repeating an input on several targets does not create additional unique cases.
