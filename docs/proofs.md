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

### What the theorem checker trusts

- The table above lists the logical rules. Variables range over arbitrary propositions or natural numbers. The checker assumes the usual zero and successor interpretation, the four recursion equations for arithmetic, equality with substitution, natural-number induction and constructive logic with contradiction elimination. Assumptions may be reused or left unused. A scope cannot consume an older fact. Only its single conclusion wrapped in an implication escapes.
- Proofs have no declarations, imports, forward references or facility for adding axioms. An active hypothesis must match exactly. A proof of `A -> A` does not establish `A`. Tactics and model output supply ordinary steps and cannot bypass replay.
- The implementation trusts the input snapshot, notation parser, sort and substitution checks, inference functions, compiler, runtime, operating system and machine running them. Supply a stable regular file in printable ASCII with LF or CRLF endings. The [reader](../experimental/proofs/kernel/src/paper.ty) reads at most 8,193 bytes to detect overflow before decoding a line.
- The vector, contract, compiler, enumeration and protocol checkers below use separate arguments. They cannot introduce new facts into the theorem kernel. There is no general dependent type system or facility for user-defined inductive types. A theorem alone gives no guarantee about a compiled program.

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

With an empty list and `n = 0` the requested end is −1. Arithmetic succeeds, bounds are refuted and the unavailable result leaves the postcondition unknown. No proof is written. A timeout also returns unknown. Pass a timeout in milliseconds as the last argument to `prove` (default 1,000, use 0 to exercise the timeout). The budget applies to the solver process. The launcher checks a monotonic deadline and reaps the solver if time runs out. Before publishing a new proof it independently replays the certificate and compares every byte. Compilation, input snapshots and final replay are outside the solver budget. Exit status 0 means a proof was written, 1 means a claim was refuted and 2 denotes an incomplete decision without a refutation. Parsing and file failures are reported separately.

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
- A separate function evaluates the three vertices of the triangle. Every affine expression reaches its extremes at vertices, so checking those points covers all allowed integer pairs. The checker reconstructs all expected steps, including the exact source digest and rewrite rule. The [launcher](../experimental/host/src/proof.ty) compares every byte of the supplied certificate before allowing the rewrite.
- The translator uses the same private source snapshot. A production build with a verified proof can replace `n + 0` by `n`. This identity preserves every signed integer and cannot overflow. All builds retain contract, arithmetic and bounds guards.
- The [test suite](../experimental/host/src/proof.ty) checks both modes and rejects altered proofs, stale sources, leaked assumptions, malformed inputs and unsafe arithmetic. A bounded sweep checks 1,960 offset and bound combinations against concrete inputs. Timer tests cover failure, missing output, partial writes and late completion. Run it with `./bin/tachyon proof-test`.

The slice proof depends on the restricted parser, vertex checker, launcher, digest utility, compiler, runtime and host. Applying the result also depends on the translator. The certificate covers the source-level slice property and one identity rewrite. It does not certify the complete executable or other Vulcan optimizations.

## Prove a loop invariant

```text
./bin/tachyon run experimental/proofs/kernel --production -- loop experimental/proofs/affine.ty
./bin/tachyon run experimental/proofs/affine.ty --production
```

The [example](../experimental/proofs/affine.ty) starts at 4 and adds 3 each turn. Entering 5 prints 19. The [checker](../experimental/proofs/kernel/src/affine.ty) proves the invariant `total == 3 * i + 4` at entry, after each addition and at exit for every permitted input. The remaining work `n - i` decreases by one. For a positive step it checks the bound against `(Int.max - initial) / step` before any multiplication could overflow.

Only the exact 11-line template with nonnegative signed 64-bit decimal constants is supported. Its comments carry the invariant and postcondition for this checker. The ordinary compiler ignores these comments. The proof assumes the documented semantics of the input guard, exclusive upper bound, checked addition and return. It covers the source, excludes resource exhaustion and never executes the proposed loop. Changing the increment to 4 refutes the invariant at `n = 1`. A different loop body is unresolved. Both outcomes return a nonzero status.

## Check Vulcan against its own source

Tachyon can prove specific properties of its own compiler. For example, when the optimizer sees two integer literals, it must leave an overflowing addition in the program so the program still reports the error. The checker considers every possible pair of signed 64-bit operands, including the smallest and largest values.

Run the source proof and its mutation tests from the repository root.

```text
./bin/tachyon run experimental/proofs/self --dev -- compiler
./bin/tachyon run experimental/proofs/self --production -- compiler
./bin/tachyon test experimental/proofs/self --dev
./bin/tachyon test experimental/proofs/self --production
```

The [source reader](../experimental/proofs/self/src/source.ty) checks the layout of the relevant functions in [core.ty](../compiler/core.ty), [constants.ty](../compiler/constants.ty) and [vulcan.ty](../compiler/vulcan.ty). It fixes the operand bindings, integer limits, branch order, return sites and literal constructors. It extracts the actual guards, arithmetic expressions, shortcut conditions and comparisons. Unsupported syntax and changes to the fixed layout stop the proof.

| Property | What the checker establishes |
| --- | --- |
| Checked addition and subtraction | The overflow guard always runs safely and is true exactly when the mathematical answer falls outside the signed 64-bit range. Every safe pair produces the exact answer. The overflow branch keeps the original operation. |
| Integer shortcuts | For these two operations, keeping the left operand requires a literal zero on the right. Keeping the right operand requires addition with a literal zero on the left. Each shortcut preserves the retained operand and cannot hide arithmetic overflow. The two literal flags vary independently of the operand data, so a nonliteral with zero in its data field cannot be dropped. |
| Multiplication, division and remainder shortcuts | The checker verifies exactly when Vulcan may return an operand. It allows `x * 1`, `1 * x` and `x / 1` when the one is a literal. It rejects a shortcut for `1 / x` or any remainder. The expression that supplies `x` must still run. |
| Six comparisons | The shortcuts cannot intercept a comparison. For literal operands, each folded comparison agrees with signed ordering or equality, even if subtracting the operands would overflow. |
| Short-circuit evaluation | The checker fixes the order of visits and the literal test in `v_binary`. It verifies that the optimiser skips the right operand only when the left literal already decides `and` or `or`. When the left operand is unknown, neither arithmetic shortcut may trap or discard a Boolean operand. Arithmetic and comparison operations must still visit both sides. |

The [interpreter](../experimental/proofs/self/src/circuit.ty) represents each result bit and the absence of a trap as Boolean functions. It tracks which side of `and` or `or` actually runs. The [specification](../experimental/proofs/self/src/checks.ty) uses a separate subtraction circuit with a borrow bit and detects overflow from operand and result signs. The interpreter uses a two's-complement adder and the carries into and out of the sign bit. The specification derives signed order from the sign of the difference corrected for overflow.

[Reduced ordered binary decision diagrams](../experimental/proofs/self/src/bdd.ty) share identical subproblems. Equal branches collapse and each distinct decision has one node. Comparing canonical nodes therefore covers all 2¹²⁸ integer pairs without running a separate test per pair. Changing `a+b` to `b+a` still passes. Reversing the order of the two tests in `b > 0 and a > hi-b` fails because `hi-b` can then overflow for a negative `b`.

The checker accepts at most 65,536 bytes and 2,048 lines per file, 512 bytes per line, 256 bytes per extracted expression and 24 recursive parsing levels below the root. It stops before allocating node 262,144 or exceeding five million uncached decision steps. Only a successful run establishes the listed properties.

This proof assumes well-formed compiler sources with unique declarations, correctly typed input nodes, the documented operator codes, literal semantics and working memory primitives. It trusts the checker, compiler and runtime that execute it. For `*`, `/` and `%` it checks the shortcut conditions only. It assumes the usual arithmetic identities for one. General constant folding for these operations, the remaining optimiser passes, memory safety and code generation still require separate verification.

## Generate and replay a proof

```text
./bin/tachyon run experimental/proofs/kernel --production -- search '0 * n = 0'
./bin/tachyon run experimental/proofs/kernel --production -- bench
./bin/tachyon run experimental/proofs/kernel --production -- library
```

The [search procedure](../experimental/proofs/kernel/src/search.ty) tries assumptions, implication, conjunction, disjunction, arithmetic simplification and induction. It prints ordinary proof steps only after the original parser and kernel accept them. Save those lines in a new file to use them with `tachyon theorem`. Failure means the tactic found no proof within its budget. A valid statement can still fail.

When a rule needs several facts together, search can now build the missing premise. For example, it derives `C` from `A and B -> C`, `A` and `B` by pairing the last two facts. It can also split a disjunction inside a larger premise, prove both cases in separate scopes and combine the results.

```text
./bin/tachyon run experimental/proofs/kernel --production -- search 'A and (B or C) -> (A and B) or (A and C)'
./bin/tachyon run experimental/proofs/kernel --production -- search '((A -> B) -> C) -> B -> C'
```

The fallback shares a limit of 384 search calls across all branches, stops at 24 active goals and avoids repeating an active goal in the same context. Exhausting this budget leaves the goal unresolved. Every generated step must still pass the same independent replay checks.

If `a = b` and `c = d`, the prover can now derive `(a + c) * succ(a) = (b + d) * succ(b)`. It proves each changed argument equal, chooses a fresh substitution variable and constructs ordinary rewrite steps. The independent kernel still checks every step. This is called congruence. The search limits still apply, so a failure to find a proof leaves the question open.

Search can also follow equality chains in both directions and lift them through up to 12 matching successors. Try `search 'x = y and z = y -> succ(x) = succ(z)'`. The search visits at most 96 distinct terms in a chain.

```text
./bin/tachyon run experimental/proofs/kernel --production -- challenge
```

The [fixed extension](../experimental/proofs/kernel/src/challenge.ty) adds 30 development goals and eight negative controls. The command fails if at most 95% of the positives are solved, any proof fails replay or any negative succeeds. It lists unresolved cases. Rejection of a negative control only shows that search did not prove it.

Search proved all 30 statements in the original set and all 30 in the extension. The kernel replayed every result. These goals exercise the supported rules. They do not estimate performance on unseen mathematics. Search accepts up to 128 internal symbols, 12 recursive levels and 96 processed facts per local context.

For addition, the tactic recognises either direction of `(x + y) + z = x + (y + z)`. It proves the equality by induction on a fresh variable, then substitutes the actual last term. All three terms may be expressions. Try `search 'a * t + (succ(b) + z) = (a * t + succ(b)) + z'` and compare the generated steps with the [handwritten proof](../experimental/proofs/associative.proof). The tactic needs two unused lowercase letters. If it runs out of names, it leaves the goal open.

Nested induction also proves `x + y = y + x` and `x * (y + z) = x * y + x * z`. Exchange uses a second induction to move the successor out of the left summand. The multiplication proof uses associativity inside its induction step. The variables may stand for compound terms. The tactic checks for unused variable names, then the kernel checks every assumption and substitution.

```text
./bin/tachyon run experimental/proofs/kernel --production -- search 'x * (y + z) = x * y + x * z'
```

### Rearrange a sum

```text
./bin/tachyon run experimental/proofs/kernel --production -- search 'a + b + c + d = c + a + d + b'
```

The search arranges both sides in a common order, treating products and successors as whole terms and preserving duplicates. It then proves each exchange and reassociation, including changes inside a larger sum. Replay checks the entire derivation. Equal-looking lists alone cannot establish an equality.

This fallback considers at most six summands and sixteen expressions per side. The checker still enforces its ordinary step and text limits. Running out of space leaves the goal unresolved.

### Reuse a theorem

The [mathematics library](../experimental/proofs/kernel/src/laws.ty) replays 20 named theorem schemas. The catalogue lists the name, parameter order and claim. Use `statement` to see the chosen instance and `lemma` to print the steps. Omit all arguments after the name for the general theorem.

```text
./bin/tachyon run experimental/proofs/kernel --production -- catalogue
./bin/tachyon run experimental/proofs/kernel --production -- statement mul-comm 'x + y' z
./bin/tachyon run experimental/proofs/kernel --production -- lemma mul-comm 'x + y' z
```

Here `mul-comm` proves `(x + y) * z = z * (x + y)`. Substitutions are simultaneous. Giving `y` then `x` swaps the variables. A proposition, a malformed term, an incorrect argument count or a proof over budget fails. Save the printed steps alone to a proof file to replay with `theorem`. The [cross-mode test](../tests-native/laws.ty) builds two fresh checkers. Each replays the other build's files and rejects the same files against an incorrect goal. The kernel has no rule for trusting a lemma by name.

The 445-step `monomial-product` proof establishes the coefficient identity `(z*w)*(x+y) = (z*x)*w + z*(w*y)` for two monomials with natural coefficients and exponents. The examples include area identities, discrete differences, inclusion and exclusion for masses split into two exclusive parts and one shared part, and pointwise set identities. For `interior-idempotent`, fix a point. Let `A`, `B` and `C` mean that it lies in a set, its interior and the interior of that interior. Let `D` mean the first interior is open. The implication derives both directions between `B` and `C` from contraction, a monotonicity instance, openness and the inclusion of an open set in its own interior. These are pointwise assumptions. The checker does not infer a topology or prove general real analysis.

Four [additional checks](../experimental/proofs/kernel/src/library.ty) exhaust finite domains directly in Tachyon. The formal derivative satisfies the product rule on all 729 pairs of quadratic-or-lower polynomials with coefficients in −1, 0 and 1. Interior preserves binary intersections and is idempotent for all subsets of all 29 labelled three-point topologies. Inclusion and exclusion agree for all 256 pairs of events with four outcome weights 1, 2, 3 and 4. Manhattan distance satisfies the triangle inequality on all 15,625 triples of a five-by-five grid. Finite enumeration trusts its own definitions and checker. These checks do not prove analogues for arbitrary spaces.

### Check an outside suggestion

```text
./bin/tachyon experimental/proofs/kernel --production -o build/proof-kernel
./bin/tachyon run experimental/proofs/compare.ty --production -- ./build/proof-kernel 'A and B -> B and A' experimental/proofs/exchange.proof
```

Supply a trusted checker executable first. The last file contains plain text steps produced by a person or model. The checker never executes the steps as a program or treats a supplied premise as true. `hyp A` without an active assumption fails. The [comparison](../experimental/proofs/compare.ty) alternates seven runs per accepted path and reports median CPU microseconds, including process launch. It stops on a failed replay. No model service is required. This experiment measures proof checking and local search. It excludes suggestion generation and gives no estimate of a particular model's success rate.

For a fixed comparison, run the following command in both modes.

```text
./bin/tachyon run experimental/proofs/kernel --production -- evaluate experimental/proofs/candidates.txt
```

The [12 offline proposals](../experimental/proofs/candidates.txt) were written by Codex with the [claims](../experimental/proofs/kernel/src/challenge.ty) visible. A row holds one script, with steps separated by semicolons. Claims come from the checker. It rejects any failed submission and five deliberately invalid controls. Each path warms up once. Nine trials alternate the order and report the median elapsed microseconds per batch. File access, process launch and proposal generation are excluded. The supplied scripts passed 12 of 12 claims. Local search solved 10 of 12. The last two scripts supply explicit substitution steps. This measures replay on a known fixture and cannot estimate how often a model will solve a new problem.

### Verify recursion and length

```text
./bin/tachyon run experimental/proofs/kernel --production -- vector 'tail recur head same'
./bin/tachyon run experimental/proofs/kernel --production -- example 'tail recur head same'
```

The [vector checker](../experimental/proofs/kernel/src/vector.ty) handles a small language of length-preserving functions on integer vectors. The empty case returns an empty vector. The nonempty case starts with length `k + 1` for an arbitrary natural number `k`. The checker tracks a symbolic offset from `k` through every operation.

- `tail` discards the first element only when the current vector is provably nonempty.
- `recur` requires length `k`, so each call strictly decreases. The induction hypothesis preserves that length.
- `head` appends the original input's first element. `zero` appends zero.
- `same` checks that the current length equals the input length. The final result must also have length `k + 1`.

The example reverses 3, 5, 8 and prints 8, 5, 3. The proof establishes length, element type and termination. It does not establish that elements appear in reverse order. The concrete interpreter permits one recursive call site and at most 64 items. Try `recur` for a rejection or `tail same` to see the failing length for a one-element input.

A second checker allows polynomial output lengths. This example turns a Boolean vector of length `n` into one of length `2*n+1`.

```text
./bin/tachyon run experimental/proofs/kernel --production -- family 'Bool 2 1' true 'recur-tail head head'
```

The compact affine form takes `Int` or `Bool`, followed by a multiplier and offset. Both branches start with an empty output. The empty-input branch appends one Boolean. The nonempty branch appends the recursively transformed tail and two copies of the original head. Only `recur-tail` may recurse. Other operations append the original tail (`tail`), append a typed literal (`true` or `zero`), remove a provably present item (`drop`) or leave the output unchanged (`empty`). The checker compares the symbolic coefficients at each branch exit.

The [two-input checker](../experimental/proofs/kernel/src/indices.ty) accepts lengths `n` and `m`. Its output has length `(n+1)*(m+1)`.

```text
./bin/tachyon run experimental/proofs/kernel --production -- family "Int (n+1)*(m+1)" "other zero" "recur-tail other head"
./bin/tachyon run experimental/proofs/kernel --production -- example "Int n*m" empty "recur-tail other"
```

The first base branch copies the second input and adds a zero. The recursive branch appends that input and one head after each shorter call. The second example runs with `[3, 5, 8]` and `[1, 2]`. It prints 1 and 2 three times. For `Bool` the example inputs are `[true, false, true]` and `[false, true]`. The module functions `integers` and `booleans` accept custom input lists. Both check the program before execution.

The base case substitutes zero for `n`. The recursive case compares the inferred coefficients with those of the output polynomial at `n=k+1`, using the induction hypothesis at `n=k`. This establishes length for every pair of natural numbers. It does not establish equality of the elements. Use `other` to append all `m` items. Use `repeat-other` or `repeat-tail` to repeat the accumulated result `m` or `k` times. Only `n` may control recursion. Write natural polynomial expressions without spaces using `+`, `*` and parentheses. The checker bounds the degree in each variable at 8 and coefficients at one billion, including after substituting `n=k+1`. Each branch has a 128-byte limit. The expression has a 96-byte limit and at most 32 levels of recursive parsing. Concrete examples are limited to 64 items per input, 4,096 result items and 262,144 appends.

## Explore all schedules of a bounded protocol

```text
./bin/tachyon run experimental/proofs/kernel --production -- model mailbox
./bin/tachyon run experimental/proofs/kernel --production -- model replica
```

The [model checker](../experimental/proofs/kernel/src/protocol.ty) explores every reachable state in breadth-first order and checks every transition. A bounded rank must strictly increase and every terminal state must be complete. This proves progress only when an enabled transition eventually runs. The replica model also requires the partition to heal, the follower to recover and messages to be redelivered. It assumes one immutable primary log, a durable applied prefix and one outage.

| Model | States | Transitions | Property |
| --- | ---: | ---: | --- |
| mailbox | 9 | 10 | Two receivers compete for two messages in a one-slot mailbox. Each turn has one writer and commits in order. |
| replica | 44 | 71 | Two writes can arrive in either order. The follower preserves a prefix through partition, volatile buffer loss, replay and one upgrade. |

Use `model deadlock`, `model race` or `model reorder` to get a shortest failing trace and nonzero status. The last variation commits write 2 before write 1 after recovery. These are proofs of small transition systems. No correspondence with general actor machine code or a consensus implementation is assumed.

The [extended models](../experimental/proofs/kernel/src/schedules.ty) track the exact order of all four committed IDs.

```text
./bin/tachyon run experimental/proofs/kernel --production -- model queue
./bin/tachyon run experimental/proofs/kernel --production -- model journal
./bin/tachyon run experimental/proofs/kernel --production -- model out-of-order
./bin/tachyon run experimental/proofs/kernel --production -- trace out-of-order 'cut restore upgrade write write cut restore get2 commit'
```

- `queue` checks 44 states and 64 transitions. Two workers alternate claims in a two-slot queue. A crash may interrupt one turn and the same worker must retry. Use `overlap`, `stalled` or `unfair` to inject double ownership, a missing restart or an incorrect assignment.
- `journal` checks 747 states and 1,954 transitions. The primary can keep writing across two partitions. Recovery drops volatile data and retains the committed prefix. One upgrade requires catch-up. The model permits reordered deliveries, a duplicate per connected phase and a stale sender attempt per connected phase after upgrade. Use `out-of-order`, `twice` or `obsolete` to violate the ordering, duplicate or stale sender check.
- Faulty models return a nonzero status after replaying a shortest failure. The final command independently requests replay of that trace and succeeds only if it demonstrates a failure. The same trace is invalid on the corrected journal.
- The finite rank must increase on every enabled transition. Progress assumes an enabled transition eventually runs, supervision restarts the worker, connectivity returns and missing messages are redelivered. Arbitrary repeated failures, permanent partition and indefinitely idle schedules are outside these models.

## Check a source transformation against ARM64 or x86-64 instructions

```text
./bin/tachyon experimental/proofs/add.ty --production --target linux-arm64 -o build/add-arm64
./bin/tachyon run experimental/proofs/self --production -- image experimental/proofs/add.ty < build/add-arm64
```

Repeat with `subtract.ty` in both source positions. The [binary checker](../experimental/proofs/self/src/lowering.ty) accepts five-line source examples in the same layout. It checks `(a + 0) op b` for `+`, `-`, `<`, `>`, `==`, `!=`, `<=` and `>=`. Both inputs are signed 64-bit integers read once. It treats the ELF file as data and never executes it.

It can also check a choice between two results. Save this as `choice.ty`, then replace `experimental/proofs/add.ty` with `choice.ty` in both commands above.

```tachyon
fn main() {
    let a = input[Int]()
    let b = input[Int]()
    if a < b { b - a } else { a - b }
}
```

This computes the distance between two integers. The result may exceed the largest signed integer. The checker requires the selected branch to report that overflow. The unselected branch cannot cause a failure. The test can use any of the six comparisons above, with `a` or `(a + 0)` on the left and `b` on the right. Each branch can return `a`, `b`, `a + b`, `b + a`, `a - b` or `b - a`. Keep the entire choice on one line with spaces as shown.

The [ARM64](../experimental/proofs/self/src/arm.ty) and [x86-64](../experimental/proofs/self/src/amd64.ty) decoders check the ELF headers, startup and main instructions, stack guards, input slots and return sequence. Checked arithmetic must branch on signed overflow to the expected diagnostic and Linux exit sequence. Comparisons must use the signed condition and return a Boolean. Both decoders recognise the optional checked addition of zero. For a conditional, the checker follows the jump to the second branch and the jump past it. Both branches must load the correct inputs, perform only the recognised operations and reach the same return sequence. The checker compares results under each branch condition. For example, returning `b` instead of `a` is valid on a path where `a == b` holds.

Decision diagrams compare the source operation with the decoded result and overflow flags over all pairs of signed 64-bit inputs. On each successful check, two instruction changes in a private copy must be rejected. This verifies results between the input calls and return, assuming valid loading, successful stack setup and input routines, the stated instruction semantics and working Linux calls. It trusts the checker and compiler that built it. It does not verify output formatting or arbitrary runtime code.

The [integration test](../experimental/proofs/images.ty) checks 32 straight-line and 96 conditional binaries across both compiler modes and both targets. Two builds of the checker must agree. The test rejects mismatched operations, altered branch destinations and overflow paths, damaged headers, stack checks, saved inputs, return instructions, truncation and trailing bytes. Images must be smaller than 65,536 bytes. Nested choices, loops and general memory accesses remain outside the check.

For the longer test, choose a new absolute directory. This covers all 432 supported conditional expressions in both modes on both targets, plus the 32 straight-line binaries. The test directory retains the inputs and checkers.

```text
./bin/tachyon run experimental/proofs/images.ty --production -- "$PWD/build/image-sweep" --all-branches
```

## Replay a checked image

For a supported two-input example, [receipt.ty](../experimental/proofs/receipt.ty) checks the operation and compares the complete image with a clean rebuild. It records SHA-256 digests of the exact source, executable, compiler and checker along with the mode and target. Replaying a receipt repeats both checks and compares all fields byte for byte.

```text
./bin/tachyon experimental/proofs/add.ty --production --target linux-arm64 -o build/add-arm
./bin/tachyon experimental/proofs/receipt.ty --production -o build/receipt
./build/receipt issue experimental/proofs/add.ty build/add-arm linux-arm64 production "$PWD/build/issued"
./build/receipt replay experimental/proofs/add.ty build/add-arm linux-arm64 production "$PWD/build/replay" build/issued/receipt.txt
```

Use an absolute path to a new directory under a trusted parent for each invocation. Keep the source and image inputs separate from these directories. The tool snapshots up to 4,096 source bytes, 65,535 image bytes and 1,024 receipt bytes. It never runs the supplied executable. Use a trusted checkout on a supported development host. The supplied source is parsed and compiled. Never use this tool alone to process hostile input.

A change to whitespace can invalidate a receipt even when the machine code stays identical. A different host or toolchain can also change the hashes. Protect the original receipt independently. It has no signature or proof of authorship. Exact reproduction checks bytes outside the decoded function but cannot establish that the rest of the compiler or runtime is correct.
