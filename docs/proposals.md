# Language proposals

These sketches explore possible additions to Tachyon. The compiler does not implement them. For programs you can build, see the [syntax guide](syntax.md).

## Proofs

These ideas need a formal verifier.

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

## Concurrency and numerical libraries

These features still need runtime support, libraries or both. The proposed spellings may change.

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
