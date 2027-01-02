# Replace services in tests

The [sample](../experimental/simulation/src/main.ty) passes one `Services` value to the application. Change the value at the call site to run the same code with a real clock and filesystem or a private, predictable simulation.

```tachyon
let env = simulated(100, [17])
let first = save_sample(env, "counter")?
let later = advance(first, 7)?
let second = save_sample(later, "counter")?
```

`load_line(first, "counter")` returns `Ok("100 17")`. The second snapshot returns `Ok("107 17")`. A missing simulated file stays missing even if the path exists on the host.

- `live(7)` uses the OS monotonic clock, real files and a seeded number sequence for experiments. Never use this sequence for secrets.
- `simulated(100, [17])` starts at 100 microseconds. Call `tick(env)` to read the time. `advance` rejects negative steps and overflow.
- `draw(env, i)` reads a zero-based random input. The same index gives the same answer regardless of scheduling. Running out of scripted values returns an error.
- `replace_line(env, key, text)` writes one UTF-8 line. Retain its returned environment. Live files use the normal replacement rules and are visible to all live readers. Only simulated environments preserve previous versions.

Run `./bin/tachyon test experimental/simulation --production` from the repository root. To reuse the operations, copy [providers.ty](../experimental/simulation/src/providers.ty) into your project’s `src`, declare the four provider types in the entry file and import the required functions. This library only substitutes calls through its own API. It does not intercept direct host access.

## Interrupt a checkpoint update

[cut_sweep](../experimental/simulation/src/cuts.ty) checks one sequence of atomic line replacements, renames and removals. Supply a simulated initial image, a list of edits, and the expected values before and after the update. It rejects live storage, invalid operations, and an uninterrupted run that fails to commit. Start with at most 512 files and supply 1 to 512 edits.

The [application recovery rule](../experimental/simulation/src/recovery.ty) runs on a fresh view of the files before and after every edit. It must be deterministic and use only the supplied map. No application state, clock or tape is passed in. An error or unexpected value at any cut fails the check. Inspect `first_bad` on every successful return. Zero means all cuts passed. Otherwise `image_at(disk, edits, first_bad)` reconstructs the first failing disk.

The test stages a new generation, publishes its pointer, then deletes the old generation. It recovers the old or new value at all eight cuts. Deleting the old file just before switching the pointer breaks recovery at cut six. This models interruptions between application operations, excluding torn sectors, cached writes, storage reordering or actual power loss.

Each provider accepts one line of up to 65,536 UTF-8 bytes, excluding the line ending. Use a trusted directory with regular files owned by the caller. Live reads reject links, multiple hard links and oversized files before reading. Keep directory entries and open files under your control during the operation. Virtual disks hold up to 512 lines at every step. Renaming a file at capacity works because the source and destination change together.

The sweep also checks publication order. If recovery observes the new generation at any cut, all later recoveries must return that value. A sequence that publishes B, reverts to A and publishes B again therefore fails at the first reversion, even though it finishes at B. The built-in checkpoint rule rejects a pointer to itself. For tests using real writer processes see [catalog recovery](catalog.md#check-process-failure-during-publication).
