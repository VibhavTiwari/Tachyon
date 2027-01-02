# Web targets

## Compile a function to WebAssembly

From the checkout root, build the example with the local compiler.

```
./bin/tachyon run tools/wasm.ty --production -- examples/web/count.ty build/count.wasm
```

The output is a binary module. A WebAssembly host can instantiate it with no imports. Call `main()` to get 55 or `count(10000)` to get 50005000. Loading the module alone runs nothing. There is no JavaScript runtime, external linker or linear memory in this module.

A named, non-generic function with a single signature becomes an export with that name. Include a zero-argument `main`. Arguments and results use signed 64-bit integers. Pass `0` for false and `1` for true. Other values for a Boolean parameter trap. Use the host's 64-bit integer representation.

The compiler type-checks the source, then emits WebAssembly from the checked expressions. The first target supports `Int`, `Bool`, direct calls, local variables, checked arithmetic, comparisons, short-circuit logic, early returns, `if`, `while`, `for` ranges, `break`, `continue`, `band`, `bor`, `bxor`, `shl` and `shr`. Shifts use the low six bits of the count. Right shifts fill with zero bits. Overflow, division by zero and a zero range step trap. The host controls stack and execution limits. Apply a time budget to untrusted workloads.

Range annotations also apply to calls from outside Tachyon.

```tachyon
strict fn month(x: Int[1 to 12]) { x }
fn main() { month(12) }
```

The exported `month` accepts both 1 and 12. A host call with 13 traps at entry. A known out-of-range literal in the source fails to compile. Local declarations and assignments check computed values before storing them.

Keep the source in a single file. Leave out collections, strings and I/O. The tool checks unused ordinary functions and every concrete specialisation. Keep source and output under 64 MiB each. The `--production` flag builds the tool itself. This experimental target has one checked emission path.

### Specialise private helpers

```tachyon
fn keep[T](x: T) -> T { x }
fn amount(x: Int) -> Int { x * 2 }
fn amount(x: Bool) -> Int { if x { 9 } else { 2 } }
fn score(n: Int, bonus: Bool) {
    let plus = fn(delta: Int) { n + delta }
    plus(amount(keep(bonus))) + amount(keep(n))
}
fn main() { score(4, true) }
```

The module exports `score` and `main`. Calling `main()` returns 21. Each concrete use of `keep` gets its own checked signature. Overloads, functions with multiple inferred signatures and local closures remain private. The compiler passes captured scalars as hidden arguments. To make one particular signature public, call it from a named wrapper with explicit parameter types.

## Render a browser page

Build and preview the workshop schedule. Open the resulting HTML files in a browser.

```
./bin/tachyon experimental/web --production -o build/agenda
./build/agenda > build/agenda.html
./build/agenda view=pm > build/afternoon.html
```

The browser opens and closes session details without scripts. A static file keeps the view chosen at build time. To make the filter buttons change the schedule, configure a CGI server to run the compiled `agenda` binary for this page. It detects `GATEWAY_INTERFACE`, reads `QUERY_STRING` and writes the response headers and body. No database or session cookie is needed. The selected view lives in the URL.

| Request query | Result |
| --- | --- |
| Empty or `view=all` | All four sessions |
| `view=am` | The two morning sessions |
| `view=pm` | The two afternoon sessions |
| Other values or repeated fields | HTTP 400 |

In [the example](../experimental/web/src/main.ty), a `View` selects which components appear. The [renderer](../experimental/web/src/html.ty) accepts headings, paragraphs, expandable details and a GET form with labelled buttons. For example, in the same project you can write

```tachyon
fn preview() {
    let session = Detail(title: "Q&A", body: "Bring your questions.")
    render_page("Schedule", [Heading("Today"), Disclosure(session)])
}
```

Pass ordinary UTF-8 strings. The renderer escapes text and attribute values, fixes the form destination to the current page and defines the styles itself. Its API does not accept raw markup, scripts, URLs or event attributes. This example renders HTML on the host. The WebAssembly target above handles separate calculations and has no DOM bindings.
