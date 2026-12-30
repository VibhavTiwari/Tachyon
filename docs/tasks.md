# Experimental tasks and actors

Use this opt-in library on an Apple Silicon Mac or Linux x86-64 with Perl and its core modules. The coordinator, each worker and the counter transition compile to native executables. An external Perl adapter starts and monitors the processes. It uses Unix sockets for local messages and a monotonic clock for deadlines. Ordinary Tachyon executables have no dependency on this adapter.

## Run a batch

Run these commands from the repository root.

```sh
./experimental/tasks/run experimental/tasks/example experimental/tasks/square.ty
./experimental/tasks/run experimental/tasks/example experimental/tasks/square.ty --production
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

Two FIFO workers handle ordinary tasks. The short and blocking lanes each have one dedicated worker. The adapter starts workers on demand and limits the group to 256 outstanding tickets, including uncollected replies. Each dispatched calculation has five seconds to reply. Queue time is separate. Long calculations cannot occupy a reserved lane unless explicitly placed there. This is process-level scheduling. The OS schedules runnable workers across cores.

A worker failure stops and joins all ordinary siblings before reporting an error. Use `cancel_group()` to reset a failed group. Collect outstanding tickets or cancel before leaving the coordinator. Exiting with outstanding work fails the run. Cancellation terminates worker processes and lets the OS close their descriptors and reclaim their private memory. It cannot undo external side effects or run application cleanup handlers. Keep updates in the coordinator.

Each counter gets a separate mailbox with eight places including the active message. The [adapter](../experimental/tasks/Tasks.pm) keeps the last committed integer in private host memory. A [counter worker](../experimental/tasks/counter.ty) computes the next state from that integer and a delta. A complete checked reply commits the state. On a crash, the adapter retries from the last committed state. Two restarts per actor are allowed over its lifetime. Further failure rejects queued and future sends to that actor. Other actors continue. This in-memory protocol loses state if the entire coordinator exits.

## Loopback service

[Counter.pm](../experimental/tasks/Counter.pm) is a host library. It accepts TCP connections on an ephemeral IPv4 loopback port. The caller drives `tick(seconds)`, which waits for worker or socket events up to the nearest deadline. A client sends signed decimal increments followed by LF. The server replies with the current sum, `busy` when submission fails or `error` when an accepted computation fails. The listener serves up to 16 clients, with at most 256 queued input bytes and one pending request per connection. Disconnect and timeout remove the client and cancel outstanding work. A completed update can survive a lost reply. Do not retry a missing response blindly. This local example has no authentication.

## Check reliability on your Mac

Run [setup](../tools/setup-mac) once in each clone to install the local Git hook. The [Mac suite](../tools/test-mac) runs a 60-second counter test on each distinct commit being pushed. An existing Tachyon hook that calls this suite picks up the change when you push the updated commit. Push checks always finish or fail. They never install a background job.

### Leave the test running

From a trusted checkout, run this command as your normal user on an Apple Silicon Mac.

```sh
./tools/soak-mac start
```

The command installs a per-user login job and starts it at background priority. You can close Terminal. The job uses a private package built from the current checkout, including any local edits to packaged files. It starts a fresh test each time you log in. A failure stops the current run for inspection. Launching again uses the installed copy. Stop and start to pick up changes from a new checkout.

```sh
./tools/soak-mac status
./tools/soak-mac stop
```

Use the first command to see the job state and last checkpoint. Use the second to stop the job and remove its login registration and private copy. Saved results stay in `~/Library/Logs/Tachyon/`. A run interrupted by a logout, reboot or stop cannot provide continuous evidence across the interruption. The job never disables Mac sleep. After an idle pause, the indefinite runner can reconnect between confirmed replies. If a request times out with an uncertain result, the run fails to avoid replaying a write. Keep the Mac awake for a timed release run.

The login job runs on the Mac. It uses local CPU, memory and power. Its sockets listen only on loopback. It needs no cloud account. The counter pauses for 10 milliseconds after each reply in indefinite mode to leave time for foreground work. Its throughput is not a performance benchmark.

### Choose a duration

Use one command at a time in the foreground. The duration can be any positive whole number of seconds that fits in a signed 64-bit integer, or use `s`, `m`, `h` or `d`. To keep going until you stop it, use `forever`. Press Ctrl-C to save an interrupted result and stop.

| Command | Use |
| --- | --- |
| `./experimental/tasks/soak 60` | Repeat the one-minute pre-push check. |
| `./experimental/tasks/soak 24h` | Minimum continuous check before a major release. |
| `./experimental/tasks/soak 7d` | Track gradual changes in memory. |
| `./experimental/tasks/soak 30d` | Check a month of service. |
| `./experimental/tasks/soak forever` | Run without a time limit in the current terminal. |

These runs use `~/.tachyon/soak.status`. Add `--output FILE` to choose an existing private directory and a fresh filename. Only one writer can use a given path. Files are private to your user. A new run starts its clock at zero and keeps the previous snapshot as `FILE.previous`.

### Read the results

The runner replaces the status file atomically at startup, every minute and when the test finishes or receives a stop signal. It records elapsed time, replies, deliberate failures, losses, outstanding requests, latency, sampled memory and completed stress rounds. A sudden power loss or forced kill can leave the last `running` snapshot in place. Check the job state and update time. Only a timed run marked `passed` counts as a completed test.

The tab-separated `FILE.minutes` history groups measurements by start time. At 8 MiB it rotates to `FILE.minutes.1`, retaining at most two segments. The empty `FILE.lock` file is reused. The operating system releases its lock when the process exits.

- `p99_us_at_most` is the upper bound in microseconds for 99% of all reply times so far.
- `rss_kib_start`, `rss_kib_peak` and `rss_kib_end` sample combined resident memory of the main adapter and counter. They can double-count shared pages and miss short peaks. The separate stress workers are outside this measurement.
- Every reply must equal the running total calculated from seed 731. The test kills a worker seven times per day, compressed into shorter runs. A deliberate restart earns back one retry only after recovery is verified. An unexpected restart fails the test. The private client reuses request numbers only when all earlier work is complete.
- The runner schedules a [stress round](../experimental/tasks/stress) at the start of checks lasting at least one minute and every hour thereafter. Separate local workers keep two 8 MiB tensors live during three bursts from 16 clients, disconnect queued clients, retry rejected requests and swap native counter versions with messages in flight. A failed round fails the run. These controlled scenarios do not simulate every possible network or system failure.

For a quick functional test, `./experimental/tasks/test` checks both compiler modes, replays the same 96 requests and two failures twice, then runs a one-second production check. `./experimental/tasks/stress` runs just one stress round. See the [release checklist](compatibility.md#rehearsal-and-signing) before collecting evidence.
