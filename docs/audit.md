# Implementation audit

## 31 December 2026

The release remains pre-alpha. All 40 [roadmap areas](Tachyon-Roadmap.xlsx) have work in progress. None has passed its entire acceptance criterion. The results here are local Linux x86-64 checks. A cross-built image alone does not establish that a target works.

### Latest checks

- [The native driver](../bootstrap/README.md) reproduced the Linux compiler in successive stages. Rebuilding both checked-in driver images reproduced their exact bytes. A damaged seed failed without replacing the installed compiler. The macOS driver still needs a physical Apple Silicon run.
- [The ownership probes](../tests-native/owners.ty) counted 17 allocations for 131,072 successive integer appends in both modes. An earlier copy and a slice retained their values. The live count returned to baseline on exit.
- The [worker tests](actors.md) cover cancellation, supervision, replay and a writer killed during a journal update. Recovery reads the last complete record. Power failure and multi-machine failover remain open.
- The [proof search](proofs.md) solved 30 development goals and replayed every derivation. Separate checks read two Linux ARM64 executables. This leaves general source-to-binary correctness open.
- The [buffer adapter](development.md#variable-length-buffers) passed 90 local cases. Two independent C client requests and 200 Python client requests checked a Linux production binary. No external client is required to build or test the adapter. Rust interoperability remains untested.
- The [standard-stream profile](development.md#restrict-host-calls-at-compile-time) rejected direct and imported host operations. Its allowed programs matched the ordinary executables. It provides no runtime containment.
- The [numeric tests](numerics.md) compare CPU gradients, training checkpoints and packed operations. The [JSON parser](json.md) rejects malformed text, ambiguous duplicate keys and over-budget inputs. Real accelerator and application benchmarks remain open.

### Host dependencies

Nine Shell entry points were removed. The checkout retains 58 scripts with Shell interpreters, eight Perl programs, six Perl modules and a Windows batch file. The native driver can bootstrap the compiler and build dependency-free projects independently. The full launcher, test gate, package manager, deployment checks, reliability service and Windows host verification still need host tooling. The counts exclude shell fragments embedded in fixtures and documentation.

### Earlier measurements

| Change | Evidence on Linux x86-64 | Limits |
| --- | --- | --- |
| [Host operations](files.md#host-processes) | Direct executable launch, exit and CPU accounting, private workers, shared integer storage and checked slot reuse. A duplicate start, invalid slot, oversized argument or failed launch cannot yield a passing measurement. | Workers inherit permissions. Shared ranges need coordination. Hung workers can block shutdown. Other platforms still need hardware tests. |
| [Ownership](ownership.md) | Last uses can transfer inputs to calls and aggregates. The instrumented compiler recorded zero extra allocations or retains in 10,000 list replacements. A shared value forced one copy. The compiler respects nested borrow boundaries and user-defined callables named like ownership operations. | Shared values still use deterministic counts. No collector scans the heap. This analysis does not establish a general lifetime proof across functions. |
| [Scheduling](actors.md) | A four-worker batch finished 16,777,216 turns in 0.401 s against 1.207 s with one worker, medians of seven pairs. A killed worker's replacement reproduced the expected total. | Independent batches only. Work stealing, cross-worker subscriptions, deadlines and general supervision remain open. |
| [Scale check](actors.md#one-billion-live-compact-counters) | One billion two-byte counters each held a pending message before dispatch. One thread checked all final states. The ordinary pool passed one million actors. | The compact state and inbox are one byte each. A billion ordinary actors with one inbox slot would need 120,000,000,072 bytes of workspace. |
| [Compiler proofs](proofs.md) | A Tachyon checker verified selected Vulcan rules for addition, subtraction and six comparisons over signed 64-bit pairs. It rejected altered guards and results. | Assumes the source reader, checker, runtime and generated code work as specified. This does not prove the complete compiler. |
| [Tools](../tools/suite.ty) | Tachyon coordinates the test suite, checks the minute checkpoint and validates release evidence. The ownership test program is now a standalone Tachyon source. | This earlier run used Shell for bootstrapping, native launch and package operations. Perl still powers the process pool, recovery, service and reliability adapters. The Windows kit retains its batch launcher. |

The local [Rust comparison](platforms.md#compare-one-checked-integer-loop-with-rust) passed its Tachyon controls. Rust was unavailable. The earlier 22.14 ms to 6.83 ms improvement below applies to a single compiler workload across two Tachyon revisions.

### Build timings

For 21 alternating pairs, a production program starting with an empty integer list, appending 1 through 16,000 and printing its sum took a median of 450.05 ms on revision `2a0072d` and 0.61 ms on this build. Both returned 128,008,000. Timings include process launch and exclude two warm-up pairs. This measures the removal of repeated list copying on one workload.

The production 512-helper clean build took 12 ms at the median. A one-function incremental edit took 62 ms. On a separate 1,026-function project one compiler worker took 72.5 ms and four took 107 ms. Each sample set contains 30 launches on shared Linux x86-64, timed with zsh. Worker setup still costs more than it saves on these compilation workloads. Keep parallel compilation opt-in. These measurements are independent of the actor timings above.

## 30 December 2026

**Release judgement: pre-alpha.** The compiler can build itself and the five engineering programmes have working implementations of their first features. Full language safety, process isolation, arbitrary hot loading, verified compilation and production readiness remain open.

### Scope and method

The review covered the tracked source and script inventory, bootstrap and package contents, compiler changes, runtime ownership, actor queues, proof acceptance, examples, documentation, numerical controls and platform tests. It included targeted source review, negative cases, differential execution, fault injection, release-gate checks and timings against [the previous revision](https://github.com/VibhavTiwari/Tachyon/commit/5e2d948fcc6ad2f0be8641cb3bc1939398642ac8). It was a repository-wide engineering review. It cannot certify every line or substitute for independent review and physical-device testing.

The [roadmap](Tachyon-Roadmap.xlsx) tracks the original backlog separately from ranks 1–40. The additional speech recognition sheet lists numerical and training work and requires equal accuracy in the end-to-end speed comparison. Those targets remain unverified.

### Findings and changes

| Area | Evidence in this revision | Remaining risk or work |
| --- | --- | --- |
| Language and types, 1–3 | [Core rules](language.md), [inference cases](../tests-native/inference_p4.cases). A named type parameter can coexist with independently inferred inputs. Earlier arguments can type empty literals. Branches can fix a recursive result. | Inference proceeds in source order. Some recursive results need annotations. Unconstrained recursion can default to Int. No general trait, refinement or dependent type system. |
| Memory safety, 2 | [Ownership](ownership.md). The compiler transfers local owners at proven last uses and ends used views between statements. The instrumented build observed zero retains through the 1,000-call transfer test. Negative cases cover stale views, loop exits and alias conflicts. | Shared buffers still have deterministic owner counts and copy-on-write. A long-lived alias can force a copy. Loans are conservative across branches and loops. The raw workspace interface allows manual offsets within its allocation. This is a different ownership model from Rust. |
| Vulcan and builds, 4–5 | Checked 64-bit folding uses the constant evaluator's range rules. Small scalar paths inline without duplicating effects. Structural types and generic instances use indexed lookup with full equality checks. Cache tests now change an inlined body and compare incremental and clean output. | Larger loops, vectorization, register allocation, profile-guided changes, persistent compilation and incremental proof checking need separate work. More workers and incremental builds can cost more on small edits. |
| Core facilities, 6–8 | Examples cover records, enums, closures, collections, error propagation, file I/O and text. The syntax guide is an input to the test suite. | General first-class closures, complete Unicode facilities, secure networking, database libraries, generators and hygienic macros remain incomplete. |
| Actors and scheduling, 9–12 | [Actors](actors.md). A full subscriber inbox previously allowed one sender to starve another. Blocked senders now queue in order, retain admission rights across retries and relinquish them on cancellation. Stress checks cover stale handles, a million actors and a million senders targeting one subscriber. | Cooperative turns on one thread. State and messages are integers. Retrying a transition is distinct from restarting an isolated process. A fatal trap can still end the entire native process. Work stealing, preemption and general typed protocols remain open. |
| Recovery, 13–16 | [Worker recovery](tasks.md), [live replacement](live.md) and [distributed processing](distributed.md). The native scheduler migrates between prelinked handlers and can roll back without undoing committed updates. A separate process experiment can replace a compiled worker. | The native scheduler cannot load arbitrary new code. The live experiment covers a specific counter protocol. General schema migration, durable execution, network partitions and replay still require work. Three independent hosts were not tested. |
| Mathematics and verification, 17–25 | [Proof rules](proofs.md). A native checker replays implication, equality, arithmetic and induction steps. A separate verifier checks slice certificates at the domain vertices. Publication now requires successful timer supervision and independent replay. | Small logic and restricted slice contracts. The parser, checker, arithmetic implementation, launcher and toolchain remain trusted. There is no general proof of compiled code, concurrent scheduling or distributed recovery. |
| Toolchain and portability, 26–33 | The editor protocol, fixtures, release record validation, developer tools and much of the data pipeline now compile from Tachyon. The debugger probe was updated and tested after declaration lowering changed. The Windows kit includes a cross-compiled manifest checker. | The Windows command launcher still needs real Windows testing. Mobile builds need native SDK checks. The initial compiler seeds and OS launchers remain trusted inputs. Signed release evidence and external adoption tests are outstanding. |
| Numerical and application work, 34–40 | [Numerical controls](accelerators.md) exercise CPU matrix operations, Float64 training, mixed precision and 960 checked updates. [Data](data.md) and [training](training.md) exercise streaming, checkpoint replay and rollback. | The former experimental JavaScript and WGSL adapter was removed. No GPU execution is available. Device checks fail closed and CPU fallback requires opt-in. INT4 kernels, hardware tuning, reverse-mode differentiation, general distributed training and application frameworks remain open. |

### Test evidence

- Linux x86-64 produced identical compiler binaries in stages two and three. The main suite exercised 1,107 source cases in each of check, development and production modes. Both modes passed 10,000 independently evaluated generated programs and 56 boundary cases.
- A separate integer comparison checked 3,250 executions. The inputs included both Int limits, values around 32-bit and multiplication boundaries and random signed inputs. The reference used exact integer arithmetic and compared the result or the specific trap.
- In emulation, all 1,107 cases matched in both modes on macOS ARM64, Linux ARM64, Linux RISC-V, Windows x86-64, Android ARM64 and the iOS ARM64 object path. Rejections were checked at compilation. The emulated Apple Silicon seed produced identical second and third compilers matching the cross-built image. The emulator supplies host operations. It does not validate the Apple loader, native signatures, drivers or mobile application lifecycle.
- Each actor with one inbox slot occupied 120 bytes of scheduler workspace. One million actors used 120,000,072 bytes, excluding the rest of the process. A second run delivered one million values to one subscriber. The sum was 500,000,500,000. Both modes also passed two million forwarding turns.
- The large data checks covered 12,582,912 columnar rows and 10,598,400,000 bytes of JSON input. The JSON run exceeded the host's physical RAM and kept the consumer under an 8 MiB virtual memory limit. It used three lookup keys.
- The short reliability runs checked interruption, report replacement, minute checkpoints and a simulated Mac login job. A continuous M5 run, real launchd checks, GPU tests, independent SSH machines and signed release testing remain outstanding.

### Performance sample

Linux x86-64, shared host. Each pair used the same input and target, four warm-up pairs and 30 measured pairs with alternating order. Compiler measurements start at the compiler executable, excluding the shell launcher and disk cache. Runtime measurements include process launch. The table reports medians in milliseconds. These samples do not establish a general speed advantage.

| Production workload | Previous | This revision |
| --- | ---: | ---: |
| Compile 1,000 distinct generic record specializations | 22.14 | 6.83 |
| Compile the previous compiler source | 80.17 | 76.41 |
| Compile a chain of 512 small functions | 5.27 | 5.58 |
| Sum `price(i)` for 10 million iterations, where `price(x) = x * 3 + 1` | 38.33 | 29.86 |
| Tail-recursive sum of 10 million integers | 13.66 | 14.52 |

The recursive-sum binaries were byte-identical. The timing difference illustrates host noise. The 512-function result needs a controlled rerun. In separate launcher measurements, the production clean build took 19 ms and a one-function incremental edit took 109 ms. Four workers took 188.5 ms for 1,026 functions against 163.5 ms with one. Keep incremental and parallel modes opt-in while measuring their fixed costs. No matched Rust, Erlang, Elixir, Rattle or Lean comparison was completed.

### Source inventory

Tachyon source uses `.ty`. The former `.spec` file was a plain table of numerical test inputs. It is now [dev-edges.txt](../tools/dev-edges.txt). No Ruby implementation was found. The checkout no longer contains JavaScript, WGSL, Awk or PowerShell source. No language statistics are suppressed.

Perl remains in the process pool, live counter, loopback service, reliability runner and Mac job management. Those paths use facilities such as process supervision, timed sockets, file locks and durable writes. Shell scripts still launch tools and assemble packages. The mobile harness contains Java and Swift. The Windows kit uses a command file. The compiler and ordinary generated applications have no tracing collector or collector thread. The repository as a whole still relies on host infrastructure.

## Repeat locally

Run the first command on Linux x86-64 or Apple Silicon. The large and physical data checks below are Linux-only. The physical check generates a stream larger than available memory. All commands terminate.

```sh
./bin/tachyon test
./tests-native/backend --stress
./experimental/data/test --large
./experimental/data/test --physical
./experimental/distributed/test --large
./bin/tachyon run experimental/actors --production -- million
./bin/tachyon run experimental/actors --production -- fanin
./bin/tachyon run experimental/actors --production -- stream
./bin/tachyon run experimental/actors --production -- serial
./bin/tachyon run experimental/actors --production -- parallel
./tools/bench
./tools/bench-workers
```
