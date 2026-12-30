# Core language rules

This document specifies how Tachyon reads a source file and evaluates an expression. The [syntax guide](syntax.md) has runnable examples. The [safety rules](safety.md) cover memory and errors.

## Names and files

Sources use UTF-8. Names start with an ASCII letter or underscore. Digits are allowed after the first character. Names are case-sensitive. Outside a string, `//` starts a comment that ends with the line. Use double quotes for text.

A program has one entry function, `fn main()`. A directory project selects its entry file in `Tachyon.toml`. Each imported module declares its filename without the extension. A function is private unless it starts with `pub fn`. An explicit import can give the function a local alias. Import cycles fail before code generation. Functions are type-checked even when unreachable. For ordinary functions and local closures, each call supplies the exact types of omitted parameters. A collection supplies its item type and a fold also supplies its accumulator type. Distinct combinations generate separate checked bodies. Mutating a variable cannot change its type. A declaration with an explicit generic parameter list uses the declared type variables. Annotate each generic input that should vary. Unused inputs with no call information and bare inputs on explicit generic declarations retain the legacy Int default. Recursion without a known result defaults to Int on the recursive edge. Specify other recursive results explicitly. A chain that keeps generating fresh specializations is bounded.

File constants use `const NAME = value` on a separate line or before a semicolon. Integer initializers can refer to earlier integer constants in that file. They support parentheses, unary minus and checked arithmetic. A compiler error stops a build with an invalid or overflowing initializer, even for an unused name. Boolean and string initializers are literals. A constant reserves its name in that file. Choose unique names that do not collide with fields or local declarations.

## Blocks and boundaries

- Braces delimit function bodies, control-flow blocks, record declarations and map literals. Indentation has no effect.
- A complete statement ends before a closing brace, at a newline, or at an explicit semicolon. A semicolon separates statements on the same line. A block can return its last expression. A `return` exits the function immediately.
- If an operator still needs its right operand, the expression continues onto the next line. After a complete expression a leading minus begins a new expression. A leading dot continues the call or field chain.
- Inside parentheses and delimited argument expressions the parser can continue across newlines. Commas separate arguments. A newline alone cannot replace a comma.
- Postfix calls, fields, indexing and error propagation bind first. Next come unary minus and `not`, then `* / %`, then `+ -`, comparisons, `and`, and finally `or`. Binary operators in each group associate to the left. Use parentheses when grouping affects meaning.

## Calls and errors

A call evaluates inputs once, from left to right. In `x.f(y)`, the receiver is input zero. The expression means `f(x, y)` including the order of side effects. Each link uses the previous result once. A bare `x.f` selects a field. There is no pipe operator. User functions accept at most 16 inputs. Closures have a smaller limit of eight inputs and captures combined.

In `a and b`, a false left side skips the right side. In `a or b`, a true left side skips it. Only the selected branch of an `if` is evaluated. Each field in `f"{a} {b}"` is evaluated once from left to right. Braces in ordinary strings are literal. Within formatted text, paired braces `{{` and `}}` stand for single braces.

A result followed immediately by `?` unwraps a success or returns a compatible error from the current function. Errors from file operations are recoverable. Invalid direct access with `at`, integer overflow, division by zero and an invalid loop step stop the program. Use optional indexing or `get_or` where a missing item is expected.

## Loops and slices

A range loop evaluates the start, end and step once, in that order. The default step is +1. A positive step moves upward, and a negative step moves downward. An initial value already outside the range produces zero iterations. The last possible step stops without wrapping.

| Form | Values |
| --- | --- |
| `for n in 1 to 5` | 1, 2, 3, 4, 5 |
| `for n in 1 until 5` | 1, 2, 3, 4 |
| `for n in 5 to 1 step -2` | 5, 3, 1 |
| `xs[1 until 4]` | Elements at indices 1, 2 and 3 |

`break` exits the innermost loop. `continue` advances to the next iteration. Map and set traversal preserves insertion order. Replacing a key leaves its original position intact. Removing a key and inserting it again places it last.

The [core language tests](../tests-native/core-language.cases), [collection comparisons](../tests-native/collections) and executable examples exercise these rules in both native build modes.
