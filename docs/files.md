# Arguments, files and processes

Save this program as `count.ty`. It counts lines in the first file and writes the count to the second. A blank line counts. A final line without a newline counts too.

```tachyon
fn count_lines() -> Result[Int, String] {
    let source = open_file(arg(0)?)?
    let output = arg(1)?
    var count = 0
    while true {
        match read_line(source) {
            Ok(_) => { count = count + 1 }
            Err(problem) => {
                if problem == "eof" { break }
                return Err(problem)
            }
        }
    }
    write_file(output, concat(text_int(count), "\n"), source)
}

fn main() {
    match count_lines() {
        Ok(bytes) => print("Count saved.")
        Err(problem) => {
            print(problem)
            quit(1)
        }
    }
}
```

Run these commands from the repository root. `--` separates build options from the arguments for your program. Quoting a path keeps spaces inside a single argument.

```sh
work=$(mktemp -d)
printf 'first\n\nlast' > "$work/my notes.txt"
./bin/tachyon run count.ty -- "$work/my notes.txt" "$work/count.txt"
cat "$work/count.txt"
```

The program prints `Count saved.` and the new file contains `3` followed by a newline.

## What each call returns

Each call gives you `Ok(value)` or `Err(message)`. The `?` in the example takes the value or sends the error back to the caller. The loop handles `"eof"` itself because reaching the end of the file is normal.

| Call | Success | Possible error messages |
| --- | --- | --- |
| `arg(0)` | The first argument as a String. The next is `arg(1)`. | `argument` for a missing or negative index, `utf8` for invalid text |
| `open_file(path)` | A File open for reading | `path` for an empty path, an embedded zero or an excessive length, `open` if the system refuses to open it |
| `read_line(file)` | A String without the final LF or CRLF. A blank line returns `Ok("")`. | `eof` when no lines remain, `utf8` for invalid text, `read` on a system error |
| `create_file(path, text)` | Save complete text under a new name. The call returns the number of bytes written and refuses any existing destination. | `path`, `create` or `write` |
| `write_file(path, text)` | The number of bytes written. Add `"\n"` yourself if needed. | `path`, `create`, `write` or `replace` |
| `write_file(path, text, source)` | The same byte count, with a check against an open input File | The same errors plus `same_file` if the output refers to the input |

## Lifetime and safety

- Assigning a File to another variable shares its position. Open it again for a separate position. The runtime closes it when its last owner goes out of scope, including when `?` returns early.
- Each File reads ahead in 4,032-byte chunks. The decoder assembles one complete line before checking UTF-8, so characters can span chunks. Memory for reading grows with the longest line. The writer takes the whole output String at once.
- `create_file` publishes by hard-linking the fully written, synced and closed temporary file to the chosen name. Only one concurrent creator can succeed. Existing files, links and directories remain unchanged. Use a filesystem that supports hard links and a directory you control. A crash or failed cleanup can leave an extra temporary name. For directory-entry durability, separately sync the directory on supported hosts.
- Writes use a separate file in the destination directory with owner-only permissions. The runtime writes, syncs and closes it before renaming it. An error before replacement leaves an existing report intact. The destination must be missing or a regular file. Symbolic links, directories and devices are rejected.
- Pass the open input File as the third argument to protect it from accidental replacement through another path or a hard link. Use a directory you control. These checks do not lock a directory against other processes changing paths during the write. Abrupt termination can leave a temporary file behind.

## Platforms

These calls target macOS ARM64, Linux x86-64, ARM64 and RISC-V, and Android ARM64 command-line programs. The compiler rejects them for Windows and iOS. Use the [platform table](compiler.md#platform-support) to check which systems can run the compiler.

For a larger example, see the [orders report](../examples/report).

## Host processes

On macOS ARM64 and Linux x86-64, ARM64 and RISC-V, `run_process(arguments)` takes a `List[String]`. Its first item names an executable starting with `/` or `./`. There is no PATH search, interpolation or implicit interpreter. A script may still name its own interpreter. The child receives the environment, working directory and standard streams. Tachyon opens its own files with close-on-exec.

The call waits for completion. A nonnegative result is the child's exit status. Setup or wait failure returns −1 and signal termination returns −2. The internal launcher uses 126 for invalid argument data or scratch space failure and 127 if the OS rejects execution. A program can itself return either code. Pass at most 128 strings and 130,040 UTF-8 bytes including one terminating zero per string. Embedded zero bytes are rejected. This synchronous operation uses worker slot zero and has no deadline.

Use `time_files(arguments, input, output, errors)` for the same redirections as `run_files` with elapsed child CPU reported in microseconds. A nonzero exit or a failed launch returns −1. The command needs process permission. Redirections follow the same exclusive output creation rules as `run_files`.

Use `time_process(arguments)` for local CPU measurements. It runs the same command and returns the child’s user plus system CPU time in microseconds. Any launch failure or nonzero status gives −1. The time can include children the process waited for. It excludes time spent asleep or waiting for I/O. Never interpret it as elapsed time.

### Working with child processes

Use the [actor batch API](actors.md) for ordinary parallel work. These low-level operations are for trusted programs. The processes share permissions, file descriptors and access to the shared word buffer.

| Operation | Behaviour |
| --- | --- |
| `workers_supported()` | Reports whether the target has process support. A host can still deny a request. |
| `workspace_size()` | Number of bytes in the current private workspace, initially zero. |
| `shared_words(n)` | Reserve one zero-filled block before starting workers. Returns its size in words or −1. Pass zero to query the size. The maximum request is 2³⁰ words and physical memory can run out before then. |
| `shared_store(i, x)`, `shared_load(i)` | Write or read one signed integer at a zero-based index. A missing reservation or bad index traps. A store returns the value written. |
| `worker_fork(slot)` | A free slot from 0 through 31 starts a child with a private copy of the caller's memory. Returns zero there, a positive process ID to the parent, or −1 on failure. A worker cannot fork another worker. |
| `worker_join(slot)` | Wait for a child. A normal exit returns 0 to 255. A signal returns −2. Invalid slots and system errors return −1. |
| `worker_poll(slot)` | Return −3 while the child is running. Otherwise collect the same status as `worker_join`. A second wait fails. |
| `worker_cancel(slot)` | Reap an already finished child, or force the current child to stop and wait. An invalid slot or a signal configuration that may permit process ID reuse gives −1. |
| `monotonic_us()` | Elapsed microseconds from a host-specific origin, or −1 on failure. Compare readings on one host only. |
| `process_id()` | Get the current process ID. Never use it as proof of identity. |

Give each writer a separate range. Only read results after a successful join. The runtime checks bounds but cannot prove two writers used different indices. Updates such as a load followed by an increment and a store are not atomic. A child should call `quit(0)` when done. The parent waits for outstanding workers at ordinary exit. A hung worker can block that exit. External termination of a parent can orphan workers.

## Binary files and directories

These calls work on the supported macOS and Linux hosts. Use a private directory if another process might change a path. Path checks and later opens are separate operations.

- `make_directory(path)` requests permissions 0700. It returns false on any failure, including a name already in use. `change_directory(path)` changes the process working directory and returns a Boolean. It follows links and leaves the environment unchanged.
- `path_kind(path)` returns 0 for a missing path, 1 for a regular file, 2 for a directory, 3 for other entries including a final symlink, and −1 for other failures.
- `workspace(words)` reserves storage in eight-byte words. `workspace_size()` reports bytes. Both block calls use a byte offset and a byte count. Negative or out-of-range requests trap before I/O.
- `read_block(file, start, count)` writes into that workspace. It returns the number of bytes read, zero at end of input for a positive request, or a negative value on failure. Keep reading after a short block. Alternating with `read_line(file)` preserves unread bytes.
- `write_scratch(path, text)` writes disposable text, such as a generated test case. It still checks the path and writes, closes and renames a private temporary file. It skips the disk sync, so a crash can lose the result. Keep using `write_file` for saved work.
- `write_scratch_block(path, start, count)` uses the workspace bounds and replacement rules of `write_block` and skips the durability step for disposable binary data. A final saved result still needs `write_block`.
- `write_block(path, start, count)` writes bytes from the workspace using the replacement rules of `write_file`. It returns a `Result[Int, String]`. Keep input and output paths distinct.
- `run_files(command, input, output, errors)` redirects the three standard streams of a child. Each name can be `""` to inherit or `"-"` for the null device. A named input must be a regular file. A named output must be new. Setup failure can return 126 and leave an empty output file if a later redirect failed. Use distinct names in a fresh directory. Successful setup gives the same exit codes as `run_process`. A child can also exit with 126 or 127 itself.

Use `spawn_files(command, input, output, errors, slot)` to start a child without waiting. Choose a free slot from 1 through 31. A successful fork returns a positive process ID. Check the result with `worker_join(slot)` or `worker_poll(slot)`. The child can still fail with 126 during redirection or 127 on launch. Never reuse a slot until the previous child has been reaped. Synchronous operations use slot 0. The [concurrency tests](../tests-native/cache.ty) exercise both forms together.

The [host tests](../tests-native/host.ty) mix text and binary reads, reject unsafe inputs, verify child cancellation and reuse a slot. Killing a process does not run its cleanup code or automatically stop its descendants.


## Verify a local TLS service

The [TLS client](../experimental/tls/src/tls.ty) sends a single request to a service listening on `127.0.0.1`. The service closes the connection after the reply. The caller supplies the DNS identity and an absolute path to a trusted PEM file. The name selects the certificate and checks its identity. It never controls the network destination.

```tachyon
from tls import tls_local

fn read_status(ca: String) -> Result[Int, String] {
    workspace(8193)
    let request = "GET / HTTP/1.0\r\nHost: service.test\r\n\r\n"
    let bytes = tls_local(1, "service.test", 8443, ca, request, 0, 65536, 3000)?
    Ok(send(0, bytes))
}
```

Use a free process slot from 1 to 31. The final three arguments select the first workspace byte, maximum reply size and total timeout in milliseconds. Reserve one extra byte to detect oversized replies. The call requires a timeout of 1 to 60,000 ms. A request can occupy up to 16 KiB and must fit inside the reply buffer. The maximum reply is 1 MiB. Treat the bytes as valid only after a successful result. The client cancels and reaps an unfinished provider and clears the supplied window after a failed exchange.

This experiment relies on OpenSSL 3 at `/usr/bin/openssl` on x86-64 Linux or `/opt/homebrew/opt/openssl@3/bin/openssl` on Apple Silicon. The provider runs as a separate process with TLS 1.3, hostname verification, server certificate purpose checks and a dedicated trust file. The host, its clock, OpenSSL installation and trust file must be trustworthy. There is no certificate revocation service, connection pool or public network API.

```text
./bin/tachyon test experimental/tls --dev
./bin/tachyon run experimental/tls --dev -- test
./bin/tachyon test experimental/tls --production
./bin/tachyon run experimental/tls --production -- test
```

The [local checks](../experimental/tls/src/main.ty) create temporary test certificates and a loopback server. They verify the rejection reasons for an untrusted issuer, an expired certificate, the wrong DNS name and a certificate intended solely for client use. They also test a stalled handshake, an oversized response, buffer boundaries and reuse of the worker slot. No external network, user credentials or saved keys are involved.


## Monitor a Linux network device

The [device poller](../experimental/device/src/device.ty) reads the kernel counters for a named interface in `/proc/net/dev`. For example, monitor the loopback device for 100 samples spaced 10 ms apart. Give each read and parse a 1,000 μs budget.

```text
./bin/tachyon run experimental/device --production -- monitor lo 100 10 1000
./bin/tachyon run experimental/device --dev -- test
./bin/tachyon run experimental/device --production -- test
```

Polling uses an 8,192-byte workspace plus a file handle and the normal runtime overhead. Each poll opens a new snapshot, reads fixed blocks, validates sixteen nonnegative counters and closes the handle. A row longer than 512 bytes, a scan past 512 KiB, overflow or a counter reset invalidates the interval. The summary reports the maximum measured poll duration and misses. Only on-time samples contribute to received and transmitted byte differences. A session needs at least two of them. It stores no per-sample history.

The [load test](../experimental/device/src/main.ty) uses an 8 MiB address-space limit per process and a temporary child that sends data over a local TCP connection. It checks that real traffic reaches the counters. A 10,000-poll Linux x86-64 run measured a maximum of 12,548 μs in development and 942 μs in production, with 42 and zero late polls respectively. Another run measured 11,332 and 11,823 μs with 59 and 42 late polls. Scheduling and concurrent load vary. These observed maxima include kernel I/O and processing but exclude any requested delay between polls. They establish neither a hard deadline nor behavior on a physical network interface.
