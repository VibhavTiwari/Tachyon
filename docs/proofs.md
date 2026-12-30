# Mathematical proofs and slice contracts

## Check a mathematical statement

Give Tachyon a statement and a separate proof. Change the statement or any step and the checker replays the whole argument.

```sh
p=experimental/proofs
./bin/tachyon theorem '0 + n = n' "$p/zero-left.proof"
./bin/tachyon theorem '(x + y) + z = x + (y + z)' "$p/associative.proof"
./bin/tachyon theorem '(A -> B) -> (B -> C) -> A -> C' "$p/compose.proof"
```

The first example proves that adding zero on the left preserves **every natural number**. It checks zero first. Then it shows that if the statement holds for a number, it holds for the next number too. This is induction. The proof has eight lines.

```text
add-zero 0
assume 0 + n = n
add-succ 0, n
hyp 0 + n = n
succ
trans
intro
induct n, 0 + n = n
```

The first step proves the base case using the definition of addition on the right. Inside the assumption, the third step expands `0 + succ(n)` to `succ(0 + n)`. The next three steps use the hypothesis to reach `succ(n)`. The last two steps close the assumption and apply induction. Try the same proof with `'0 + n = 0'`. It fails because the last fact differs from the requested statement.

### Write a proof

Use lowercase letters for arbitrary natural numbers, uppercase letters for propositions, `false` for contradiction and `succ(n)` for the number after `n`. Multiplication binds more tightly than addition, followed by equality, `and`, `or` and implication. `A -> B -> C` means `A -> (B -> C)`. Arithmetic here concerns unbounded natural numbers. Machine integers and overflow require separate checks.

Each line puts one fact onto a stack, except that `assume` opens a new scope. A rule using two facts takes the older one first. Use commas between arguments. Finish with exactly the requested fact and no open assumptions.

| Instruction | What it checks |
| --- | --- |
| `assume A`, `hyp A`, `intro` | Open a scope, recall an active assumption, or close a scope whose single result is B to obtain A → B. |
| `apply`, `pair` | A → B with A gives B. A with B gives A and B. |
| `first`, `second` | Select one side of a conjunction. |
| `left B`, `right B` | Turn A into A or B, or B or A, respectively. |
| `cases`, `absurd A` | A → C with B → C gives (A or B) → C. From false infer A. |
| `refl x`, `symm`, `trans`, `succ` | Prove x = x, reverse an equality, chain two matching equalities or apply successor to both sides. |
| `add-zero x`, `mul-zero x` | Compute x + 0 = x or x * 0 = 0. |
| `add-succ x, y`, `mul-succ x, y` | Unfold x + succ(y) = succ(x + y) or x * succ(y) = x * y + x. |
| `rewrite t, F` | Given x = y and F with x substituted for t, infer F with y substituted for t. |
| `specialize n, x` | Replace free n by a term x. |
| `induct n, F` | Require F at zero and the implication from F at n to F at succ(n). Conclude F at arbitrary n. |

Specialization and induction require the variable to be absent from every open assumption. The [kernel](../experimental/proofs/kernel/src/logic.ty) checks the structure and sorts of every result, including those produced from [readable notation](../experimental/proofs/kernel/src/notation.ty). There is no instruction for admitting an unproved claim. The file limit is 8,192 bytes. A proof permits 512 instructions, 530 ASCII bytes per line, 48 levels of nested parsing and 256 symbols per internal expression.

The trusted rules cover constructive propositional logic, equality and the stated natural-number operations. The implementation depends on its parser, compiler and runtime. It has no dependent types, proof search, user-defined inductive types or theorem library. Success establishes the statement in this fragment. It gives no general guarantee about a compiled program.

## Slice contracts

The [prefix example](../experimental/proofs/prefix.tyc) promises to return the first `n` elements of a list. This experiment checks that the slice is in bounds and that its **length** is `n`. The user writes the two claims and the tool computes the proof. It does not prove anything about the values of the elements.

The [included certificate](../experimental/proofs/prefix.proof) can be checked directly with `./bin/tachyon proof-check experimental/proofs/prefix.tyc experimental/proofs/prefix.proof`. The test suite also regenerates it and compares every byte.

### Run the example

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

With an empty list and `n = 0` the requested end is −1. Arithmetic succeeds, bounds are refuted and the unavailable result leaves the postcondition unknown. No proof is written. A timeout also returns unknown. Pass a timeout in milliseconds as the last argument to `prove` (default 1,000, use 0 to exercise the timeout). The budget applies to the solver process. The launcher supervises it with the host timeout utility or the system zsh timer. Before publishing a new proof it independently replays the certificate and compares every byte. Compilation, input snapshots and final replay are outside the solver budget. Exit status 0 means a proof was written, 1 means a claim was refuted and 2 denotes an incomplete decision without a refutation. Parsing and file failures are reported separately.

### Exact subset

Use the layout in the example, one line per rule. The contract file and caller are limited to 8,192 bytes each. The function has a lowercase name, one `List[Int]` and one `Int`. It returns a `Slice[Int]`.

1. Declare `fn prefix(xs: List[Int], n: Int) -> Slice[Int] {`.
2. Use `requires n >= K and n <= xs.len()`. A strict `<` is also supported.
3. Use `ensures result.len() == n` with an optional ` + C` or ` - C`.
4. Return `xs.slice(A, n)` with an optional ` + B` or ` - B` on the end index.
5. Close the function with `}`.

All constants are nonnegative signed 64-bit literals. The result excludes the end index. A negative start, reversed range, excessive end or signed overflow stops execution. Preconditions with no possible inputs are rejected. The expression has no mutation, effects, recursion or loops, so evaluation terminates with a value or an error. Resource exhaustion is outside the proof. The three-line caller accepts one literal list with 1–256 elements and one signed integer count. The proof covers empty lists even though this literal caller has no type annotation for an empty list.

### How checking works

Let L be the input length, M the largest signed 64-bit integer and d either 0 for the inclusive bound or 1 for the strict bound. Every valid input lies in the triangle `K ≤ n ≤ L − d`, `L ≤ M`. Every expression is linear plus a constant.

- The [Tachyon prover](../experimental/proofs/kernel/src/contract.ty) computes tight ranges for the end, result length and remaining space. It checks available headroom before each potentially overflowing sum.
- A separate function evaluates the three vertices of the triangle. Every affine expression reaches its extremes at vertices, so checking those points covers all allowed integer pairs. The checker reconstructs all expected steps, including the exact source digest and rewrite rule. The [launcher](../experimental/proofs/run) compares every byte of the supplied certificate before allowing the rewrite.
- The translator uses the same private source snapshot. A production build with a verified proof can replace `n + 0` by `n`. This identity preserves every signed integer and cannot overflow. All builds retain contract, arithmetic and bounds guards.
- The [test suite](../experimental/proofs/test) checks both modes and rejects altered proofs, stale sources, leaked assumptions, malformed inputs and unsafe arithmetic. A bounded sweep checks 1,960 offset and bound combinations against concrete inputs. Timer tests cover failure, missing output, partial writes and late completion. Run it with `./experimental/proofs/test`.

The slice proof depends on the restricted parser, vertex checker, launcher, digest utility, compiler, runtime and host. Applying the result also depends on the translator. The certificate covers the source-level slice property and one identity rewrite. It does not certify the complete executable or other Vulcan optimizations.
