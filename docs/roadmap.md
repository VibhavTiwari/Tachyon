# Tachyon development roadmap

The first milestone is a service that can survive a worker crash and a code upgrade while clients keep sending requests. Start with one service, one message format and one documented recovery policy. Use that workload to test the language, compiler and runtime together.

The [40-area review](l2.md) records 28 areas at L2, 11 at L1 and one at L0 on [3cf0675](https://github.com/VibhavTiwari/Tachyon/commit/3cf0675). The numbers below match the Maturity sheet in the [Excel roadmap](Tachyon-Roadmap.xlsx). L2 covers the documented feature in both build modes. It leaves stress testing, independent review and production acceptance open.

## Close the remaining 12 areas

Work down each track in order. The compiler and toolchain tracks can start together. Start collecting device and dataset access early. A target without a test machine stays marked as cross-compiled.

### 1. Make compiler decisions predictable

| Area | Next change to review | Evidence needed for L2 |
| --- | --- | --- |
| 2 · [Ownership](ownership.md) | Reject recursive records that cannot have a finite value. Then check borrows across calls. | Test moves, cycles, returned views and cancellation at each exit. Check that drops run once and live allocations return to baseline without a collector. |
| 7 · [Errors](syntax.md#handle-bad-input-and-return-early) | Point to the expression before `?` and name both error types. Then carry the source range through nested calls. | Cover each missing match case and inject failure at each call. Check the reported location, the error returned and the release of every temporary. |
| 3 · [Type inference](language.md) | Infer a return type from a reachable base case across mutually recursive functions. Then solve constraints for the full group. | Reordering functions leaves inferred types unchanged. Annotated and inferred programs agree. Reject conflicting, ambiguous and invalid refinement constraints. |
| 6 · [Language ergonomics](syntax.md) | Resolve labelled overloads first. Add generators after cancellation is reliable. Give macro-generated names their own scope. | Test ordinary and chained calls, ambiguous labels, closure captures, early generator exit and macros that use the same names as their callers. |

### 2. Prove optimisations and measure real edits

| Area | Next change to review | Evidence needed for L2 |
| --- | --- | --- |
| 4 · [Vulcan](vulcan.md) | Check the guards for multiplying and dividing by one. Next cover inlining and discarded branches, one rule per change. | Map every enabled rewrite to a check. Change each rule deliberately and confirm the check catches it. Compare values, side effects, first failure and cleanup against development builds. |
| 5 · [Build speed](compiler.md) | Remove per-file helper processes. Then measure changes to shared imports, leaf functions and public signatures separately. | Compare cached and clean output after edits, deletes and renames. Record cold builds, median and 95th percentile edit times, peak memory and a matched Rust baseline. Keep safety checks enabled. |
| 30 · [Interoperability](buffers.md) | Run an independent Rust client against the existing copied-buffer protocol. | Verify each supported width and size boundary. Reject expired IDs, truncated packets and wrong shapes. Confirm release after an interrupted request and compare results across clients. |
| 31 · [Platforms](platforms.md) | Rebuild on Apple Silicon, run the local suite and stop at a breakpoint. Then verify one target per report. | List build, execution and debugger support separately. Exercise device loading, I/O, arithmetic failures, deployment and debugging on each claimed target. Keep emulation results separate. |

### 3. Test real applications and devices

| Area | Next change to review | Evidence needed for L2 |
| --- | --- | --- |
| 35 · [GPU](accelerators.md) | On Apple Silicon, upload two small matrices, execute one Metal kernel and read back the answer. | Confirm the device actually ran it. Compare with the CPU, test transfer and device failures, and distinguish required GPU execution from explicit fallback. |
| 36 · [Machine learning](training.md) | Compare a single backward pass with numerical gradients. Independently validate model import and export on CPU. | Run TinyASR with a pinned checkpoint and a permitted held-out speech set. Compare transcripts, word error rate, latency, peak memory and exported predictions with a reference. |
| 37 · [Distributed training](numerics.md) | Resume one interrupted update across two devices after local recovery works. | Disconnect a worker before and after acknowledgement. Restore weights, optimiser and step. Compare with an uninterrupted run under a declared numerical tolerance and count duplicate updates. |
| 40 · [Application frameworks](projects.md) | Extract a reusable request handler from the service pilot. Package a separate application against its public API. | Ship and maintain web, desktop, mobile, game and scientific libraries. Build each sample from a clean checkout, test invalid inputs, upgrade it and roll it back. |

## What to build next

| Priority | Project | First useful demonstration |
| --- | --- | --- |
| 1 | Supervised job service | Give every job an ID. Crash a worker after saving a result but before replying. A retry must return the saved result without applying the update twice. Bound the queue and report overload. |
| 2 | Live upgrades with checked state migration | Change the job record while work is in flight. Reject an incompatible migration before switching. Roll back a failed health check and reconcile the accepted job IDs. |
| 3 | Proofs that travel with a package | Publish a queue bound with a replayable certificate. An independent consumer checks it against the pinned source and rejects a changed premise. State which properties still rely on the compiler. |
| 4 | Deterministic failure replay | Save a failing message order, deadlines and version IDs with payload recording disabled by default. Reproduce the failure locally and minimise the sequence into a regression test. |
| 5 | Offline streaming speech demo | Run a bounded audio pipeline on CPU. Measure time to first text and final accuracy. Enable an accelerator only after measuring the same inputs and checking parity. |

## How to review changes

- Give each PR one observable behaviour and a way to reproduce it. Keep regression tests with the change. Separate unrelated refactors, generated artefacts and performance experiments.
- Keep each commit buildable. Split a change when either part can be reviewed or reverted independently. Name dependencies explicitly when a PR needs another branch.
- Run the focused tests on the branch and the full suite on the proposed combined tree. For compiler work compare both modes and reproduce the bootstrap. Record untested hosts.
- For a speed claim, alternate the old and new versions on the same inputs. Check the answers before comparing timings. Report slowdowns alongside gains.
- Promote an area only when its acceptance evidence is linked in the review and workbook. Keep security sign-off separate from implementation progress.
