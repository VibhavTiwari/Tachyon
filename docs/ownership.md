# Ownership and last use

The compiler inserts cleanup on ordinary exits, early returns, loop exits, cancellation and error propagation. Shared heap storage uses deterministic owner counts. Releasing the last owner frees the block. There is no background collector or cycle scan.

## Give recursive types a stopping point

A node with a required `Tensor[Node, 2]` field would always need two more nodes. The compiler rejects that definition. A tree can stop at a leaf.

```tachyon
enum Tree { Branch(Tensor[Tree, 2]), Leaf(Int) }
```

The check follows nested, fixed-size tensors whose dimensions are all positive. A dynamic shape such as `Tensor[Node]` can be empty. A zero dimension such as `Tensor[Node, 2, 0]` means the tensor has no elements. Either allows a finite node.

The [allocation checks](../tests-native/owners.ty) alternate between building a tree with a shared branch and calling `cancel()` partway through its construction. After each result leaves scope, the live allocation count must return to its starting value. These checks cover cooperative cancellation inside the function. Terminating a worker process externally does not exercise this cleanup.

The [private test compiler](../tests-native/probes.ty) records the address of each live heap block. It rejects duplicate live addresses and attempts to free unknown blocks. A free removes the address, so the allocator may reuse it. The diagnostic table has 256 slots and fails the test if full. Programs built with the normal compiler never allocate this table.

A recursive test moves a tree into another function while forwarding a borrowed list. It shares subtrees on the way back. The test stops at each of seven depths with an error or cancellation, then checks the list and the original live allocation count. Separate cases reject an escaping borrow and a cycle through a record, result, tuple, fixed tensor and enum. Adding a leaf lets the same type group build.

## Finish using a view

```tachyon
fn main() {
    var values = [1, 2]
    let view = borrow(values)
    print(view.sum())
    let writer = exclusive(values)
    writer = writer.update(0, 7)
    values.sum()
}
```

This prints 3 and then 9. After the read, the writer can take over. After the edit, the original name works again. A later use of either old view after a conflicting access is a compile error.

The compiler tracks uses down to individual statements inside a branch. A read completed before an `if` or a loop can end before a write inside it. A view with no completed use keeps its lock. A view borrowed outside a loop stays subject to the same checks across the loop condition and every iteration. A fresh view created inside the loop has its own lifetime on each pass.

### What happens when the program branches?

```tachyon
fn choose(replace: Bool) {
    var values = [3]
    let view = borrow(values)
    let before = view.sum()
    if replace {
        values = [9]
        return before + values.sum()
    }
    before + view.sum()
}

fn main() {
    print(choose(true))
    choose(false)
}
```

The first call prints 12. Replacing `values` ends the view on that path. The function immediately returns. The second call prints 6 because the only path reaching the last line still has the original owner. Remove the early return and that last read fails to compile.

The compiler checks `if`, `else if` and `match` arms from the same state after evaluating the condition or subject. A view that ended on **any** path reaching the next statement stays ended there. An arm that returns or calls `cancel()` cannot reach that statement. The compiler treats a conditional inside a loop conservatively for outer views. Different arms could run on successive iterations.

A read inside one arm can now finish before a write in that arm.

```tachyon
fn update(change: Bool) {
    var values = [3]
    let before = borrow(values)
    if change {
        print(before.sum())
        values = [11]
        return values.sum()
    }
    before.sum()
}
fn main() { print(update(true)); update(false) }
```

This prints 3, 11 and 3. The first call finishes using the view in the branch, replaces its owner and returns. The arm with the replacement cannot reach the final read. A loan needed in a surrounding expression stays active while its arguments run. The [branch checks](../tests-native/loans.ty) cover 2,048 combinations of reads, replacements and returns.

A view cannot escape into a collection, a return value or a closure. Reading a managed field creates a separate owner that can outlive the parent. An explicit `move` makes any later use of the original name a compile error.

## Calculate later inputs during a read

```tachyon
fn combine(read values: List[Int], n: Int) { values.sum() + n }
fn twice(read values: List[Int]) { 2 * values.sum() }

fn main() {
    let data = [2, 3]
    let view = borrow(data)
    combine(view, twice(view) + view.first())
}
```

This prints 17. The compiler checks later arguments before allowing the first read to stay active. Nested calls, field reads and conditional expressions can use the same data. A later argument may change an unrelated variable. It cannot replace any pending read's storage, even via an exclusive view with a different name.

A later argument can use `?`, as in `combine(view, read_input[Int]()?)` inside a function returning `Result[Int, String]`. The compiler checks the expression before `?` for writes to the borrowed storage. If it returns an error, the function releases the arguments it already owns and returns the error without calling `combine`. A borrowed argument adds no owner to release. A later argument may run a loop over another value. The compiler checks the condition, range bounds, step, source and body for writes to any pending reader's storage. For explicit control transfers or expressions beyond the checker's depth limit, calculate the value in a separate statement first.

## Edit a buffer on its last use

```tachyon
fn set_pair(values: List[Int], n) {
    let first = values.update(0, n * 2)
    first.update(1, n + 1)
}

fn main() { set_pair([0, 0], 4).sum() }
```

This returns 13. The two names can use the same storage. Each edit is the last use of its input, and the compiler can transfer that input's cleanup responsibility to its result. Calling code that still needs the previous contents keeps an independent owner. A shared buffer or view forces a copy on the first write.

This works for scalar list and byte updates, scalar list appends, map writes and set insertions with inline contents. The compiler can also borrow the receiver while evaluating a simple scalar expression such as `n + 1`. It preserves bounds, byte range and overflow checks. Calls and expressions that could replace the receiver or exit early keep the ordinary staged evaluation.

[Instrumented tests](../tests-native/owners.ty) exercise 10,000 rounds of list, byte, map and set edits in each mode. After initialisation they require zero allocations and zero retains. Keeping another owner of the list then requires exactly one copy for both edits.

## Pass an owner through a call

```tachyon
fn edit(xs: List[Int], n: Int) {
    var changed = xs
    changed = changed.update(0, n)
    changed
}

fn main() {
    var xs = [0, 3]
    for n in 1 to 10000 { xs = edit(xs, n) }
    xs.sum()
}
```

This prints 10003. Each call takes the old list and hands back the edited list. The same storage can serve all 10,000 updates. If another name still owns the old list, the first edit copies it so that name keeps its original value.

Both build modes apply the same rules.

- A declaration, assignment or closure snapshot can take over a managed local's cleanup. A later use of the original owner or its view cancels the transfer.
- Direct calls and list, tuple and variant constructors can take the last use of each input separately. Passing a value twice creates a second owner. Pure reads through a `read` parameter do not create an owner.
- For `xs = edit(xs, n)`, the callee consumes the old value and the caller keeps the existing cleanup slot for the result. This works across loop iterations. It requires a direct call with plain loads or literals and no read parameters. A later input that could reassign the slot or exit early keeps the ordinary retain and cleanup path.
- Returning an owned slot passes it to the caller. An early return changes cleanup only on the path that returns.
- Every transfer requires an active cleanup entry. A borrowed parameter, hidden closure input or iteration element has none. Creating a separate owner then requires a retain.

Transfer decisions stay local to a block. The branch checks cover lexical views. They do not infer general lifetimes across functions or allow a function to return a borrowed reference.

The [branch cases](../tests-native/ownership_branches.cases) check calls, aliases, early exits and loops. The [generated checks](../tests-native/loans.ty) compare 864 conditional and match combinations against the rule that a write matters to a later read only when its path reaches that read. Private allocation counters also check 10,000 iterations alternating early return, cancellation and successful completion. Each iteration must free its temporary storage. The nested reads must add no retains or allocations.

[Borrow cases](../tests-native/ownership_p4.cases) and [transfer cases](../tests-native/ownership_transfers.cases) cover the boundaries. The [instrumented suite](../tests-native/gates/src/ownership.ty) runs [private checks](../tests-native/owners.ty) to verify that 10,000 direct replacement calls add zero allocations and zero retains, then checks that sharing the list forces exactly one copy. Counters exist only in a private test build.

## Keep scalar fields in the current function

When a production build can account for every use of a small, immutable tuple or record, it can store numeric and Boolean fields in local slots. A slot can become a register. Each initializer still runs once, in source order. Even an unused field can print, fail or return early.

For example, `let pair = (x, x + 1)` followed by `pair[0] + pair[1]` needs the two values. There is no reason to allocate a tuple for them. Passing the whole pair to another function, capturing it or returning it as a pair keeps its usual representation. Managed fields and mutable bindings keep their owners.

The pass considers up to eight fields and reserves at most 32 extra slots per function. The [allocation probe](../tests-native/owners.ty) creates a pair and a record on each of 10,000 iterations. It checks 20,000 allocations in development and zero in production, with the same result in both.
