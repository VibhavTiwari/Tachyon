# Reuse passed tests during local edits

Run from the root of a trusted checkout. Give the source or project, a private cache directory, the build mode and one or more exact test names. Each name selects all tests with that name, as with `--filter`.

```text
./bin/tachyon run tools/retest.ty --production -- build/sample.ty build/my-passes --production first second
```

Try this in `build/sample.ty`.

```tachyon
fn value() { 3 }
test "first" { assert value() >= 3 }
test "second" { assert 1 == 1 }
```

Run twice. Change 3 to 4 in the function. In production only the first test runs again. Change it to 2 and it fails on every attempt.

Each test is recompiled with the normal project reader, permission checks and standard streams only. Its input is empty. The runner compares the SHA-256 of the entire generated executable with private receipts from successful runs. Cached data never runs. A dependency edit that changes a test binary invalidates it. Development builds can include unused functions, so more tests may run. Recompiling each test can cost more than running small tests together.

Use this for deterministic, independent tests on the same host. The compiler restricts host calls but cannot prove that a test is independent of machine conditions. Only use a cache you control. Choose a new directory after changing hosts or runtime conditions. A cache hit omits test output. The default suite and pre-push checks still run in full.
