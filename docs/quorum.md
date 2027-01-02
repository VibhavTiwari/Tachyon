# One durable decision across three voters

The [quorum project](../experimental/quorum) runs single-decree Paxos. One cluster chooses **one** unsigned 32-bit value. A successful proposal prints the value chosen, which can differ from the value requested. The same cluster cannot choose a replacement. Use this experiment separately from your application data.

## Try three local processes

Build once from the repository root. Use a fresh private directory on a local filesystem.

```sh
./bin/tachyon experimental/quorum --production -o build/quorum
q="$PWD/build/quorum"
d=$(mktemp -d)
"$q" init "$d/a" voter 71 1
"$q" init "$d/b" voter 71 2
"$q" init "$d/c" voter 71 3
"$q" init "$d/p" proposer 71 1
"$q" init "$d/r" proposer 71 2
"$q" propose "$d/p" 42 "$q" "$d/a" "$d/b" "$d/c"
"$q" propose "$d/r" 99 "$q" "$d/a" "$d/b" "$d/c"
"$q" recover "$d/p" "$q" "$d/a" "$d/b" "$d/c"
```

All three commands after setup print `42`. Each phase starts fresh voter processes. The routes always correspond to voter IDs 1, 2 and 3 in that order. The executable path after the proposal value selects the local adapter. Proposer directories and executable paths must be absolute.

## Across machines

Prepare three trusted machines with distinct SSH aliases, pinned host keys and authorized noninteractive access to dedicated accounts. Each machine needs the same revision of the quorum program built for its own target. Install it as `tachyon-quorum` on the noninteractive SSH path. Its working directory must be the account's home. Use a local, private, persistent filesystem with atomic replacement, advisory locks, hard links, file sync and directory sync. Provision each voter **once** in that home, using its own ID.

```sh
tachyon-quorum init .tachyon-voter voter 82 1
```

Use ID 2 on the second machine and 3 on the third. On the coordinator, select a fresh persistent directory for the proposer. Use a different nonzero cluster number for each independent decision. Never reuse an identity across independent copies of the same cluster.

```sh
q="$PWD/build/quorum"
p="$HOME/.tachyon-proposer-82"
"$q" init "$p" proposer 82 1
"$q" propose "$p" 42 ssh east west south
"$q" recover "$p" ssh east west south
```

This sends protocol messages and values to the named hosts. Only use authorized destinations. The operator supplies `/usr/bin/ssh`, credentials, key pins, trusted client configuration and remote account restrictions. The adapter requests strict host checks, batch operation, no connection sharing and no forwarding. Each request uses a fixed remote program and state path. Untrusted users must have no way to invoke arbitrary voter commands. Host authentication alone cannot prevent a faulty or malicious authorized proposer from violating the protocol.

A custom trusted adapter can replace `ssh`. Supply its absolute path. The coordinator invokes the adapter with three arguments, `acceptor`, an opaque voter route and one frame. The adapter must authenticate both ends, bind each route to the correct voter, bound output and enforce deadlines for any descendants. Exit zero and write exactly one response with a single LF. Other results contribute no vote. The protocol is visible in local process arguments and requires trusted hosts.

## Decisions and recovery

- The proposer reserves a strictly increasing ballot on disk before contacting voters. Proposer IDs 1, 2 and 3 own disjoint sequences beginning at their ID and increasing by three. Reservations can skip above a higher promise. Exhaustion fails closed.
- A voter records the highest promise and the last accepted ballot and value. It only accepts at its current promise. Repeating an acceptance is harmless. A different value at the same ballot is refused.
- The proposer needs promises from at least two distinct voter IDs. It adopts the value of the highest accepted ballot reported by those voters. Only when none has accepted can it introduce a new candidate. Any two majorities intersect.
- A decision is acknowledged after two matching durable acceptances. Each phase has a shared two-second wait budget plus process launch, scheduling and cleanup. A higher promise can trigger another round, up to three rounds in all. Contending proposers can prevent progress.
- A failed command leaves the outcome uncertain. Quiesce competing writers and run `recover`. Recovery starts a new ballot and can finish a partially accepted proposal. It never invents a value. If its quorum has no accepted value, the command fails. A missing decision in one quorum does not rule out an unchosen vote elsewhere.
- A stable lock file serializes each local transition. The process syncs a replacement snapshot and its directory before replying. A separate identity record and CRC-32 catch mismatched snapshots and accidental damage. Initialization requires a new directory. Missing, malformed or damaged state is never reset automatically. Keep the parent directory durable when provisioning. Never clone, roll back, delete or recreate a live identity. A complete loss of history requires operator intervention. Checksums cannot detect rollback to a valid older snapshot.

### Frame format

`TQ1 OP CLUSTER NODE BALLOT PRIOR VALUE` uses canonical unpadded unsigned decimal fields and single spaces. Cluster and ballot are nonzero. NODE identifies the target voter. Requests use zero PRIOR. A prepare also uses zero VALUE.

| OP | Meaning | PRIOR and VALUE |
| --- | --- | --- |
| 1 | Prepare | Both zero |
| 2 | Accept | Zero and candidate |
| 3 | Promise | Last accepted ballot and value, or two zeros |
| 4 | Accepted | Ballot and accepted value |
| 5 | Refused | Highest promise and zero |

## Verification and limits

```sh
./bin/tachyon test experimental/quorum --dev
./bin/tachyon test experimental/quorum --production
./bin/tachyon run tests-native/quorum.ty --production -- "$PWD" "$PWD/build/quorum-test-$$"
```

Local tests kill locked voters and proposers after sync, race proposers, isolate voters, rotate majorities, replay old requests, drop all acceptance replies, stall an adapter and corrupt snapshots. They check SSH command construction without connecting to remote machines. Independent physical hosts, power loss and real network partitions remain untested. The implementation assumes crash failures and trusted participants. Replicated logs, membership changes, automatic disk repair and Byzantine faults are outside its scope.
