# Replace services in tests

The [sample](../experimental/simulation/src/main.ty) passes one `Services` value to the application. Change the value at the call site to run the same code with a real clock and filesystem or a private, predictable simulation.

```tachyon
let env = simulated(100, [17])
let first = save_sample(env, "counter")?
let later = advance(first, 7)?
let second = save_sample(later, "counter")?
```

`load_line(first, "counter")` returns `Ok("100 17")`. The second snapshot returns `Ok("107 17")`. A missing simulated file stays missing even if the path exists on the host.

- `live(7)` uses the OS monotonic clock, real files and a seeded number sequence for experiments. Never use this sequence for secrets.
- `simulated(100, [17])` starts at 100 microseconds. Call `tick(env)` to read the time. `advance` rejects negative steps and overflow.
- `draw(env, i)` reads a zero-based random input. The same index gives the same answer regardless of scheduling. Running out of scripted values returns an error.
- `replace_line(env, key, text)` writes one UTF-8 line. Retain its returned environment. Live files use the normal replacement rules and are visible to all live readers. Only simulated environments preserve previous versions.

Run `./bin/tachyon test experimental/simulation --production` from the repository root. To reuse the operations, copy [providers.ty](../experimental/simulation/src/providers.ty) into your project’s `src`, declare the four provider types in the entry file and import the required functions. This library only substitutes calls through its own API. It does not intercept direct host access.
