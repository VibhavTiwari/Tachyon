# Programme 6. Security

Security applies to each of the 40 areas in the [capability review](l2.md). A passing compiler check covers a specific rule. Production approval also requires evidence for the platform, deployment and data being protected.

## Verify package identity

A reviewed [publisher policy](development.md#pin-the-publisher) requires a matching signature for every package and pins the key in the lock. This check authenticates the selected bytes against the pinned key. It cannot decide whether an author should be trusted. An unsigned project with no publisher policy keeps its earlier local-registry behaviour. Protect the configuration, build tools and filesystem. A party that controls them can change which keys are trusted. A signed dependency still needs appropriate permissions. For a distribution archive, use [package signing](syntax.md#verify-a-local-release) and a separately reviewed allowed-signers file. Verification checks the archive and compiler manifest before unpacking. An unsigned archive only has a checksum. Production key management, independent approval and revocation remain open.

## Choose a boundary

| Mechanism | What it enforces | Limit |
| --- | --- | --- |
| `permissions scoped {}` | Imports have no host grants unless the entry file names their module and operations. | Code shares a process and can call public functions. |
| `permissions {}` | The checked program uses no file, process, argument, clock or worker operations. Computation, standard streams and the checked workspace remain available. | An author can edit the source. |
| `--require-permissions` | Enforce the same rule on a file without a declaration. A declared block may grant selected operations. | A declaration is an assertion by the program author. Review the grants first. |
| `--permissions` | Print categories of host operations in the checked code. No application binary is produced. | This reports use, including checked unreachable bodies. It does not inspect an external executable. |
| `--stdio-only` | Reject all extra grants and host operations, including those in imported code. | This is a source check. |
| `--isolate` | Apply the standard-stream rules and emit a Linux x86-64 entry stub that restricts system calls and resources. | This does not isolate the compiler, build tools or input and output providers. |

`tachyon new` starts projects with `permissions scoped {}`. Older files with no declaration keep their original access unless a restrictive option is used. Use one profile at a time. Restricted command-line profiles require a fresh build. The launcher rejects their use with cached compilation.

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
- The compiler accepts up to 256 grants across all modules. It rejects duplicate grants, variable paths, absolute paths, empty components, wildcards, control characters and dot components. Paths are relative to the working directory at execution. Filesystem case folding, hard links, mount points and symbolic links can still refer to other data. Keep the working directory and its contents under trusted control.
- `args` grants argument access. `clock` grants elapsed-time readings. `workers` grants worker slots, shared words and process identification. A checked declaration cannot grant execution of an external program or changing the working directory.
- `accelerator` grants the calling module access to [Metal matrix products](accelerators.md#metal-matrix-products). This operation requires an explicit grant even in legacy source. Standard-stream-only builds reject it. The compiler selects fixed system imports. Application code cannot specify a library or selector through this operation.
- Only the entry file can grant permissions. The older spelling `permissions { ... }` shares every grant with every imported module.
- A file grant never implies user authorisation. The [invoice example](queries.md) checks the caller's grant on each lookup and keeps private fields out of results.

## Restrict each module separately

Suppose `src/reader.ty` contains a function that checks for an input file.

```tachyon
module reader
pub fn available() { path_kind("orders.csv") == 1 }
```

In `src/main.ty`, give only that module the right to check the file. Allow only the entry file to inspect command-line arguments.

```tachyon
module main
from reader import available as ready

permissions scoped {
    args
    module reader { read "orders.csv" }
}

fn main() {
    match arg(0) {
        Ok(_) => ready()
        Err(_) => false
    }
}
```

Run `./bin/tachyon --permissions PROJECT` to see the operations in checked code, including unused functions. A scoped project reports the total followed by each visited module.

```text
Checked host operations read args
Module main args
Module reader read
```

- A grant applies at the file containing the built-in call. Calling `ready()` can check the file. Calling `path_kind("orders.csv")` in `main` directly fails. An unlisted import has no host grants, even if reached through another module.
- Use the imported file's module name, including for indirect dependencies. Local aliases do not change the name. The compiler rejects duplicate source names across project and package files, unknown or unreachable modules, duplicate module blocks and nested module grants.
- Compile tests independently. Host calls in a test body are checked under the defining module's grants when the test build includes that body.
- These checks do not isolate data. Modules can share a workspace, pass open files or call an authorised helper. A module with read permission can read a handle given to it. Review privileged APIs and data flow. Use separate processes and operating-system controls for mutually untrusted code.

## Linux x86-64 system call filter

```text
./bin/tachyon run examples/chains.ty --production --isolate
```

The [entry stub](../compiler/isolated.ty) lowers the soft and hard limits for address space to 256 MiB, CPU time to 10 seconds and core size to zero. It preserves a tighter inherited soft limit. It sets no-new-privileges and installs a kernel filter before calling the program. Failure to install a limit or the filter exits with status 1 before user code runs. Other target formats are rejected for this option.

The filter validates the architecture. It allows reading descriptor 0, writing descriptors 1 and 2, private anonymous read/write allocation, unmapping and exit. It denies other calls. The launcher chooses what those three descriptors refer to. An isolated binary sets a 15-second elapsed-time alarm before installing the filter. It restores the default action for `SIGALRM`, unblocks that signal and keeps a shorter inherited real-time alarm. Expiry normally terminates the process by signal, including while waiting for a pipe. Scheduling, a stopped process or an uninterruptible kernel operation can delay termination.

The generated runtime allows 8 MiB of combined standard output and errors, including prompts, diagnostics, `send` and `warn`. A request larger than the remaining budget exits with status 1 without writing that request. Previous writes stay visible. A partial write consumes only the bytes written. This budget is enforced by the runtime. The kernel filter cannot count cumulative bytes.

Keep a supervisor, a safe output destination and independent per-user limits. Restricted programs can still print terminal control sequences or disclose their input. Parallel runs have separate budgets.

See the Linux documentation for [system call filtering](https://docs.kernel.org/userspace-api/seccomp_filter.html) and [resource limits](https://man7.org/linux/man-pages/man2/getrlimit.2.html). Do not use this option alone to host hostile workloads. It provides no protection against bugs in the host kernel, compiler or launcher.

## Release evidence

The [profile tests](../tests-native/profile.ty) compare accepted binaries byte for byte. The [policy tests](../tests-native/security.ty) exercise denied operations, imported requests, conflicting flags, resource limits and supported targets. The [output tests](../tests-native/budgets.ty) check the shared byte limit and an unrestricted control. The [cache tests](../tests-native/cache.ty) check concurrent builds and damaged entries. A checksum detects corruption but does not prove who produced the program. Do not share a writable build cache.

For each release, record the exact revision, platform, negative test results, dependency provenance, remaining access, resource budgets and rollback exercise. Validate on the actual deployment host. A release still needs independent review and operational evidence. The [implementation audit](audit.md) records the current limits.
