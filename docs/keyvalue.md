# Store binary keys and values locally

The [kv module](../experimental/keyvalue/src/kv.ty) suits a small local index or application settings. Keys and values are byte lists. No server needs to run. A read loads and checks the entire snapshot, then point lookups use binary search. Prefix scans return records in byte order. A commit rewrites the entire snapshot.

## Try it

Choose a fresh private directory on a local filesystem.

```text
./bin/tachyon experimental/keyvalue --production -o build/kv
mkdir -m 700 build/sample-data
./build/kv build/sample-data init
./build/kv build/sample-data seed
./build/kv build/sample-data count team/
./build/kv build/sample-data version
```

The commands after directory creation print 0, 1, 2 and 1. The example commits two entries under one revision, then reads them from separate processes.

## Use the module

Add the module to the project's `src` directory. Import it with `import kv`. Call `workspace(131073)` once at startup if the application has no workspace. Create the store explicitly with `kv.create_store(dir)`. Use a private directory owned by the caller and reserve lock lane 25 and the first 1,048,577 workspace bytes during each operation.

```tachyon
fn rename(dir: String) -> Result[Int,String] {
    let before = kv.open_store(dir)?
    let key = kv.utf8("team/sound")
    let value = kv.lookup(before,key)
    match value {
        None => Err("Could not find that team.")
        Some(bytes) => {
            let edits = [kv.erase(key),kv.store(kv.utf8("team/audio"),bytes)]
            let after = kv.commit_store(dir,before.revision,edits)?
            Ok(after.revision)
        }
    }
}
```

Existing snapshots retain their values. Opening again reads the latest complete file. A stale revision, repeated key, absent deletion or invalid byte rejects the entire batch. On contention, reopen and reconsider the edits. On a sync or unlock error, the write might already have committed. Check the current revision and contents before retrying.

## Limits

- Each snapshot fits in 1 MiB and holds up to 4,096 entries. A batch contains 1 to 4,096 distinct keys. Keys contain 1 to 256 bytes and values 0 to 65,536 bytes. An empty prefix selects everything. A zero-length value differs from a missing key.
- Use one private directory per store. All writers must honour its advisory lock. Writers replace a synced file atomically and sync the directory before reporting success. Revisions stop at 4,294,967,295.
- The on-disk format has a magic number, revision, count and sorted, length-prefixed records followed by CRC-32. The checksum detects accidental damage. Keep untrusted writers out of the directory. There is no encryption, SQL planner, replication or protection from restoration of an older valid file.
