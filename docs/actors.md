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

Use trusted, deterministic handlers without external side effects. A retry can execute a handler twice. Workers inherit open descriptors and can access the shared result mapping. A hung handler can block an ordinary `run_batch` join. Use `run_batch_within(workers, kind, initial, messages, repeats, budget_us)` to put a single deadline on worker waits, including one restart. The budget is 1 to 60,000,000 microseconds. Expiry cancels the outstanding children and discards partial results. Cleanup and a blocked kernel operation can outlast the deadline. Cancellation needs the default child signal disposition. This batch API has no cross-worker subscriptions or work stealing. Both forms return an error on targets without native workers.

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
./bin/tachyon run experimental/actors --production -- idle
./bin/tachyon run experimental/actors --production -- million
./bin/tachyon run experimental/actors --production -- stream
./bin/tachyon run experimental/actors --production -- fanin
./bin/tachyon run experimental/actors --production -- compact
./bin/tachyon run experimental/actors --production -- serial
./bin/tachyon run experimental/actors --production -- parallel
```

| Run | Workspace bytes | What gets checked |
| --- | ---: | --- |
| `idle` | 120,000,072 | Check all one million ordinary actors before submitting anything. Then fill three inboxes, reject overflow and test recycled handles. |
| `million` | 120,000,072 | A million actors receive one message each. Check turn order and every final state. |
| `stream` | 536 | Submit a million increments in groups of eight. Check the sum of a million forwarded totals. |
| `fanin` | 120,000,192 | A million senders share one subscriber with one inbox slot. Check FIFO admission, then retire the subscriber during a second batch and check that its replacement receives no stale updates. |
| `compact` | 8,224 | Check 4,099 small counters, full inbox rejection, circular service and overflow isolation. |
| `serial`, `parallel` | 491,592 or 491,808 private, 33,032 shared | Run 4,096 ordinary actors for 16,777,216 turns using one or four workers. Check every state and the total of 8,423,424. |

Each run terminates after the checks. The byte counts exclude input and output lists, executable code, stacks and the rest of each process.

On one shared Linux x86-64 host the production executable took a median of 1.207 seconds with one worker and 0.401 seconds with four. This included launch and result checks. The comparison used one warm-up pair and seven timed pairs in alternating order. It measures this Tachyon workload only.

The idle test used 117,248 KiB peak resident memory under a 192 MiB address-space limit on x86-64 Linux. Both modes completed in under 0.6 seconds in one run each on 31 December 2026. The queue accepts scalar copies. [The compile gate](../tests-native/actor_isolation.ty) checks that mutating the original list cannot change queued items and that direct list, shared borrow and exclusive borrow sends fail. Privileged code with direct workspace access still has to be trusted.

### Nested supervision and deterministic replay

```text
./bin/tachyon run experimental/actors --production -- trace
./bin/tachyon run experimental/actors --production -- trace-values
./bin/tachyon run experimental/actors --production -- trace-bench
```

[Supervision](../experimental/actors/src/supervision.ty) uses a parent-first list of up to 256 nodes. Start it with `manager(-1, one_for_one(), 2)`. A node can manage another branch or own a counter via `watch_counter(parent_index, id, initial)`. Report a failure with `restart(nodes, index, generation)?` and retain the returned nodes. Use one coordinator and report a retired counter immediately, before any other slot changes.

- `one_for_one()` replaces the failed child. `one_for_all()` replaces all direct children. `rest_for_one()` replaces that child and its later siblings. Selecting a branch includes all its descendants.
- Exhaustion promotes the failed branch to its parent. Budgets do not refill. Stale generations fail before any live state changes. Replacements are fresh version-one counters with new handles and no subscriptions. Pending messages in stopped live actors count towards `dropped`. A terminal turn reports its own losses via `discarded()`. Durable applications must recover those requests separately.
- The upgrade check keeps a six-command backlog through 4,096 cycles of switching, rejecting an incompatible version, rolling back and applying updates. All 24,576 turns use already compiled handlers.

[Tracing](../experimental/actors/src/tracing.ty) runs a private copy of a populated pool in a worker. Call `record_turns(limit)?` once. Before changing the original pool, call `replay_turns()?` to verify the whole drain or `replay_failure()?` to verify through the first terminal failure. The latter returns the one-based turn number and ignores later events. It fails if no actor stopped. A blocked mailbox alone does not count as a stop.

By default replay checks routing and outcomes. Payload and state fields stay zero. Use `record_values(limit)?` instead to save and compare their exact values. Treat both traces as private. Actor IDs, mailbox slots and outcomes can reveal activity. Each forward carries the original request's slot tag. Use an exclusive shared mapping and worker slot zero. The limit is 4,096 turns and 65,536 mailbox slots.

The test finds actor 1 blocked by mailbox 2, then stops at actor 3 overflowing on turn three. Full replays check all five turns and reject truncated, extended and altered traces. The mapping uses 96 bytes per turn, 8 bytes per mailbox slot and a 16-byte header. For 4,096 depth-one actors this totals 426,000 extra bytes. In four batches of 20 alternating production pairs after two warm-ups each on x86-64 Linux, median drain time rose from 371 to 1,062.5 microseconds with recording. This excludes setup, worker launch and verification. The regular dispatch path performs no trace writes.

### One billion live compact counters

Run this separately on a machine with comfortably more than 2 GB of available memory. It does not run in the normal test suite.

```text
./bin/tachyon run experimental/actors --production -- billion
```

The Linux x86-64 production run held **1,000,000,000 live compact counters with one pending message each** before taking the first turn. It used 2,000,000,024 workspace bytes. It checked every turn and every final state, totaling 63,999,998,575. The run also checked overflow isolation and finished in 54.5 seconds on the test host.

A single thread serviced these inboxes in sequence. The ordinary depth-one pool would need 120,000,000,072 bytes of workspace for a billion actors. The largest ordinary pool tested here held a million senders and their subscriber.

## Typed messages and buffers

The [message module](../experimental/actors/src/messages.ty) wraps integer handles with separate counter and peak types. Copy the four corresponding type and enum declarations from the [entry module](../experimental/actors/src/main.ty) when reusing these functions.

```tachyon
let total = new_counter(7)?
let high = new_peak(0)?
tell_counter(total, AddBatch([1, 2]))?
tell_counter(total, SwitchTo(2))?
tell_peak(high, Samples([1, 9, 4]))?
```

Use a depth of at least three here. Run `tick()` until idle to see 10 and 9. Sending `Sample(1)` to a counter is a type error. The receiver also checks the generation and handler kind at run time. The low-level integer API remains available. Typed handles are not access control.

An empty batch, full inbox or reservation returns an error before admitting any part. Each message copies one signed integer. Later edits to the input list cannot alter accepted messages. A full batch takes one mailbox slot per item and one scheduler turn per item.

## Bounded service scopes

[Scheduler](../experimental/services/src/scheduler.ty) runs trusted requests in private processes. Use a Linux or macOS host.

```text
./bin/tachyon test experimental/services --dev
./bin/tachyon test experimental/services --production
./bin/tachyon run experimental/services --production -- read docs/actors.md
./bin/tachyon run experimental/services --production -- record docs/actors.md
./bin/tachyon run experimental/services --production -- bench
```

- `execute(jobs, plan(4))` takes 4 to 256 requests for four workers. Choose 1 to 32 workers, up to the job count. Each request has one logical actor. A central scheduler keeps FIFO order by home queue. A worker takes the oldest item from another queue when idle, when a local repeat would bypass a first launch, or when its own oldest ready stamp is newer by at least one worker round. Each computational turn consumes at most the configured quantum and then yields. The limit is 256 slices per request. This policy applies to the fixed compute handler. It does not preempt arbitrary user functions.
- A child publishes its result with a fresh turn number. The parent checks both the exit code and the number. It discards incomplete writes. On a crash, an isolated branch supervisor can restart that actor from its last completed slice. The root owns separate budgets for leaf retries per actor and supervisor replacements per scope. Exhaustion fails the affected request and preserves siblings. Ordinary application errors finish without a retry. The root itself is a single process.
- A scope has a monotonic deadline of up to one minute. Expiry stops all outstanding workers and waits for them before returning an error. File reads use a private 4 KiB buffer with at most 4,096 lines and 4,096 bytes per line before LF. A final unterminated line counts. A Linux named pipe with a missing writer was cancelled and reaped in 250.8 ms with a 250 ms deadline. Process cancellation requires the default child signal disposition. An uninterruptible kernel operation can delay cleanup. A caller can supply an already connected socket. Creating listeners, connecting to a host and remote cancellation still require external support.
- The report retains the queue high-water mark, first start and end times, final state, retries, steals and failures. Tracing stores at most 4,096 completed turns. Each has eleven 64-bit fields, at most 352 KiB of field data plus allocation and container overhead. `replay(jobs, options, report)` reconstructs the ready queues from the launch and completion order. It checks tickets, slot occupancy, FIFO and stealing choices, arithmetic, first and last timestamps, retry decisions and supervisor budgets. It refuses incomplete histories and ordinary file reads. A replay uses a fresh time budget, checked between turns. The trace helps diagnose errors. It does not authenticate a report. The scheduler polls rather than sleeping. A process per turn makes short CPU jobs expensive.

### Record a bounded file input

`capture(path, budget_us)?` starts a private [recording worker](../experimental/services/src/capture.ty). Call it before any ordinary request takes the shared mapping. Pass the returned snapshot as `RecordedLines(snapshot)` to a job. Replay compares every byte and computes the line count again without opening the file. A changed file with the same line count cannot substitute for the captured input. An ordinary `CountLines(path)` job does not retain its input.

Use regular files in a directory you control. A path check cannot prevent concurrent replacement. The worker limits each recording to 65,536 bytes, normalises padding and transfers owned bytes after a successful exit. This mode reserves 8,258 shared words instead of 65. Snapshots across one scope cannot exceed 1 MiB of payload. Traced reports retain the recorded bytes in memory. Do not record secrets. The caller and the linked workers share trust and inherited permissions. A worker process provides crash containment, not a sandbox.

### Cancel a stalled peer

Give a service a connected socket or pipe as unbuffered standard input. `CountFrame(n)` reads exactly 1 to 65,536 bytes and counts the lines, including an unterminated last line. It reads at most 4 KiB at a time, allows 4,096 lines of at most 4,096 bytes each and leaves the next frame untouched. Only one task per scope may read the stream. The parent must not consume it concurrently, including through another scope or a buffered input operation. A crash or partial read ends the request without retry. After failure, discard the connection. Worker exit closes its inherited handles and the launcher still owns its original descriptor.

Build the service with `./bin/tachyon experimental/services --production -o ./build/services`. Launch that binary with `frame` and send four bytes. For example, sending `a`, LF, `b`, LF gives 2. For `cancel-frame`, send just two bytes and leave the socket open. The 250 ms scope deadline must cancel the reader, collect it and leave both worker slots reusable.

On 31 December 2026, both Linux x86-64 builds passed fragmented frames, preserving trailing bytes, and rejected early EOF over connected Unix socket pairs. Three stalled runs per mode produced median end-to-end times of 258.08 ms in development and 256.14 ms in production. We observed the blocked child holding the socket, its process disappearing and the peer receiving EOF after the service exited. The ordinary suite checks the reader and frame limits, crash policy and cancellation without requiring a socket provider.

### Fairness and tracing measurements

On 31 December 2026, one production actor ran 4,000,000 recurrence steps in 40 turns while 16 small actors each ran 100 steps. Each row used two warm-ups and 10 measured pairs alternating `bench` and `bench-reverse` on shared x86-64 Linux. The clock includes process launch and collection. It excludes later trace replay. Start delay is the median of each run's longest delay among the small requests.

| Workers | Untraced median | Traced median | Untraced steps/s | Small request start delay |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 136.38 ms | 159.53 ms | 29.63 million | 8.66 ms |
| 2 | 149.69 ms | 148.23 ms | 26.74 million | 1.94 ms |
| 4 | 166.31 ms | 142.12 ms | 24.06 million | 2.77 ms |

Every request completed. In every traced run the 16 short requests all started within the first 17 launches. Extra workers reduced the median worst untraced start delay but lowered overall measured throughput. A single long dependency chain, worker creation and host load affect these results.

## Replicated counter and crash recovery

The [replica module](../experimental/actors/src/replica.ty) uses one writer per channel. Each command has one strictly increasing sequence number. Send `Add`, `SwitchTo` or `Revert` packets. Give every item in a batch a separate number. A follower can lag while disconnected and cannot publish beyond a gap. It buffers commands within a window of 1 to 256 positions. Identical duplicates within its history are harmless. Conflicting duplicates, foreign channels and requests older than the checkpoint fail. The tests disconnect a follower for eight commands, reorder and duplicate deliveries and check the resulting state and version. That protocol test supplies packets locally.

### Catch up a separate replica process

```text
./bin/tachyon run experimental/actors --production -- replicate PATH_TO_EMPTY_DIRECTORY
```

The [file replication worker](../experimental/actors/src/sync.ty) accepts only a contiguous, verified extension of the local committed history. `catch_up(local_path, writer_path, budget_us)?` reads both files in a child, checks a shared checkpoint, compares all retained overlapping decisions and replays the missing suffix. A lagging peer outside the retained window needs a separately trusted checkpoint. An uncommitted writer inbox stays private. Rows are capped at 160 bytes before assembly, with at most 772 rows. A failed acknowledgement is ambiguous. Reload and retry the same generation.

The test withholds delivery from one follower and upgrades the other. Two child processes catch up from a single writer file. One exits after publishing but before acknowledgement. A retry leaves the result unchanged. A third follower uses `deliver_committed(local_path, writer_path, sequence_numbers, budget_us)?` to request up to 512 retained positions per batch. It persists gaps across worker exits and verifies old buffered messages before accepting more. The test delivers duplicates and reordered commands, rejects an uncommitted position and recovers all three followers to sequence 9 and total 1,018. Two failed catch-ups against the same divergent history reproduce the conflict. `explain_conflict(local, upstream)?` finds actor 13, message 8 at journal row 11 and retained slot 7 on both sides. Slots identify logical records. Native heap allocation and source-code tracing remain open. A stale snapshot, a conflicting command with the same total, a different channel and an oversized line are rejected. The input and output files must belong to a trusted private directory with a single writer for each path. A checkpoint authenticates neither the writer nor the discarded history. These local processes use files for transport. Network partitions, consensus, leader election and multi-host failover remain open.

The [journal](../experimental/actors/src/journal.ty) stores a checkpoint, up to 512 later decisions, the resulting state and the pending inbox. Create a fresh file with `save(path, empty_journal)?`. This low-level operation replaces an existing file unconditionally. Subsequent `accept_saved(path, journal, packet)?`, `accept_many_saved(path, journal, packets)?` and `step_saved(path, journal)?` check the entire previous publication for stale snapshots before writing. This requires one writer. A batch accepts 1 to the inbox capacity of packets and publishes once after every admission succeeds. Each call returns after publication. Only then can the writer acknowledge the packet. `step_saved(path, journal)?` verifies and saves the next transition. Keep the returned journal for the next operation. A failed save does not grant permission to publish the in-memory candidate. After an uncertain response, reload and retry with the same sequence number. `restore(path)?` borrows and restores up to 4 KiB of workspace for bounded reads. If no workspace exists it reserves 4 KiB, so start the actor pool first when sharing a process. It checks the final newline, format and checksum, replays committed transitions, validates the resulting state and reconstructs pending messages. Automatic compaction drops the old decisions after 512. A peer behind that checkpoint needs a fresh snapshot.

Run the crash test with a new empty directory you control. It writes `counter.tyq` there. An interrupted writer may leave a separate temporary file. Run from a private directory with a single writer and trusted files. The checksum detects accidental damage and provides no authentication.

```text
./bin/tachyon run experimental/actors --production -- recover PATH_TO_EMPTY_DIRECTORY
```

Three runs per Linux build killed an active writer after one or two commits, restored 254 or 255 pending updates, reached sequence 256 and verified 32,896. The exact interruption point varies. The test reserves the last command for recovery, requires a signal exit (−2) and fails if the writer reaches its five-second deadline. Each published file replaces the prior generation after a file sync. Directory syncing and hardware power-loss tests remain open. The delivery contract covers this deterministic counter state only. It cannot make arbitrary external side effects exactly once.
