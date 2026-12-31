# Native actors and live upgrades

An actor owns one integer state and a bounded inbox. A call to `tick()` gives one ready actor one turn. Other actors can run between retries. The [scheduler](../experimental/actors/src/actors.ty) and [handlers](../experimental/actors/src/behavior.ty) compile together into the same executable. Independent batches can run on multiple cores. A separate compact pool supports very large numbers of small counters.

Run from the checkout root.

```text
./bin/tachyon run experimental/actors --production
./bin/tachyon test experimental/actors --dev
./bin/tachyon test experimental/actors --production
```

## Follow an upgrade

The [demo](../experimental/actors/src/main.ty) connects a running total to a second actor that remembers its highest value. Each successful update sends a copy of the new total to the second actor.

```tachyon
start(2, 5)?
let total = spawn(counter(), 0, 1)?
let high = spawn(peak(), 0, 0)?
connect(total, high)?
post(total, 7)?
upgrade(total, 2)?
post(total, 5)?
rollback(total)?
post(total, -2)?
while tick() != 0 { print(event()) }
```

Use this inside a function returning `Result[Int, String]`. The `?` passes an admission error to the caller. The first message takes the total to 7. Version 2 adds 5, bringing it to 12. Switching back preserves all 12. Subtracting 2 leaves a total of 10 and a peak of 12.

The upgrade waits its turn in the same inbox as data. Version 1 stores a signed 64-bit total. Version 2 stores twice a signed 32-bit total plus one. Before switching, the scheduler checks that the new state is valid, reports the same total and converts back exactly. A failed migration keeps the prior version. A later update outside the narrower range triggers a switch back to the prior version and a retry on a later turn.

This replaces a handler while the process runs. Both versions must be linked into the binary in advance. Loading a new binary and recovering a log after a process crash are separate capabilities.

## Use the scheduler

Copy `actors.ty` and `behavior.ty` into a project's `src` folder. Import the functions as shown in the demo. Each pool belongs to one process and takes turns on one thread.

| Call | Effect |
| --- | --- |
| `start(capacity, depth)` | Call once before using the scheduler. Reserves the process workspace and returns its byte count. Both sizes must be positive. |
| `spawn(kind, initial, retries)` | Start a counter or peak tracker in version 1. Returns an integer handle. The nonnegative retry allowance lasts for the actor's lifetime. |
| `post(id, value)` | Copy one signed integer into the inbox. Return its new length or an error for a full inbox, a reserved inbox or an unknown handle. |
| `try_post(id, value)` | Return a Boolean admission result when all errors have the same recovery. |
| `connect(id, subscriber)` | Publish each new value to one subscriber. Use zero to disconnect. Drain the sender first. Cycles are rejected. |
| `upgrade(id, version)`, `rollback(id)` | Queue a version change or switch back to the previous handler. Admission and migration are separate outcomes. |
| `tick()` | Return the handle that took a turn, or zero when idle. |
| `state(id)`, `version(id)`, `pending(id)` | Read the committed logical value, active version or inbox length. |
| `stop(id)` | Cancel pending work, return its count and release the slot. The old handle cannot reach a replacement. |

Check `event()` immediately after a turn. A successful data update reports `applied`. A version change reports `switched` or `rejected`. An empty scheduler reports `idle`.

When the subscriber is full or reserved, the sender reports `blocked`. It keeps its pending message and committed state. The scheduler parks it in the subscriber's first-in, first-out queue. As space opens, the oldest waiter gets a reservation and rejoins the ready queue. Cancelling that sender passes its reservation to the next waiter. Direct calls to `post`, `upgrade` and `rollback` must retry later while the reservation is active. Their callers retain responsibility for rejected inputs. Only parked senders get a place in the waiting queue.

On a failed transition, a validated `fallback` changes handlers and retries the message on a later turn without consuming a retry. Otherwise each `retry` spends one unit of the lifetime allowance and returns the actor to the back of the ready queue. The scheduler runs the same handler again with the same state and message. Deterministic errors such as integer overflow will recur. Use zero retries to stop immediately after fallback options run out. A retry does not start a new process.

An exhausted allowance reports `stopped`. A stale subscriber reports `disconnected`. In both cases the sender retires and `discarded()` counts its lost entries, including the active one. Stopping a subscriber returns its parked senders to the ready queue. Each discovers the disconnect on its next turn.

## Memory, fairness and limits

The workspace occupies `8 * (9 + capacity * (13 + 2 * depth))` bytes. A pool with one inbox slot uses 120 bytes per actor plus one 72-byte header. Waiting senders reuse the links that previously kept them in the ready queue. The scheduler owns the pool for the life of the process and reuses slots directly. Queued messages contain integers only. Ordinary data turns and `try_post` use scalar operations, with no heap allocation, tracing or reference counting in the queues. Calls returning `Result` use Tachyon's ordinary managed values.

Admission, dispatch bookkeeping and cancellation take constant time. Wiring walks the subscriber chain once. Each ready actor takes at most one message per turn. Work inside a handler must also be bounded. Only pending actors are visited.

To define other handlers, adapt `behavior.ty`. Validate inputs in `accepts` before arithmetic in `receive`. Keep the result check in `valid`, and keep `observe` and `convert` consistent. Handlers must be trusted and free of side effects. They share the process and must leave the workspace to the scheduler. A rejected transition is recoverable. A trap, an infinite loop or a process crash can still affect every actor in that process. Turns are cooperative. Delivery and state are in memory.

## Run independent actors on multiple cores

Add [batches.ty](../experimental/actors/src/batches.ty) to a project alongside `actors.ty` and `behavior.ty`. This example uses two worker processes with separate pools. Each worker runs the same scheduler as the demo.

```tachyon
module main
from batches import run_batch
from behavior import counter

fn example() -> Result[Int, String] {
    let initial = [10, 20, 30]
    let messages = [1, 2, 3, -2, 0, 4]
    let totals = run_batch(2, counter(), initial, messages, 1)?
    Ok(totals.sum())
}

fn main() {
    match example() {
        Ok(total) => print(total)
        Err(reason) => print(reason)
    }
}
```

The first row adds 1, 2 and 3 to the respective counters. The next adds −2, 0 and 4. The three results are 9, 22 and 37, in the original order. Their sum is 68.

`run_batch(workers, kind, initial, messages, repeats)` accepts 1 to 32 workers, up to the actor count. Choose `counter()` or `peak()`. Supply at least one complete row and a positive repeat count. Each worker handles a fixed range of actors, admitting one row to depth-one inboxes and draining it in order before the next. Each call starts fresh actors. Pass the output list as the next initial state to continue.

The first call reserves a shared result buffer of `8 * (33 + actor_count)` bytes. Call `reserve_batches(max_actors)?` first if later batches may grow. The parent must still have its private workspace free. Run batches before calling `start`, `open_counters` or `workspace` in the parent. Leave the shared mapping and worker slots to the batch scheduler.

Workers inherit a snapshot of the input. They write disjoint result ranges and mark completion last. The parent joins every started worker before returning a list. If a worker exits unexpectedly or omits the completion marker, the parent retries that whole range once from the original inputs. An actor error such as overflow fails the batch. The caller never receives a partial list.

Use trusted, deterministic handlers without external side effects. A retry can execute a handler twice. Workers inherit open descriptors and can access the shared result mapping. A hung handler can block the join. This API has no cross-worker subscriptions, work stealing or timeout. It returns an error on targets without native workers.

## Keep many small counters live

The [compact pool](../experimental/actors/src/compact.ty) stores one byte of state and one inbox byte per actor. All IDs from 1 through `size` begin live at zero. There is no slot reuse. This pool uses the private workspace for the life of the process.

| Call | Effect |
| --- | --- |
| `open_counters(size)?` | Reserve `24 + 8 * ceil(size / 4)` bytes and return the byte count. |
| `send_delta(id, delta)` | Accept one pending change from −126 through 127. Return false on an invalid change, full inbox, unknown ID or retired actor. |
| `queued()` | Count the currently occupied inboxes. |
| `counter_turn()` | Scan in round-robin order. Return the served ID, zero if idle or the negative ID on retirement. |
| `read_counter(id)` | Read a value from 0 through 255. Return −1 for an unknown or retired actor. |

A change outside the state range retires just that actor. Each turn may scan the entire population when messages are sparse. Use the ordinary scheduler for sparse workloads, larger states, retries, subscriptions or upgrades.

## Reproduce the scale checks

```text
./bin/tachyon run experimental/actors --production -- million
./bin/tachyon run experimental/actors --production -- stream
./bin/tachyon run experimental/actors --production -- fanin
./bin/tachyon run experimental/actors --production -- compact
./bin/tachyon run experimental/actors --production -- serial
./bin/tachyon run experimental/actors --production -- parallel
```

| Run | Workspace bytes | What gets checked |
| --- | ---: | --- |
| `million` | 120,000,072 | A million actors receive one message each. Check turn order and every final state. |
| `stream` | 536 | Submit a million increments in groups of eight. Check the sum of a million forwarded totals. |
| `fanin` | 120,000,192 | A million senders share one subscriber with one inbox slot. Check FIFO admission, then retire the subscriber during a second batch and check that its replacement receives no stale updates. |
| `compact` | 8,224 | Check 4,099 small counters, full inbox rejection, circular service and overflow isolation. |
| `serial`, `parallel` | 491,592 or 491,808 private, 33,032 shared | Run 4,096 ordinary actors for 16,777,216 turns using one or four workers. Check every state and the total of 8,423,424. |

Each run terminates after the checks. The byte counts exclude input and output lists, executable code, stacks and the rest of each process.

On one shared Linux x86-64 host the production executable took a median of 1.207 seconds with one worker and 0.401 seconds with four. This included launch and result checks. The comparison used one warm-up pair and seven timed pairs in alternating order. It measures this Tachyon workload only.

### One billion live compact counters

Run this separately on a machine with comfortably more than 2 GB of available memory. It does not run in the normal test suite.

```text
./bin/tachyon run experimental/actors --production -- billion
```

The Linux x86-64 production run held **1,000,000,000 live compact counters with one pending message each** before taking the first turn. It used 2,000,000,024 workspace bytes. It checked every turn and every final state, totaling 63,999,998,575. The run also checked overflow isolation and finished in 54.5 seconds on the test host.

A single thread serviced these inboxes in sequence. The ordinary depth-one pool would need 120,000,000,072 bytes of workspace for a billion actors. The largest ordinary pool tested here held a million senders and their subscriber.
