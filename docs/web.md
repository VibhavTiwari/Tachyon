# Web targets

## Compile a function to WebAssembly

From the checkout root, build the example with the local compiler.

```
./bin/tachyon run tools/wasm.ty --production -- examples/web/count.ty build/count.wasm
```

The output is a binary module. A WebAssembly host can instantiate it with no imports. Call `main()` to get 55 or `count(10000)` to get 50005000. Loading the module alone runs nothing. There is no JavaScript runtime, external linker or linear memory in this module.

Each function in the file becomes a public export with the same name. Include a zero-argument `main`. Arguments and results use signed 64-bit integers. Pass `0` for false and `1` for true. Other values for a Boolean parameter trap. Use the host's 64-bit integer representation.

The compiler type-checks the source, then emits WebAssembly from the checked expressions. The first target supports `Int`, `Bool`, direct calls, local variables, checked arithmetic, comparisons, short-circuit logic, early returns, `if`, `while` and `for` ranges. Overflow, division by zero and a zero range step trap. The host controls stack and execution limits. Apply a time budget to untrusted workloads.

Use a single file with unique function names. Leave out generics, closures, collections, strings, I/O, `break` and `continue`. The tool rejects unsupported operations even in unused functions. Keep source and output under 64 MiB each. The `--production` flag builds the tool itself. This experimental target has one checked emission path.
