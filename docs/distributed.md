# Columnar joins with bounded workers

Run a small job from the repository root. The generator writes a binary table. The lookup CSV assigns keys 1 and 2 to group 10 and key 3 to group 20. Key 9 has no match. Negative amounts subtract from the total.

```sh
d=experimental/distributed
w=$(mktemp -d)
./bin/tachyon "$d/worker.ty" --production -o "$w/worker"
./bin/tachyon distributed generate 4 >"$w/sample.tycol"
./bin/tachyon distributed aggregate "$w/worker" "$d/keys.csv" "$w/sample.tycol" 3 --interrupt
```

```text
group,count,total
10,131072,327680
20,65536,720896
```

Use 1 for a single worker, 3 for local parallelism or three distinct trusted SSH host aliases to distribute a job. Use `-` for the column input to stream from standard input. The optional `--interrupt` flag makes the last local worker stop after its first block on the first attempt. The adapter reports retries on standard error.

## Files and resource bounds

- A TYC1 file begins with four ASCII bytes `TYC1`. All other values are signed 64-bit little-endian integers. Each block starts with a count from 1 to 65,536, then all keys, then all amounts. A final zero count ends the stream. Trailing bytes are invalid. The total limit is one billion rows.
- A lookup CSV has a `key,group` header followed by unique decimal keys and group IDs from 0 to 255. It fits in 4,096 bytes. Input keys have the same range. Amounts are between −1,000,000 and 1,000,000. The maximum legal sum fits in a signed 64-bit integer.
- The [column reader](../experimental/distributed/columns.ty) validates the lookup and the input stream. For three workers, the launcher feeds the same stream to three readers through bounded pipes. Each reader keeps every third block, starting with its own index. This trades extra pipe traffic for a single pass over the source. Each private shard starts with the lookup encoded in 256 words, with −1 for missing keys. Use a disk-backed `TMPDIR` with space for one copy of the input.
- A [compiled worker](../experimental/distributed/worker.ty) stores one block, the lookup and fixed arrays of counts and sums. Each reply has 256 counts, 256 totals and a row count. The coordinator checks size, ranges and row accounting, then merges a successful attempt exactly once. It emits results only when all shards have succeeded.
- The [Tachyon coordinator](../experimental/host/src/columns.ty) gives parallel shard workers a common 120-second deadline per attempt. A failed process gets one retry with its original shard. The compiled reader validates and merges complete replies. An invalid result, duplicate key, read error or repeated failure stops the job. Disk spill is temporary. A coordinator failure requires a fresh job.

## Across machines

Prepare three trusted hosts with preconfigured SSH aliases, pinned host keys and a matching worker built for each host. Install it as `tachyon-column-worker` on the noninteractive SSH path. This command sends the lookup and row data to those hosts. Use only machines authorised to receive the data.

```sh
./bin/tachyon distributed aggregate - "$d/keys.csv" "$w/sample.tycol" east west south
```

The coordinator uses batch SSH and disables agent forwarding. Treat the hosts, their software and their results as trusted. Structural checks cannot detect a dishonest worker returning plausible numbers. The local tests exercise the command arguments and a lost connection with a transport fixture. Verification on three independent hosts remains open.

## Reproduce the memory checks

```sh
./bin/tachyon distributed test
./bin/tachyon distributed test --large
```

The Linux large test processes 12,582,912 rows with a 32 MiB virtual address limit per process. A 201,328,140-byte file exceeds the combined limits for the coordinator and three workers. Both modes compare a single worker and a retried three-worker job against independently calculated counts and totals.

For the larger production test, choose an existing private directory on disk with at least 11 GB free and set `TMPDIR` to that location. Build the generator, coordinator and reader before applying the memory cap. Use only a trusted local reader with `--codec`. With the worker built as above, run the following on Linux.

```sh
./bin/tachyon "$d/generate.ty" --production -o "$w/generate"
./bin/tachyon "$d/columns.ty" --production -o "$w/columns"
./bin/tachyon experimental/host --production -o "$w/coordinator"
(ulimit -v 32768
 "$w/generate" 10000 | "$w/coordinator" "$PWD" distributed aggregate --codec "$w/columns" "$w/worker" "$d/keys.csv" - 3 --interrupt)
```

The 10,485,840,012-byte stream repeats four rows. Expect group 10 to contain 327,680,000 matches totalling 819,200,000 and group 20 to contain 163,840,000 matches totalling 1,802,240,000. This measures bounded processing with a small key space. It does not test high-cardinality joins.
