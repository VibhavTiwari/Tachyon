# Arguments and text files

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
| `write_file(path, text)` | The number of bytes written. Add `"\n"` yourself if needed. | `path`, `create`, `write` or `replace` |
| `write_file(path, text, source)` | The same byte count, with a check against an open input File | The same errors plus `same_file` if the output refers to the input |

## Lifetime and safety

- Assigning a File to another variable shares its position. Open it again for a separate position. The runtime closes it when its last owner goes out of scope, including when `?` returns early.
- Each File reads ahead in 4,032-byte chunks. The decoder assembles one complete line before checking UTF-8, so characters can span chunks. Memory for reading grows with the longest line. The writer takes the whole output String at once.
- Writes use a separate file in the destination directory with owner-only permissions. The runtime writes, syncs and closes it before renaming it. An error before replacement leaves an existing report intact. The destination must be missing or a regular file. Symbolic links, directories and devices are rejected.
- Pass the open input File as the third argument to protect it from accidental replacement through another path or a hard link. Use a directory you control. These checks do not lock a directory against other processes changing paths during the write. Abrupt termination can leave a temporary file behind.

## Platforms

These calls target macOS ARM64, Linux x86-64, ARM64 and RISC-V, and Android ARM64 command-line programs. The compiler rejects them for Windows and iOS. Use the [platform table](compiler.md#platform-support) to check which systems can run the compiler.

For a larger example, see the [orders report](../examples/report).

## Host processes

On macOS ARM64 and Linux x86-64, ARM64 and RISC-V, `run_process(arguments)` takes a `List[String]`. Its first item names an executable starting with `/` or `./`. There is no PATH search, interpolation or implicit interpreter. A script may still name its own interpreter. The child receives the environment, working directory and standard streams. Tachyon opens its own files with close-on-exec.

The call waits for completion. A nonnegative result is the child's exit status. Setup or wait failure returns −1 and signal termination returns −2. The internal launcher uses 126 for invalid argument data or scratch space failure and 127 if the OS rejects execution. A program can itself return either code. Pass at most 128 strings and 130,040 UTF-8 bytes including one terminating zero per string. Embedded zero bytes are rejected. This synchronous operation uses worker slot zero and has no deadline.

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

Give each writer a separate range. Only read results after a successful join. The runtime checks bounds but cannot prove two writers used different indices. Updates such as a load followed by an increment and a store are not atomic. A child should call `quit(0)` when done. The parent waits for outstanding workers at ordinary exit. A hung worker can block that exit. External termination of a parent can orphan workers.
