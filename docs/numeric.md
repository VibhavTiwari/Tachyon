# Tensor storage and CPU calculations

Use the [syntax guide](syntax.md#typed-tensors) for complete programs. Tensor dimensions and indices are checked. An invalid index stops the program before accessing memory. A ragged list, incompatible shape or overflowing dimension product also stops the program.

## Storage

| Tensor element | Bytes per stored cell | How to read it |
| --- | ---: | --- |
| UInt8 | 1 | Unsigned byte |
| Float32 | 4 | IEEE 754 binary32, widened exactly for scalar calculations |
| Other numeric types and Bool | 8 | One checked scalar value |
| Managed values | 8 | One reference to a separate value |

A tensor that owns its cells requests 48 bytes for its header, 16 bytes per axis and the payload. The allocator has its own bookkeeping and can round the request up. A 17 by 19 tensor holds 323 cells. The [allocation probe](../tests-native/gates/src/ownership.ty) checks for requests of 403 bytes with UInt8 and 1,372 bytes with Float32. Transposing either matrix requests 80 bytes for a new descriptor.

A tensor view retains its backing storage. Releasing the original name leaves the view valid. The final owner releases the allocation, including each managed value held by the original tensor. An index map left by a previous reshape is retained only while needed. Keeping a small view can keep a large allocation alive.

## Views and order

- `t.element_size()` reports bytes per stored cell. The logical length can exceed the number of stored cells after broadcasting.
- `t.strides()` gives the steps between adjacent logical elements on each axis. For two rows of three elements the ordinary steps are 3 and 1. Transposition swaps them. An expanded axis uses zero.
- `t.broadcast_to(2, 3)` aligns the source shape with the target from the right. A missing axis or an axis of size one can expand. Equal sizes are accepted, including zero. No source axis can disappear. Addition still requires exactly matching shapes, so broadcast explicitly first.
- `t.reshape(...)` keeps the logical order. If the earlier view was non-contiguous, the new strides apply to that earlier ordering. Indexing walks the retained maps iteratively. Deep chains of alternating reshape and transpose can increase the cost of one access.
- `t.is_contiguous()` reports whether logical iteration can read consecutive stored cells directly. `flatten()` returns a word-sized list. It shares a contiguous word buffer and gathers a new list for packed or mapped input. Reshaping a list of UInt8 or Float32 values first packs its cells.

## CPU kernels

Matrix multiplication checks both ranks, the shared inner dimension and the output size. Each ordinary operand has separate row and column steps. Transposed and broadcast matrices can be read directly. Composed maps use logical indexing. The inner loop visits terms in increasing order and checks the intermediate product and sum. A zero inner dimension produces zeros.

Reductions traverse values in logical order, including repeated values in a broadcast. For example, the sum of two copies of UInt8(128) fails the range check. Convert to a wider tensor before adding to obtain 256.

The [kernel cases](../tests-native/packed.cases) compare every output cell and the reduction against explicit scalar loops. Int and UInt8 require exact equality. Float32 and Float64 use zero absolute and relative tolerance against the same ordered scalar calculation. Multiplication and addition round separately. No reassociation is permitted. The tests include an integer outer product, direct and mapped strides, subnormal Float32 values, an empty inner dimension and range failures.

Run `./bin/tachyon test` on each native host. Linux x86-64 passed the new checks. Emulated checks cover the six other output targets. Native Apple Silicon verification remains open.
