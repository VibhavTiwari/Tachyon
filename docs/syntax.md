# Tachyon syntax guide

The [L2 review](l2.md) separates the features tested in both compiler modes from work that still needs implementation or hardware tests.

See [checked functions and values](#checked-functions-and-values), [type inference](#type-inference), [parallel work and data](#parallel-work-and-data) and [experimental contracts and services](#experimental-contracts-and-services) for the new examples.

For applications, try [an offline web page or a native X11 window](studio.md), the [WebAssembly target](web.md), the [persistent price catalog](catalog.md), [binary key-value storage](keyvalue.md) and [three-voter agreement](quorum.md). Compare [arithmetic and matrix programs](runtime-comparison.md) and [larger application workloads](application-benchmarks.md). Run [incremental tests](retest.md) when changing a project.

See the [core language rules](language.md), [constants and text](#constants-and-text), [sorting and taking items](#sorting-and-taking-items), [generics and borrows](#generics-borrows-and-closures) and [developer commands](development.md).

Start with [projects and tests](#projects-and-tests), [the basics](#the-basics) and [standard input](#read-standard-input), or jump to [numbers and precision](#numbers-and-precision), [memory and ownership](#memory-and-ownership), [tensor shapes](#tensors-and-shapes), [typed tensors](#typed-tensors), [tensor arithmetic](#tensor-arithmetic) or [building tools](#building-tools-in-tachyon).

On a new checkout, run the [first build](../bootstrap/README.md#first-build) for your computer. This creates `bin/tachyon`. The compiler, command line, local tests and package tools are written in Tachyon.

Each runnable example is a complete program. Save it as `demo.ty`. On an Apple Silicon Mac or x86-64 Linux, run these commands from the repository root.

```sh
./bin/tachyon demo.ty --check
./bin/tachyon run demo.ty
./bin/tachyon demo.ty --production -o demo
./demo
```

The first command checks the source. The second builds and runs a temporary program. The last two build and run an executable you can keep. Both build modes preserve the same safety checks.

### Build options

| Option | What it does |
| --- | --- |
| `--dev` | Build in development mode, the default |
| `--production` | Use the Vulcan optimiser |
| `--stats` | Show the function count and output size, or report a cache hit |
| `--incremental` | Check the local cache and reuse unchanged functions. For small programs, a clean build can still be faster. |
| `--jobs 4` | Split function code generation among four workers and enable caching |
| `--permissions` | Check the source and list the categories of host operations it calls |
| `--require-permissions` | Reject undeclared host operations even in older source files |
| `--stdio-only` | Allow standard streams and reject file, argument, process and worker calls |
| `--isolate` | Add Linux x86-64 system call filtering and resource limits to a standard-stream build |
| `--list-targets` | List the output targets |
| `--target linux-riscv64` | Build a program for a RISC-V Linux machine |

For example, `./bin/tachyon demo.ty --target windows-x86_64 --production -o demo.exe` creates a Windows executable. Use `run` for the local machine only. See the [target table](compiler.md#platform-support) and [build costs](compiler.md#incremental-and-parallel-builds). [Language proposals](proposals.md) are separate from supported syntax.

### Tune a program with sample input

When an integer decision usually goes the same way, Vulcan can place the common path first. Save this program as `choose.ty`.

```tachyon
fn choose(x: Int) {
    if x < 5 { 120 / x } else { (x+1)*2 }
}

fn main() {
    let n = input[Int]()
    var total = 0
    for i in 0 until 100 { total = total+choose(n+i%2) }
    total
}
```

**Input**

```text
12
```

**Output**

```text
2700
```

Put `12` and a newline in `sample.in`. Choose a new directory called `tuned`.

```sh
./bin/tachyon tune choose.ty sample.in tuned
./tuned/program < sample.in
```

The answer is `2700`. Try `2` instead and you get `5000`. A zero still stops the program at the division. The sample can guide code placement. It cannot prove that an error is impossible.

Use a trusted, deterministic, single-file program that reads standard input and writes standard output. Training executes it twice locally with the standard-stream restrictions. There is no timeout or operating system sandbox. Keep the source and sample together below 64 MiB minus 4 KiB, and leave standard error free. The command compares both outputs before publishing a production executable without counters. It can inspect up to 128 simple integer decisions with two arithmetic branches. It favours the second branch when it ran at least eight times and more than twice as often. Some programs have no eligible branches. Measure on fresh inputs before adopting a tuned build.

### Write loops Vulcan can optimise

```tachyon
fn main() {
    let samples = bytes([3,4,5])
    var energy = 0
    for x in samples { energy = energy+x*x }
    energy
}
```

```text
50
```

In production, supported processors can sum several samples or their squares per instruction. Long contiguous workspace loops can also multiply two byte ranges and sum their products. Short tails and uncertain reads retain individual checks. Appending to a uniquely owned byte buffer can reuse spare capacity. Older values and views keep their contents.

Vulcan also accounts for which registers called functions can overwrite, shares temporary space across separate scalar calls and skips arithmetic checks only when it can prove the result fits. For eligible integer matrix products, it packs small column groups together. ARM64 can reuse one group for four output rows. On Linux x86-64, a processor and operating system that support AVX-512 VNNI can process eight terms at once. Ordinary `matmul` syntax stays the same.

### Skip empty entries in a table

```tachyon
fn total(base: Int, count: Int) {
    var sum = 0
    for i in 0 until count {
        let slot = base+i
        let amount = mem(slot)
        if amount > 0 { sum = sum+amount }
    }
    sum
}

fn main() {
    workspace(20)
    poke(2,7)
    poke(18,11)
    total(0,20)
}
```

```text
18
```

Only two entries contribute to the total. In production on x86-64, Vulcan can skip groups of zeroes when the loop has no work to do for those entries. The scan stays inside the table and workspace. After a nonzero entry it checks again, so a write to the next entry takes effect immediately.

For a table that changes frequently, you can also keep one bit for each occupied level. The [indexed order book](../benchmarks/application/orders_bitmap.ty) shows how to maintain those bits as orders arrive. The [linear version](../benchmarks/application/orders.ty) uses less storage. They accept the same input.

### Write pricing and signal calculations

Use ordinary integer expressions. The compiler recognises these patterns in eligible production builds.

| Pattern | What Vulcan can do |
| --- | --- |
| `total = total + (if x < 500 { 2 } else { 2 + (x-500)*3/100 })` | Group a sequence of at least 16 compatible rules into a table. The constants may vary. The input, accumulator and divisor must stay the same. |
| `let word = octet(i)+256*octet(i+1)` | Read a pair of little-endian bytes after checking both positions. |
| `let sample = if word < 32768 { word } else { word-65536 }` | Interpret the bits as a signed 16-bit sample. The unsigned value of `word` remains available. |
| `if a < b { a } else { b }` | Select the smaller of two existing integer values without a branch. |

The [speech example](../benchmarks/application/speech.ty) reads samples, measures changes in energy and counts sign changes. ARM64 and Linux x86-64 can process eight samples together for supported loops. Any remaining samples run through the original checked loop.

Vulcan can reuse registers when two scalar values are never needed at the same time. It can also read adjacent record fields together and fill spare space in privately owned lists. A record that needs to live beyond the function keeps its ordinary storage. The [optimisation guide](vulcan.md#checked-data-processing) explains the limits.

### Try algebra, trigonometry and calculus

Run `./bin/tachyon run experimental/analysis --production` for a [complete example](../experimental/analysis/src/main.ty). These functions belong to that experimental project. Inside the project, import `crosswise` and `evaluate` from `polynomial`, and `sincos` and `compose` from `angles`. Handle the returned errors with `match` or `?`.

| Expression | Meaning |
| --- | --- |
| `crosswise([2,1],[3,1])?` | Multiply (2 + x) by (3 + x). The coefficients are `[6,5,1]`, starting with the constant. |
| `evaluate([6.0,5.0,1.0],2.0)?` | Get the value 20, slope 9, second derivative 2 and integral from 0 to 2 of about 24.667. |
| `sincos(0.375)?` | Get the sine and cosine of the same angle in radians. |
| `compose(r,r)` | Combine two rotations. If `r` represents 0.375 radians, this represents 0.75. |

Integer products accept 1 to 4,096 coefficients on each side with magnitudes up to one million. Evaluation uses `Float64`, degrees up to 128, coefficient magnitudes up to 1e24 and inputs from −64 to 64. Angles are limited to ±10,000 radians. Floating-point results are approximate. Repeated rotations can accumulate error.

## Projects and tests

### Split a program across files

Pass the project directory to the compiler. A [working example](projects.md) includes the complete project and a step-by-step tutorial.

| File | Contents |
| --- | --- |
| `Tachyon.toml` | `entry = "main"` |
| `src/prices.ty` | `module prices` followed on a new line by `pub fn double(n) { n * 2 }` |
| `src/main.ty` | The entry module below |

```text
module main
from prices import double as twice

fn main() { 21.twice() }

test "two tickets" {
    assert twice(21) == 42
}
```

The import makes `double` available as `twice`. You can also write `from prices import double` and call `double(21)`. A function stays private unless you put `pub` before `fn`. Give each imported module the same name as its file. Keep `main` in the entry file. Use `pub` to export functions, records, enums and their cases, traits and constants. An import cycle is an error.

An installed library uses the same syntax. The [desk example](projects.md#build-a-client-of-a-local-request-library) declares its dependency, runs `./bin/tachyon resolve PROJECT REGISTRY` and uses `from requests import serve`. Resolving selects and verifies the package. An import selects what you can use in a file. For example, use these declarations at the top of a project module.

```text
import items as inv
from items import Item as Ticket, amount as price
```

Now `Ticket(cents: 40)` and `inv.Item(cents: 40)` create the same type. You can also write `import items` and use `items.Item`. A record can contain another record. Mark a field `private` in its defining module to keep outside code from reading or setting it. See [complete projects with imports and composition](modules.md) and [publishing packages](projects.md).

### Let different types share an interface

```tachyon
trait Priced { fn price(self) -> Int }

type Book { cents: Int }
enum Plan { Monthly, Weekly }

fn price(x: Book) -> Int { x.cents }
fn price(x: Plan) -> Int {
    match x { Monthly => 30, Weekly => 10 }
}

fn total[T: Priced](item: T) { item.price() + 5 }

fn main() {
    print(Book(cents: 20).total())
    total(Weekly)
}
```

```text
25
15
```

A book stores its price. A plan calculates it. Both work with `total` because they supply the required method. The compiler selects that method before the program runs. Use `T: Priced + Named` to require two [traits](modules.md#give-different-types-a-common-interface).

### Borrow two values of the same type

```tachyon
trait Equivalent { fn same(read self, read other: Self) -> Bool }
type Point { x: Int }

fn same(read a: Point, read other: Point) -> Bool { a.x == other.x }
fn equal[T: Equivalent](read a: T, read b: T) -> Bool { a.same(b) }

fn main() {
    let a = Point(x: 3)
    let b = Point(x: 4)
    print(equal(a, a))
    equal(a, b)
}
```

```text
true
false
```

Lowercase `self` names the receiver. Capitalised `Self` means the receiver's type. Here the compiler checks that both inputs are points and lets the caller keep both. See [borrows and last uses](ownership.md).

### Run a named test

```sh
./bin/tachyon test examples/report
./bin/tachyon test examples/report --production --filter "valid dates"
```

Tests have access to private functions in their own module. `assert` checks a yes-or-no expression. An equality check evaluates each side once and prints the expected and actual values on failure. The first failure stops the test program with a nonzero exit code. Use a different name for each test in a file. The filter matches the complete name.

A standalone file can also contain tests. Save this as `demo.ty`. Running it prints 9. The command `./bin/tachyon test demo.ty` runs its test instead. With no path, `./bin/tachyon test` runs the compiler's own suite.

```tachyon
fn square(x) { x * x }
fn main() { square(3) }

test "square of three" {
    assert square(3) == 9
}
```

**Output**

```text
9
```

## Two ways to call a function

### Dot chain

Read the calls from left to right. Double 5 to get 10, square it to get 100, then add 10.

```tachyon
fn double(x) { x * 2 }
fn square(x) { x * x }
fn add(x, y) { x + y }

fn main() { 5.double().square().add(10) }
```

**Output**

```text
110
```

### Ordinary calls

Read from the innermost call out. The compiler gives both spellings the same meaning.

```tachyon
fn double(x) { x * 2 }
fn square(x) { x * x }
fn add(x, y) { x + y }

fn main() { add(square(double(5)), 10) }
```

**Output**

```text
110
```

### Label the inputs

```tachyon
fn transfer(amount, from, to) {
    f"Move {amount} from {from} to {to}"
}

fn main() {
    print(transfer(amount: 5000, from: "Savings", to: "Current"))
    5000.transfer(from: "Savings", to: "Current")
}
```

**Output**

```text
Move 5000 from Savings to Current
Move 5000 from Savings to Current
```

This example prints a description. It moves no money. Input labels help distinguish two values of the same type. Each label must match the declared name at that position. The compiler rejects swapped labels. It evaluates each input once, left to right. Plain calls still work. The dot supplies the first input. Use labels on named user functions, including generics.

### Choose a function by its input labels

```tachyon
fn cost(x: Int, tax: Int) { x + tax }
fn cost(x: Int, rebate: Int) { x - rebate }

fn main() {
    print(cost(8, tax: 1))
    8.cost(rebate: 1)
}
```

**Output**

```text
9
7
```

The two functions share a name. The compiler checks the number, types and labels of their inputs. Here `cost(8, 1)` is ambiguous. Add `tax:` or `rebate:` to say which operation you want. Overloads need explicit input types and the same visibility in one module.

### Expand a scalar expression

```tachyon
macro fn shifted(x: Int) {
    let base = x + 1
    base * base
}

fn main() {
    let base = 10
    shifted(3) + base
}
```

**Output**

```text
26
```

Tachyon checks this macro where you define it. At the call, it evaluates each input once and gives each local its own storage. The macro's `base` is 4. The caller's `base` stays 10. Use `Int` and `Bool` for this form. See the [limits on macro bodies](language.md#expand-a-checked-expression).

## The basics

### Start here

Tachyon starts at `main()`. The braces enclose the code. Its final number, text or yes/no answer appears automatically.

```tachyon
fn main() { 42 }
```

**Output**

```text
42
```

### Names and comments

Use `let` to name a value once. Start a name with an ASCII letter or underscore. Later characters can also be digits. The compiler ignores the rest of a line after `//`.

```tachyon
fn main() {
    // Price in rupees
    let ticket_price = 100
    let count = 3
    ticket_price * count
}
```

**Output**

```text
300
```

### Changing a value

Use `var` when the value will change. Assign to the same name to replace the score. Its type stays the same. Choose a new name if another binding is still in scope.

```tachyon
fn main() {
    var score = 9
    score = score + 1
    score
}
```

**Output**

```text
10
```

### Read a compiler error

Run `./bin/tachyon demo.ty --check` to check a file without building an executable. If you define `price` and then type `prcie`, the compiler can suggest the name in scope.

```text
demo.ty:3:5
    prcie * 2
    ^^^^^
'prcie' isn't defined here. Did you mean 'price'?
```

The first line points to line 3, column 5. Columns count UTF-8 bytes from 1. The carets mark the name. If a character could change the alignment, the compiler marks the expression in place, like `>>>3?<<<`. Correct the spelling and run the check again. Errors that occur while the program runs, such as division by zero, currently omit the source location.

### Read standard input

`input()` reads one line of text. `print(value)` writes a string, number or boolean followed by a newline.

```tachyon
fn main() {
    print("What is your name?")
    let name = input()
    print(name)
}
```

**Input**

```text
Mira
```

**Output**

```text
What is your name?
Mira
```

`input()` and `input[String]()` keep spaces and remove the line ending (LF or CRLF). A blank line gives you `""`. The last line can end without a newline. Use `input("Your name? ")` to show a prompt before reading. Asking for another line after the input ends, or reading invalid UTF-8, stops the program with a message.

### Ask for a number or a yes-or-no answer

Put the type in brackets and an optional prompt in parentheses. The prompt leaves the cursor on the same line. The output below shows only what the program writes.

```tachyon
fn main() {
    let age = input[Int]("Age? ")
    print(age + 1)
    let again = input[Bool]("Play again? ")
    print(again)
}
```

**Input**

```text
29
true
```

**Output**

```text
Age? 30
Play again? true
```

`input[Int]()` accepts a decimal whole number with an optional `+` or `-`. Other integer types work too. For example, `input[UInt8]()` accepts 0 through 255. `input[Bool]()` accepts `true` or `false`. Both ignore spaces and tabs at the ends. A wrong format or an out-of-range number stops the program and explains the problem. Reading a floating-point number directly is unsupported.

### Handle bad input and return early

Use `read_input()` for text or `read_input[Int]()` for whole numbers when you want to handle a problem yourself. The call returns a `Result`. An `Ok` holds the value. An `Err` holds the reason.

```tachyon
fn next_age() -> Result[Int, String] {
    let age = read_input[Int]()?
    if age < 0 { return Err("Age cannot be negative.") }
    Ok(age + 1)
}

fn main() {
    for attempt in 1 to 3 {
        match next_age() {
            Ok(n) => print(n)
            Err(reason) => print(reason)
        }
    }
}
```

**Input**

```text
oops
-3
29
```

**Output**

```text
integer
Age cannot be negative.
30
```

The `?` takes the value from `Ok`. With `Err`, it returns the error immediately. Give the enclosing function a `Result` return type with the same error type. `return value` leaves the function at that line. A bare `return` leaves a function with no result. The compiler releases owned temporaries on both paths.

If you change `next_age` to return `Result[Int, Bool]`, the compiler underlines `read_input[Int]()?`. The reader returns a `String` error, but `next_age` promises a `Bool` error. Keep the error type as `String` or use `match` to handle the error yourself. When a helper passes on the result of another call unchanged, the diagnostic can follow up to eight such calls back to the declared result. It stops at a branch.

Both readers accept the same prompt and input types. The recoverable reader reports `integer`, `boolean`, `overflow`, `utf8`, `read` or `eof`. A blank line is valid text. End of file is a separate result.

### Build text

```tachyon
fn main() {
    let label = concat("Total ", text_int(20000))
    print(label)
    print(text_slice(label, 6, 11))
    join_text(["tea", ", ", "coffee"])
}
```

**Output**

```text
Total 20000
20000
tea, coffee
```

`text_int` converts an Int to decimal text. `concat` combines two strings. `join_text` combines a list or slice of strings in one allocation for the output. `text_slice` takes a start byte and an exclusive end byte. Both must fall on UTF-8 character boundaries. Invalid offsets stop the program.

### Arguments and files

```sh
./bin/tachyon run examples/report -- examples/report/orders.csv daily.csv
```

Here `arg(0)` returns the orders path and `arg(1)` returns the report path. Open the input with `open_file(path)`. Read one line at a time with `read_line(file)`. Use `write_file(output, text, file)` to guard against overwriting the open input. Each operation returns a `Result`. The last owner closes the file, including on an early return.

See [arguments and files](files.md) for a complete program, error codes and limits. These calls support macOS, Linux and Android command-line targets. The Windows and iOS targets reject file and argument calls.

### Read raw bytes

For binary data, reserve space with `workspace` and call `readin`. The input bytes go into that space. The return value is the number of bytes read.

```tachyon
fn main() {
    workspace(8)
    print("What is your name?")
    let count = readin(0, 64)
    send(0, count)
    quit(0)
}
```

**Input**

```text
Mira
```

**Output**

```text
What is your name?
Mira
```

Eight words hold 64 bytes. This example reads one chunk of up to 64 bytes at offset zero. `send` writes those same bytes, including the newline from the input. `quit(0)` exits successfully without printing an extra number. For longer streams, repeat the read until it returns zero. See [building tools](#building-tools-in-tachyon) for byte operations.

### Whole numbers and arithmetic

Parentheses group the sum. Multiplication, division and remainder come before addition and subtraction. If a calculation exceeds the range of a signed 64-bit `Int`, the program stops.

```tachyon
fn main() { (10 + 2) * 3 - 1 }
```

**Output**

```text
35
```

### Division and remainder

Seventeen makes three groups of five with two left over. Integer division rounds towards zero. A zero after `/` or `%` stops the program.

```tachyon
fn main() {
    print(17 / 5)
    print(17 % 5)
    print(-7 / 3)
}
```

**Output**

```text
3
2
-2
```

### Text and equality

Write UTF-8 text between double quotes. Use `==` to check if two strings match. Each `print` adds a line break.

```tachyon
fn main() {
    let item = "Tea"
    print("Tea costs ₹20")
    print(item == "Tea")
}
```

**Output**

```text
Tea costs ₹20
true
```

### Quotes and line breaks

Use `\"` for a quote, `\n` for a line break and `\\` for a backslash. Keep the string itself on one source line.

```tachyon
fn main() {
    print("Say \"hello\"\nThen wave")
}
```

**Output**

```text
Say "hello"
Then wave
```

### Yes or no

A `Bool` is true or false. Use `and` when both checks must pass, `or` when either can pass, and `not` to reverse an answer.

```tachyon
fn main() {
    let paid = true
    let cancelled = false
    paid and not cancelled
}
```

**Output**

```text
true
```

### Comparisons

Use `==` for equal, `!=` for different, and `<`, `<=`, `>` or `>=` to compare numbers. A single `=` gives a name a value.

```tachyon
fn main() {
    let age = 21
    age >= 18 or age == 17
}
```

**Output**

```text
true
```

### Stop as soon as you know

The first check fails, so the division never runs. With `or`, the second check is skipped when the first succeeds.

```tachyon
fn main() {
    let people = 0
    people != 0 and 12 / people >= 1
}
```

**Output**

```text
false
```

### Choose a price

Only the chosen branch runs. When an if gives you a value, both branches must produce the same type.

```tachyon
fn main() {
    let count = 12
    let rate = if count >= 10 {
        80
    } else {
        100
    }
    rate * count
}
```

**Output**

```text
960
```

### More than two choices

Tachyon checks conditions in order. The first one that matches gives the answer.

```tachyon
fn main() {
    let n = -4
    if n < 0 { -1 }
    else if n == 0 { 0 }
    else { 1 }
}
```

**Output**

```text
-1
```

## Numbers and precision

Whole number literals start as `Int`. A decimal point or an exponent, as in `1.5` or `1e3`, gives a literal the type `Float64`. Smaller types limit the allowed range or round the answer. Each number occupies a 64-bit slot, including in a tensor.

### Decimal arithmetic

Multiply 2.5 by 1.5 to get 3.75. Floating-point values can approximate fractions. For exact rupee amounts, use whole paise.

```tachyon
fn main() {
    let width = 2.5
    let height = 1.5
    width * height
}
```

**Output**

```text
3.75
```

### Signed whole numbers

A signed number can be negative. The digits in the type give its bit width. `Int64` is another spelling of `Int`. The smallest type, `Int8`, accepts −128 through 127.

```tachyon
fn main() {
    print(Int8(-128))
    print(Int16(-1000))
    print(Int32(70000))
    print(Int64(5000000000))
}
```

**Output**

```text
-128
-1000
70000
5000000000
```

### Add a sequence safely

Use the ordinary loop. Here `to` includes 5. The result is 2 + 4 + 6 + 8 + 10.

```tachyon
fn twice_sum(n: Int) {
    var total = 0
    for i in 1 to n { total = total + 2 * i }
    total
}

fn main() { twice_sum(5) }
```

**Output**

```text
30
```

In production, [Vulcan](vulcan.md) can replace some loops with a short calculation, even when it learns the count at runtime. It checks the input range first. It keeps the checked loop when a shortcut could change the answer or skip an error. A short expression like `a * b + c * d` can keep both products in processor registers.

### Unsigned whole numbers

Unsigned numbers start at zero. Each line shows the largest value allowed for that type. Going outside the range causes an error.

```tachyon
fn main() {
    print(UInt8(255))
    print(UInt16(65535))
    print(UInt32(4294967295))
}
```

**Output**

```text
255
65535
4294967295
```

### Choose a floating-point type

All five types can represent 1.5 exactly. `BFloat16` covers a wider range than `Float16` with less precision. `Float8` uses the E5M2 format. `Float` means `Float64`.

```tachyon
fn main() {
    print(Float64(1.5))
    print(Float32(1.5))
    print(Float16(1.5))
    print(BFloat16(1.5))
    print(Float8(1.5))
}
```

**Output**

```text
1.5
1.5
1.5
1.5
1.5
```

### See rounding happen

Near 1, adjacent Float8 values include 1 and 1.25. The halfway value 1.125 rounds to 1. Float32 keeps 1.125 exactly.

```tachyon
fn main() {
    print(Float32(1.125))
    print(Float8(1.125))
}
```

**Output**

```text
1.125
1.0
```

### Convert decimals to integers

Conversion to an integer drops the fractional part towards zero. The resulting number has to fit in the chosen type.

```tachyon
fn main() {
    print(Int8(2.75))
    print(Int8(-2.75))
}
```

**Output**

```text
2
-2
```

## Calls and types

Pass the value as the first input or write it before a dot. Both forms call the same function, with inputs evaluated once from left to right.

### Ordinary call

Define a function with `fn`, then call it by name. The final expression inside the function gives its answer.

```tachyon
fn square(x) { x * x }

fn main() { square(5) }
```

**Output**

```text
25
```

### Dot call with another input

The 5 becomes the first input. The 3 is the second. This means `add(5, 3)`.

```tachyon
fn add(x, y) { x + y }

fn main() { 5.add(3) }
```

**Output**

```text
8
```

### Use both spellings

Square 3, then add 2. The same calculation is `add(square(3), 2)`.

```tachyon
fn square(x) { x * x }
fn add(x, y) { x + y }

fn main() { square(3).add(2) }
```

**Output**

```text
11
```

### What the dot applies to

A dot applies first. Parentheses let you call a function on the whole sum or on a negative number.

```tachyon
fn square(x) { x * x }

fn main() {
    print(2 + 3.square())
    print((2 + 3).square())
    print(-2.square())
    print((-2).square())
}
```

**Output**

```text
11
25
-4
4
```

### Declare a type

The colon labels an input or a local value. The arrow labels the result. Here the function takes a whole number and answers yes or no.

```tachyon
fn adult(age: Int) -> Bool {
    age >= 18
}

fn main() {
    let age: Int = 20
    adult(age)
}
```

**Output**

```text
true
```

### Work with a list of numbers

`List[Int]` means a list of whole numbers. Ordinary functions infer input types from calls. Write `x: Int` to require a whole number. A recursive call needs a return annotation when the compiler cannot determine its result from a base case or other type information.

```tachyon
fn total(xs: List[Int]) -> Int {
    xs.sum()
}

fn main() { total([8, 12, 5]) }
```

**Output**

```text
25
```

### When does a recursive function need an arrow?

The arrow in `fn square(x: Int) -> Int` promises a whole number as the result. Leave it out when the result is clear. Here the last branch tells the compiler what the first branch will eventually return. A singleton list or `Some(value)` also works when the element is a simple local or literal.

```tachyon
fn collect(n, word) {
    if n > 0 { collect(n - 1, word) } else { [word] }
}

fn main() { collect(3, "ready").first() }
```

**Output**

```text
ready
```

In `fn spin(n) { spin(n) }`, no call supplies an answer. Tachyon now rejects this direct cycle and unannotated chains that only call each other. Give the function a stopping case. If it should keep running, declare the result type explicitly. A type declaration does not prove the function stops.

### A function that prints

A `Unit` function finishes without giving back a value. A final `print`, assignment or loop leaves no extra result for `main` to display.

```tachyon
fn greet(name: String) -> Unit {
    print(name)
}

fn main() { greet("Mira") }
```

**Output**

```text
Mira
```

### Calling a function from itself

Add 3, then 2, then 1. Stop at zero. A direct self call in the final position reuses the current stack frame.

```tachyon
fn sum(n, total) {
    if n == 0 { total }
    else { sum(n - 1, total + n) }
}

fn main() { sum(3, 0) }
```

**Output**

```text
6
```

## Newline rules

Braces mark blocks. Indentation is up to you. Write one complete step per line. No semicolon is needed at the end of a line.

### A complete line ends a step

The minus sign starts a new expression because the previous line is complete.

```tachyon
fn main() {
    let value = 5
    -value
}
```

**Output**

```text
-5
```

### Finish a calculation on the next line

An operator at the end of the line needs another input. Put the operator before the line break.

```tachyon
fn main() {
    let price = 50
    let total = price *
        3
    total
}
```

**Output**

```text
150
```

### Stay inside parentheses

Inside parentheses, an expression can continue even when the operator starts the next line.

```tachyon
fn main() {
    let total = (80
        + 20
        - 5)
    total
}
```

**Output**

```text
95
```

### Stay inside brackets

Inside the brackets, 8 minus 3 is one item. Use commas to separate the items.

```tachyon
fn main() {
    let scores = [
        8
        - 3,
        7
    ]
    scores.sum()
}
```

**Output**

```text
12
```

### Subtract across two lines

```tachyon
fn charge(total, discount) {
    total -
        discount
}

fn main() { charge(100, 20) }
```

**Output**

```text
80
```

If you put the minus at the start of the second line after a complete numeric expression, the first number would be discarded. The compiler stops and shows how to fix it. Use parentheses around a multiline calculation or leave the operator at the end of the first line. A separate negative result is still valid after a declaration, assignment, print or explicit statement separator.

### Continue a chain

A leading dot continues the previous line. Square 3 to get 9. Square 9 to get 81.

```tachyon
fn square(x) { x * x }

fn main() {
    3
        .square()
        .square()
}
```

**Output**

```text
81
```

### Two steps on one line

A semicolon can separate two steps on the same line. Leave it off the final result. Short bindings like `let n = 3 n + 2` also work. A newline makes the boundary easier to see.

```tachyon
fn main() { let n = 3; n + 2 }
```

**Output**

```text
5
```

### Leave a comment in a calculation

The compiler ignores the comments. It sees that the plus sign still needs a value, so it reads the next line.

```tachyon
fn main() {
    let amount = 20 + // tea
        30            // coffee
    amount
}
```

**Output**

```text
50
```

## Loops

A range with `to` includes the end if a step lands on it. With `until`, stop before the end. The step defaults to 1. A step of zero stops the program with an error. The start, end and step are read once.

### Include the end

Count from 1 through 5. A final loop prints only the lines you ask it to print.

```tachyon
fn main() {
    for n in 1 to 5 {
        print(n)
    }
}
```

**Output**

```text
1
2
3
4
5
```

### Stop before the end

Stop just before 5. This is useful when the last valid position is one less than a collection’s length.

```tachyon
fn main() {
    for n in 1 until 5 {
        print(n)
    }
}
```

**Output**

```text
1
2
3
4
```

### Keep a running value

Start with 2. Each turn multiplies the current value by 3, adds 1 and keeps the remainder after dividing by 7. The four results are 0, 1, 4 and 6. A loop with zero turns leaves the starting value alone.

```tachyon
fn advance(seed, turns) {
    var n = seed
    for i in 0 until turns {
        n = (n * 3 + 1) % 7
    }
    n
}

fn main() {
    print(advance(2, 4))
    print(advance(2, 0))
    advance(-3, 1)
}
```

**Output**

```text
6
2
-1
```

The last call takes the remainder of `-8` divided by 7. In Tachyon the remainder keeps the sign of the number being divided.

Write ordinary checked arithmetic in both modes. In production, [Vulcan](vulcan.md#integer-loops) can keep values in registers or combine several turns when it can show that every intermediate operation fits. An overflow in `n * 3` still stops the program, even if a later remainder would be small.

### Skip by two

Add 2 each time. The next value after 9 would be 11, so the loop stops.

```tachyon
fn main() {
    for n in 1 to 10 step 2 {
        print(n)
    }
}
```

**Output**

```text
1
3
5
7
9
```

### Count down

Use a negative step to move towards a smaller number. If the step points away from the end, the loop runs zero times.

```tachyon
fn main() {
    for n in 5 to 1 step -1 {
        print(n)
    }
}
```

**Output**

```text
5
4
3
2
1
```

### Visit each item

Visit each price in order and keep a running total. The name price exists only inside the loop. Each loop reads its original collection even if you assign a new one to the same variable.

```tachyon
fn main() {
    var total = 0
    for price in [20, 30, 10] {
        total = total + price
    }
    total
}
```

**Output**

```text
60
```

### Generate one value at a time

```tachyon
fn main() {
    var sum = 0
    for square in generate(10, fn(i) { i * i }) {
        if square > 4 { break }
        sum = sum + square
    }
    sum
}
```

**Output**

```text
5
```

The generator starts at index 0. It produces 0, 1, 4 and 9. The loop stops at 9 and adds only the first three values. It never builds a list. The count is checked once. A nonpositive count gives no values. An early exit releases the current item. Use a named closure to capture values from outside the loop.

### Repeat while a condition holds

Check before every turn. Lower count each time so the loop eventually stops.

```tachyon
fn main() {
    var count = 3
    while count > 0 {
        print(count)
        count = count - 1
    }
}
```

**Output**

```text
3
2
1
```

### Skip or stop

Skip 2 with continue. Stop the loop at 4 with break. A guard that only controls the loop can omit else.

```tachyon
fn main() {
    for n in 1 to 6 {
        if n == 2 { continue }
        if n == 4 { break }
        print(n)
    }
}
```

**Output**

```text
1
3
```

### Nested loops

Break ends only the innermost loop. Each row still prints two values.

```tachyon
fn main() {
    for row in 1 to 2 {
        for col in 1 to 3 {
            if col == 3 { break }
            print(10 * row + col)
        }
    }
}
```

**Output**

```text
11
12
21
22
```

## Lists, arrays and slices

A list can grow or shrink. An array keeps its length. Slices share the original items in lists, arrays and deques. A byte slice copies the selected bytes into a slice of whole numbers. Updates give you a new value and keep the old one intact.

### List and index

Positions start at 0. Brackets give you an Option. The first score is 7, so Some(n) runs. Change 0 to 10 to see the missing case.

```tachyon
fn main() {
    let scores: List[Int] = [7, 9, 4]
    print(scores.len())
    match scores[0] {
        Some(n) => print(n),
        None => print("No score")
    }
}
```

**Output**

```text
3
7
```

### Grow and shrink a list

Push adds an item to the end. Pop returns the shorter list after removing the last item. The original keeps its two items. Check the length before popping from a list that could be empty.

```tachyon
fn main() {
    let original = [10, 20]
    let more = original.push(30)
    print(original.len())
    print(more.sum())
    print(more.pop().sum())
}
```

**Output**

```text
2
60
30
```

### Start empty and add text

Give an empty list a type when it should hold something other than whole numbers. Append adds at the end, like push. Prepend adds at the front.

```tachyon
fn main() {
    let names: List[String] = []
    let team = names.append("Ali")
        .prepend("Mira")
    print(team.first())
    print(team.last())
}
```

**Output**

```text
Mira
Ali
```

### Convert between collections

Make a list from an array to add a fourth item. `xs.at(3)` reads the fourth item directly. It stops the program if the position is missing. Even built-in calls like `len(xs)` can be written as `xs.len()`.

```tachyon
fn main() {
    let a = array([3, 6, 9])
    let xs = list(a).push(12)
    print(xs.at(3))
    print(len(xs))
}
```

**Output**

```text
12
4
```

### Keep the latest version

Use `var` to replace the list after each change. `sum` adds up all the numbers.

```tachyon
fn main() {
    var scores = [7, 9]
    scores = scores.push(4)
    scores.sum()
}
```

**Output**

```text
20
```

### Build a long list

```tachyon
fn main() {
    var scores: List[Int] = []
    for i in 1 to 10000 { scores = scores.push(i) }
    let old = scores
    scores = scores.push(0)
    print(old.len())
    scores.len()
}
```

**Output**

```text
10000
10001
```

Tachyon can reserve extra space as an integer list grows. If the next change would affect a saved copy or a slice, Tachyon keeps the old data intact.

### Fixed-size array

Update replaces the first item in a new array. Both arrays still have three items.

```tachyon
fn main() {
    let a: Array[Int] = array([1, 2, 3])
    let b = a.update(0, 9)
    print(a.at(0))
    print(b.at(0))
    print(b.len())
}
```

**Output**

```text
1
9
3
```

### Slice a list

Start at position 1 and stop before position 3. This view contains 9 and 4. You can also write `scores[1..3]` or `scores.slice(1, 3)`.

```tachyon
fn main() {
    let scores = [7, 9, 4, 6]
    let part: Slice[Int] = scores[1 until 3]
    print(part.at(0))
    print(part.sum())
}
```

**Output**

```text
9
13
```

### Choose a fallback

The list has no item at position 10. Use `get_or` when a sensible default exists. Tachyon evaluates the default even when it finds the item.

```tachyon
fn main() {
    let scores = [7, 9]
    scores.get_or(10, -1)
}
```

**Output**

```text
-1
```

### Check whether an item exists

Writing `scores.get(1)` is the same as `scores[1]`. Both return an Option. Some carries the item. None tells you it was missing, so you can decide what to do.

```tachyon
fn main() {
    let scores = [7, 9]
    match scores.get(1) {
        Some(value) => value,
        None => 0
    }
}
```

**Output**

```text
9
```

### Store bytes

Each byte must be between 0 and 255. Tachyon checks the range and packs each value into a single byte.

```tachyon
fn main() {
    let data: Bytes = bytes([0, 65, 255])
    print(data.at(1))
    print(data.len())
}
```

**Output**

```text
65
3
```

### Read packed bytes

Read the three byte values, then add 66 and 67. Position 3 is outside the slice.

```tachyon
fn main() {
    let data = bytes([65, 66, 67])
    for n in data { print(n) }
    data[1 until 3].sum()
}
```

**Output**

```text
65
66
67
133
```

### Update a list without changing a view

The updated list starts with 1. The view still sees 9 because it refers to the original list.

```tachyon
fn main() {
    let xs = [9, 8, 7]
    let view = xs[0 until 2]
    let ys = xs.update(0, 1)
    print(ys.at(0))
    print(view.at(0))
}
```

**Output**

```text
1
9
```

## Memory and ownership

Tachyon asks the operating system for memory as needed. The compiler inserts instructions to release temporary results, replaced values and local values when their block ends. The runtime reuses small blocks and can return unused pages to the operating system. Shared collection values are immutable and cannot form reference cycles.

### Share a list safely

The two names initially share a list. Updating `scores` creates a new list while `saved` keeps the original. Tachyon counts how many owners each list has and releases its storage when the last owner goes away. If only `scores` owns a list, an update can reuse the buffer.

```tachyon
fn main() {
    var scores = [10, 20, 30]
    let saved = scores
    scores = scores.update(1, 50)
    print(saved.at(1))
    print(scores.at(1))
}
```

**Output**

```text
20
50
```

### Return a slice from a function

The local name `xs` goes away when `middle` finishes. The slice still needs the original storage for 20 and 30, so it keeps that storage alive. Even a small view can keep a large list in memory.

```tachyon
fn middle() -> Slice[Int] {
    let xs = [10, 20, 30, 40]
    xs[1 until 3]
}

fn main() {
    let part = middle()
    part.sum()
}
```

**Output**

```text
50
```

### Release temporary work in a loop

Each turn needs one pair. Its storage becomes available for reuse when that turn ends. Only the running total carries over. You can also leave a loop with break or skip ahead with continue.

```tachyon
fn main() {
    var total = 0
    for n in 1 to 3 {
        let pair = [n, n + 1]
        total = total + pair.sum()
    }
    total
}
```

**Output**

```text
15
```

### Allocate a large tensor

Each Int here occupies eight bytes, so the 100,000 cells need 800,000 bytes plus storage for the tensor’s shape and other metadata. A failed allocation stops the program with an error.

```tachyon
fn main() {
    let values = fill(7, [100000])
    values.at(99999)
}
```

**Output**

```text
7
```

## Maps, sets and queues

Choose a map to find values by key, a set to avoid duplicates, a deque for either end, and a heap for the lowest value first. Map keys and set members can be whole numbers, strings or booleans.

### Find a value by key

Tea has a price. Juice is missing. Use has or get_or when the key might be absent. Brackets return Some(price) or None. Use `menu.at("tea")` only when a missing key should stop the program.

```tachyon
fn main() {
    let menu = {"tea": 20, "coffee": 30}
    match menu["tea"] {
        Some(price) => print(price),
        None => print("Missing")
    }
    print(menu.has("juice"))
    print(menu.get_or("juice", 0))
}
```

**Output**

```text
20
false
0
```

### Change a map

Put adds or replaces a price. If a key appears twice, the last price wins. Delete removes a key. The new menu has one entry.

```tachyon
fn main() {
    let menu = {"tea": 20, "coffee": 30}
    let next = menu.put("tea", 25)
    let small = next.delete("coffee")
    print(small.at("tea"))
    print(small.len())
}
```

**Output**

```text
25
1
```

### Map keys and values

Use `keys()` to get the names and `values()` to get the prices. The two prices add up to 50.

```tachyon
fn main() {
    let menu = {"tea": 20, "coffee": 30}
    print(menu.keys().len())
    print(menu.values().sum())
}
```

**Output**

```text
2
50
```

### Loop over map keys

The map connects each string to a whole number. Each turn gives you a key. Look up its price and add it to the total.

```tachyon
fn main() {
    let menu: Map[String, Int] = {
        "tea": 20, "coffee": 30
    }
    var total = 0
    for item in menu {
        total = total + menu.at(item)
    }
    total
}
```

**Output**

```text
50
```

### Set of distinct values

A set stores each value once. Sets and maps preserve insertion order. Add 3 and remove 1 to leave the values 2 and 3.

```tachyon
fn main() {
    let ids: Set[Int] = set([1, 1, 2])
    let next = ids.insert(3).remove(1)
    print(ids.len())
    print(next.contains(2))
    print(next.contains(1))
}
```

**Output**

```text
2
true
false
```

### Add at either end

A deque is a queue with two ends. Read the front or back without removing anything.

```tachyon
fn main() {
    let q: Deque[Int] = deque([2])
        .push_front(1)
        .push_back(3)
    print(q.front())
    print(q.back())
}
```

**Output**

```text
1
3
```

### Remove from either end

Remove 1 from the front and 3 from the back. The new queue contains only 2. Check the length before taking an item.

```tachyon
fn main() {
    let q = deque([1, 2, 3])
    let middle = q.pop_front().pop_back()
    middle.front()
}
```

**Output**

```text
2
```

### Smallest number first

A min-heap keeps the smallest number at the top. Peek reads it. Pop returns a new heap without it. Iterating over the heap visits its internal order. Repeatedly use peek and pop to get sorted order.

```tachyon
fn main() {
    let jobs: Heap[Int] = heap([4, 1]).push(2)
    print(jobs.peek())
    print(jobs.pop().peek())
}
```

**Output**

```text
1
2
```

### Choose a type for an empty collection

Use brackets in the type name to show what goes inside. Empty collections otherwise default to whole numbers.

```tachyon
fn main() {
    let names: Set[String] = set()
    let scores: Map[String, Int] = {}
    print(names.insert("Mira").len())
    scores.put("Mira", 9).at("Mira")
}
```

**Output**

```text
1
9
```

### Run jobs in order

Start with the lowest number. Remove it and repeat until the queue is empty.

```tachyon
fn main() {
    var jobs = heap([3, 1, 2])
    while jobs.len() > 0 {
        print(jobs.peek())
        jobs = jobs.pop()
    }
}
```

**Output**

```text
1
2
3
```

## Tuples, records and enums

Use a tuple for a few related values, a record for named fields and an enum to choose one of several cases.

### Unpack a tuple

A tuple groups values by position. A tuple index must be a whole number written in the code. Tachyon checks the position before it runs, so no Option is needed. Unpacking gives each one a name.

```tachyon
fn main() {
    let point = (3, 4)
    let (x, y) = point
    x * x + y * y
}
```

**Output**

```text
25
```

### Use different types together

Read the first item with a fixed position. Use an underscore to skip an item when unpacking.

```tachyon
fn main() {
    let item: Tuple[String, Int] = ("tea", 20)
    let (_, price) = item
    print(item[0])
    print(price)
}
```

**Output**

```text
tea
20
```

### Define and read a record

Point names a type with two fields. The expression p.x reads a stored value. A call such as p.distance() would need a function named distance.

```tachyon
type Point { x: Int, y: Int }

fn main() {
    let p = Point(x: 3, y: 4)
    p.x + p.y
}
```

**Output**

```text
7
```

### Change one field

Copy the fields of p into a new point, then set x to 3. The new y is still 2.

```tachyon
type Point { x: Int, y: Int }

fn main() {
    let p = Point(x: 1, y: 2)
    let next = Point(..p, x: 3)
    print(p.x)
    print(next.x + next.y)
}
```

**Output**

```text
1
5
```

### Accept a record in a function

The function takes an Order and returns the amount paid. The dot passes the whole record as its first input.

```tachyon
type Order { total: Int, paid: Bool }
fn revenue(o: Order) -> Int {
    if o.paid { o.total } else { 0 }
}

fn main() {
    let tea = Order(total: 50, paid: true)
    tea.revenue()
}
```

**Output**

```text
50
```

### Choose an enum case

Each status represents exactly one choice. Failed also carries a message. Match decides what to do with each choice.

```tachyon
enum Status {
    Pending, Paid, Failed(String)
}

fn main() {
    let status = Failed("Declined")
    match status {
        Pending => "Wait",
        Paid => "Ship",
        Failed(reason) => reason
    }
}
```

**Output**

```text
Declined
```

### Use a default case

Check for zero first. The underscore accepts any remaining value. If a match on a Boolean, option, result or enum misses a case, the compiler names a missing case. For example, if a result only handles `Ok(value)`, add `Err(reason) => ...` with an expression that explains or propagates the failure.

```tachyon
fn main() {
    let n = 6
    match n {
        0 => "zero",
        _ => "another number"
    }
}
```

**Output**

```text
another number
```

## Missing values and errors

Use `Option` for a value that might be missing. Use `Result` when you want to explain what went wrong. A match must cover every possibility.

### An absent key

The menu has no milk. The lookup gives `None`, so this program chooses −1. If the menu had milk, `Some(n)` would hold its price.

```tachyon
fn main() {
    let menu = {"tea": 20}
    let price: Option[Int] = menu["milk"]
    match price {
        Some(n) => n,
        None => -1
    }
}
```

**Output**

```text
-1
```

### A successful result

The first type describes a success. The second describes a failure. This time we got 7, so the first branch runs.

```tachyon
fn main() {
    let answer: Result[Int, String] = Ok(7)
    match answer {
        Ok(n) => n + 1,
        Err(reason) => -1
    }
}
```

**Output**

```text
8
```

### Explain a failure

A negative number gives an error message. The caller chooses how to handle it. Try changing the input to 12 to see the other branch.

```tachyon
fn check_age(n: Int) -> Result[Int, String] {
    if n < 0 { Err("Negative age") }
    else { Ok(n) }
}

fn main() {
    match check_age(-1) {
        Ok(n) => print(n),
        Err(reason) => print(reason)
    }
}
```

**Output**

```text
Negative age
```

### Look up a record safely

A map can hold a whole record. Once Some tells you the item exists, you can read its price.

```tachyon
type Item { price: Int }

fn main() {
    let stock = {"tea": Item(price: 20)}
    match stock["tea"] {
        Some(item) => item.price,
        None => 0
    }
}
```

**Output**

```text
20
```

## Functions on collections

Pass a function by name when another operation should call it for you. Map and filter each produce a new list. Fold combines the items into one answer.

### Map each item

Square each number to get 1, 4 and 9. Then add them together. Write square without parentheses when passing the function itself.

```tachyon
fn square(x) { x * x }

fn main() { [1, 2, 3].map(square).sum() }
```

**Output**

```text
14
```

### Filter a list

Keep the even numbers 2 and 4 and add them.

```tachyon
fn even(n: Int) -> Bool { n % 2 == 0 }

fn main() {
    let numbers = [1, 2, 3, 4]
    numbers.filter(even).sum()
}
```

**Output**

```text
6
```

### Fold into one result

Start at 0. Call add with the running total and the next number. The totals are 1, 3 and 6.

```tachyon
fn add(x, y) { x + y }

fn main() { [1, 2, 3].fold(0, add) }
```

**Output**

```text
6
```

### Combine three steps

Keep 2 and 4, square them to get 4 and 16, then add the squares.

```tachyon
fn even(n: Int) -> Bool { n % 2 == 0 }
fn square(x) { x * x }

fn main() {
    [1, 2, 3, 4]
        .filter(even)
        .map(square)
        .sum()
}
```

**Output**

```text
20
```

### Add up paid orders

Keep the two paid orders. Read their totals, 20 and 30, then add them. The unpaid order contributes nothing.

```tachyon
type Order { total: Int, paid: Bool }
fn paid(o: Order) -> Bool { o.paid }
fn total(o: Order) -> Int { o.total }

fn main() {
    let orders = [
        Order(total: 20, paid: true),
        Order(total: 50, paid: false),
        Order(total: 30, paid: true)
    ]
    orders.filter(paid).map(total).sum()
}
```

**Output**

```text
50
```

## Tensors and shapes

A tensor holds values of one type. Its rank counts the axes. Its shape lists the sizes of those axes. A table with two rows and three columns has rank 2 and shape `[2, 3]`. Positions and axes start at zero.

### A scalar has rank zero

A single value has no axes. It needs no index, so the call to at has empty parentheses.

```tachyon
fn main() {
    let ready = tensor(true)
    print(ready.rank())
    print(ready.at())
}
```

**Output**

```text
0
true
```

### A vector has one axis

There is one axis of length three. Index 1 selects the second score. A vector of length one still has one axis.

```tachyon
fn main() {
    let scores = tensor([8, 4, 3])
    print(scores.rank())
    print(scores.dim(0))
    print(scores.at(1))
}
```

**Output**

```text
1
3
4
```

### Build a grid

There are two rows and three columns. The second row starts with 4. Every row must have the same number of values.

```tachyon
fn main() {
    let a = tensor([[1, 2, 3], [4, 5, 6]])
    print(a.rows())
    print(a.cols())
    print(a.at(1, 0))
}
```

**Output**

```text
2
3
4
```

### Read a three-dimensional tensor

Think of two tables. Pick a table, a row and a column. You can pass the positions separately or in a list. Each axis needs one valid index.

```tachyon
fn main() {
    let a = tensor([
        [[1, 2], [3, 4]],
        [[5, 6], [7, 8]]
    ])
    print(a.rank())
    print(a.at(1, 0, 1))
    print(a.at([0, 1, 0]))
}
```

**Output**

```text
3
6
3
```

### Build a shape at runtime

A four-axis tensor has 2 × 3 × 4 × 5 cells. Fill puts 9 in each cell. The shape is a list you can loop over. For more axes, add sizes to the list.

```tachyon
fn main() {
    let sizes = [2, 3, 4, 5]
    let data = fill(9, sizes)
    print(data.rank())
    print(data.len())
    for size in data.shape() {
        print(size)
    }
}
```

**Output**

```text
4
120
2
3
4
5
```

### Choose the number of axes in a loop

Each turn adds one axis of length 1 and one index of 0. The tensor has 12 axes and still contains just one value. A list lets you pass many positions in one function input.

```tachyon
fn main() {
    var sizes: List[Int] = []
    var index: List[Int] = []
    for n in 1 to 12 {
        sizes = sizes.push(1)
        index = index.push(0)
    }
    let a = fill(42, sizes)
    print(a.rank())
    print(a.at(index))
}
```

**Output**

```text
12
42
```

### An empty axis

This table has zero rows and three columns. It has two axes and no elements. There is no valid index to read.

```tachyon
fn main() {
    let data = fill(1, [0, 3])
    print(data.rank())
    print(data.len())
}
```

**Output**

```text
2
0
```

### Reshape a list

A plain `Tensor` holds Int values. Fill a two-by-two grid row by row. The number of values must equal rows times columns.

```tachyon
fn main() {
    let a: Tensor = reshape([1, 2, 3, 4], 2, 2)
    a.at(1, 0)
}
```

**Output**

```text
3
```

### Rearrange an existing tensor

Reshape changes the way you index the same six values. The data stays in the same order. The original tensor remains usable.

```tachyon
fn main() {
    let a = tensor([1, 2, 3, 4, 5, 6])
    let b = a.reshape([2, 3])
    print(b.at(1, 0))
    print(a.at(3))
}
```

**Output**

```text
4
4
```

### Transpose and flatten

Transpose reverses the axes. On a table, it swaps rows and columns. Flatten gives a list in the new order, [1, 3, 2, 4].

```tachyon
fn main() {
    let a = tensor([[1, 2], [3, 4]])
    let b = a.transpose().flatten()
    b.at(1)
}
```

**Output**

```text
3
```

### Move an axis

The last axis comes first. The new shape is [4, 2, 3]. List each original axis number exactly once.

```tachyon
fn main() {
    let a = fill(1, [2, 3, 4])
    let b = a.permute([2, 0, 1])
    for size in b.shape() { print(size) }
}
```

**Output**

```text
4
2
3
```

## Typed tensors

Put the element type first and optional sizes after it. `Tensor[Float32]` allows different shapes. `Tensor[Float32, 2, 2]` requires two rows and two columns. Sizes are checked when the tensor is built or passed to a typed function.

### Specify the type and shape

The last cell contains 4.5. Float32 specifies the precision of every entry. A different shape would fail the check.

```tachyon
fn main() {
    let a: Tensor[Float32, 2, 2] = tensor([
        [1.5, 2.0],
        [3.0, 4.5]
    ])
    a.at(1, 1)
}
```

**Output**

```text
4.5
```

### Require a particular input shape

This function expects one axis containing exactly two Int values. Passing a tensor with three entries would fail the shape check.

```tachyon
fn total(pair: Tensor[Int, 2]) -> Int {
    pair.sum()
}

fn main() {
    let row = tensor([40, 60])
    total(row)
}
```

**Output**

```text
100
```

### Check the range of every entry

Every value must fit in Int8. Replacing 127 with 128 would fail the range check. An Int8 cast alone does no automatic scaling or calibration.

```tachyon
fn main() {
    let a: Tensor[Int8, 2, 2] = reshape(
        [-3, 0, 7, 127], [2, 2]
    )
    a.at(1, 1)
}
```

**Output**

```text
127
```

### Convert a tensor

The dot call converts every number. You can also write `Float32(a)`. Narrower types apply rounding or range checks. UInt8 uses one byte per tensor cell and Float32 uses four. Other types currently use eight.

```tachyon
fn main() {
    let a = tensor([1, 2, 3])
    let b = a.Float32()
    print(b.at(1))
    print(a.at(1))
}
```

**Output**

```text
2.0
2
```

### Store text

The final position in the second row of the first table holds the same text as the other 23 cells.

```tachyon
fn main() {
    let labels: Tensor[String] = fill(
        "ready", [2, 3, 4]
    )
    labels.at(0, 1, 3)
}
```

**Output**

```text
ready
```

### Store records

Each cell holds a Point. Read the second one and then its x field. You can store, reshape and index records. Numeric operations require numbers.

```tachyon
type Point { x: Int, y: Int }

fn main() {
    let data: Tensor[Point] = tensor([
        Point(x: 3, y: 4),
        Point(x: 5, y: 6)
    ])
    data.at(1).x
}
```

**Output**

```text
5
```

### Store a whole list in a cell

Use fill to repeat a list as a single value. The three cells share the same immutable list. Passing nested lists to tensor would describe several axes instead.

```tachyon
fn main() {
    let a: Tensor[List[Int]] = fill(
        [10, 20], [3]
    )
    a.at(2).sum()
}
```

**Output**

```text
30
```

### Quantise model weights

Divide by the positive scale 0.5, round to the nearest whole number and add the zero point 1. The first weight becomes −4. Zero becomes 1. Reuse both settings to recover an approximate Float64 value. Keep those settings alongside the Int8 tensor.

```tachyon
fn main() {
    let t = tensor([-2.5, 0.0, 4.5])
    let q = t.quantize(0.5, 1)
    print(q.at(0))
    print(q.at(1))
    q.dequantize(0.5, 1).at(2)
}
```

**Output**

```text
-4
1
4.5
```

### Understand lost precision

The zero point defaults to 0. At a tie, rounding chooses the even neighbour, so 2.5 becomes 2 and 3.5 becomes 4. Values outside the Int8 range stop at −128 or 127. This illustrates quantisation error. Each cell still occupies eight bytes.

```tachyon
fn main() {
    let t = tensor([1.25, 1.75, 100.0])
    let q = t.quantize(0.5)
    for n in q.flatten() { print(n) }
}
```

**Output**

```text
2
4
127
```

## Tensor arithmetic

Add numbers at matching positions, sum a tensor or multiply matrices. The operation checks its inputs. Keep the same numeric type on both sides or convert one side first.

### Add matching cells

Add the values at each matching position. The second row starts with 3 + 7. The grids must have the same dimensions. If your own function is named `add`, use `a.tensor_add(b)` here.

```tachyon
fn main() {
    let a = tensor([[1, 2], [3, 4]])
    let b = tensor([[5, 6], [7, 8]])
    a.add(b).at(1, 0)
}
```

**Output**

```text
10
```

### Add up a tensor

The grid has 24 cells. Each holds 2, so the sum is 48.

```tachyon
fn main() {
    let a = fill(2, [2, 3, 4])
    a.sum()
}
```

**Output**

```text
48
```

### Multiply matrices

Matrix multiplication takes two rank-2 tensors. Multiply each row by the column and add the products. The first result is 1 × 5 + 2 × 6. The left column count must equal the right row count.

```tachyon
fn main() {
    let a = tensor([[1, 2], [3, 4]])
    let b = tensor([[5], [6]])
    let c = a.matmul(b)
    print(c.at(0, 0))
    print(c.at(1, 0))
}
```

**Output**

```text
17
39
```

In production, `matmul` can calculate several columns at once on Arm64 and x86-64. It handles leftover columns separately. For integer matrices, it first checks that the inputs fit the fast path. Larger values still work with the ordinary overflow checks. See [CPU matrix products](numerics.md#native-floating-point-matrix-products).

### Request a Metal matrix product

This experimental example needs an Apple Silicon Mac. Each row has three values. Multiplying one row by the column gives 2 × 3 + 2 × 3 + 2 × 3, or 18.

```text
permissions { accelerator }

fn main() {
    let a = fill(Float32(2), [2, 3])
    let b = fill(Float32(3), [3, 1])
    print(a.metal_matmul(b).at(0, 0))
}
```

Use two contiguous, two-dimensional `Float32` tensors. Each dimension must be between 1 and 4,096. A missing device, failed command or non-finite output stops the operation. GPU rounding may differ from the CPU. Use `matmul` for the CPU and see [device checks](accelerators.md#metal-matrix-products) before relying on this path.

### Score two inputs

This small model gives 2 a weight of 0.5 and 3 a weight of 0.25. Multiply and add to get 1 + 0.75. You can choose different inputs or weights and run it again.

```tachyon
fn main() {
    let inputs = tensor([[2.0, 3.0]])
    let weights = tensor([[0.5], [0.25]])
    inputs.matmul(weights).at(0, 0)
}
```

**Output**

```text
1.75
```

## Building tools in Tachyon

### Read and change bytes

`workspace(words)` reserves one zeroed region for the life of the process. Each word has eight bytes. The result is the size in bytes.

```tachyon
fn main() {
    workspace(2)
    poke(0, 258)
    print(octet(0))
    print(octet(1))
    setbyte(0, 3)
    mem(0)
}
```

**Output**

```text
2
1
259
```

`mem` and `poke` take word positions. `octet` and `setbyte` take byte positions. They share the same storage. The least significant byte comes first. A write returns the supplied value and a byte write stores its low eight bits. Positions start at zero. Reading or writing outside the region stops the program. Choose a positive size and call `workspace` only once. Ordinary lists and tensors use their own memory.

### Combine bits

To encode an instruction, shift a value into position and combine it with another value. Use `band`, `bor` and `bxor` for bitwise AND, OR and exclusive OR. `shl` and `shr` shift left and right, filling empty positions with zero. Only the low six bits of the shift count are used.

```tachyon
fn main() {
    let packed = bor(shl(3, 8), 5)
    print(shr(packed, 8))
    print(band(packed, 255))
    bxor(5, 1)
}
```

**Output**

```text
3
5
4
```

### Write a stream

This program writes the bytes of a greeting to standard output. It exits explicitly to suppress automatic printing of a final number.

```tachyon
fn main() {
    let greeting = "Hello\n"
    workspace(1)
    for i in 0 until textlen(greeting) {
        setbyte(i, textbyte(greeting, i))
    }
    send(0, textlen(greeting))
    quit(0)
}
```

**Output**

```text
Hello
```

`textlen` counts UTF-8 bytes. `textbyte` returns zero outside the string. `send(start, count)` writes workspace bytes to standard output and `warn(start, count)` writes them to standard error. Both return zero on success. `readin(start, count)` reads up to that many bytes from standard input. With a positive count, zero means end of input. Use a loop for a stream that may arrive in pieces. `quit(status)` ends the process immediately.

### Check tensor storage

Use `element_size()` to see how many bytes one cell occupies. The shape, strides and ownership information take additional space.

```tachyon
fn main() {
    let a = UInt8(tensor([1, 2, 3]))
    print(a.element_size())
    print(Float32(a).element_size())
    print(Int(a).element_size())
}
```

**Output**

```text
1
4
8
```

### Repeat a row without copying it

`broadcast_to` matches dimensions from the right. A missing axis or an axis of length one can expand. A stride tells you how many elements to advance on an axis. Here the first stride is zero because both rows use the same three values. Use an explicit broadcast to match shapes before adding.

```tachyon
fn main() {
    let row = tensor([1, 3, 5])
    let a = row.broadcast_to(2, 3)
    for step_size in a.strides() { print(step_size) }
    print(a.is_contiguous())
    a.add(fill(4, 2, 3)).sum()
}
```

**Output**

```text
0
1
false
42
```

### Reshape a transposed view

Transpose, permute, broadcast and reshape of a tensor share its existing cells. Reshaping a transposed view keeps its logical order. In this case `strides()` describes steps in that earlier view. `flatten()` creates a word-sized list, copying when the cells are packed or out of order. See the [tensor layout and checks](numeric.md).

```tachyon
fn main() {
    let a = tensor([[1, 2, 3], [4, 5, 6]])
    let b = a.transpose().reshape(2, 3)
    print(b.at(0, 1))
    print(b.at(1, 0))
    print(b.is_contiguous())
}
```

**Output**

```text
4
5
false
```

## Checked functions and values

### Ask for three guarantees in one word

```tachyon
strict fn square(x) { x * x }

fn main() { 5.square() }
```

**Output**

```text
25
```

The compiler checks that `square` uses no host services, allocates no heap storage and copies no collection buffers. An ordinary `fn` needs no annotation. Stack space, moving a number and checking arithmetic are still allowed. If the compiler cannot verify a requested guarantee it rejects the function.

For a work limit, write `strict fn square(x) budget(4) { x * x }`. The four steps are the block, the multiplication and the two reads of `x`. The longer form `budget(steps, allocations, copies)` sets three upper limits. Both branches and all declared callee costs count. A loop with literal bounds and step charges the body for each iteration, at least once. A budgeted function cannot loop an unknown number of times. These limits count operations. Timing depends on the machine. See [function guarantees and limits](guarantees.md).

### Require a positive even number

```tachyon
fn valid(n: Int) -> Bool budget(15) { n > 0 and n % 2 == 0 }
fn half(n: Int[where valid]) { n / 2 }
fn main() { half(42) }
```

```text
21
```

The compiler checks that the rule has a bounded cost and uses no heap allocations or collection copies. The running program checks the value before it enters `half`. Passing 41 fails the check. This enforces a condition on an integer. It does not prove the condition for every possible caller.

### Check one argument against another

```tachyon
fn room(n: Int, max: Int) -> Bool budget(8) { n >= 0 and n <= max }
fn even(n: Int) -> Bool budget(8) { n % 2 == 0 }
fn reserve(max: Int, n: Int[1 to 32 where room(max) and even]) { n }
fn main() { reserve(10, 6) }
```

```text
6
```

The count must be between 1 and 32, fit the available space and be even. All arguments are evaluated before checking the rules. Passing 12 with ten places available fails at entry. Use [immutable limits](guarantees.md) so the condition cannot change after the check.

### Read a resource before handing it over

```tachyon
fn inspect(read xs: List[Int]) { xs.len() }
fn finish(xs: List[Int]) { xs.sum() }

fn main() {
    linear items = [4, 8]
    print(inspect(items))
    finish(items)
}
```

```text
2
12
```

The reader borrows the list until it returns. The final call takes ownership. The compiler rejects a second handoff or an overlapping move. See [linear resources and their limits](guarantees.md).

### Describe input and errors separately

```tachyon
fn next() -> Int needs(input) fails(String) {
    let n = read_input[Int]()?
    Ok(n + 1)
}

fn main() needs(input, output) {
    match next() {
        Ok(n) => print(n)
        Err(reason) => print(reason)
    }
}
```

**Input**

```text
8
```

**Output**

```text
9
```

Bad input returns an explanation. `needs(input)` allows input in the checked body and its calls. `needs()` allows no external services. Host permissions still apply. `fails(String)` makes the return type `Result[Int, String]`. Arithmetic overflow still stops the program.

### Restrict a number and hand a value over once

```tachyon
fn issue(month: Int[1 to 12]) { month }

fn main() {
    let number: Int[1 to 12] = input[Int]()
    linear ticket = number
    issue(ticket)
}
```

**Input**

```text
8
```

**Output**

```text
8
```

Both 1 and 12 are allowed. A literal such as `issue(13)` fails to compile. A number read at runtime is checked before the binding succeeds. Use integer ranges on ordinary function inputs and on `let` or `var` bindings. Reassignment checks the new value. Arithmetic returns an ordinary integer. This syntax does not define arbitrary predicates or record invariants.

Each structured path must pass `ticket` directly to one owning argument. Dropping it on a return path or passing it twice fails compilation. The [handoff rule](guarantees.md) ends at the call. It cannot guarantee delivery after a crash.

### Calculate an integer while compiling

```tachyon
const fn area(n) { n * n }
const CELLS = area(12)

fn main() { CELLS }
```

**Output**

```text
144
```

A [constant function](const-functions.md) uses checked integer arithmetic, its parameters and earlier constants or constant functions from this file. There is no runtime call.

### Choose a tool or example

| Goal | Starting point |
| --- | --- |
| Reuse a deterministic test after an edit | [Run named tests against previous successful builds](retest.md). Full tests remain the default. |
| Test clocks, files and recovery | [Swap providers and simulate a crash at each change](simulation.md). |
| Find a failing input | [Sample integers, reduce a failure and replay it](model-checking.md#sample-a-property). |
| Check a state machine | [Explore the reachable graph](model-checking.md). A proof covers the supplied finite model. A sample covers only tried inputs. |
| Take the first successful result | [Race workers and wait for cleanup](tasks.md#first-successful-result) with `race_ok`. |
| Generate code | [Turn a flat record into a checked JSON encoder and argument reader](derive.md). |
| Update earlier syntax | [Upgrade simple range loops into a new file](compatibility.md#upgrade-early-range-syntax). |
| Build for a browser | [Compile scalar functions to WebAssembly or render HTML](web.md). |
| Build a terminal app | [Render controls and handle typed events](native-ui.md). |
| Query records | [Apply access rules to invoices](queries.md) or [serve a public in-memory index over local TCP](catalog.md). |

## Type inference

### Say what a function returns

```tachyon
fn square(x: Int) -> Int { x * x }
fn main() { square(5) }
```

```text
25
```

Read `-> Int` as “returns an integer”. You can write `fn square(x) { x * x }` for ordinary calls. With `square(5)` the compiler can work out both types. Choose the longer version to promise that this function always takes and returns an integer. A change that breaks that promise fails to compile.

The final expression supplies the answer. An explicit `return` can finish a function early. The arrow describes a function's result. For a variable, use a colon as in `let count: Int = 5`.

### Use one function for several types

```tachyon
fn keep(x) { x }
fn square(x) { x * x }

fn main() {
    print(keep("hello"))
    print(true.keep())
    print(square(4))
    square(1.5)
}
```

```text
hello
true
16
2.25
```

The compiler works out each input and result before the program runs. It builds one version for each combination it needs. Calling `square("hello")` fails because text cannot be multiplied. A variable still has one fixed type throughout its life.

### Infer a recursive result

```tachyon
fn countdown(n) {
    if n > 0 { countdown(n - 1) } else { "Ready" }
}

fn main() { countdown(3) }
```

**Output**

```text
Ready
```

Here the last branch returns text. Tachyon can infer the recursive result even though the recursive call comes first.

### Infer a nested result

Tachyon can also read the shape of a simple base case containing nested tuples, lists and `Some`. The compiler still checks all the elements and both branches. An empty list on its own gives no evidence for this rule.

```tachyon
fn down(n, x) {
    if n > 0 { down(n - 1, x) }
    else { (Some([x, x]), [true, false]) }
}

fn main() {
    let pair = down(3, 21)
    match pair[0] { Some(xs) => xs.sum(), None => 0 }
}
```

**Output**

```text
42
```

The first item of the pair holds two copies of 21. The second holds two Booleans. Use a result annotation such as `-> String` for recursive results that are still unclear.

### Infer a type from another input

```tachyon
fn count[T](sample: T, items: List[T], label) {
    print(label)
    items.len()
}

fn empty[T]() -> List[T] { [] }

fn main() {
    let names: List[String] = empty()
    print(count("Asha", [], "Names"))
    count(true, [false, true], 7)
}
```

```text
Names
0
7
2
```

The first call supplies a name, so `[]` holds strings. The second supplies a Boolean, so every item must be a Boolean. The label can change type independently. In `empty()`, the type of `names` tells the compiler what the empty list will hold. With no such clue use `empty[String]()`. Written alone, `empty().len()` fails. Counting the items tells us nothing about what type of item goes in the list.

### Infer a result across two functions

```tachyon
fn even(n) {
    if n == 0 { true } else { odd(n - 1) }
}
fn odd(n) {
    if n == 0 { false } else { even(n - 1) }
}
fn main() { even(8) }
```

```text
true
```

The base cases tell Tachyon both functions return `Bool`. Both expect a nonnegative input. A direct call can come first in the final `if`, too. Try `if n > 0 { even(n - 1) } else { false }` in `odd`. A simple value such as `-1.5` also gives a clue about the return type. Conflicting branches still fail. When neither function supplies a clue, specify the result with `->`.

### Infer a decimal result inside an expression

```tachyon
fn amount(n) {
    if n > 0 { 0.25 + amount(n - 1) } else { 1.5 }
}
fn main() { amount(2) }
```

**Output**

```text
2.0
```

The stopping value 1.5 tells the compiler the result is a decimal. When several functions return one another's results, their types must agree. If there is no usable evidence, add an explicit return type. A fixed tensor shape that conflicts with the expected one fails at compile time. A shape supplied at run time is checked when used.

### Infer fields and callback inputs

```tachyon
type Box[T] { value: T }
fn main() {
    let labels = [Box(value: "red"), Box(value: "gold")]
    let width = fn(box) { box.value.char_count() }
    labels.map(width).sum()
}
```

```text
7
```

Each field supplies the missing type in `Box[String]`. The list tells the closure what each item looks like. Use a named type parameter such as `fn pair[T](a: T, b: T)` when both inputs must have the same type. See [compatibility](compatibility.md) before upgrading code that depends on integer widening.

## Generics, borrows and closures

### Reuse a function with different types

`T` stands for one type you choose when you call the function. Each call can choose a different type. In `pair(1, 2)`, both inputs are integers. In `pair("one", "two")`, both are strings. Mixing a number with a string in the same pair is an error.

```tachyon
type Ticket { price: Int }
type Box[T] { value: T }

fn identity[T](x: T) -> T { x }
fn pair[T](x: T, y: T) -> List[T] { [x, y] }
fn pack[T](x: T) -> Box[T] { Box[T](value: x) }

fn main() {
    print(pair(1, 2).sum())
    print(pair("one", "two").last())
    let ticket = Ticket(price: 250)
    print(pack(ticket).value.price)
    print(identity[String]("hello"))
}
```

**Output**

```text
3
two
250
hello
```

A call can infer the type from its inputs. Write it explicitly when neither inputs nor the expected result fix it. Record constructors infer type arguments from the supplied fields. Write them explicitly for a type parameter absent from the fields. A definition can use several type parameters, as in `type Entry[K, V] { key: K, value: V }`. The compiler checks each concrete version before it emits machine code. It checks unused generic bodies with their type parameters left abstract. Generic enums and type constraints are outside this version.

### Move a value or borrow it

A move gives the same storage a new name. Using the old name after the move is an error. A borrow lets you inspect an existing value while its owner stays alive. Passing a local list to a `read` parameter leaves its owner count alone.

```tachyon
fn total(read values: List[Int]) { values.sum() }

fn main() {
    let original = [10, 20, 30]
    let scores = move(original)
    let view = borrow(scores)
    print(total(view))
    print(scores.total())
}
```

**Output**

```text
60
60
```

Use `move` in the same block that declared the owner. You can move a function input in the outermost block of the function. The compiler rejects a move when the value still has a borrow.

You can pass a borrowed value to another `read` parameter, read a field, or call a supported method such as `len()`, `sum()`, `at()`, `first()`, `last()` or `contains()`. A borrowed name cannot be stored, returned or captured. Bind a temporary input to a name before passing it by reference. Calculate later inputs first if evaluating them could change the owner.

### Read a list while checking another input

Suppose `fn add(read scores: List[Int], n: Int) { scores.sum() + n }` adds a number to a total. In a function returning `Result[Int, String]`, write `Ok(add(scores, read_input[Int]()?))`. A list containing 4 and 5 plus the input 3 gives `Ok(12)`. If reading fails, `?` returns the error before `add` runs. Tachyon releases any owned arguments it already prepared. The later argument cannot change `scores` while the first argument borrows it.

### Borrow along one path

```tachyon
fn score(replace: Bool) {
    var scores = [3]
    let view = borrow(scores)
    let original = view.sum()
    if replace {
        scores = [original + 6]
        return scores.sum()
    }
    view.sum()
}

fn main() { print(score(true)); score(false) }
```

**Output**

```text
9
3
```

The first read finishes before the `if`. The branch that replaces `scores` returns immediately. Only the unchanged branch reaches `view.sum()`. Removing the early return would let that line read the old view after a replacement. The compiler rejects that version. The same rule applies to `match` arms. A loop needs additional checks because a later iteration can read the view again.

### Finish reading before writing

```tachyon
fn main() {
    var values = [1, 2]
    let view = borrow(values)
    print(view.sum())
    let writer = exclusive(values)
    writer = writer.update(0, 7)
    values.sum()
}
```

```text
3
9
```

The last read finishes before the edit. Trying to use `view` again after the edit fails at compile time. A used borrow can end between statements in its own block. An unused view keeps its lock to the end of the block. See [ownership and last use](ownership.md) for the exact limits.

### Edit a buffer exclusively

A writer needs a `var` owner. While the writer exists, the compiler rejects a second writer and direct access through the original name. The writer expires at the closing brace. An earlier copy or slice still sees its original data.

```tachyon
fn main() {
    var pixels = bytes([10, 20, 30])
    let saved = pixels
    if pixels.len() > 0 {
        let edit = exclusive(pixels)
        edit = edit.update(0, 100)
        print(edit.sum())
    }
    print(saved.sum())
    print(pixels.sum())
}
```

**Output**

```text
150
60
150
```

The first update above must copy the shared buffer. If a buffer has a single owner, Tachyon can update it in place.

### Cancel a task cooperatively

Call `cancel()` inside a function returning `Result[T, String]`. It immediately returns `Err("cancelled")` from that function. The caller can handle the error or pass it on with `?`. This uses normal cleanup for local files and buffers. It cannot interrupt a different running function.

```tachyon
fn process(stop: Bool) -> Result[Int, String] {
    let data = bytes([1, 2, 3])
    if stop { cancel() }
    Ok(data.sum())
}

fn main() {
    match process(true) {
        Ok(total) => print(total)
        Err(reason) => print(reason)
    }
}
```

**Output**

```text
cancelled
```

### Remember a value in a closure

A closure is a function that remembers a value from the surrounding block. Here `above` remembers 3 even after `limit` changes. The same function filters two lists. The final line uses an unnamed function directly.

```tachyon
fn main() {
    var limit = 3
    let above = fn(x) { x > limit }
    limit = 100
    print([2, 4, 5].filter(above).sum())
    print([1, 10].filter(above).sum())
    print([1, 2, 3].map(fn(x) { x * 2 }).sum())
}
```

**Output**

```text
9
10
12
```

An inline callback infers the item type from its collection. A local closure can also infer its inputs from its calls. Use `fn(ticket: Ticket) { ticket.price }` for another type. You can call a local closure directly or pass it to a collection operation. The current limit is eight inputs and captured values combined. Closures stay in their block. You cannot put one in a collection, return it, or capture another closure, a borrow or the closure itself.

## Constants and text

### Calculate a fixed value before the program starts

Use `const` for a number, a boolean or text shared within one file. The compiler checks the arithmetic even if the name is never used.

```tachyon
const PRICE = 125
const PAIR = PRICE * 2
const ITEM = "tickets"

fn main() {
    f"Two {ITEM} cost ₹{PAIR}. {{paid}}"
}
```

**Output**

```text
Two tickets cost ₹250. {paid}
```

In an `f` string, braces evaluate an Int, Bool or String expression. Double the braces for literal braces. An ordinary string keeps braces unchanged. Put a nested formatted string in its own variable first.

### Clean and split text

`trim()` removes ASCII whitespace at both ends. `split(separator)` keeps empty fields, including a final one. A separator can contain several UTF-8 bytes. It must be nonempty. `join(separator)` inserts the separator between the items in a list or slice.

```tachyon
fn main() {
    let names = "  ÉVA,RAJ,,MIRA  ".trim().lower().split(",")
    print(names.len())
    print(names.join(" / "))
    names.at(0).upper()
}
```

**Output**

```text
4
éva / raj /  / mira
ÉVA
```

`lower()` and `upper()` convert ASCII and the paired Latin-1 letters. Other characters keep their original bytes. These operations do not perform locale-specific or multi-character conversions.

### Count characters or bytes

`char_count()` counts Unicode scalar values. A visible character can contain several of them. `byte_count()` counts UTF-8 bytes. Use byte offsets for `text_slice`.

```tachyon
fn main() {
    print("आज".char_count())
    "आज".byte_count()
}
```

**Output**

```text
2
6
```

## Sorting and taking items

### Total the first ten paid orders

`filter` keeps paid orders. `sort_by` calculates an Int key once per item, sorts from low to high and keeps the original order for ties. `take(10)` gives a view of up to ten items. `sum(total)` adds their prices. Both ordinary calls and dot chains work.

```tachyon
type Order { paid: Bool, date: Int, total: Int }
fn paid(order: Order) { order.paid }
fn date(order: Order) { order.date }
fn total(order: Order) { order.total }

fn main() {
    let orders = [
        Order(paid: true, date: 3, total: 125),
        Order(paid: false, date: 1, total: 400),
        Order(paid: true, date: 2, total: 75)
    ]
    orders.filter(paid).sort_by(date).take(10).sum(total)
}
```

**Output**

```text
200
```

An empty list sums to zero. A negative count is an error. Sorting builds a new list, so the original stays in its previous order. The stable merge sort takes O(n log n) time and O(n) extra space.

## Parallel work and data

### Hand a list to a function

```tachyon
fn edit(items: List[Int], value: Int) {
    var changed = items
    changed = changed.update(0, value)
    changed
}

fn main() {
    var prices = [10, 20]
    let original = prices
    for n in 1 to 3 { prices = edit(prices, n) }
    print(original.first())
    prices.first()
}
```

```text
10
3
```

The first edit preserves the original list. If a chain of edits uses each temporary for the last time, the next edit can take over its buffer. Small, immutable pairs and records whose fields stay local can also avoid a heap allocation in production. Later edits can reuse the new list's storage because nobody else needs its old contents. The compiler also checks whether a borrowed view can still be used. See [ownership](ownership.md) for the rules on loops and early exits.

### Run independent batches on several cores

```text
./bin/tachyon run experimental/actors --production -- serial
./bin/tachyon run experimental/actors --production -- parallel
```

Both commands check the same 4,096 counters after 16,777,216 turns. The first uses one worker and the second uses four. Each worker owns a group of actors. The parent collects the results in the original order. No result is returned for an incomplete batch.

Use `run_batch(2, counter(), [10, 20], [3, -2], 1)?` in the [actor project](actors.md). It sends 3 to the first counter and −2 to the second, once. The result is `[13, 18]`. Use `compact` for small counters with a single pending message. The optional `billion` check needs over 2 GB free and uses one thread.

### Declare permissions

```tachyon
permissions scoped {}

fn main() { 6 * 7 }
```

**Output**

```text
42
```

New projects start with `permissions scoped {}`. They can compute, read standard input and write standard output and errors. Put the block after imports in the entry file and before definitions. The following example lets the entry module read arguments and lets an imported module named `reader` open one file.

```text
permissions scoped {
    args
    module reader { read "orders.csv" }
}
```

The entry module can call `reader` but cannot open the file directly. Other imports receive no host access by default. Modules in one process can still exchange data. Grant access only to modules whose public functions you trust.

The older form below shares all listed permissions with all imports.

```text
permissions {
    read "orders.csv"
    write "report.txt"
    args
    clock
    workers
}
```

`args` permits program arguments, `clock` the elapsed-time clock, and `workers` worker and shared-memory calls. `metal_matmul` always requires an explicit `accelerator` grant. A restricted program cannot start an external executable. File permissions check literal spellings only. Use a trusted working directory. A symbolic link can point somewhere else.

Use `./bin/tachyon --permissions examples/report` to inspect an older project. A source file with no block keeps its old behaviour unless you pass a restrictive flag. See [security](security.md) for enforcement, limits and examples.

### Limit a program to standard streams

```text
./bin/tachyon run examples/chains.ty --production --stdio-only
```

This prints `110`. The compiler rejects file, argument, worker and process operations in checked code, including imported calls. You can still use `input()` and `print()`. The option checks source code. Running an untrusted binary still requires operating system isolation.

### Start a process

`run_process(["./bin/tachyon", "--list-targets"])` starts that executable, waits and returns its exit code. Each string stays one argument, including any spaces. Pass an absolute path or a path beginning with `./`. Use only trusted programs. A child inherits the environment, standard streams and access to the user's files. See [host processes](files.md#host-processes) for errors and limits.

### Apply operating system limits

```text
./bin/tachyon run examples/chains.ty --isolate --production
```

On Linux x86-64 the program prints `110`. Before starting, the binary installs a system call filter. It allows up to 256 MiB of address space, 10 CPU seconds and 15 seconds of elapsed time, including waits for input. Standard output and errors share 8 MiB per run. A write that exceeds the remaining budget fails before writing. Setup failure stops the program. Other targets reject this option. See the [security guide](security.md) for the limits of this protection.

### Check a package publisher

For a signed library, pin a trusted Ed25519 public key in the consuming project's `Tachyon.publishers`. Each line contains the package name, `ssh-ed25519` and the full public key without its comment. Include indirect dependencies too. Keep private keys outside the project.

```text
./bin/tachyon publish library prices 1.2.3 registry /private/path/to/signing_key
./bin/tachyon resolve shop registry
./bin/tachyon run shop --production
```

The first command is for the publisher. The next two are for the consumer. The [package guide](development.md#pin-the-publisher) explains trust, offline builds and changing keys. An unsigned project without a policy still relies on a trusted registry.

### Keep a worker from blocking the parent

`worker_poll(2)` checks slot 2 without waiting. A result of −3 means the child is still running. Measure elapsed time with `monotonic_us()`. If the deadline passes, `worker_cancel(2)` asks the operating system to kill that child and collects its status. A signal gives −2. A completed child can still return its own exit code. Check for −1 before reusing the slot.

`run_files(["/bin/cat"], "in.bin", "out.bin", "errors.txt")` copies the input bytes to a new output file. Each output name must be new. `read_block` and `write_block` handle raw data in a checked workspace. See [binary files and directories](files.md#binary-files-and-directories) for the exact arguments and failure behaviour.

In the [service example](actors.md#cancel-a-stalled-peer), `CountFrame(4)` reads exactly four bytes from an inherited stream. An incomplete frame fails. A stalled reader is cancelled at the scope deadline. Only one reader can own that stream in a scope.

### Select only authorised invoices

`./bin/tachyon run experimental/queries --production --stdio-only` selects rows using a typed filter and an authenticated identity supplied by the application. The [example](queries.md) checks each request, redacts private fields and rejects stale permissions. It uses an in-memory store.

### Exchange binary data with another program

The [buffer example](development.md#variable-length-buffers) accepts one array of 1, 2, 4 or 8 byte values over standard input. It can copy them or reverse their order. Each process owns its own copy. It rejects requests with extra bytes, missing data or an unsupported layout.

The [session protocol](buffers.md) keeps one copied buffer for several requests. Open it with a fresh identifier, use that identifier for reads or reversals, then release it. Reusing a released identifier fails.

The [Base64 example](../experimental/encoding.ty) converts at most 65,536 bytes to text. Its decoder checks padding and rejects extra bits. This encoding does not encrypt the data.

### Read a JSON field

```text
./bin/tachyon run experimental/json --production -- '{"paid":true,"amount":12.50}' '"amount"'
```

This returns `12.50`. The [JSON module](json.md) checks the entire document before returning a field. Duplicate names and invalid Unicode are errors.

### Send work to several processes

Run the [worker example](../experimental/tasks/example/src/main.ty) with the example's `tasks` module in the project. These calls belong to the optional [task library](tasks.md).

```sh
./bin/tachyon tasks experimental/tasks/example experimental/tasks/square.ty --production
```

The coordinator calls `spawn(9)?` to start a job. It can send two messages to a counter while that job runs. `parallel_map(moved)?` sends the numbers 3, 1 and 2 to workers, then returns their squares in the same order. `await(task)?` returns 81. The two counter replies are 7 and 12. The question mark forwards a failure to the caller. Read-only borrows cannot outlive a job's caller. Use owned inputs.

### Record input and verify a replica

Run `./bin/tachyon run experimental/services --production -- record docs/actors.md` to record bounded file data and check the scheduling decisions during replay. Run `./bin/tachyon run experimental/actors --production -- replicate DIRECTORY` with an empty directory to test two local worker processes. The [actor guide](actors.md) explains what happens when a reply disappears after the replica has committed.

Run `./bin/tachyon run experimental/actors --production -- trace` to replay the same failure in two workers. By default `record_turns(limit)?` keeps routing and outcomes. To compare message contents and actor state too, use `record_values(limit)?` and try the `trace-values` command. Keep both traces private. `replay_failure()?` checks through the first terminal failure and returns its turn number, starting at 1. Use `replay_turns()?` to check the entire trace.

The [live counter](live.md) retries a failed calculation once from its last committed total. A failed rollout requests the previous versions in reverse order and lists nodes that did not confirm restoration. This example relies on one controller. A retry cannot undo external effects such as sending an email.

### Recover after a worker stops

In an empty directory, run `./bin/tachyon run experimental/actors --production -- recover DIRECTORY`. The test interrupts a writer, reads the saved work and finishes the remaining messages. The [actor guide](actors.md) explains which failures the log can handle.

### Multiply dense, sparse or packed matrices

Run `./bin/tachyon run experimental/numerics --production -- matrix` to compare all three forms with an independent arithmetic model. See the [input ranges and storage costs](numerics.md#compare-dense-sparse-and-mixed-precision-matrix-products). For live input, `timed-frames 1000` rejects a projection that took over 1,000 microseconds. Input and output waits are separate.

### Check a training step

Run `./bin/tachyon run experimental/numerics --production -- check`. This [CPU example](numerics.md) checks that changing a model weight by a tiny amount changes the answer by the predicted amount. Use `train build/step.txt` and then `resume build/step.txt` in place of `check` to save and replay a training run.

### Classify a stream of audio frames

Run `./bin/tachyon run experimental/numerics --production -- voices` for a [synthetic CPU test](numerics.md). The `detect` command accepts little-endian signed 16-bit samples at 8 kHz and emits one byte per 20 ms frame. The test distinguishes periodic signals from noise. It does not transcribe speech.

### Train and reload a small model

```sh
work=$(mktemp -d)
./bin/tachyon run experimental/data -- train 42 "$work/model.tn" <experimental/data/points.csv
./bin/tachyon run experimental/data -- predict 2 3 <"$work/model.tn"
```

The program learns from a small table and tests the weights on rows it did not train on. The last command loads the saved weights and returns a number close to 13. See the [data guide](data.md) for the portable model format, gradient checks and replaying an interactive session.

## Experimental contracts and services

### Replace a running handler

Run `./bin/tachyon run experimental/actors --production`. The example sends values to an actor, a small worker with its own state and inbox. `upgrade(total, 2)?` puts a change in the queue. Earlier messages finish on version 1. Later messages run on version 2 if the state converts safely. `rollback(total)?` switches back while keeping accepted updates. Both handlers ship in this binary. See [native actors](actors.md) for the imports, limits and recovery rules.

### Check a mathematical statement

```sh
./bin/tachyon theorem '0 + n = n' experimental/proofs/zero-left.proof
./bin/tachyon theorem '(A -> B) -> (B -> C) -> A -> C' experimental/proofs/compose.proof
```

The first proof covers every natural number by induction. The second says that if A implies B and B implies C, then A implies C. Here the arrow inside a logical statement means “implies”. The [checker](proofs.md) rejects missing steps and unclosed assumptions. This arithmetic is about natural numbers. Machine integers have bounds.

### Verify a counting loop

```text
./bin/tachyon run experimental/proofs/kernel --production -- loop experimental/proofs/affine.ty
./bin/tachyon run experimental/proofs/kernel --production -- evaluate experimental/proofs/candidates.txt
```

The [first example](../experimental/proofs/affine.ty) starts at 4 and adds 3 per turn. Its invariant says `total == 3 * i + 4` after `i` turns. The checker verifies that the invariant survives a turn, arithmetic stays in range and the loop finishes for every permitted input. It reads a restricted source layout, including two specification comments. The general compiler treats the comments as ordinary comments. See the [exact limits](proofs.md#prove-a-loop-invariant).

The second command compares saved proof suggestions against automatic search. Only the kernel can accept a proof. No online model is called.

### Check the compiler's own integer rules

```text
./bin/tachyon run experimental/proofs/self --production -- compiler
```

Tachyon reads the optimiser's source and checks the rules for addition, subtraction and six comparisons across every pair of signed 64-bit integers. A symbolic proof covers many values at once. It also checks when a calculation must report overflow. The [proof guide](proofs.md) lists the assumptions and the parts of the compiler that remain unverified.

To check generated binaries, follow the [image checks](proofs.md). The standard test checks 128 Linux binaries for ARM64 and x86-64, including conditional jumps and arithmetic overflow on both branches. [Replay a receipt](proofs.md#replay-a-checked-image) to check the exact source, binary and local toolchain again. The checker covers a small subset of the language.

### Check a slice

The `.tyc` experiment accepts a single function with two promises. `requires` describes what the caller must supply. `ensures` describes what the function must return. Use the dedicated commands below for this subset. Ordinary `.ty` source uses the core grammar.

```tyc
fn prefix(xs: List[Int], n: Int) -> Slice[Int] {
    requires n >= 0 and n <= xs.len()
    ensures result.len() == n
    xs.slice(0, n + 0)
}
```

The first `n` elements form a slice of length `n`. The included caller asks for two elements of `[11, 22, 33]`.

```sh
p=experimental/proofs
work=$(mktemp -d)
./bin/tachyon prove "$p/prefix.tyc" "$work/prefix.proof"
./bin/tachyon proof-check "$p/prefix.tyc" "$work/prefix.proof"
./bin/tachyon contracts "$p/prefix.tyc" "$p/call.ty" --production --proof "$work/prefix.proof" -o "$work/app"
"$work/app"
```

The binary prints the length `2`, then `11` and `22` on separate lines. A failed precondition points to the call. A failed postcondition points to the result. See [proofs](proofs.md) for a false claim, timeouts and the exact grammar.

### Replay a generated test

```text
./bin/tachyon run tools/replay.ty --production -- "$PWD/build/replay-42" 42
```

Use a fresh directory each time. The seed selects the same operations in each build. The [test](development.md#replay-a-seed) checks results, output order, rejected programs and the first failing operation. It also plants a wrong result and a slow implementation to check that the testing tools notice both.

### Inspect a streaming query

```text
./bin/tachyon run experimental/data -- explain csv count 1 joined experimental/data/countries.csv
./bin/tachyon run experimental/data -- query csv count 1 joined experimental/data/countries.csv <experimental/data/transactions.csv
```

The first command describes the plan. The second counts amounts of at least 1 per matching group. [Ordered input](data.md#choose-and-inspect-a-query-plan) needs only the current group. Joined input needs a bounded lookup table.

### Run a parallel join

```sh
d=experimental/distributed
work=$(mktemp -d)
./bin/tachyon distributed generate 4 >"$work/input.tycol"
./bin/tachyon "$d/worker.ty" --production -o "$work/worker"
./bin/tachyon distributed aggregate "$work/worker" "$d/keys.csv" "$work/input.tycol" 3
```

Three workers join rows to a group by key and add the matching amounts. Each group prints once. The [column format and retry rules](distributed.md) explain what happens when a worker fails.

### Trace a disagreement between two workers

```text
mkdir build/replicas
./bin/tachyon run experimental/actors --production -- replicate build/replicas
./bin/tachyon diagnose build/replicas/first.tyq build/replicas/conflict.tyq --production
```

Two counters end with the same value even though message 8 asked for different upgrades. The debugger replays both saved histories twice. It reports the actor, message, source line and the heap record each replay allocated. The numbers belong to the replay. They are not memory addresses. Identical, damaged or incompatible histories fail the check.

### Give a worker a turn

A worker can call `worker_quantum(4096)` to request a scheduling break after 4,096 function entries and loop checkpoints. This needs a coordinator that understands the [worker protocol](tasks.md). Ordinary binaries have no checkpoint calls. A blocking operating system call still needs a deadline.

### Try a proof

```text
./bin/tachyon run experimental/proofs/kernel --production -- catalogue
./bin/tachyon run experimental/proofs/kernel --production -- statement mul-comm x y
./bin/tachyon run experimental/proofs/kernel --production -- lemma mul-comm x y
```

The statement asks whether swapping the two natural numbers in a product gives the same result. The last command generates a script for the [proof checker](proofs.md). The catalogue covers a limited set of theorems.

### Compare transcripts

Run `./bin/tachyon run examples/speech --production -- examples/speech/pairs.tsv`. Each line contains the expected words, a tab and the words the recogniser produced. One wrong word out of five gives `20.0` percent. The [example](../examples/speech/README.md) counts insertions, deletions and substitutions across all rows.

To score word-level model outputs, run `./bin/tachyon run examples/speech --production -- --ctc scores.tsv`. The [input format](../examples/speech/README.md) uses one frame per row. Consecutive repeats count once. A blank separates repeated words. This command consumes scores that a model already produced.

### Verify a local release

```text
./bin/tachyon package dist signing-key
./bin/tachyon verify-package dist allowed-signers
./bin/tachyon verify-package dist allowed-signers --proofs
```

The first command needs an existing private signing key. The second checks the archive and compiler manifest against trusted OpenSSH signers with the identity `tachyon-release`. Obtain the allowed signers independently. Keep the signing key outside the package. Use `./bin/tachyon package dist` for an unsigned local build.

The third command also runs the trusted local [proof checker](proofs.md) on selected compiler sources from the archive. For example, `false and ready()` skips `ready()`, but `ready() and false` must still call it. The [package check](releasing.md) requires a matching file list and never runs the packaged compiler. Verify the binary separately by rebuilding.

### Try the other experiments

- [Compare an external accelerator](accelerators.md#compare-an-external-adapter) with the CPU result using `./bin/tachyon accelerators compare matmul /absolute/path/to/adapter`. Run only an adapter you trust. A matching result alone cannot identify which hardware ran it.
- The [request handler](../libraries/requests/src/requests.ty) keeps a bounded history in one batch. The [desk example](../examples/desk/src/main.ty) reads a request ID and a change separated by a tab. Repeating an ID with the same change returns its original answer.

- Try the [local TLS client and device monitor](files.md). The client checks the peer's name and certificate. The monitor can withhold samples that miss a deadline.
- [Upgrade a counter](live.md) while it serves requests. Request IDs let a client retry an update safely within the documented history.
- [Train a tiny transformer](training.md), resume from a checkpoint and try a versioned prediction endpoint.
- [Multiply matrices](accelerators.md) using `./bin/tachyon accelerators run cpu matmul --workers 2` with a JSON request on standard input. Choose 1 to 8 local workers, up to the number of output rows. Use `run metal matmul` for an opt-in Apple Silicon device request.

These tools have separate commands and dependencies. None changes the syntax of an ordinary function.
