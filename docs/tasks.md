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

## Reproduce the checks

```sh
./experimental/tasks/test
./experimental/tasks/soak 86400
```

The first command checks both modes, including a borrowed list rejection, three blocked workers, a responsive short lane, overflow, joins, mailbox pressure, actor retries, a failed actor beside a healthy one, malformed network input and a partial request that times out. It replays the same 96 admissions and two forced worker failures twice, comparing each reply with an independently computed prefix sum. It then runs a one-second production service check.

The second command takes 24 hours. It checks every response against the expected sum and kills the worker seven times. Seed 731 determines the input sequence. Actual scheduling and throughput vary by host. The report includes accepted requests, replies, losses, outstanding tickets, the upper bound on the measured 99th percentile round trip and sampled combined resident memory for the adapter and worker. The samples can miss peaks and double-count shared pages. This single-client test exercises recovery under continuous traffic. A short run cannot establish a full day of reliability.
