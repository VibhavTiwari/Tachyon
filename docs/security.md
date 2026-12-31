# Programme 6. Security

Security applies to each of the 40 areas in the [roadmap](Tachyon-Roadmap.xlsx). A passing compiler check covers a specific rule. Production approval also requires evidence for the platform, deployment and data being protected.

## Choose a boundary

| Mechanism | What it enforces | Limit |
| --- | --- | --- |
| `permissions {}` | The checked program uses no file, process, argument, clock or worker operations. Computation, standard streams and the checked workspace remain available. | An author can edit the source. |
| `--require-permissions` | Enforce the same rule on a file without a declaration. A declared block may grant selected operations. | A declaration is an assertion by the program author. Review the grants first. |
| `--permissions` | Print categories of host operations in the checked code. No application binary is produced. | This reports use, including checked unreachable bodies. It does not inspect an external executable. |
| `--stdio-only` | Reject all extra grants and host operations, including those in imported code. | This is a source check. |
| `--isolate` | Apply the standard-stream rules and emit a Linux x86-64 entry stub that restricts system calls and resources. | This does not isolate the compiler, build tools or input and output providers. |

`tachyon new` starts projects with an empty declaration. Older files with no declaration keep their original access unless a restrictive option is used. Use one profile at a time. Restricted command-line profiles require a fresh build. The launcher rejects their use with cached compilation.

## Declare what a project needs

Put one block in the entry file after imports and before definitions. This complete program reads a single line from a fixed relative path.

```tachyon
permissions {
    read "orders.csv"
}

fn first_line() -> Result[String, String] {
    let file = open_file("orders.csv")?
    read_line(file)
}

fn main() {
    match first_line() {
        Ok(line) => print(line)
        Err(problem) => { print(problem); quit(1) }
    }
}
```

- A `read` grant permits that exact literal in `open_file` or `path_kind`. Reading an already open file requires read permission. A `write` grant permits that literal in the file writers or `make_directory`.
- The compiler accepts up to 256 grants. It rejects duplicate grants, variable paths, absolute paths, empty components, wildcards, control characters and dot components. Paths are relative to the working directory at execution. Filesystem case folding, hard links, mount points and symbolic links can still refer to other data. Keep the working directory and its contents under trusted control.
- `args` grants argument access. `clock` grants elapsed-time readings. `workers` grants worker slots, shared words and process identification. A checked declaration cannot grant execution of an external program or changing the working directory.
- Imports cannot add permissions. All code in the program shares the entry's grants. Isolate components in separate processes if they should have different privileges.
- A file grant never implies user authorisation. The [invoice example](queries.md) checks the caller's grant on each lookup and keeps private fields out of results.

## Linux x86-64 system call filter

```text
./bin/tachyon run examples/chains.ty --production --isolate
```

The [entry stub](../compiler/isolated.ty) lowers the soft and hard limits for address space to 256 MiB, CPU time to 10 seconds and core size to zero. It preserves a tighter inherited soft limit. It sets no-new-privileges and installs a kernel filter before calling the program. Failure to install a limit or the filter exits with status 1 before user code runs. Other target formats are rejected for this option.

The filter validates the architecture. It allows reading descriptor 0, writing descriptors 1 and 2, private anonymous read/write allocation, unmapping and exit. It denies other calls. The launcher chooses what those three descriptors refer to. Use bounded inputs, collect outputs in a safe sink and limit elapsed time separately. Even restricted code can exhaust output storage, wait for input, emit terminal control sequences or disclose data it received.

See the Linux documentation for [system call filtering](https://docs.kernel.org/userspace-api/seccomp_filter.html) and [resource limits](https://man7.org/linux/man-pages/man2/getrlimit.2.html). Do not use this option alone to host hostile workloads. It provides no protection against bugs in the host kernel, compiler or launcher.

## Release evidence

The [profile tests](../tests-native/profile.ty) compare accepted binaries byte for byte. The [policy tests](../tests-native/security.ty) exercise denied operations, imported requests, conflicting flags, resource limits and supported targets. The [cache tests](../tests-native/cache.ty) check concurrent builds and damaged entries. A checksum detects corruption but does not prove who produced the program. Do not share a writable build cache.

For each release, record the exact revision, platform, negative test results, dependency provenance, remaining access, resource budgets and rollback exercise. Validate on the actual deployment host. A release still needs independent review and operational evidence. The [implementation audit](audit.md) records the current limits.
