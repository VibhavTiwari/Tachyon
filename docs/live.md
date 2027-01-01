# Experimental live counters

This example replaces a compiled counter while it is handling messages. Two [Tachyon workers](../experimental/live/v1.ty) implement the same operation with different state layouts. A [Tachyon host](../experimental/tasks/host/src/live.ty) uses [process channels](tasks.md) to run them in separate processes. The event log, request history and version changes belong to one counter.

## Try a live upgrade

Run this in a trusted checkout on a local filesystem. Use a new state directory each time you want a fresh counter.

```sh
state=$(mktemp -d)
./bin/tachyon live "$state" --production <<'EOF'
v1 42 7
upgrade
v2 8 add 5
snapshot
v1 42 7
rollback
v1 9 -2
EOF
```

The program prints the following lines.

```text
7
v2
12
saved
7
v1
10
```

Request 42 adds seven. After the upgrade, request 8 adds five. Retrying request 42 returns its original answer, seven. The counter stays at twelve. Switching back to version 1 preserves the total, so subtracting two returns ten.

```sh
printf 'v2 8 add 5\nstats\n' | ./bin/tachyon live "$state"
```

This returns twelve for the earlier request, followed by the worker name, committed event count, log digest, peak queue depth, recent 99th percentile latency in microseconds and automatic rollback count. Each launch starts with the version 1 worker. The committed state and request history persist across launches. Runtime statistics start fresh.

## Message and storage rules

- Both workers accept `v1 ID DELTA` and `v2 ID add DELTA` through the adapter. IDs range from 1 to 999,999,999. Delta and the resulting total must each fit between −1,000,000,000 and 1,000,000,000. Use plain decimal integers with no leading zeros.
- IDs identify operations. Arrival order determines the order of commits. Any retry must use the same ID and delta. The server rejects conflicting values, unknown schemas and updates beyond the allowed range. Historical replies remain available for the entire log. The service stops accepting new IDs at 100,000 events.
- Up to 64 uncommitted requests can wait in memory. Queued work can disappear if the host dies. Retry with the same ID after reconnecting. A successful reply follows a durable commit. Keep transitions free of external side effects.
- If a worker exits before receiving a request or after computing a reply, the host discards the channel and retries the calculation once with the last committed total. It reloads the prior version when available, otherwise the current version. It checks the replacement's digest, interface, migration and result before committing. If replacement fails, the command stays at the front of the queue. An uncertain log write stops processing until recovery. This guarantee covers the counter only.
- [The event store](../experimental/tasks/host/src/events.ty) holds an exclusive writer lock. Each record includes the previous SHA-256 digest. The writer syncs a pending record, appends and syncs the event, replaces the commit marker and clears the pending record. Snapshot and marker replacement use temporary files and a directory sync.
- A snapshot stores the event position, total and digest. Opening the log verifies the prefix and rebuilds the ID index, then applies later events. Keep the full log. A complete staged event can survive a crash before the reply. An incomplete final record is discarded only if it matches the start of the valid pending event. Inconsistent data stops recovery.
- Use a private directory under your account. Checksums detect accidental changes. Anyone able to replace the entire directory can also change its contents and checksums. There is no remote authentication or protection against a hostile operator.

## When code changes

[The live host](../experimental/tasks/host/src/live.ty) checks each candidate against an approved digest, runs a private copy, checks the interface version and tests a known state change. The example builds its own approved images from the checkout. This assumes trust in the checkout, compiler and host. An external deployment must obtain approved digests independently.

The old worker finishes its active message before the host migrates state. Other requests can enter the queue during the transition. [Version 1](../experimental/live/v1.ty) stores the total directly. [Version 2](../experimental/live/v2.ty) stores twice the total plus one. The host checks the migrated value and every new result against the expected counter arithmetic. A failed migration leaves the previous code in place. A faulty transition restores the previous worker, converts the last committed total and retries the pending request. An unsupported module fails before activation.

## Replication and rollout

[The cluster test](../experimental/tasks/host/src/cluster.ty) runs three processes with independent logs. Only the primary accepts writes. Each successful reply requires a durable local commit. The followers can lag. A failed primary makes writes unavailable until restored. The example has no leader election.

A private control socket asks each node to listen on a new IPv4 loopback port. The node uses the system OpenSSL utility to generate 32 random bytes and publishes a private discovery file with its node number, process ID, port and credential. The controller checks the identity and both ends exchange distinct challenge responses before sending data. This assumes a trusted machine and private state directory. The stream is unencrypted and restricted to loopback.

The tests drop a reply after a primary commit, reconnect and retry the same ID. They also disconnect a follower while it stays alive, write to the primary and reconnect the follower using a fresh endpoint. Reconciliation verifies the last shared digest, applies missing events in order and checks the resulting digest. A second reconciliation must leave the log unchanged. These tests exercise a TCP disconnect on one machine. Cross-machine discovery, network partitions and consensus remain open.

The rollout visits both replicas before the primary. The controller checks the active version, rollback count, peak queue depth and the 99th percentile of the latest 1,024 commit times. A failed transition, queue peak above 48 or latency above the caller's budget stops promotion. A failed switch, status lookup or replication request also stops the rollout.

Before sending a switch, the controller records the previous version. This includes a node that may have switched before its reply was lost. On failure, it requests restoration in reverse order and checks the active version on each node. If one node cannot be reached, the controller continues restoring the others and reports every unconfirmed node. Reconnect and verify these nodes before another rollout. Committed messages remain in the logs. A failure of the controller itself can still interrupt recovery.

## Run the checks

```sh
./bin/tachyon run experimental/tasks/host --production -- . test-live
```

Both build modes run the same checks. The tests kill a writer halfway through a synced event, damage and truncate committed data, replay duplicates after a restart and break a replica's socket during writes. They keep an old worker alive across an upgrade, queue new work, reject a bad migration and verify a latency-triggered rollback. A deliberately faulty module reaches two replicas before its first incorrect result stops promotion. The tests also check a successful rolling upgrade. These checks exercise one computer and a bounded integer counter.
