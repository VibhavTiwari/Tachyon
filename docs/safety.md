# Safety rules

Development and production builds accept the same source. Optimisations must preserve observable results, error order and ownership. A failed check stops the operation. An error returned as a `Result` can be handled by the caller.

| Rule | Valid case | Failure case |
| --- | --- | --- |
| Integer arithmetic | The largest signed 64-bit integer is valid. | An overflowing intermediate stops the program, even if a later operation would bring the value back into range. Division by zero also stops it. |
| Access | A list of three elements has indices 0, 1 and 2. A slice ending just before 3 is valid. | A negative index or an end beyond the collection is rejected before a load or store. |
| Text | Input creates a value. Aliases, slices and map keys stay valid after a local is replaced. Equal text compares by content. | An invalid Unicode escape in a literal is a compilation error. Malformed UTF-8 from a stream is an input error. |
| Evaluation order | Evaluate the receiver once, then arguments from left to right. `and` and `or` skip an unnecessary right operand. | A trap in the second argument prevents the third argument from running. A compiler must preserve the first argument's effects. |
| Resource lifetime | A view keeps its backing data alive. An update can reuse storage if it is exclusively owned. | Replacing a shared value must leave the original intact. Exiting a scope, including through `return`, `?`, `break`, `continue` or `cancel()`, must release each owned temporary once. |

Tachyon uses compiler-generated cleanup and owner counts for shared storage. The last owner releases a block. This is deterministic cleanup. A slice can retain a large buffer. The allocator can retain empty pages for reuse. A live-block count measures ownership rather than the size of those pages.

## Moves and borrows

A [move](syntax.md#move-a-value-or-borrow-it) transfers a name in its declaring block. A read-only alias can coexist with other readers. An [exclusive alias](syntax.md#edit-a-buffer-exclusively) requires a mutable owner and prevents access through the original name while active. A used borrow can end after its [last completed statement](ownership.md) in its declaring block. Borrows cannot be stored, captured or returned. Earlier copies keep their own valid storage through copy-on-write. The compiler can transfer cleanup directly when an ordinary declaration is the owner's last use.

[Local closures](syntax.md#remember-a-value-in-a-closure) snapshot their captured values. They cannot escape, capture themselves or capture another closure. Collections and record updates preserve immutable sharing. A record or enum must have at least one finite construction. For example, a node can use `Option[Node]` for its next link. An unconditional `Node` field would require an infinite chain. A cancellation is an explicit early return at the call site. Immediate process termination with `quit` or a fatal runtime trap does not unwind the stack.

## Checks

- [Language cases](../tests-native/language.cases) cover moves, conflicting access, generic type errors and closure capture. The instrumented tests count allocations and owner updates on read and write paths and open files under a low descriptor limit.
- [Boundary cases](../tests-native/safety.cases) test valid and invalid operations. [Input cases](../tests-native/input.cases) include a malformed byte sequence. [Ownership cases](../tests-native/ownership.cases) test nested containers and aliases.
- [Generated cases](../tests-native/gates/src/differential.ty) use 20 templates with 500 different inputs each. Independent calculations give expected values, runtime traps and exit codes. Rejected programs must have matching diagnostics across the two build modes. A failure prints the complete small program and its replay command. Keep the smallest reproducer in the source cases before fixing a mismatch.
- [Live-block checks](../tests-native/gates/src/ownership.ty) instrument an isolated compiler. A control allocation must increase the count. Updates and nested exits must restore it. Reading the first line also creates a read buffer and a weak lookup table. Later lines must leave the count at that baseline. Normal builds have no probe instructions.
- [Cache checks](../tests-native/gates/src/incremental.ty) compare output bytes after edits. An invalid build must preserve the previous executable. A damaged or truncated entry must trigger fresh compilation. Cache files contain executable code. Keep them in the private directory created by the launcher.

These checks sample behaviour. They cannot prove that every input is safe or that every optimisation is correct.
