# Function guarantees

Use one word to ask the compiler to check three promises together.

```tachyon
strict fn square(x) { x * x }
strict fn next_square(n) { (n + 1).square() }
fn main() { next_square(4) }
```

This prints `25`. A strict function calls no host services, requests no heap storage and copies no collection buffers. Reading an existing list and passing a reference are fine. So are local variables and loops. A strict function can call another strict function. An ordinary function makes no promise, even if its implementation looks simple.

The guarantee covers the function body and its calls. Work at the call site, startup, stack frames, register moves, retaining or releasing a reference and displaying the program's final result are separate. Arithmetic, bounds and other safety checks stay active. A strict function can still fail a check or run forever.

## Services and failures

```tachyon
fn next() -> Int needs(input) fails(String) {
    let value = read_input[Int]()?
    Ok(value + 1)
}

fn main() needs(input, output) {
    match next() {
        Ok(number) => print(number)
        Err(message) => print(message)
    }
}
```

`needs(input)` allows reading standard input. A prompt also needs `output`. `needs()` allows no services but permits building data. `-> Int fails(String)` means `-> Result[Int, String]`. The compiler checks the success and error types. Use `?` to pass an error on or `match` to handle it. `fails` is independent of `needs` and does not catch traps.

```tachyon
permissions { clock }
fn now() needs(clock) { monotonic_us() }
fn main() needs(clock) { now() >= 0 }
```

`needs` bounds what a function may use, including the declared needs of its callees. It grants no permissions. Host operations involving `read`, `write`, `args`, `clock`, `workers` or `accelerator` also require the entry file's permissions. File paths and module scopes still apply. See [security](security.md) for the limits of source checks.

Checks run on resolved operations before optimisation and incremental code reuse. They cover both sides of a branch, overloaded calls, specialised bodies and imported functions such as `pub strict fn square(x) { x * x }`. There is no runtime contract checker. The compiler currently recognises scalar arithmetic, selected collection reads, ordinary control flow and a subset of host operations. It rejects operations it cannot classify, including calls to unannotated functions. A `needs(...)` declaration covers collection iteration and named callbacks in `map`, `filter` and `fold`. The callback must declare its own services. The checker also visits the source and the initial accumulator. For instance, an empty collection cannot conceal an undeclared input operation. Use a small checked helper for the part that needs a guarantee.

## Work limits

```tachyon
strict fn square(x) budget(4) { x * x }

fn replace(xs: List[Int]) budget(5, 1, 1) {
    xs.update(0, 9)
}

fn main() {
    let xs = [1, 2]
    print(replace(xs).at(0))
    square(xs.at(0))
}
```

This prints `9` and `1`. `budget(steps)` also requires zero allocations and zero buffer copies. `budget(steps, allocations, copies)` gives each a separate limit. Budgeted functions cannot use host services.

A step is one operation in the compiler's resolved expression tree. For `square`, count the block, the multiplication and both reads of `x`. `replace` has a block, a call and three arguments. Updating a shared list of integers may allocate a new list and copy the old buffer once. The compiler charges both costs even if it can reuse storage. Constructing a list literal costs one allocation in addition to any work done by its elements.

The compiler counts both branches and charges each call the full declared budget of its target in addition to the call and argument evaluation. It rejects unbudgeted callees, dynamic loops, recursion and unsupported operations in budgeted bodies.

For a range with literal endpoints and step, the checker counts the body for each iteration. It counts at least one body, even when the range is empty, so an unreachable operation cannot hide a missing guarantee. Nested ranges multiply their costs. Limits are checked before multiplication to avoid overflow. For example, `fn sum4() budget(28) { var n = 0; for i in 1 to 4 { n = n+i }; n }` passes with 28 steps and fails with 27. Each specialisation is checked independently.

Steps measure work in this compiler's representation. They do not bound machine instructions, time, bytes, or the internal work of a primitive such as copying a long list. There are no runtime counters.

## One consuming call per path

```tachyon
fn finish(ticket) { ticket + 1 }

fn send(enabled: Bool) {
    linear ticket = 3
    if enabled { return finish(ticket) }
    finish(ticket) + 3
}

fn main() { send(false) }
```

A `linear` local must pass directly to one owning parameter of a named function on each structured path out of its block. Here the early return and the normal result each call `finish` once. Omitting either call or adding a second call on the same path fails compilation. The checker also considers short-circuit conditions, `?`, `break` and `continue`.

The compiler checks the handoff at the call site. It cannot guarantee that the receiving function completes or that a side effect reaches another system. A trap, `quit`, process termination or a loop that runs forever can prevent a handoff. Keep mandatory cleanup and durable delivery separate from this check.

You can inspect a linear value through a function's `read` parameter before handing it over. The loan ends when the reading call returns. Passing the same value to another argument that takes ownership while a loan is live is an error. A reader on its own does not discharge the handoff.

```tachyon
fn inspect(read xs: List[Int]) { xs.len() }
fn finish(xs: List[Int]) { xs.sum() }

fn main() {
    linear items = [4, 8]
    print(inspect(items))
    finish(items)
}
```

## Name the rule an integer must satisfy

```tachyon
fn valid(n: Int) -> Bool budget(15) { n > 0 and n % 2 == 0 }
fn half(n: Int[where valid]) { n / 2 }
fn main() { half(42) }
```

This prints 21. The compiler checks the predicate signature and its budget. Execution checks the value before entering the body. A false predicate stops the program. This also applies to an initial binding or a later assignment to a variable declared with the same annotation. Each input expression runs once. The check is present in both binary modes and in WebAssembly.

Each predicate needs a plain Int first input, an explicit Bool result and a finite budget with zero allocations and copies. Arithmetic checks inside the rule still apply. Integer intervals also check direct literals during compilation. Named predicates run at the boundary and do not constitute a symbolic proof. Arithmetic results have the ordinary Int type.

### Relate several values

```tachyon
fn room(n: Int, max: Int) -> Bool budget(8) { n >= 0 and n <= max }
fn even(n: Int) -> Bool budget(8) { n % 2 == 0 }
fn reserve(max: Int, n: Int[1 to 32 where room(max) and even]) { n }
fn main() { reserve(10, 6) }
```

This prints 6. The interval checks the number first. Then `room(max)` checks `room(n, max)`, followed by `even(n)`. Calling `reserve(4, 6)` fails the capacity check. Calling `reserve(10, 5)` fails the even-number check. The first failing condition stops evaluation.

- The value being checked is always the first argument. Additional arguments can be Int or Bool literals, immutable locals or parameters of either type. A function input may also depend on a later parameter. The checks run after evaluating all arguments and before entering the function body.
- Keep calculations outside the annotation. For example, use `let limit = available - reserved` before `var count: Int[where room(limit)] = 2`. A mutable limit could change after the check, so the compiler rejects it.
- Combine up to sixteen predicates, with at most fifteen additional arguments per predicate. Use the same syntax on concrete Int parameters in generic functions. All predicates contribute to a budgeted caller's declared cost.
