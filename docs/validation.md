# Project and file I/O test results

Tested [4cb3775](https://github.com/VibhavTiwari/Tachyon/commit/4cb37759b1bbd2fbdda3ca646451cba8d7d53e9c) against [b52118a](https://github.com/VibhavTiwari/Tachyon/commit/b52118a11dc6a7a6f5a632782680e27f8fe1db53). The alpha remains on hold. The [roadmap](https://github.com/VibhavTiwari/Tachyon/blob/main/docs/Tachyon-Roadmap.xlsx) tracks the evidence for each task.

## Native x86-64 Linux

Run `./bin/tachyon test` from a clean checkout. See the [test inventory](../tests-native/README.md) for the individual checks.

| Check | Result |
| --- | --- |
| Rebuild from the bundled seed | The second and third compilers matched byte for byte. Only the initial seed needs a combined source file. |
| Compiler and linker | 879 cases passed in each of check, development and production modes. |
| Generated programs | Both build modes matched the expected output, diagnostics and exit status for 10,000 programs. |
| Memory use | Live allocations returned to baseline after 100,000 updates, 20,000 lines and 3,000 success and error paths per mode. |
| Incremental builds | Clean and cached builds agreed after edits. The tests covered stale and damaged entries. |
| Local Git hook | A broken commit failed even with a staged or unstaged fix in the working tree. |
| Projects and files | Module visibility, cycle errors, named tests, descriptor lifetimes, split UTF-8 and failed writes passed. The example reported 20,000 paise for two paid orders. |
| Offline package | Installation, rebuild, report comparison and removal passed. A rollback restored the earlier compiler and byte-identical application output. |

The [rehearsal](releasing.md) used a temporary local tag on a snapshot with Git tree `a2e40df95072ff4bdd00bf1787461af5f385faea`, identical to the source tree of 4cb3775. Release sign-off requires fresh evidence tied to the actual release tag.

## Additional comparisons

Across seven targets and two build modes, the 879 cases produced 12,306 comparisons. For 9,856 successful builds, the output bytes matched across clean, cold-cache, warm-cache and two-worker builds. For 2,450 rejected builds, diagnostics and exit codes matched. The 1,336 existing Linux x86-64 development and production outputs also matched the previous compiler byte for byte.

Emulation covered macOS ARM64, Linux ARM64 and RISC-V, Android ARM64, Windows x86-64 and linked iOS ARM64 test objects. All 879 cases passed in both build modes on each simulated target. These checks cannot verify a physical device, its system loader or Apple's signature checks. [File operations](files.md#platforms) have a narrower target list.

## Build and run times

The same [benchmark](../tools/metrics/src/bench.ty) ran 30 samples per workload and mode on a shared x86-64 Linux host. Times include process launch. Each pair gives median and 95th percentile in milliseconds. Peak memory is the largest resident set reported for the new compiler or program.

| Workload | Mode | b52118a (ms) | 4cb3775 (ms) | Peak (MiB) |
| --- | --- | ---: | ---: | ---: |
| Clean build | Development | 23 / 38 | 23 / 35 | 1 |
| One changed function | Development | 152.5 / 269 | 128 / 164 | 2 |
| Sum 10 million integers | Development | 25 / 38 | 18 / 23 | Below resolution |
| Sum a tensor | Development | 22 / 89 | 14 / 76 | 16 |
| Clean build | Production | 26 / 53 | 25 / 36 | 1 |
| One changed function | Production | 142.5 / 218 | 139 / 207 | 2 |
| Sum 10 million integers | Production | 15 / 24 | 15.5 / 39 | Below resolution |
| Sum a tensor | Production | 15 / 37 | 12.5 / 28 | 16 |

The edit reused 513 of 514 functions. Cache overhead still exceeded the cost of a clean build on this sample. Caching remains opt-in. The production integer sum had a higher tail time despite matching machine code. Repeat the measurements on a quiet host before drawing performance conclusions.

## SHA-256 digests

| File | SHA-256 |
| --- | --- |
| Linux x86-64 compiler, stages 2 and 3 | `79a4b7ad8c8d17fc0899956a7f5e76258155ebfb853f6d3866eb3ca251693d3a` |
| macOS ARM64 compiler, emulated stages 2 and 3 | `0b10ced3e029050c77428f9ebec9c8898434757319362f21e2b512a6a5cfcde1` |
| `bootstrap/tachyon-linux-x86_64` | `5d5a27784617d8afe30c4d475eb330e1a49a525bf6ac9fb13c69a60345867733` |
| `bootstrap/tachyon-arm64` | `5ce3a0f2a51a0dae78313a2e858c9251f3c3747d8bc4434a22bb235a06476da1` |

## Remaining checks

1. On an M5 Mac, run `./bin/tachyon setup`, verify the actual push hook, run `./bin/tachyon test` and collect native [benchmarks](compiler.md#measure-performance) and package results.
2. Observe [five first-time users](first-use.md), fix the most common issue and retest it. At least four must finish unaided in 15 minutes.
3. Follow the [release checks](releasing.md) for the same tagged revision on both hosts. Review failures, measurements and rollback evidence before deciding whether to publish an alpha.
