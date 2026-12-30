# Slice contracts and checked proofs

The [prefix example](../experimental/proofs/prefix.tyc) promises to return the first `n` elements of a list. This experiment checks that the slice is in bounds and that its **length** is `n`. The user writes the two claims and the tool computes the proof. It does not prove anything about the values of the elements.

The [included certificate](../experimental/proofs/prefix.proof) can be checked directly with `./bin/tachyon proof-check experimental/proofs/prefix.tyc experimental/proofs/prefix.proof`. The test suite also regenerates it and compares every byte.

## Run the example

```sh
p=experimental/proofs
w=$(mktemp -d)
./bin/tachyon prove "$p/prefix.tyc" "$w/good"
./bin/tachyon proof-check "$p/prefix.tyc" "$w/good"
./bin/tachyon contracts "$p/prefix.tyc" "$p/call.ty" --production --proof "$w/good" -o "$w/prefix"
"$w/prefix"
```

The caller supplies `[11, 22, 33]` and `2`. The compiled binary prints the length 2 followed by 11 and 22. Try replacing the count with 4. The binary reports the caller's name and line 2. With a valid count and an incorrect length claim, the postcondition reports the function's result on line 4.

### Find a counterexample

```sh
sed 's/n + 0/n - 1/' "$p/prefix.tyc" >"$w/short.tyc"
./bin/tachyon prove "$w/short.tyc" "$w/bad"
```

With an empty list and `n = 0` the requested end is −1. Arithmetic succeeds, bounds are refuted and the unavailable result leaves the postcondition unknown. No proof is written. A timeout also returns unknown. Pass a timeout in milliseconds as the last argument to `prove` (default 1,000, use 0 to exercise the timeout). The budget applies to deciding the claims. Exit status 0 means a proof was written, 1 means a claim was refuted and 2 denotes an incomplete decision without a refutation. Parsing and file failures are reported separately.

## Exact subset

Use the layout in the example, one line per rule. The contract file and caller are limited to 8,192 bytes each. The function has a lowercase name, one `List[Int]` and one `Int`. It returns a `Slice[Int]`.

1. Declare `fn prefix(xs: List[Int], n: Int) -> Slice[Int] {`.
2. Use `requires n >= K and n <= xs.len()`. A strict `<` is also supported.
3. Use `ensures result.len() == n` with an optional ` + C` or ` - C`.
4. Return `xs.slice(A, n)` with an optional ` + B` or ` - B` on the end index.
5. Close the function with `}`.

All constants are nonnegative signed 64-bit literals. The result excludes the end index. A negative start, reversed range, excessive end or signed overflow stops execution. Preconditions with no possible inputs are rejected. The expression has no mutation, effects, recursion or loops, so evaluation terminates with a value or an error. Resource exhaustion is outside the proof. The three-line caller accepts one literal list with 1–256 elements and one signed integer count. The proof covers empty lists even though this literal caller has no type annotation for an empty list.

## How checking works

Let L be the input length, M the largest signed 64-bit integer and d either 0 for the inclusive bound or 1 for the strict bound. Every valid input lies in the triangle `K ≤ n ≤ L − d`, `L ≤ M`. Every expression is linear plus a constant.

- The [prover](../experimental/proofs/prove) computes the possible ranges and remaining space on both sides of the slice with arbitrary-precision integers.
- A [separate checker](../experimental/proofs/check) computes the actual end and promised length at all three corners of the triangle. Linear expressions reach their extremes at corners. Checking each corner therefore covers every allowed pair, including all integer pairs. The checker requires all steps in order, the exact source digest and the correct rewrite rule. It never evaluates proof text as code.
- The [contract compiler](../experimental/proofs/contracts) translates the checked grammar into ordinary Tachyon. A production build supplied with a matching verified certificate can replace `n + 0` with `n`. Zero cannot change a signed integer or overflow. The same source snapshot is checked and translated. A stale proof fails. Without a proof the frontend emits the original expression. All builds keep contract, arithmetic and bounds guards.
- [Tests](../experimental/proofs/test) alter a step, insert an assumption, remove a lemma, change the source, force an unknown result and compare compiled output with and without the rewrite.

The trusted components are the [shared parser](../experimental/proofs/Contract.pm), the checker, Perl and its integer and digest libraries. Connecting the result to execution also trusts the translator, Tachyon compiler, runtime and host. The certificate establishes a property of the restricted source and one identity rewrite. It does not certify a complete executable or the rest of Vulcan.
