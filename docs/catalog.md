# A loopback price catalog

Run the [example](../experimental/catalog/src/main.ty) on x86-64 Linux or an Apple Silicon Mac.

```
./bin/tachyon run experimental/catalog --production
./bin/tachyon test experimental/catalog --dev
./bin/tachyon test experimental/catalog --production
```

The program prints `Item 8 costs 240 cents.` It creates a read-only index, opens a TCP connection to its own ephemeral port on 127.0.0.1, looks up the item and closes the three handles. No process keeps listening after the example exits.

## Use the library

The [catalog module](../experimental/catalog/src/catalog.ty) exposes four operations. Keep the record and enum declarations in your entry module as shown in the example.

1. Call `load_prices(rows)?` once on the server. An empty catalog is valid. The loader accepts up to 4,096 unique, nonzero item numbers and checks that every price is an unsigned 32-bit amount in cents.
2. Call `send_query(client, item, 1000)?` on a fresh connection. The client sends one item number and closes the writing half of its socket.
3. Call `answer(catalog, peer, 1000)?` on the accepted connection. The server validates the entire request, looks up its item and sends one reply.
4. Call `read_reply(client, item, 1000)?` on the client. Match `Found(cents)` or `Missing`. A free item returns `Found(0)`.

The last argument of each network operation is its own polling budget in milliseconds, from 1 through 30,000. The server shares one budget across reading and replying. Connection setup is separate. Close both handles even on errors. Reserve the first ten workspace bytes exclusively while a call is active. The example allocates two 64-bit words once. Do not interleave calls using this scratch space.

## Wire format

A single byte gives the payload length. Payloads begin with a one-byte tag, followed by unsigned 32-bit fields in network byte order.

| Message | Payload length | Tag | Fields |
| --- | ---: | ---: | --- |
| Lookup | 5 | 1 | Item |
| Found | 9 | 2 | Item, cents |
| Missing | 5 | 3 | Item |

Both ends require the sender to finish its stream immediately after the frame. Invalid lengths, tags, short frames, trailing data, mismatched keys and unfinished requests fail. No packet controls memory allocation.

Use public data only. Other local processes can reach the listener. This example provides no authentication, encryption, persistence, concurrent scheduling or SQL. The in-memory index lasts for the lifetime of the value.

## Persist a private database

The [storage module](../experimental/catalog/src/storage.ty) can keep a public price index on disk. Supply a dedicated directory you own with mode 0700 under a trusted path. Reserve 4,099 workspace words and give the call exclusive use of lane 24. In the example project, use the entry module's record definitions and `from storage import database`.

```tachyon
let initial = database(dir,CreateCatalog)?
let changes = [SetPrice(Price(item:8,cents:240)),SetPrice(Price(item:9,cents:125))]
let batch = Batch(expected:initial.number, changes:changes)
let saved = database(dir,UpdateCatalog(batch))?
let current = database(dir,OpenCatalog)?
print(current.data.prices.at(8))
```

This creates revision 0, saves both prices in revision 1 and reads 240 cents. A new process can reopen the same catalog. Use `DropItem(8)` to remove an existing key. Supply 1 to 4,096 edits per batch. They execute in order on a private copy. A missing deletion, invalid change, full catalog or stale revision rejects the whole transaction. A successful batch advances the revision once. Revision 4,294,967,295 is the last representable value.

All cooperating readers and writers take a nonblocking exclusive file lock on a stable `lock` inode. Leave it in place. A busy call fails instead of waiting forever. The writer checks the on-disk revision under the lock, writes and syncs a temporary file, atomically replaces `prices` and syncs the directory before acknowledging. A process can stop between publication and acknowledgement. Reopen and compare the revision and values before retrying an uncertain commit. A valid checksum detects many accidents but provides no protection against intentional changes.

The TYC1 snapshot uses four-byte big-endian words. It contains magic `TYC1`, revision, row count, key and price pairs, then an IEEE CRC-32 of the preceding bytes. At most 4,096 rows fit in 32,784 bytes. Loading rejects malformed lengths, extra bytes, zero keys, duplicate keys and checksum mismatches. Each transaction reads and replaces the complete file. Reuse the immutable in-memory result for many lookups.

Use a local filesystem with working advisory locks, atomic rename and file and directory sync. No other process should modify directory entries outside this protocol. Restoring an older backup can reset the revision fence. This package has no backup service, cross-host locking or recovery of damaged media.

### Try it in separate processes

Run these commands from the repository root after bootstrapping the compiler. Choose a new directory for this example.

```text
./bin/tachyon experimental/catalog --production -o build/catalog
mkdir -m 700 build/prices
./build/catalog init build/prices
./build/catalog put build/prices 0 8 240
./build/catalog version build/prices
./build/catalog get build/prices 8
./build/catalog drop build/prices 1 8
./build/catalog get build/prices 8
```

The six calls print `0`, `1`, `1`, `240`, `2` and `missing`. Each update takes the expected revision before the item number. Using revision 0 for the deletion would fail because the insertion already advanced the database to 1. Pass unsigned decimal arguments without leading zeroes.

## Read from three local replicas

Run the following after building `build/catalog` above. Use fresh directories.

```text
mkdir -m 700 build/a build/b build/c
./build/catalog init build/a
./build/catalog init build/b
./build/catalog init build/c
./build/catalog put build/a 0 8 250
./build/catalog mirror build/a build/b
./build/catalog quorum build/a build/c build/b 1 8
```

The last call prints `250`. Copies A and B agree at revision 1. C is still at revision 0 and cannot vote at revision 1. Call `mirror build/a build/c` on the executable to bring C up to date. Keep a single trusted primary, here A. A mirror takes a point-in-time snapshot, rejects a lower revision and refuses to overwrite conflicting content at the same revision. Repeating a successful mirror is safe. Writes are acknowledged locally. Copying to other replicas is a separate action.

The [reader](../experimental/catalog/src/replicas.ty) uses `majority_price(dirs, revision, item, ms)`. Reserve lanes 26 through 28 and worker slot 29, plus the normal catalog resources. Each attempt opens a temporary loopback socket pair and forks one reader. The worker loads its local copy, checks the exact revision and answers a single framed lookup. The caller waits for a clean worker exit before accepting the reply. Two distinct replica directories must give identical answers for the requested item. Two matching absences also count. A split vote, missing majority or cleanup failure returns an error.

The 3 to 30,000 ms budget covers response acceptance. Each attempt receives its share of the remaining time. Process launch, blocking system calls and cancellation can delay the caller. Tests interrupt a reader, try aliased paths, check conflicting and stale revisions, corrupt one copy and verify reuse of the worker slot. All three copies run on one host. These checks cover process failure and replica disagreement. Losing the host, coordinating writers across a partition and defending against a malicious peer require additional protocols.

### Check process failure during publication

The catalog tests start a real child and wait for a signal while the child holds its writer lock. The supervisor checks that a competing open fails, terminates the child, confirms it was reaped and reopens the database. Three cuts cover the moment before file replacement, after rename but before directory sync, and after directory sync but before acknowledgement. The old revision survives the first cut. Both edited rows appear together after each of the others. Retrying with the prior revision fails. These are process deaths while the operating system keeps running. They cannot establish power-loss durability.
