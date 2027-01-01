# Train and serve a tiny transformer

This two-token experiment tests attention, reproducibility and recovery. Tachyon implements the model, gradients, updates, prediction, [packet checks and promotion rules](../experimental/training/batch.ty). The [Tachyon coordinator](../experimental/host/src/train.ty) supplies process channels, locking and deadlines. The [HTTP service](../experimental/host/src/server.ty) handles requests over loopback and keeps the current and previous approved models in memory. The checker uses the compiler’s existing SHA-256 implementation. The packaging command assembles that source with the training rules before compilation.

## Build and train

Run from a trusted checkout in a private working directory.

```sh
work=$(mktemp -d)
./bin/tachyon training package "$work/kit"
./bin/tachyon "$work/kit/app" --production -o "$work/worker"
mkdir "$work/v1" "$work/v2"
./bin/tachyon training drive "$work/worker" "$work/v1" 1 12
cp "$work/v1/checkpoint" "$work/v2/"
./bin/tachyon training drive "$work/worker" "$work/v2" 2 20
```

The [packager](../experimental/host/src/train.ty) publishes two version 1.0.0 libraries to a new local registry. Pin `attention 1.0.0` for inference or `learn 1.0.0` for training. The second depends on the first. Run `./bin/tachyon resolve PROJECT "$work/kit/registry"` to generate an offline lock and cache. The [example project](../experimental/training/app/src/main.ty) uses both libraries.

The final two arguments to [drive](../experimental/host/src/train.ty) are the CPU worker count (1–6) and the target step (0–99,999). A fresh run starts from fixed weights. An existing checkpoint resumes at the next step. The first result line is validation mean squared error. Nine predictions follow, ordered by the first token and then the second.

## What the model learns

Given two token IDs from 0 to 2, predict the first ID minus one. Train on the six pairs with different IDs. Reserve the three repeated pairs for validation. This tiny copying task makes every prediction easy to inspect.

The [transformer](../experimental/training/network/src/attention.ty) uses 12 trainable parameters. Three token embeddings and two position embeddings feed a single attention head with scalar query, key and value projections. Only the last position needs a prediction. It attends to itself and its predecessor. The attention output and a one-unit ReLU feed-forward layer both have residual connections. A scalar readout produces the prediction. There is no normalisation or dropout.

For the two logits, the probability of the first token is the sigmoid of their difference. The implementation approximates the exponential by 16 repeated squarings and saturates above 20 or below −20. The supported model uses weights within ±8. A full-batch gradient step uses learning rate 0.05.

### How the worker computes gradients

[Learning](../experimental/training/learn/src/learn.ty) uses `gradients(w, a, b)` to compute all 12 derivatives in one forward pass and one reverse pass. Training keeps intermediate scalars locally. The standalone scorer stays unchanged. Both paths use the same `attend` function.

For a logit difference `d` and attention weight `p`, the slope inside the interval is `p * (1 - p) / (1 - d / 65536)`. The divisor accounts for repeated squaring. Outside the interval the slope is zero. The ReLU slope is zero at and below zero. Shared token embeddings receive both contributions before truncation to millionths. Each derivative must be within ±1.5 trillion so all six contributions fit in a signed 64-bit sum.

The original `gradient(w, a, b, k)` remains available as a numerical reference. Checking every component by centred differences takes 24 forward passes with step 0.00001. Tests compare six weight sets, nine token pairs and twelve components. Each of the 648 comparisons must agree within one millionth. Separate tests check the slope convention at zero and in both saturated regions.

## Reproduce a failure and recovery

```sh
mkdir "$work/lost"
cp "$work/v1/checkpoint" "$work/lost/"
./bin/tachyon training drive "$work/worker" "$work/lost" 2 20 14
cmp "$work/v2/checkpoint" "$work/lost/checkpoint"
```

The optional fifth argument selects a step to interrupt, after the checkpoint and no later than the target. The sixth chooses the point of failure.

- `during` interrupts the last worker after dispatch. This is the default.
- `before-ack` kills it after the coordinator has checked the gradient packets and before sending acknowledgements.
- `after-ack` asks the last worker to exit with status 71 after consuming the acknowledgement. Use the worker from this checkout for this test.

Try `./bin/tachyon training drive "$work/worker" "$work/lost" 2 22 21 after-ack` after the example. The run discards step 21 once and retries it. The test suite also restarts at an already published step and requires zero further updates and an unchanged checkpoint. All workers in this test run on one machine.

The coordinator divides the six examples by rank. Each worker sums per-example gradients in integer millionths. The reducer checks the order and number of examples in every reply before applying one update. No worker updates the model independently. An acknowledgement confirms the gradient packet passed validation. The coordinator applies the update only after every worker has acknowledged cleanly by exiting with status 0. On a failed worker, the coordinator discards the whole step, checks the checkpoint step and weights against the last saved values and retries once. A validator failure or second worker failure ends the run.

Each checkpoint names the exact worker binary by digest and stores the step and all twelve weights in millionths. There is no momentum or random shuffle state. The coordinator locks the run, syncs a fresh file and replaces the checkpoint by rename. A changed digest or incompatible binary stops the run. This protects against incomplete steps and accidental changes in a trusted directory. It does not authenticate a publisher or guarantee survival of a power loss.

## Serve and roll back

Run the endpoint from the checkout. Keep the directory path from the training step.

```sh
./bin/tachyon training serve "$work/worker" "$work" 8181
```

In another terminal, set `work` to that same path. The first request uses v1. The next request evaluates the candidate before switching. The previous version remains addressable.

```sh
curl http://127.0.0.1:8181/live/score/0/1
printf 'v2 100000\n' >"$work/next"
mv "$work/next" "$work/change"
curl http://127.0.0.1:8181/live/score/0/1
curl http://127.0.0.1:8181/v1/score/0/1
printf 'rollback\n' >"$work/next"
mv "$work/next" "$work/change"
curl http://127.0.0.1:8181/live/score/0/1
```

The second field in the change file gives a microsecond limit. A new version must have a higher number, validation error at most 0.10 and a native validation call within that limit. A failed candidate leaves the previous model active. An over-budget live prediction automatically restores the prior version and repeats the request there. The timer includes native process startup. Use `watch 50000` in the change file to change the live limit to 50 ms. A manual rollback turns off the latency watch until it is set again.

This single-request-at-a-time service binds to loopback. It offers no user authentication, encryption or public deployment controls. Local users can request predictions. Keep checkpoints, change files and workers in owner-only directories. Restarting the server starts again from v1. Stop it with Ctrl+C.

## Measurements and limits

Run `./bin/tachyon training test` for development and production. Both modes trained from validation error 0.49220955 to 0.02698759 after 20 steps. The numerical reference reached 0.02698737. One final embedding differed by one millionth. The worker digest has changed, so start a fresh checkpoint directory when upgrading.

Resuming at step 12 and killing a worker at step 14 produced the same final checkpoint as uninterrupted training in that mode. All nine predictions and validation loss were identical across both modes and worker counts. The test also rejects a damaged checkpoint, out-of-range weights with a valid digest, symlinks, mismatched worker binaries and concurrent writers, builds with the registry offline and probes a live endpoint with valid, inaccurate and over-budget versions. The probe also requests a discarded model and malformed token IDs. It verifies complete HTTP responses over the loopback connection.

On shared x86-64 Linux, seven paired production runs timed only the derivatives and a checksum over all 12 components. Each run used the starting weights and repeated the six training pairs 1,000 times. After ten warm-up batches per method, the order alternated. The median was 13.212 ms for reverse mode and 70.650 ms for centred differences. These times exclude worker startup, communication, reduction and checkpoint writes.

Before the Tachyon coordinator replaced the original launcher, nine paired 20-step production runs on shared Linux x86-64 alternated the order of one and two workers. Each run used a new directory. The native checker stays alive for the training run and closes before the final report. Timings include worker launches, gradient collection, reduction and checkpoint writes. They exclude checker compilation, initial setup and the final report.

| CPU workers | Median | Range | Largest sampled worker RSS sum |
| ---: | ---: | ---: | ---: |
| 1 | 94.5 ms | 82.1–138.7 ms | 72 KiB |
| 2 | 108.4 ms | 102.2–177.2 ms | 144 KiB |

Two workers had a slower median for this tiny batch. The Linux sampler reads worker resident memory while each process waits for acknowledgement. It excludes the coordinator and reducer, may count shared pages twice and can miss transient peaks. Timing and memory on other systems will vary. These runs used processes on one CPU host. Multi-device training, accelerator memory use and network scaling remain unverified.
