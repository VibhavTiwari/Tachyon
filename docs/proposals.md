# Language proposals

These sketches explore possible additions to Tachyon. The compiler does not implement them. For programs you can build, see the [syntax guide](syntax.md).

## Language features

### Text interpolation

Insert a value into text. Today the braces inside a string are ordinary characters.

```text
let name = "Mira"
print("Hello, {name}!")
```

### Named constants

Give a fixed value a name while building the program.

```text
const MAX_TRIES = 3
```

### Generic functions

Pass any type in and get the same type back. T stands for that type.

```text
fn identity[T](x: T) -> T { x }
```

### Early return

Leave a function immediately for a free item. Today, write an if with an else branch.

```text
fn fee(free: Bool) {
    if free { return 0 }
    20
}
```

### Short, unnamed functions

Create a function inside an expression and save it for later use.

```text
let twice = fn(x) { x * 2 }
twice(4)
```

### Remember a nearby value

A closure can remember the value of minimum from where you wrote the function.

```text
let minimum = 5
let big = fn(x) { x >= minimum }
```

### Sort and limit

With suitable functions, keep paid orders, sort from oldest to newest and add the totals of up to ten orders. Sorting and taking a fixed count are proposed additions.

```text
orders.filter(paid)
    .sort_by(date)
    .take(10)
    .map(total)
    .sum()
```

### Pass an error to the caller

A question mark would extract a successful value or immediately return the error.

```text
fn adult(n: Int) -> Result[Bool, String] {
    let age = check_age(n)?
    Ok(age >= 18)
}
```

## Modules and proofs

These examples describe possible tools for sharing and checking code. A proof feature would need a formal verifier.

### Modules and exports

Group related code together. Make double visible outside its module.

```text
module prices
pub fn double(x: Int) -> Int { x * 2 }
```

### Imports

Bring functions into scope. Use a local name to avoid a clash.

```text
from prices import double
from stats import mean as average
```

### Tests

Run one example and check the answer against the expected value.

```text
test "square of three" {
    assert square(3) == 9
}
```

### Contracts

Specify what the caller must supply and what the function promises.

```text
fn half(n: Int) -> Int
    requires n >= 0
    ensures result >= 0
{ n / 2 }
```

### Proof request

Ask a verifier to prove the claim for every allowed input. Any claim the verifier cannot establish stays unproved.

```text
prove nonnegative(n: Int) {
    n >= 0 implies half(n) >= 0
}
```

## Concurrency, ownership and numerical libraries

These features still need runtime support, libraries or both. The proposed spellings may change.

### Read-only access

Read a value temporarily while the caller keeps ownership.

```text
fn size(data: borrow Bytes) -> Int {
    data.len()
}
```

### Transfer ownership

Give next control of the buffer. The compiler would reject further use of the old name.

```text
let next = move buffer
```

### Background work

Start a separate task and wait for the answer when you need it.

```text
let job = spawn square(9)
let answer = await job
```

### Stateful worker

Define a worker with its own count. It would handle one message at a time.

```text
actor Counter {
    state count = 0
    on Add(n: Int) { count = count + n }
}
```

### Send a message

Ask a counter to add 5 without waiting for a reply.

```text
let counter = spawn Counter()
send counter, Add(5)
```

### Supervision

Restart a failed worker. Keeping its old value would need a separate recovery plan.

```text
let counter = supervise(fn() {
    spawn Counter()
})
```

### Live upgrades

Switch code between messages after checking how to move the state safely.

```text
upgrade counter to CounterV2 using migrate
```

### Parallel lists

Resize independent images at the same time and keep the results in order.

```text
images.parallel_map(resize)
```

### Machine learning

A future library could find how quickly a calculation changes. For x squared at 3, the slope is 6.

```text
let slope = grad(fn(x) { x * x })
slope(3.0)
```
