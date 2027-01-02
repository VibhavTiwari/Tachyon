# Experimental tasks and actors

Use this opt-in library on an Apple Silicon Mac or Linux x86-64. The [Tachyon host](../experimental/tasks/host/src/main.ty) starts the coordinator and workers, exchanges messages over private Unix sockets and uses a monotonic clock for deadlines. Ordinary programs omit this runtime unless they use a host operation.

## Run a batch

Run these commands from the repository root.

```sh
./bin/tachyon tasks experimental/tasks/example experimental/tasks/square.ty
./bin/tachyon tasks experimental/tasks/example experimental/tasks/square.ty --production
```

Each run prints `9`, `1`, `4`, `81`, `7` and `12` on separate lines. The [coordinator](../experimental/tasks/example/src/main.ty) starts one task to square 9. It also sends two increments to a counter. While those run, the coordinator maps the same worker over a list.

```tachyon
let values = [3, 1, 2]
let moved = move(values)
let squares = parallel_map(moved)?
```

The three results stay in input order even if the first worker finishes last. The native [worker](../experimental/tasks/square.ty) receives one signed 64-bit integer per line and replies with one integer per line. Replace the calculation in the worker to try a different pure function. The same process can run multiple calls. Keep each calculation independent of prior calls. Each process has its own memory. A list sends a copy of its values. No process sees another process's pointers. The compiler rejects a borrowed list at the call site.

Copy [tasks.ty](../experimental/tasks/example/src/tasks.ty) into your project's `src` and import each operation you need. The functions return `Result` with a String error. Use `?` inside a function that can return that error.

| Operation | Effect |
| --- | --- |
| `spawn(value)` | Queue work and return an Int ticket. |
| `spawn_short(value)` | Use a reserved worker for short jobs. |
| `spawn_io(value)` | Use a separate worker for blocking calls. |
| `await(ticket)` | Wait for one task and consume its ticket. |
| `cancel_group()` | Stop and join all ordinary workers, clear their tickets and return the number discarded. |
| `parallel_map(values)` | Return a list of up to 128 signed integers. Worker errors identify the failing input and its zero-based index. |
| `send(actor, delta, timeout_ms)` | Submit an Int to one of 16 counters and get a ticket. Wait at most 60,000 ms for space. Zero means try once. |
| `receive(ticket)` | Collect the new counter value after an accepted increment. |

The launcher reserves standard input and lines beginning with `@task ` on standard output. Coordinator output lines are limited to 8,192 bytes. Run only trusted programs. Worker processes retain the caller's permissions.

## Scheduling and failure

Two FIFO workers handle ordinary tasks. The short and blocking lanes each have one dedicated worker. The host starts workers on demand and limits the group to 256 outstanding tickets, including uncollected replies. Each dispatched calculation has five seconds to reply. Queue time is separate. Long calculations cannot occupy a reserved lane unless explicitly placed there. This is process-level scheduling. The OS schedules runnable workers across cores.

A worker failure stops and joins all ordinary siblings before reporting an error. Use `cancel_group()` to reset a failed group. Collect outstanding tickets or cancel before leaving the coordinator. Exiting with outstanding work fails the run. Cancellation terminates worker processes and lets the OS close their descriptors and reclaim their private memory. It cannot undo external side effects or run application cleanup handlers. Keep updates in the coordinator.

Each counter gets a separate mailbox with eight places including the active message. The [scheduler](../experimental/tasks/host/src/pool.ty) keeps the last committed integer in private host memory. A [counter worker](../experimental/tasks/counter.ty) computes the next state from that integer and a delta. A complete checked reply commits the state. On a crash, the host retries from the last committed state. Two restarts per actor are allowed over its lifetime. Further failure rejects queued and future sends to that actor. Other actors continue. This in-memory protocol loses state if the entire coordinator exits.

## Share CPU time

The [time-sharing scheduler](../experimental/tasks/host/src/timeshare.ty) grants a bounded number of steps to each worker process. A program that calls `worker_quantum(n)` opts into compiler-inserted checkpoints at function entry and in user loops. A positive budget counts these checkpoints. Zero turns off the budget.

```tachyon
fn work(n) {
    var i = 0
    while i < n { i = i + 1 }
    i
}

fn main() {
    let amount = input[Int]()
    let budget = input[Int]()
    worker_quantum(budget)
    let answer = work(amount)
    worker_quantum(0)
    answer
}
```

Use this protocol only in a dedicated worker. The scheduler sends the input and budget on separate lines. Each exhausted quantum sends `@yield` on standard output and waits for a single `+` byte. The worker keeps its stack and locals. Losing the parent closes the stream and terminates the waiting worker. A blocking operating-system call or a built-in calculation can take longer than one quantum. The host separately limits each batch to two seconds and cancels unfinished workers on error.

The test exercises one, two and four simultaneous grants. In both builds four long computations resume 128 times each. Four short tasks finish in their first turn. A nonterminating loop loses its process after the configured 16 turns. This measures progress and cancellation for eight dedicated processes. It gives no throughput guarantee.

## Loopback service

The [counter service](../experimental/tasks/host/src/server.ty) accepts IPv4 connections on an ephemeral loopback port. The host admits one LF-terminated signed decimal increment per stream at a time, then collects a sum, `busy` when submission fails or `error` when computation fails. The example drives up to 16 clients, each with a 256-byte line limit. On disconnect the host can cancel an outstanding request. A completed update can survive a lost reply. Do not retry a missing response blindly. This local counter example has no authentication.

## Check reliability on your Mac

Run `./bin/tachyon setup` once in each clone to install the local Git hook. The Mac suite runs a 60-second counter test on each distinct commit being pushed. An existing Tachyon hook that calls this suite picks up the change when you push the updated commit. Push checks always finish or fail. They never install a background job.

### Leave the test running

From a trusted checkout, run this command as your normal user on an Apple Silicon Mac.

```sh
./bin/tachyon soak-mac start
```

The command installs a per-user login job and starts it at background priority. You can close Terminal. The job uses a private package built from the current checkout, including any local edits to packaged files. It starts a fresh test each time you log in. A failure stops the current run for inspection. Launching again uses the installed copy. Stop and start to pick up changes from a new checkout.

```sh
./bin/tachyon soak-mac status
./bin/tachyon soak-mac stop
```

Use the first command to see the job state and last checkpoint. Use the second to stop the job and remove its login registration and private copy. Saved results stay in `~/Library/Logs/Tachyon/`. A run interrupted by a logout, reboot or stop cannot provide continuous evidence across the interruption. The job never disables Mac sleep. After an idle pause, the indefinite runner can reconnect between confirmed replies. If a request times out with an uncertain result, the run fails to avoid replaying a write. Keep the Mac awake for a timed release run.

The login job runs on the Mac. It uses local CPU, memory and power. Its sockets listen only on loopback. It needs no cloud account. The counter pauses for 10 milliseconds after each reply in indefinite mode to leave time for foreground work. Its throughput is not a performance benchmark.

### Choose a duration

Use one command at a time in the foreground. The duration can be any positive whole number of seconds that fits in a signed 64-bit integer, or use `s`, `m`, `h` or `d`. To keep going until you stop it, use `forever`. The host records a graceful interruption when it receives INT, TERM or HUP. Forced termination can leave a running snapshot.

| Command | Use |
| --- | --- |
| `./bin/tachyon soak 60` | Repeat the one-minute pre-push check. |
| `./bin/tachyon soak 24h` | Minimum continuous check before a major release. |
| `./bin/tachyon soak 7d` | Track gradual changes in memory. |
| `./bin/tachyon soak 30d` | Check a month of service. |
| `./bin/tachyon soak forever` | Run without a time limit in the current terminal. |

These runs use `~/.tachyon/soak.status`. Add `--output FILE` to choose an existing private directory and a fresh filename. Only one writer can use a given path. Files are private to your user. A new run starts its clock at zero and keeps the previous snapshot as `FILE.previous`.

### Read the results

The runner replaces the status file atomically at startup, every minute and when the test finishes or receives a stop signal. It records elapsed time, replies, deliberate failures, losses, outstanding requests, latency, sampled memory and completed stress rounds. A sudden power loss or forced kill can leave the last `running` snapshot in place. Check the job state and update time. Only a timed run marked `passed` counts as a completed test.

The tab-separated `FILE.minutes` history groups measurements by start time. At 8 MiB it rotates to `FILE.minutes.1`, retaining at most two segments. The empty `FILE.lock` file is reused. The operating system releases its lock when the process exits.

- `p99_us_at_most` is the upper bound in microseconds for 99% of all reply times so far.
- `rss_kib_start`, `rss_kib_peak` and `rss_kib_end` sample combined resident memory of the host and counter. They can double-count shared pages and miss short peaks. The separate stress workers are outside this measurement.
- Every reply must equal the running total calculated from seed 731. The test kills a worker seven times per day, compressed into shorter runs. A deliberate restart earns back one retry only after recovery is verified. An unexpected restart fails the test. The private client reuses request numbers only when all earlier work is complete.
- The runner schedules a [stress round](../experimental/tasks/host/src/soak.ty) at the start of checks lasting at least one minute and every hour thereafter. Separate local workers keep two 8 MiB tensors live during three bursts from 16 clients, disconnect queued clients, retry rejected requests and swap native counter versions with messages in flight. A failed round fails the run. These controlled scenarios do not simulate every possible network or system failure.

For a quick functional test, `./bin/tachyon run experimental/tasks/host --production -- . test` checks both compiler modes, replays the same 96 requests and two failures twice, then runs a one-second production check. `./bin/tachyon stress` runs just one stress round. See the [release checklist](compatibility.md#rehearsal-and-signing) before collecting evidence.

## First successful result

The [service scheduler](../experimental/services/src/scheduler.ty) exports `race_ok`. One worker runs each candidate. A failure leaves the other workers eligible. The first successful exit observed by the parent wins. Slots are scanned in input order when several results are ready. The parent cancels and waits for every remaining worker before returning a winner. A partial launch, deadline or missing completion marker fails the whole call. If all jobs fail, the error identifies the first observed failure.

```tachyon
let saved = Snapshot(count: 3, words: [6425153])
let winner = race_ok([RecordedLines(saved), CountLines("backup.txt")], 250000)?
print(winner.index)
print(winner.value)
```

This example races two line counts with a 250,000-microsecond deadline. The returned index starts at zero. The saved bytes represent two lines. Use `from scheduler import race_ok` in the [service project](../experimental/services/src/main.ty). Run `./bin/tachyon test experimental/services --production` to check partial launches, timeouts and slot reuse.

Submit 1 to 32 independent jobs, with up to 1,000,000 steps per computation and a deadline of 1 to 60,000,000 microseconds. Frame readers are rejected because cancellation cannot put input back. The scope uses the existing shared result area and worker slots starting at zero. Give it exclusive use of those slots. The deadline limits result acceptance. Waiting for cancelled workers can take longer.

### Bound the number of active candidates

Use `from scheduler import race_pool` to cap concurrent attempts when a race has more candidates than process slots.

```tachyon
let jobs = [CountLines("first.txt"), CountLines("second.txt"), CountLines("last.txt")]
let winner = race_pool(jobs, 2, 250000)?
print(winner.index)
```

At most two workers run together. A failed attempt frees its slot for the next queued candidate. The winner's index refers to the original list even if the slot was reused. Each completion carries its own candidate ticket. The parent accepts a value only after a matching ticket and a successful exit. All candidates are validated before launch. A successful result cancels every remaining worker and leaves queued jobs unstarted.

Supply 1 to 256 jobs and 1 to 32 workers, with no more workers than jobs. By default `race_ok` still starts one worker per candidate. The deadline includes validation, launches and all attempts. A short deadline can expire before a queued job starts. A job that never finishes can occupy its slot until timeout. Jobs that wait for a fixed interval now yield whole milliseconds to the OS before checking any remaining fraction.
