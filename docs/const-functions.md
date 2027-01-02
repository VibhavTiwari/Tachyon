# Calculate constants before the program starts

```tachyon
const fn square(x) { x * x }
const fn tiles(side, floors) { square(side) * floors }
const ORDER = tiles(7, 2)

fn main() { ORDER }
```

This prints `98`. The compiler evaluates the calculation in both development and production builds. The program gets a literal. There is no call to `tiles` or `square` at runtime.

Give a `const fn` zero to eight integer inputs and one integer expression. It can use parentheses, `+`, `-`, `*`, `/` and `%`, its inputs, earlier integer constants and earlier constant functions from the same source file. Each function sees its own parameters and the declarations visible where it was defined. To use a result at runtime, give it a `const` name as above.

The compiler checks names and the number of arguments even in unused bodies. It checks overflow and division by zero when evaluating a call. No input, output, mutable state, recursion or ordinary function calls are available. Nesting is limited to 128 levels. A file shares a budget of 65,536 expression visits inside constant function expansion, so repeated nested calls cannot grow without bound. Save a repeated result in a constant to reuse it.
