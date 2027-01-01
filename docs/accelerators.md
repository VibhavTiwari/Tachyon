# Accelerators

Use the [CPU implementation](../experimental/accelerators/cpu.ty) for portable checks. On Apple Silicon, an experimental [Metal adapter](../experimental/accelerators/metal.ty) accepts the same validated matrix requests. Both use the [request reader](../experimental/accelerators/request.ty).

```sh
./bin/tachyon accelerators test
./bin/tachyon accelerators run cpu check
```

The tests cover both binary modes, malformed requests, error limits and CPU fallback. Device checks never permit fallback. The NVIDIA backend is unavailable.

## Matrix input

```sh
printf '%s\n' '{"rows":2,"inner":3,"cols":2,"a":[1,2,3,4,5,6],"b":[1,2,3,4,5,6]}' |
    ./bin/tachyon accelerators run cpu matmul
```

The result contains `"shape":[2,2]` and `"values":[22,28,49,64]`. Flat arrays use row-major order. The matrices have dimensions `rows × inner` and `inner × cols`. For `relu` or `transpose`, supply only `rows`, `inner` and `a`. All dimensions must be integers from 1 through 64. Cells must be finite numbers between −1,000 and 1,000 with at most three decimal places. Requests are limited to 128 KiB.

### Parallel CPU multiplication

Use `--workers N` with `run cpu matmul` to divide the output rows across local processes. Choose 1 to 8 workers and at most one per row. The default of one runs in the original process. For small inputs, starting workers can cost more than the multiplication.

```sh
printf '%s\n' '{"rows":3,"inner":2,"cols":2,"a":[1,2,3,4,5,6],"b":[1,2,3,4]}' |
    ./bin/tachyon accelerators run cpu matmul --workers 2
```

This returns `"workers":2` and `"values":[7,10,15,22,23,34]`. Each worker runs the same Float32 multiplication on its own rows and checks that the shared buffer preserves each result. The parent waits for every worker to finish successfully and mark its block complete before printing any values. Row order stays fixed regardless of completion order. A failed launch or incomplete block fails the request.

### Metal matrix products

On a Mac with Apple Silicon, run the device test before using this experimental backend.

```sh
./bin/tachyon accelerators test --metal
printf '%s\n' '{"rows":1,"inner":2,"cols":1,"a":[1,2],"b":[0.5,-0.5]}' |
    ./bin/tachyon accelerators run metal matmul
```

The test requires exact results on a rectangular product and a signed fractional product in both modes. The example should return a single value of −0.5. The JSON adapter retains the 64-cell limit per dimension. The [tensor operation](syntax.md#request-a-metal-matrix-product) permits dimensions up to 4,096.

Only programs that call `metal_matmul` need the added Apple frameworks. The runtime copies inputs into shared Metal buffers, submits a Metal Performance Shaders product and waits for completion. It checks every output for non-finite values before returning the new tensor. It does not promise identical rounding to CPU arithmetic. Keep local worker calls in a separate executable. Allow for device setup and copies when timing small products.

Cross-compilation checks the executable layout. A real device run is still required to validate the Apple frameworks and measure GPU performance.

### Device fallback

For a backend or operation unavailable on this platform, the following command permits a CPU fallback. The output includes the requested and actual backend and a reason. Device requests reject `--workers`.

```sh
printf '%s\n' '{"rows":2,"inner":2,"a":[1,2,3,4]}' |
    ./bin/tachyon accelerators run nvidia transpose --allow-cpu
```

Without the flag the same request fails. The external comparison uses an absolute error limit of `0.00001 + 0.00001 × abs(reference)` per output cell. A device error after dispatch must stop the operation.

## Compare an external adapter

Run `./bin/tachyon accelerators compare matmul /absolute/path/to/adapter` with the same JSON on standard input. The last argument launches an executable with your permissions. Use only an adapter you trust. The command first validates the request and runs the CPU calculation. It never uses fallback.

The adapter receives one item per line. Read the operation, rows, inner dimension and the row-major cells of A. For `matmul`, read the output column count followed by B. Each input cell is an integer in thousandths. For instance, `1250` means 1.25. The other operations are `relu` and `transpose`. Return the row-major output as decimal values in ordinary units, each followed by a newline. Exit with status 0.

The exchange allows five seconds and 30 ASCII characters per cell. A wrong count, non-finite value, extra output, failed process or error beyond the per-cell tolerance fails the comparison. A successful comparison prints `"matched":true` and `"device_verified":false`. Agreement measures the adapter's answer. The host cannot tell which device computed it. The bundled test uses a CPU process.

## Mixed precision

Run `./bin/tachyon accelerators run cpu train`. It uses the same 121 examples, seed 42, six weights, split, sample order, ten epochs and learning rate as the [original network](../experimental/data/src/dense.ty). A single work item preserves online gradient descent order. This is a correctness experiment. It does not measure parallel training throughput.

The mixed path rounds the active weights, inputs, hidden activations and scaled gradients to Float16 and retains Float32 master weights. An oversized gradient halves the scale before any weight changes. It retries the same example. Failure at scale one stops training. The controls compare every epoch with a second run starting at the recovered scale. A valid run requires 960 updates and at least one overflow retry. On this fixture the final held-out mean squared error must fall below 0.001 and beat the constant baseline. The prediction for inputs 2 and 3 must be within 0.02 of the saved Float64 model.

| Linux x86-64 CPU control | Float64 | Mixed precision |
| --- | ---: | ---: |
| Held-out error after epoch 1 | 0.0123166 | 0.0124461 |
| Held-out error after epoch 10, before export | 4.03 × 10⁻¹⁹ | 5.16 × 10⁻⁶ |
| Prediction for 2 and 3 | 12.99999194 after export | 12.99938795 |
| Input and master weight bytes by data type | 2,952 | 750 |

The saved Float64 model rounds its six coefficients toward zero to millionths. Its held-out error after export was 3.32 × 10⁻¹⁰. The mixed CPU run reduced the gradient scale from 1,048,576 to 4,096 after eight retries. The baseline was 121.335625. These results concern a small synthetic dataset.

The table counts logical values only. Native lists use full words. A future hardware comparison must separately record the device, driver, allocated bytes, transfer times and computation time. The CPU report gives numerical results and does not include timing fields.
