# Core language rules

Core specification revision 2, 31 December 2026. Earlier revisions accepted a purely recursive forwarding function without a declared result. See [recursive results](syntax.md#when-does-a-recursive-function-need-an-arrow) for migration. The [executable model](../tools/replay.ty) exercises a subset of these rules on generated programs. It does not cover the whole grammar.

This document specifies how Tachyon reads a source file and evaluates an expression. The [syntax guide](syntax.md) has runnable examples. The [safety rules](safety.md) cover memory and errors.

## Names and files

Sources use UTF-8. Names start with an ASCII letter or underscore. Digits are allowed after the first character. Names are case-sensitive. Outside a string, `//` starts a comment that ends with the line. Use double quotes for text.

A program has one entry function, `fn main()`. A directory project selects its entry file in `Tachyon.toml`. Each imported module declares its filename without the extension. A function is private unless it starts with `pub fn`. An explicit import can give the function a local alias. Import cycles fail before code generation. Functions are type-checked even when unreachable. For ordinary functions and local closures, each call supplies the exact types of omitted parameters. A collection supplies its item type and a fold also supplies its accumulator type. Distinct combinations generate separate checked bodies. Mutating a variable cannot change its type. An unannotated input on a generic declaration is also inferred independently. When no calls supply an input type, the compiler checks the unused body with Int for that input. A chain of expanding specializations is bounded.

A recursive function can get its result type from a known branch or an annotation. In a final `if`, a direct call in the `else` arm can use the checked result of the first arm. When the call comes first, the compiler can look ahead to a simple `else` value. This includes literals (even negative numbers), owned locals, homogeneous lists, tuples and `Some` around those values. The same rule covers [mutual recursion](../tests-native/inference_p4.cases) through direct calls, including functions that simply forward a result.

```tachyon
fn even(n) { if n > 0 { odd(n-1) } else { true } }
fn odd(n) { if n == 0 { false } else { even(n-1) } }
fn main() { even(4) }
```

The two stopping cases agree on `Bool`, so this prints `true`. Each combination of input types is checked separately. A cycle inferred from these stopping cases rejects conflicting types, including a mix of whole numbers and decimals. Give an explicit result type when a conversion is intended. A cycle made only of forwarding calls needs a declared result on at least one member. If the compiler cannot establish a recursive result, it asks for a base case or an explicit result type.

For example, `fn sum(n) { if n > 0 { 0.25 + sum(n-1) } else { 1.5 } }` returns a decimal. The known arm can also come first. A function forwarding the whole result of a call shares its result constraint. An operator or field access breaks that connection. An exact Boolean condition and the other items in a simple list can constrain a recursive call in those positions.

Fixed tensor dimensions participate in the check. Two direct recursive calls with incompatible fixed result shapes fail during compilation. When the supplied shape is only known at run time, the call still checks the dimensions before using its input. A successful type check cannot prove termination.

File constants use `const NAME = value` on a separate line or before a semicolon. Integer initializers can refer to earlier integer constants in that file. They support parentheses, unary minus and checked arithmetic. A compiler error stops a build with an invalid or overflowing initializer, even for an unused name. Boolean and string initializers are literals. A constant reserves its name in that file. Choose unique names that do not collide with fields or local declarations.

## Blocks and boundaries

- Braces delimit function bodies, control-flow blocks, record declarations and map literals. Indentation has no effect.
- A complete statement ends before a closing brace, at a newline, or at an explicit semicolon. A semicolon separates statements on the same line. A block can return its last expression. A `return` exits the function immediately.
- If an operator still needs its right operand, the expression continues onto the next line. A leading minus can start a new expression after a declaration, assignment or Unit statement. If the previous statement is a numeric expression, the compiler rejects the ambiguous break. Put the minus on the preceding line for subtraction, use parentheses across lines or end the earlier statement explicitly with `;` to discard it. A leading dot continues the call or field chain.
- Inside parentheses and delimited argument expressions the parser can continue across newlines. Commas separate arguments. A newline alone cannot replace a comma.
- Postfix calls, fields, indexing and error propagation bind first. Next come unary minus and `not`, then `* / %`, then `+ -`, comparisons, `and`, and finally `or`. Binary operators in each group associate to the left. Use parentheses when grouping affects meaning.

## Calls and errors

A call evaluates inputs once, from left to right. In `x.f(y)`, the receiver is input zero. The expression means `f(x, y)` including the order of side effects. Each link uses the previous result once. A bare `x.f` selects a field. There is no pipe operator. User functions accept at most 16 inputs. Closures have a smaller limit of eight inputs and captures combined.

Named functions accept optional input labels. Given `fn transfer(amount, from, to)`, both `transfer(amount: 50, from: a, to: b)` and `50.transfer(from: a, to: b)` mean `transfer(50, a, b)`. A label must match the declared parameter at that position. Labels may be mixed with ordinary arguments. A label adds no runtime work. Renaming a public parameter can break callers that use its label. This rule applies to user-defined functions, including generics. Local closures and built-ins keep their existing syntax.

After a managed `read` argument the compiler accepts plain values and simple integer or Boolean calculations that leave all slots intact. A later call, branch or early exit still requires a separate statement before the borrowed call. For example, `sample(xs: view, index: i + 1)` is valid when the function declares its first parameter as `read xs`. [Regression cases](../tests-native/meaning.cases) cover effects, conflicting labels, traps and reuse after a move.

In `a and b`, a false left side skips the right side. In `a or b`, a true left side skips it. Only the selected branch of an `if` is evaluated. Each field in `f"{a} {b}"` is evaluated once from left to right. Braces in ordinary strings are literal. Within formatted text, paired braces `{{` and `}}` stand for single braces.

A result followed immediately by `?` unwraps a success or returns a compatible error from the current function. When the error types differ, the diagnostic marks the failing call through `?`, names both error types and suggests a repair. For a direct call it follows up to eight checked functions that return the next call unchanged, stopping at a result declaration or a branch. This trace runs only while reporting an error.

Errors from file operations are recoverable. Invalid direct access with `at`, integer overflow, division by zero and an invalid loop step stop the program. Use optional indexing or `get_or` where a missing item is expected.

## Loops and slices

A range loop evaluates the start, end and step once, in that order. The default step is +1. A positive step moves upward, and a negative step moves downward. An initial value already outside the range produces zero iterations. The last possible step stops without wrapping.

| Form | Values |
| --- | --- |
| `for n in 1 to 5` | 1, 2, 3, 4, 5 |
| `for n in 1 until 5` | 1, 2, 3, 4 |
| `for n in 5 to 1 step -2` | 5, 3, 1 |
| `xs[1 until 4]` | Elements at indices 1, 2 and 3 |

`break` exits the innermost loop. `continue` advances to the next iteration. Map and set traversal preserves insertion order. Replacing a key leaves its original position intact. Removing a key and inserting it again places it last.

For `xs = xs.push(value)`, evaluate the receiver and the new item once, in order. The result contains the original elements followed by the item. A saved copy or a slice continues to see the original elements. Reusing the receiver's allocation is valid only if the program cannot observe the reuse. This optimisation currently covers inline scalar lists.

The [core language tests](../tests-native/core-language.cases), [collection comparisons](../tests-native/collections.ty) and executable examples exercise these rules in both native build modes.

## Static and dynamic semantics of the checked core

These rules specify the scalar, call and ownership subset. The case files linked below exercise the rules in check mode and in both binary modes. Tensor arithmetic, low-level workspace operations and host effects have separate contracts.

### Static judgements

Write `Γ ⊢ e : T` when the names and types in Γ give expression e a type T. A substitution S maps a type parameter to one type. A parameter without a type gets its own independent slot. No substitution is stored in a running program.

| Construct | Rule |
| --- | --- |
| Name | If Γ binds x to an accessible slot of type T, then Γ ⊢ x : T. A moved name or an ended view is inaccessible. |
| Binding | Check the initializer before adding the new slot. A type annotation constrains the initializer. Reject a Unit initializer, duplicate local name or reassignment of an immutable slot. |
| Literal | An ordinary whole number has type Int. A truth value has type Bool. A quoted value has type String. A literal collection has a single element type. Without other information an empty list has type List[Int]. |
| Integer operation | Two Int operands give Int for arithmetic and Bool for comparison. Both operands must type-check even if one is unreachable. Numeric conversions for other scalar types follow the [numeric rules](numeric.md). |
| Conditional | The condition has type Bool. In value position each branch that can fall through must yield the same result type. A branch that always returns early places no constraint on the other branch's value. |
| Generic parameter | Matching T against U adds T ↦ U if unbound. A repeated T must agree with the earlier binding. Match compound types recursively, including tuple arity, nominal record identity and tensor dimensions. |
| Generic call | Match receiver and arguments from left to right. Previously bound variables can supply context for later literals. A complete expected result may fix unresolved result parameters. Reject remaining unknowns. |
| Application | The specialization key includes explicit substitutions and the exact types of all unannotated inputs. Reuse a matching body or check a fresh one. Reject wrong arity, conflicting annotated results or unbounded specialization. |
| Return | In `fn f(x: A) -> B`, every reachable return supplies B, including a final expression. Unit is the absence of a value. A result annotation constrains checking and does not perform an unchecked cast. |

For example, matching `f[T](a: T, b: List[T], c)` against `f("A", [], true)` first binds T to String. The list is then checked as List[String]. The last input independently fixes c to Bool. Changing c to an integer requires a different specialization. Changing b to a list of Booleans fails.

### Transitions and failure

An evaluation step changes the current expression, local slots, live owners and observable stream of effects. A result is a value, an early control transfer or a trap. A trap terminates this execution. It cannot be treated as an ordinary Result. Earlier output is observable.

1. Evaluate the receiver and each argument once in source order. A failure stops evaluation before the next argument. Invoke the body only when all inputs are ready.
2. Select just one conditional arm. For `and`, skip the right operand when the left is false. For `or`, skip it when the left is true.
3. For Int addition, subtraction, negation and multiplication, compute the mathematical result and trap if it falls outside [−2⁶³, 2⁶³ − 1]. Division truncates toward zero. Division by zero and remainder by zero trap. The quotient of −2⁶³ by −1 traps. Its remainder is zero.
4. A move transfers the obligation to release the value. A read view cannot escape. A writer excludes other live views. End a used view only at a later statement boundary in its own block. A conflicting subsequent use fails during compilation.
5. On a normal exit, return, loop exit or propagated error, release owned temporaries and exited slots exactly once, excluding transferred results. Shared buffers remain alive until the final owner releases them. A process trap offers no user cleanup guarantee.
6. A valid optimization preserves output order, the answer or first trap and ownership obligations. In particular, multiplying by zero cannot discard a failing operand. A constant branch cannot hide an invalid type.

The [inference cases](../tests-native/inference_p4.cases), [ownership cases](../tests-native/ownership_p4.cases), [optimizer cases](../tests-native/vulcan_p4.cases) and [independent integer oracle](../tests-native/gates/src/differential.ty) provide executable checks. The [proof checker](proofs.md) covers a smaller logic. These tests do not establish a proof of compiler correctness.

## Replay the reference model

The [seeded evaluator](../tools/replay.ty) calculates expected values and visible effects from each generated operation before compilation. Run it from the checkout, replacing the first argument below with a fresh absolute directory. The suite uses seed 42. Other seeds from 1 through 2,147,483,646 select different operands and orders.

```text
./bin/tachyon run tools/replay.ty --production -- /absolute/path/to/new-directory 42
```

Each seed exercises six scalar cases and forty compound cases in both modes. A compound program permutes 18 operations. The reference model represents a list and its saved copy as four integers plus a separate running score. It checks snapshots, slices, records, tuples, maps, closure captures, move and borrow rules, named calls, integer arithmetic, error propagation and cancellation. For Boolean, option, result and three-variant enum matches it exercises every nonempty set of explicit cases, partial sets with a wildcard and the wildcard alone.

A static error must precede all effects and produce the same diagnostic in check-only mode. Execution must match the expected output byte for byte, including any lines printed before the first trap. The evaluator deliberately changes a final value and reverses two observable argument effects to check its failure detector. Removing irrelevant operations leaves zero operations for the changed value and one for the reversed pair. The model covers these generated forms. It does not parse arbitrary source, model allocator state or prove compiler correctness.

## Select an overload

Use the same name for functions that accept different concrete input types or labels. For example, `fn cost(x: Int, tax: Int) { x + tax }` and `fn cost(x: Int, rebate: Int) { x - rebate }` let you write `cost(8, tax: 1)` or `8.cost(rebate: 1)`. Calling `cost(8, 1)` is ambiguous.

Tachyon compares the argument count, exact types and labels in their written positions. It never chooses by result type or declaration order. Give each overload explicit parameter types, the same `read` positions and the same visibility within one module. A callback without labels must match exactly one signature. No dispatch table is used at runtime.

## Generate one item at a time

In `for square in generate(5, fn(i) { i * i }) { print(square) }`, the compiler runs the callback once per index from 0 through 4. Zero or negative counts produce nothing. The bound is evaluated once. A loop exit stops the generator immediately. Each iteration releases its item when done, including on `continue`, `break`, `return` or cooperative `cancel()`.

Use a named function or bind a closure with `let` before the loop to snapshot captured values. An inline closure can use its index directly. This form creates a bounded loop. It does not materialise a collection or suspend an arbitrary function.

## Expand a checked expression

Declare `macro fn shifted(x: Int) { let base = x + 1; base * base }`. Calling `shifted(3)` yields 16. The compiler checks the body in its defining module and expands the checked expression at each call. It stores arguments once, in order. Local slots are fresh even if the caller has variables named `base` and `x`.

Macros accept explicit `Int` or `Bool` inputs. Use constants, immutable bindings, operators, conditionals and other scalar macros. An expansion is limited to 512 nodes and depth 64. Recursive macros, mutable locals, callbacks and side effects inside the definition fail at compile time. Use an ordinary function for larger calculations.
