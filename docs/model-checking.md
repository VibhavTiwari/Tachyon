# Check a finite model

Run `./bin/tachyon run experimental/verify --production --stdio-only`. The sample reports an unsafe state and prints the shortest path from state 0 through 2 to 4.

Use [explore](../experimental/verify/src/models.ty) on an explicit graph. Number states from zero. Each row of `edges` lists successor states. Use one Boolean per state for `safe` and another for `terminal`. A terminal state cannot have successors. An empty row at a nonterminal state is a deadlock.

```tachyon
let model = Graph(start: 0, edges: [[1], [1]], safe: [true, true], terminal: [false, false])
let report = explore(model, 2)
```

The report checks two reachable states and returns `Proved`. A cycle is allowed. The only claims are that every reachable state is safe and that no reachable state is deadlocked. This does not establish eventual progress, fairness, or agreement with a running program.

| Verdict | Meaning |
| --- | --- |
| `Proved` | Every reachable state was checked. |
| `Violated` | A concrete failure was found. |
| `Bounded` | A state limit interrupted exploration. |
| `Sampled` | Only examples were tested. |
| `Unknown` | The model or check could not support a conclusion. |

The checker validates all rows, including unreachable ones. It accepts up to 65,536 states and 1,048,576 directed edges. A breadth-first search stores one predecessor per discovered state. `replay(model, report)` checks the starting state, edges and first failure in a witness. Running the search again is necessary to confirm minimality.

The [tests](../experimental/verify/src/main.ty) compare all 512 directed graphs on three states with each of eight safety masks against an independent bit-set calculation.

## Sample a property

The [sampler](../experimental/verify/src/properties.ty) calls a deterministic `trial(n: Int) -> Option[Bool]` in [claim.ty](../experimental/verify/src/claim.ty). Replace the example with your property. Return `None` for an excluded input or `Some(condition)` to test it. A run that excludes every input returns `Unknown`.

`sample(1, 32, 128)` uses seed 1 to try up to 32 integers from 0 through 127. Seeds range from 1 to 2,147,483,646. Both sample count and domain size range from 1 to 65,536. Samples can repeat. A passing run only establishes `Sampled`.

The example rounds down when estimating the number of pages. It first fails at input 15. Scanning all smaller inputs finds the minimum counterexample, 9 entries on a page that holds 8. The witness stores the seed, count, domain size, zero-based trial index, failing input and minimum input. `replay_sample(report)` reruns the trial and checks every field. Keep the property and generator unchanged for replay.

## Verify the verdict before relying on it

Call `validate_proof(graph, report)` for a `Proved` result. It traverses the reachable states again using a depth-first stack instead of the original queue. It checks every safety flag and terminal, the number of reachable states, and the report fields. A failed check is never promoted to success. Use `replay` for a reported counterexample.

Call `validate_sample(seed, trials, domain, report)` to reproduce a successful sample. Keep the original inputs and property. Two different trials can have identical summaries. This establishes that the supplied inputs produce the same classification and counts. It does not authenticate a report or prove unsampled cases. Use `replay_sample` for failures.
