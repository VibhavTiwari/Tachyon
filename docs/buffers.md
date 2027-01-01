# Reuse an array across calls

Build [the adapter](../experimental/buffers.ty) from a trusted checkout. For a single copy or reversal, keep using [TYB1](development.md#variable-length-buffers). For repeated reads of one array use TYB2. The two protocols share one executable.

```text
./bin/tachyon experimental/buffers.ty --production --stdio-only -o build/buffers
./bin/tachyon run tests-native/buffers.ty --production -- "$PWD/build/buffer-tests"
```

Use a fresh test directory name. The [test harness](../tests-native/buffers.ty) builds both modes.

## Ownership and layout

The client owns the original array and sends a copy to a child process. The child owns one private buffer at a time. A lease identifies that copy from the successful open until release or process exit. Returned data belongs to the client and remains available after release. No memory address or borrowed pointer travels between processes.

Each request starts with a 16-byte header. All numbers are unsigned and little-endian.

| Byte offset | Bytes | Field |
| ---: | ---: | --- |
| 0 | 4 | ASCII `TYB2` |
| 4 | 1 | Element width of 1, 2, 4 or 8 bytes |
| 5 | 1 | Operation |
| 6 | 2 | Zero |
| 8 | 4 | Element count, with count × width at most 1,048,576 bytes |
| 12 | 4 | Nonzero lease ID |

Choose a strictly increasing ID for each open within this process. After ID 4,294,967,295 start a new process. The ID controls ordering and lifetime. It provides no authentication. Each following request repeats the same ID, width and count until release.

| Operation | Send after header | Receive after response header |
| --- | --- | --- |
| 0, open | All array bytes, possibly empty | Nothing |
| 1, read | Nothing | A copy in original order |
| 2, reverse | Nothing | A copy in reverse element order, preserving bytes inside each element |
| 3, release | Nothing | Nothing |

Send one frame and flush. Read a complete response before the next frame so neither end blocks on a full pipe. Verify the returned header matches the request with bit 7 of the operation set. For instance, open ID 7 with three one-byte values `4, 9, 2`. A reverse read returns `2, 9, 4`. The next ordinary read returns `4, 9, 2`. Release 7 before opening 8.

Close standard input after release and check for exit status 0. A second open with a live buffer, an expired ID, a shape change, a truncated request or EOF with a live buffer fails with status 2. A rejected request returns no response. Discard any incomplete reply and close the session on failure. Earlier complete replies may already have been delivered. Clients should impose their own timeout and reap the child.

The adapter reserves 1,048,600 workspace bytes. It clears the payload before confirming release and on handled session errors. The cleanup test checks full words and trailing bytes, including a full 1 MiB payload and adjacent guard bytes. Abrupt process termination can prevent cleanup code from running. Copies outside the workspace, including the client and pipe buffers, have separate lifetimes.

## Cross-client checks on 1 January 2027

An independent Rust 1.85.1 client and the Tachyon [byte fixtures](../tests-native/buffers.ty) exercised both builds on x86-64 Linux. The Rust client checked 116 cases per mode. For widths 1, 2, 4 and 8 it used element counts 0, 1, 3, 255, 256, one below capacity and full capacity. Each valid input went through a TYB1 copy, a TYB1 reversal and a TYB2 reverse, read and release cycle at the maximum ID. It checked the exit code and all reply bytes, including byte order within each element.

Failure checks included oversized counts, truncated headers and payloads, stale IDs, changed shapes, reads after release and EOF during a live lease. The native test checks the wipe operation and its adjacent guard bytes. These are observations about handled exits. A power loss or forced process termination cannot guarantee a final wipe.

## Linux x86-64 measurements

Two independent test clients used ordinary pipes. Each TYB1 trial measured the median of 100 single requests including startup and process exit. Each TYB2 trial timed 5,000 alternating reverse and ordinary reads of a previously opened array and divided by the call count. Each array contained four 4-byte elements. Times include transfer and client-side checks for TYB2. The table reports the median of five trials on a shared host, with both processes restricted to the same pair of logical CPUs.

| Client | Compiler mode | TYB1 μs per request | TYB2 μs per read |
| --- | --- | ---: | ---: |
| C | Development | 229.36 | 28.07 |
| C | Production | 227.72 | 28.18 |
| Python | Development | 210.47 | 31.21 |
| Python | Production | 235.30 | 29.24 |

The clients also checked rejected stale reads and EOF without release. Separate Python checks covered every width from empty to the largest supported payload, including ID rollover rejection. The external clients were temporary measurement tools. The repository test uses Tachyon, includes 3,072 reads across three leases in each mode and checks exact output on malformed sessions. Its file-based timing includes startup and file I/O. Rust clients, direct library bindings and zero-copy foreign references remain unverified.
