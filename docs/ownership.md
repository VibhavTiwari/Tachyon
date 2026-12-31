# Ownership and last use

The compiler inserts cleanup on ordinary exits, early returns, loop exits, cancellation and error propagation. Shared heap storage uses deterministic owner counts. Releasing the last owner frees the block. There is no background collector or cycle scan.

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

The compiler tracks statements in the block that declared the view. A read completed before an `if` or a loop can end before a write inside it. A read in a loop condition stays active through its body because the condition can run again. Conditional branches of one statement share that boundary. An unused view keeps its lock until the block ends.

A view cannot escape into a collection, a return value or a closure. Reading a managed field creates a separate owner that can outlive the parent. An explicit `move` makes any later use of the original name a compile error.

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

The analysis stays local to a block. It does not infer arbitrary lifetimes across branches or allow a function to return a borrowed reference.

[Borrow cases](../tests-native/ownership_p4.cases) and [transfer cases](../tests-native/ownership_transfers.cases) cover the boundaries. The [instrumented suite](../tests-native/owners) runs [private checks](../tests-native/owners.ty) to verify that 10,000 direct replacement calls add zero allocations and zero retains, then checks that sharing the list forces exactly one copy. Counters exist only in a private test build.
