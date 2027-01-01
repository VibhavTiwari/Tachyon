# Platform verification

## Linux user-mode emulation

The optional runner takes a new absolute working directory, a Linux target and the absolute path of a trusted emulator. For example, run `./bin/tachyon run tests-native/targets.ty --production -- "$PWD/build/arm-check" linux-arm64 /usr/bin/qemu-aarch64`. Use `linux-riscv64` with `qemu-riscv64` for RISC-V. With no target or runner the host suite only checks foreign file formats.

On 1 January 2027, QEMU 10.0.13 on x86-64 Linux executed all 14 standalone examples on each of these two architectures in development and production modes. All 56 outputs matched. Four further runs read a number, printed 42, reported division by zero on standard error and exited with status 1. The debugger could not attach in this environment. The runs exercise the guest instructions and system calls through the host kernel. Physical deployment, breakpoints on those systems and target performance remain unverified.

## Local review on 31 December 2026

The [reviewed revision](https://github.com/VibhavTiwari/Tachyon/commit/86f195c2ccedf3e5bc68f4cb311f026b4eb5957f) compiled 14 standalone examples in both modes for each target. All 196 outputs matched the previous revision `1ad3f64` byte for byte. This comparison used the compiler directly, without the command wrapper. The platform checks also rebuild selected fixtures and inspect headers and relocations. The debugging column refers to Tachyon's own commands.

| Target | Build | Execution on the target | Debugging on the target |
| --- | --- | --- | --- |
| Linux x86-64 | 28 matching ELF images | Local tests in both modes | Trace and profile passed. Debug read a local in development and diagnosed an optimised-out value in production. |
| Linux ARM64 | 28 matching ELF images | Cross-built only. The instruction checker also verified a subset. | No ARM64 Linux host |
| macOS ARM64 | 28 matching Mach-O images | No M5 available. The Mac driver reproduced. | No Mac session |
| Linux RISC-V 64 | 28 matching ELF images | No RISC-V host | No RISC-V host |
| Windows x86-64 | 28 matching PE images | No Windows host | No Windows host |
| Android ARM64 | 28 matching ELF images | No Android device | No Android device |
| iOS ARM64 | 28 matching Mach-O objects | No signed, linked application run | No iPhone session |

WebAssembly and bare-metal targets have no compiler backend in this revision. The local run leaves native validation on the other six systems open. Earlier emulator results below concern a different revision.

## Earlier platform checks

The [compiler](compiler.md#platform-support) can generate seven output formats. The P1 test run used an x86-64 Linux machine. The other six targets were tested under CPU emulation. Native testing on those systems remains open.

| Target | Evidence from this run | Still needed |
| --- | --- | --- |
| Linux x86-64 | [Full native suite](p1.md#native-linux-x86-64-results), compiler rebuilds and host kit passed. | Repeat on the release candidate. |
| Apple Silicon macOS | Both build modes passed under emulation. | Run `./bin/tachyon test` on the M5. Check breakpoints, removed locals, allocation counts and signed executables. |
| Linux ARM64 and Windows x86-64 | Both modes passed under emulation. Each emulated compiler rebuilt itself twice and reproduced the cross-built sample. | Verify loading, console I/O, bounds errors and the compiler rebuild on both native hosts. |
| Linux RISC-V and Android ARM64 | Both modes passed under emulation. | Verify alignment, floating point, page size and console I/O on a physical board and Android device. |
| iOS ARM64 object | Both modes passed after applying object relocations under emulation. | Link, sign, install and run on an iPhone. Test Android app installation separately. |

Each emulated target had 1,000 cases in each mode, for 12,000 checks in total. Per mode and target, 773 programs ran and matched expected output, diagnostics and exit status. The other 227 had to fail compilation with an error and no binary. The emulator supplied system calls or imported functions. This leaves native loaders, system permissions, device SDKs and signatures unverified.

## Build and verify a kit

From the repository root, select a fresh directory for each target.

```sh
./bin/tachyon target-kit linux-arm64 build/kit-arm
./bin/tachyon target-kit windows-x86_64 build/kit-win
./bin/tachyon target-kit linux-riscv64 build/kit-rv
./bin/tachyon target-kit android-arm64 build/kit-android
```

Use `linux-x86_64` for a local control. Each kit contains two independently checked builds of the examples, one for each mode. The input `41` should print `true` and `42` on separate lines. A second program uses the same input as an invalid index. It must exit with code 1, no standard output and the expected diagnostic.

Copy each kit to a private, executable directory on its destination. Compare `SHA256SUMS` with the original over a trusted channel before running anything. Keep the executable bits when transferring files. From inside the kit, run the relevant command.

| System | Command |
| --- | --- |
| Linux | `./verify-host` |
| Windows x86-64 | Follow the Windows checks below. |
| Android ARM64 | Run `./verify-host` in a private executable directory under `/data/local/tmp`. |

The [Linux verifier](../tools/verify-linux.ty) reads the operating system, processor, model and page size, compares the complete inventory and tests the examples. The Android kit uses the ARM64 Linux syscall ABI for the verifier and the Android target for both example binaries. A device policy that blocks process creation or execution prevents verification.

The Linux ARM64, Linux x86-64 and Windows kits also include a cross-built compiler and the exact source inputs. Compare the seed with two successive rebuilds, then compare a sample from the last compiler with the original production program. Record the revision, model, OS, page size, printed hashes and exit status. Omit serial numbers, credentials and signing material.

### Windows checks

Use a trusted x86-64 Command Prompt. Compare the manifest and verifier hashes against the originals before starting. The [stream verifier](../tools/windows-stream.ty) uses fixed file lengths and SHA-256. The [independent checker](../tools/verify-windows.ty) can also accept the manifest followed by the target file and one independently computed hexadecimal SHA-256 per line in manifest order.

Run each command separately in a fresh kit. Check the exit code after every process and stop on unexpected results. Use a five-minute limit per process. The Windows target currently requires manual process supervision. The first two commands verify the transferred files. The first reads the files in manifest order, preserving all binary bytes.

```text
copy /b SHA256SUMS+bounds-dev.exe+bounds-production.exe+bounds.ty+compiler.input+error+expected+sample.input+seed.exe+smoke-dev.exe+smoke-production.exe+smoke.ty+stdin+target+verify-files.exe+verify-host.exe kit.bin
.\verify-host.exe <kit.bin
```

The smoke checks must exit with status 0 and empty error files. The bounds checks must exit with status 1 and empty output files. Check the last exit status with `echo %ERRORLEVEL%` immediately after each command.

```text
.\smoke-dev.exe <stdin >smoke1.out 2>smoke1.err
.\smoke-production.exe <stdin >smoke2.out 2>smoke2.err
.\bounds-dev.exe <stdin >bounds1.out 2>bounds1.err
.\bounds-production.exe <stdin >bounds2.out 2>bounds2.err
```

Every command below must succeed. Stop before running any compiler that differs from the previous one. The final check compares both smoke results, both bounds diagnostics, the two compiler rebuilds and the compiled sample with their trusted hashes.

```text
.\seed.exe <compiler.input >stage2.exe
fc /b seed.exe stage2.exe
.\stage2.exe <compiler.input >stage3.exe
fc /b stage2.exe stage3.exe
.\stage3.exe <sample.input >app.exe
fc /b smoke-production.exe app.exe
copy /b target+SHA256SUMS+smoke1.out+smoke2.out+bounds1.err+bounds2.err+stage2.exe+stage3.exe+app.exe results.bin
.\verify-host.exe <results.bin
```

The [host controls](../tools/platform/src/kit.ty) cross-build all five kits and exercise both Windows verifiers against valid and intentionally damaged inputs on the build host. Running the complete checks on Windows and Android remains open.

## Mobile apps

Follow the [phone integration checks](../examples/mobile/README.md) for both build modes. The Android activity runs a packaged executable. The iOS SwiftUI app calls two linked Tachyon objects. Each should display `0, 1, 0` for success, checked integer overflow and another success. Host-side checks cover the test calculations, output formats and reproducibility. No signed phone launch has been verified.

## Compare compiler timings

Run `./bin/tachyon compare-builds --fixtures build/comparison` in a fresh location to create [Rattle](https://github.com/anthropics/rattle/blob/main/rattle/README.md) Rust-dialect and Tachyon examples with 8 and 512 helpers. A one-line edit changes an addition from 1 to 2. All four Tachyon control runs passed. This step produces no comparative timing.

On Linux x86-64, use `./bin/tachyon compare-builds --run /absolute/path/to/driver build/paired` with a trusted, installed compiler and an independently reviewed adapter.

- `driver describe` must print separate lines for `rattle=REVISION`, `proofs=enabled` and `checks=DESCRIPTION`. Review the actual [language rules](https://github.com/anthropics/rattle/blob/main/rattle/docs/GUIDE.md), proof obligations and arithmetic settings before accepting a comparison.
- `driver build SOURCE.rt OUTPUT PRIVATE_DIR` must produce an executable. Use only the supplied private directory for the build cache. Each pair starts with a new home directory and reuses it for the edit.
- Inspect the recorded versions, 30 paired trials per workload, raw times and memory samples. Compiler order alternates. Matching output checks the arithmetic result. It cannot establish equivalent proof obligations.

A suitable Rattle build with matched checks was unavailable for this run. No relative speed claim follows from the Tachyon controls.

## Compare one checked integer loop with Rust

Run from a trusted checkout on Linux x86-64 or Apple Silicon. The [comparison tool](../tools/compare-rust.ty) uses a Rust compiler that you select. The first command runs only the Tachyon control. The second takes an absolute compiler path and a fresh name for the output directory.

```text
./bin/tachyon run tools/compare-rust.ty --production -- --control control
./bin/tachyon run tools/compare-rust.ty --production -- /absolute/path/to/rustc trial
./bin/tachyon run tools/compare-rust.ty --production -- /absolute/path/to/rustc counted --runtime-count
```

The second command prints the Rust version, warms both compilers once and runs 30 alternating pairs. It writes the two programs, executables and raw data under `build/comparison-trial`. The directory must be new. It runs both binaries with the same input, checks the answer after ten million multiply, add and remainder steps and rejects failed runs. Rust uses optimisation level 3 and overflow checks. Tachyon uses production mode.

The third command gives both programs an extra input at launch. The byte `A` selects ten million iterations. This keeps the loop count unknown during compilation. Vulcan can still combine these updates at runtime. This comparison measures the final result including process startup. To measure processing every intermediate value, use the [replay control](../tools/replay.ty), which verifies both the final value and a running checksum. You can run the same control without Rust by passing `--control counted --runtime-count` in a fresh directory.

Each row records build CPU time and execution CPU time separately, in microseconds. Build time includes each tool's launcher and linker. Execution includes process startup and validation. This is a small integer workload with two input seeds. The previous 3.24× result in the [audit](audit.md) compared two Tachyon revisions compiling generic records. It says nothing about Rust or the speed of programs compiled by either language.
