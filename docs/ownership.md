# Ownership and last use

A value stays alive while someone owns it. The compiler inserts cleanup on ordinary exits, early returns, loop exits, cancellation and error propagation. Shared heap storage uses deterministic owner counts. Releasing the final owner frees the block. There is no collector, cycle scan or background cleanup thread.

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

This prints 3 and then 9. Once the read finishes, the writer can take over. Once the edit finishes, the original name works again. A later use of either old view after a conflicting access is an error.

The compiler can end a used borrow at a statement boundary in its declaring block. Unused views keep their lock until the block ends. It does not end an outer borrow inside a loop, a nested branch or the same expression. Use a smaller block to make the boundary explicit in those cases. A view cannot escape into a collection, a return value or a closure. Reading a managed field creates a separate owner that can outlive its parent.

## When copying costs nothing

```tachyon
fn change(items: List[Int]) {
    var next = items
    next = next.update(0, 7)
    next
}
```

The declaration is the last use of `items`. The compiler transfers its cleanup responsibility to `next`. Returning `next` hands that responsibility to the caller. If the caller also kept a copy, the update preserves that copy.

Both build modes apply these checks.

- Direct declarations in the owner's block can take over cleanup. A later read, write, borrow or capture through the original owner or a live view prevents this transfer.
- Returning an owned slot can pass it directly to the caller. An early return changes cleanup only on the path that returns.
- A block's final call can consume local owners when all inputs are plain loads or literals and the function has no read inputs. Passing the same slot twice still creates the second owner.
- Every transfer requires an active cleanup entry. Borrowed parameters, hidden captures and iteration elements lack one. They use the normal retain path if a separate owner is required.

Explicit `move` still makes any later use of the original name a compile error. Ordinary assignment can still share storage. The compiler does not infer lifetimes across arbitrary branches or return borrowed references.

[Regression cases](../tests-native/ownership_p4.cases) exercise these boundaries. The [instrumented suite](../tests-native/owners) checks a chain of 1,000 tail calls, a last-use declaration, an update and returns. It requires zero additional retains and exactly two allocations for the two original lists. The counters exist only in a private test build.
