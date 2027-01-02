# Bootstrapping Tachyon

The compiler is written in Tachyon. A fresh checkout starts with a small native compiler, called the seed. Each supported host has an executable and a file containing its SHA-256 digest. Use a repository revision you trust. The digest can detect a damaged file. It cannot establish who published it.

| Host | Seed |
| --- | --- |
| Apple Silicon macOS | `tachyon-arm64` |
| x86-64 Linux | `tachyon-linux-x86_64` |

## First build

From a trusted checkout, run `./bootstrap/native-macos-arm64 --verify` on Apple Silicon or `./bootstrap/native-linux-x86_64 --verify` on x86-64 Linux. The driver also compiles [the command line](../tools/launcher.ty) from source. Both installed binaries are local build outputs.

## Rebuild

```sh
./bin/tachyon bootstrap --verify
```

1. The driver copies the host seed to a fresh directory and checks its digest. On macOS it also verifies the ad hoc signature of the seed and each compiler build.
2. The pinned seeds accept one source file. Only for this first step, the driver combines `compiler/*.ty` in bytewise filename order under `LC_ALL=C`. The first input byte selects the native production target.
3. The seed builds stage one. Both seeds receive [compat.ty](compat.ty) for this step alone. Stage one uses portable hashing and cannot start parallel builds. Later stages use the real argument reader for worker selection.
4. Stage one builds stage two from individual compiler modules in a shared namespace. The [driver](driver.ty) sends a separate frame for each file. Each file has its own lexer boundaries and source locations. With `--verify`, stage two builds stage three from the same frames. The driver compares stages two and three byte for byte, including signatures, and logs their hashes before installing stage two in `build/tachyon`.

The launcher rebuilds when a compiler source, seed, driver or launcher source is newer than the cached compiler. After deleting a module or switching to an older checkout, run `./bin/tachyon bootstrap --verify` explicitly. The bundled seeds stay pinned across source changes.

## Native driver

[driver.ty](driver.ty) is a separate Tachyon program. The repository includes a compiled copy for each supported host because the older seeds lack the file and process operations that it needs. Check the pinned SHA-256 from a trusted revision before running a driver directly. The general launcher checks this automatically and verifies the Apple code signature on macOS.

From the repository root on Linux, run the following commands. On Apple Silicon use `native-macos-arm64` in place of `native-linux-x86_64`.

```text
./bootstrap/native-linux-x86_64 --verify
./bootstrap/native-linux-x86_64 check examples/chains.ty
./bootstrap/native-linux-x86_64 check examples/report --permissions
./bootstrap/native-linux-x86_64 test experimental/queries --stdio-only --dev
./bootstrap/native-linux-x86_64 run examples/chains.ty --dev
./bootstrap/native-linux-x86_64 test examples/report --production
./bootstrap/native-linux-x86_64 build examples/chains.ty --production
```

To select a [security profile](../docs/security.md), put `--stdio-only` or `--require-permissions` before the mode. Use `--permissions` with `check` to inspect host operations. The Linux x86-64 driver also accepts `--isolate` for builds, runs and tests.

The last command creates `build/app` and refuses to replace an existing file. Put program arguments immediately after the mode. The default is production. Rebuild explicitly with `--verify` after a compiler change. The direct commands accept a source file or a project with a single `entry` declaration and no external dependencies. They reject lockfiles and dependency lists. The driver uses native system utilities for listing files, permissions, comparison, hashing, installation and cleanup. It does not invoke a command interpreter.

`bin/tachyon` still provides automatic rebuilds, cross-compilation, incremental builds, package resolution, the complete test suite and other tools. To reproduce a driver from this revision, run the following command for each target, changing the target and output name as needed. [The bootstrap tests](../tests-native/bootstrap.ty) compare both images byte for byte.

```text
./bin/tachyon bootstrap/driver.ty --production --target linux-x86_64 -o build/rebuilt-driver
```

## Seed provenance

The [first self-hosted revision](https://github.com/VibhavTiwari/Tachyon/commit/3758b545a6faa00e9ae8d8f05639dc7e893dbee1) contains the source for the macOS seed. It was built under ARM64 emulation with modelled Darwin system calls.

The first Linux seed was cross-compiled by the rebuilt Mac compiler under ARM64 emulation. The Linux compiler reproduced itself on x86-64 Linux and reproduced the Mac compiler byte for byte. To check a Linux seed at the revision that introduced it, run these commands on either supported host.

```sh
./bin/tachyon bootstrap --verify
export LC_ALL=C
(printf y; cat compiler/*.ty) | build/tachyon >build/linux-seed
cmp bootstrap/tachyon-linux-x86_64 build/linux-seed
```

## Compiler protocol

Use `bin/tachyon` for everyday builds. For a direct build, send the selector followed by source bytes to the compiler's standard input. Use uppercase for statistics or `c` alone before the source to check without generating a file. The compiler writes output bytes to standard output and diagnostics to standard error. The launcher handles filenames and atomic replacement.

| Target | Development | Production |
| --- | --- | --- |
| macos-arm64 | `d` | `p` |
| linux-arm64 | `l` | `m` |
| linux-x86_64 | `x` | `y` |
| linux-riscv64 | `r` | `s` |
| android-arm64 | `a` | `b` |
| windows-x86_64 | `g` | `h` |
| ios-arm64-object | `i` | `j` |

The [incremental driver](../tools/incremental.ty) uses a separate binary protocol for worker requests and cached code. Those files contain native instructions. Treat them as trusted build products and keep the cache private.
