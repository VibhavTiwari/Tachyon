# Implementation audit

## 31 December 2026. Review of the 40 roadmap areas

The [current assessment](l2.md) lists the evidence and remaining gaps for all 40 areas following `da8ab68`. Compiler, launcher, worker coordination, developer commands, test harnesses and release tooling now have Tachyon implementations. The two mobile probes still have platform entry points written in Java and Swift. The [roadmap](Tachyon-Roadmap.xlsx) keeps all security reviews pending.

## Earlier reviews

The remaining sections describe earlier revisions. Script counts, performance numbers and maturity levels below apply only to their named revisions.

## 31 December 2026. Ownership, compiler checks and module permissions

**Tachyon remains pre-alpha.** This review follows revision `57b184f`. The [roadmap](Tachyon-Roadmap.xlsx) records 38 areas at L1 and two at L0. All 40 security decisions are pending. Of the 16 security controls, 13 have partial coverage and three are planned. The three are command injection, cross-site scripting and secret disclosure. A passing local regression test cannot establish production readiness.

### What changed

| Area | Local evidence | Remaining boundary |
| --- | --- | --- |
| [Ownership](ownership.md) | The checker now treats `if` and `match` arms separately. It keeps track of writes on paths that can reach the next read. The [branch generator](../tests-native/loans.ty) checks 864 combinations. Instrumented runs exercise 10,000 mixed exits per mode and verify that live allocations return to baseline. | Borrows cannot escape a function. A view created before a loop still needs conservative checks. General analysis of lifetimes across functions, task cancellation and external buffers remains open. |
| [Compiler correctness](proofs.md#replay-a-checked-image) | The normal gate checks 32 straight-line and 96 conditional images. Both checker builds also accepted all 1,728 conditional images in the extended sweep. The [receipt checks](../tests-native/receipts.ty) reject changed source bytes, damaged receipts, an altered image outside the decoded function and the wrong arithmetic operation. | The independent decoders cover two Linux targets and a small grammar. A clean rebuild can reproduce the compiler's own mistake. No general proof covers loops, memory accesses, arbitrary runtime code or the toolchain used to check it. |
| [Permissions](security.md#restrict-each-module-separately) | New projects use `permissions scoped {}`. Imported modules start without host grants. The compiler checks the file containing the operation, including aliased and generic calls. Changing a grant invalidates the previous build. | Old declarations can still share grants. Privileged helpers can act for a caller and modules can exchange data. File naming rules cannot contain filesystem aliases. |
| [Resource limits](security.md#linux-x86-64-system-call-filter) | Both isolated Linux x86-64 builds stopped waiting for input after about 15 seconds. A 750 ms inherited timer expired first. Blocked and ignored alarm signals were reset. The shared 8 MiB output allowance covers text, prompts, errors and binary writes. An ordinary control exceeded the cap successfully. | The elapsed-time limit depends on signal delivery. Output accounting relies on generated runtime code. Multiple processes need a supervisor and a combined budget. |

Comparisons with `57b184f` found byte-identical output for 14 ordinary examples in both modes across four targets, plus 1,728 conditional images. These checks establish unchanged output for those inputs only. The memory and permission checks add compiler work. The isolated runtime also installs its policy and counts output bytes. No performance comparison with Rust was made.

### Compile time and local test scope

Two small workloads contain 512 chained calls or 512 sequential conditions. The inputs use `tools/workloads.ty` with 512 helpers and a change of one, or an integer read followed by `if x < i { x = x+1 } else { x = x-2 }` for each literal i from 0 through 511. Both versions compiled identical source to the same bytes. On this shared Linux x86-64 host, the initial runs with piped input were variable. In one 60-pair run all four medians increased by roughly 8–20%. That result warrants a repeat on dedicated hardware.

A second setup read files directly, discarded binary output and measured child CPU time, including startup. Each pair ran on the same core. The order alternated in blocks of two. These are the medians of 100 builds per version after four warmups, rounded to two decimals.

| Workload | Mode | At 57b184f, ms | Current, ms |
| --- | --- | ---: | ---: |
| Chained calls | Development | 6.48 | 6.45 |
| Chained calls | Production | 6.92 | 6.90 |
| Conditions | Development | 9.27 | 9.06 |
| Conditions | Production | 8.74 | 9.16 |

The standard gate passed 1,211 cases per mode and 10,000 generated programs. A one-minute run returned all 122,981 replies with seven injected faults. Separate stress tests checked a 10,598,400,000-byte stream under an 8 MiB address-space limit and a 12,582,912-row shard retry. Cross-built programs still require tests on actual destination machines.

### What keeps the 40 areas below L5?

Each row groups related area numbers from **Maturity**. These examples describe work needed before a production review. The original acceptance test for every individual area still applies.

| Areas | Engineering that remains | Evidence needed in production |
| --- | --- | --- |
| 1–3, 6–7. Language and ownership | Specify evaluation and errors, finish lifetime and recursive type checks, and cover closures, generators and macros. | Migrate real programs without silent changes in bindings, behaviour or cleanup. Verify failure paths during upgrades. |
| 4–5, 21. Compiler and builds | Check every enabled rewrite, memory operation and failure path. Track dependencies across edits. | Replay validation for released binaries and block missing coverage. Measure clean builds, edits and runtime on representative projects. |
| 8, 26–32. Libraries, tools and platforms | Finish sockets, secure connections, the debugger, package provenance, interoperation and remaining host tools. | Run on physical target machines, recover from faulty upgrades and reproduce signed releases with independently reviewed tools. |
| 9–16, 22–23. Fault tolerance | Finish scheduling, cancellation, remote delivery, upgrades, recovery and protocol verification. | Exercise machine loss, power loss, network partitions and rollback under real traffic. Account for every acknowledged operation. |
| 17–20, 24–25. Proofs | Extend dependent types, proof search, contracts and mathematics. Connect real model suggestions to independent replay. | Rebuild downstream proof libraries and measure success on a frozen set of unseen problems. Reject unsupported claims. |
| 33. Security | Close all 16 controls. Isolate hostile code, validate package provenance and reduce access in deployed services. | Independently verify every control. Exercise incident response, revocation and recovery on signed releases. |
| 34–40. Computing and applications | Implement accelerator execution and actual application libraries. Extend training, data processing and device support. | Run real models, devices, datasets and applications with measured resource budgets and recovery after device loss. |

L2 requires the documented feature in both compiler modes. L3 adds boundary, stress and failure tests on supported configurations. L4 requires independent reproduction. L5 also requires monitored deployment, security approval and recovery evidence. Each step needs a dated report identifying the exact revision, configuration, reviewer, tests, limitations and results.

The first useful end-to-end exercise is a small service that accepts requests, commits them and survives worker restarts. Track live allocations, rejected operations, tail latency and acknowledged requests across an upgrade and rollback. That exercise can establish evidence for the features it uses. It cannot qualify unrelated areas such as accelerator execution.

## Earlier security and production readiness review on 31 December 2026

**Pre-alpha. No area has reached L5.** The [roadmap](Tachyon-Roadmap.xlsx) records 38 areas at L1 and two at L0. Model-assisted proofs and accelerator execution lack their defining implementation. For each of the 40 areas, the Maturity sheet keeps the original acceptance test and sets out the evidence needed for promotion. Programme 6 covers security across all areas. A local test or a successful build alone cannot establish production readiness.

### Changes since d042101

| Area | What the checks establish | What remains open |
| --- | --- | --- |
| [Security](security.md) | Entry declarations restrict checked host operations, including imports. New projects start with no grants. Both drivers can inspect host use. On Linux x86-64, an isolated program accepted input with one extra kernel filter and limits of 256 MiB address space, 10 seconds of CPU and no core files. | Older programs keep their access by default. File grants check literal paths. They cannot contain filesystem aliases. Isolation still needs external limits on wall time and output and an independent review. |
| [Language](language.md) and [ownership](ownership.md) | Ordinary, generic and chained calls can check argument labels in order. Ambiguous subtraction across lines gets a diagnostic. Some recursive functions infer their return from the base case. Simple arithmetic may follow a read-only argument without invalidating its owner. | These tests cover particular syntax and borrow rules. General lifetime verification, recursive inference, user comprehension studies and a full debugger remain open. Shared values still use deterministic counts. |
| [Verification](proofs.md) | Two checker builds read 32 Linux images across eight operations, two CPU architectures and two modes. Checks rejected incorrect operations and damaged inputs. The arithmetic library includes seven natural-number proofs. | The checker covers specific instruction sequences. Other optimisations, memory operations, calling conventions and most of the runtime lack a complete proof. |
| [Actors](actors.md) | A separate local process recovered a single-writer journal after a lost acknowledgement. Tests reject stale or divergent histories. Recorded runs replay decisions. One million ordinary actors passed. A different test checked one billion two-byte counters and their final sum of 63,999,998,575. | No billion-actor workload with full mailboxes, multi-host consensus, power-loss test or production failover was demonstrated. |
| [Data](queries.md) and [numerics](numerics.md) | A bounded invoice example checks grants and field visibility per request. The CPU voice example detected 90 of 96 synthetic signals with no detections on 96 synthetic noise frames. | The example trusts its caller identity. A real database, production network stack, speech recognition on real recordings and device execution remain open. |
| [Self-hosting](../bootstrap/README.md) | Stages two and three matched byte for byte. Both checked-in drivers were reproduced. The [incremental build coordinator](../tools/incremental.ty) now uses Tachyon. Four concurrent builds with different worker counts matched a clean image. | The full workflow still uses 57 shell scripts, eight Perl entry points, six Perl modules and one Windows command file. Counts include interpreter lines and file extensions, excluding snippets. The Mac images still need a physical run. |

### Regressions found and fixed

- A temporary file writer used on its own could omit required runtime functions. The [writer tests](../tests-native/security.ty) now build and execute both variants independently in each mode.
- When the checked graph exceeded the transfer budget, the coordinator discarded a finished image and ran the compiler again. The [large graph test](../tests-native/gates/src/backend.ty) now passes with the original one-process result and an identical clean image.
- An expression followed by a minus on the next line could silently discard the first number. The [language tests](../tests-native/meaning.cases) cover explicit subtraction, intentional negative results and invalid breaks.

### Measured performance

Linux x86-64, 30 samples per row with [the same benchmark](../tools/metrics) on the same shared host. Each time is in milliseconds. The edit changes one literal in a project with 512 helpers.

| Build | Median at d042101 | New median | Earlier p95 | New p95 |
| --- | ---: | ---: | ---: | ---: |
| Development, clean | 11 | 12 | 14 | 14 |
| Development, one edit | 58 | 30 | 63 | 32 |
| Production, clean | 11 | 11 | 12 | 15 |
| Production, one edit | 56 | 28 | 60 | 30 |

The production sum and tensor runs moved from 9 to 10 ms and 8 to 8.5 ms respectively. Their binaries matched the previous compiler's output byte for byte in both modes on Linux x86-64, ARM64, RISC-V and macOS ARM64. Only Linux x86-64 was timed. On another workload with 1,026 functions, one worker took 59 ms and four took 79.5 ms at the median. Incremental builds and worker counts remain opt-in. Neither a universal speedup nor a speed advantage over Rust has been established. This host lacked a Rust toolchain.

### Linux checks

The standard gate exercised 1,184 source cases in each of check, development and production modes and compared 10,000 generated programs. The separate stress checks processed 600,000 JSON records, repeated a failed shard in a 12,582,912-row job and streamed 10,598,400,000 bytes with an 8 MiB address-space limit. A one-minute fault run accepted 598,286 requests and returned 598,286 replies with seven injected faults. It cannot establish long-term reliability. No continuous test was left running.

## Earlier implementation snapshot on 31 December 2026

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
./bin/tachyon run tests-native/gates --production -- backend "$PWD" "$PWD/build/long" --stress
./bin/tachyon data test --large
./bin/tachyon data test --physical
./bin/tachyon distributed test --large
./bin/tachyon run experimental/actors --production -- million
./bin/tachyon run experimental/actors --production -- fanin
./bin/tachyon run experimental/actors --production -- stream
./bin/tachyon run experimental/actors --production -- serial
./bin/tachyon run experimental/actors --production -- parallel
./bin/tachyon bench
./bin/tachyon bench-workers
```
