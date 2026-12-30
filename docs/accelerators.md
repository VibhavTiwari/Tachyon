# Optional accelerator experiments

[The adapter](../experimental/accelerators/adapter.mjs) compares a native Tachyon CPU calculation with one requested graphics device. Both device paths run the same [matrix and ReLU kernels](../experimental/accelerators/math.wgsl) and [training kernel](../experimental/accelerators/train.wgsl). Metal selects an Apple M5 on macOS. The NVIDIA path selects a Vulkan adapter whose identity includes NVIDIA. The host rejects software adapters and unverifiable vendors.

## Requirements and checks

The native controls use the existing compiler and [P2 data project](data.md). The optional driver uses Node 24, including `Float16Array` for training. GPU runs additionally require a trusted [Dawn WebGPU package](https://dawn.googlesource.com/dawn/+/refs/heads/main/src/dawn/node/README.md) resolvable as `webgpu` from the adapter and a compatible device driver. Training requires `shader-f16`. There is no automatic download. Use an isolated checkout and review any third-party native package before installation.

From the repository root, run the applicable commands.

```sh
./experimental/accelerators/test
./experimental/accelerators/run cpu check
./experimental/accelerators/test --metal
./experimental/accelerators/test --nvidia
```

The first command checks both native compiler modes. With Node installed, it also runs the host interface tests. The last two commands require the selected device. They fail if it is unavailable. A device check requires matrix multiplication, ReLU and training to succeed without fallback. The default test leaves hardware validation open.

## Matrix input

```sh
printf '%s\n' '{"rows":2,"inner":3,"cols":2,"a":[1,2,3,4,5,6],"b":[1,2,3,4,5,6]}' |
    ./experimental/accelerators/run cpu matmul
```

The result contains `"shape":[2,2]` and `"values":[22,28,49,64]`. Substitute `metal` or `nvidia` to perform the same calculation on a device. Flat arrays use row-major order. The matrices have dimensions `rows × inner` and `inner × cols`. For `relu` or `transpose`, supply only `rows`, `inner` and `a`. All dimensions must be integers from 1 through 64. Cells must be finite numbers between −1,000 and 1,000 with at most three decimal places. Requests are limited to 128 KiB.

Transpose is deliberately CPU-only. The following command permits that fallback. The output includes the requested and actual backend and a reason.

```sh
printf '%s\n' '{"rows":2,"inner":2,"a":[1,2,3,4]}' |
    ./experimental/accelerators/run nvidia transpose --allow-cpu
```

The flag can also allow a CPU result when device selection fails. Once kernel compilation or dispatch starts, any failure stops the request. The adapter checks every device result against a [Tachyon Float32 reference](../experimental/accelerators/cpu.ty). Allowed absolute error per cell is `0.00001 + 0.00001 × abs(reference)`. An out-of-tolerance result fails the request.

## Mixed precision

Run `./experimental/accelerators/run cpu train`, `./experimental/accelerators/run metal train` or `./experimental/accelerators/run nvidia train`. Each uses the same 121 examples, seed 42, six weights, split, sample order, ten epochs and learning rate as the [original network](../experimental/data/src/dense.ty). A single work item preserves online gradient descent order. This is a correctness experiment. It does not measure parallel training throughput.

The GPU uses half-precision input storage. Both mixed paths round the active weights, inputs, hidden activations and scaled gradients to Float16 and retain Float32 master weights. An oversized gradient halves the scale before any weight changes. It retries the same example. Failure at scale one stops training. The controls compare every epoch with a second run starting at the recovered scale. A valid run requires 960 updates and at least one overflow retry. On this fixture the final held-out mean squared error must fall below 0.001 and beat the constant baseline. The prediction for inputs 2 and 3 must be within 0.02 of the saved Float64 model.

| Linux x86-64 CPU control | Float64 | Mixed precision |
| --- | ---: | ---: |
| Held-out error after epoch 1 | 0.0123166 | 0.0124461 |
| Held-out error after epoch 10, before export | 4.03 × 10⁻¹⁹ | 5.16 × 10⁻⁶ |
| Prediction for 2 and 3 | 12.99999194 after export | 12.99938795 |
| Input and master weight bytes by data type | 2,952 | 750 |

The saved Float64 model rounds its six coefficients toward zero to millionths. Its held-out error after export was 3.32 × 10⁻¹⁰. The mixed CPU run reduced the gradient scale from 1,048,576 to 4,096 after eight retries. The baseline was 121.335625. These results concern a small synthetic dataset.

The table counts logical values only. Native lists use full words. A device run reports allocated buffer bytes separately, including alignment, parameter, output and readback buffers. This excludes driver memory and registers. The timings include buffer setup and host upload, submitted work and synchronisation, then readback. They exclude device selection and pipeline compilation. CPU time includes process launch. A single comparison cannot establish a speed advantage.

## Hardware evidence

The native and host controls passed on Linux x86-64. Neither requested hardware backend was available. Device shader compilation, numerical comparisons, memory measurements and transfer-inclusive timings remain unverified. For a hardware run retain the command output, revision, OS, driver and Dawn versions alongside the reported adapter identity.
