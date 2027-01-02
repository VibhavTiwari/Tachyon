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
