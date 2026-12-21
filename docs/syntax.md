# Tachyon syntax guide

Each runnable example is a complete program. Save it as `demo.ty`. From the repository root on an Apple Silicon Mac with Python 3.9 or newer, run the following commands.

```sh
python3 -m tachyon demo.ty --check
python3 -m tachyon demo.ty --dev -o demo
./demo
python3 -m tachyon demo.ty --production -o demo
./demo
```

The first command checks the program. Both builds use the same safety checks. Production also runs Vulcan. See the [README](../README.md) for memory and performance limits. The last three sections describe proposals.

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

## The basics

Each local example is a complete program. Pick one, save it as demo.ty and run it with the updated compiler.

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

Use `let` to name a value once. Start a name with a letter or underscore. After that, digits are fine too. The compiler ignores the rest of a line after `//`.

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

Use `var` when the value will change. Assign to the same name to replace the score. Its type stays the same. Each name can only be declared once in a scope.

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

## Calls and types

Pass the value as the first input or write it before a dot. Both forms call the same function, with inputs evaluated once from left to right.

### Ordinary call

Define a function with fn, then call it by name. The final expression inside the function gives its answer.

```tachyon
fn square(x) { x * x }

fn main() { square(5) }
```

**Output**

```text
25
```

### Dot call with another input

The 5 becomes the first input. The 3 is the second. This means add(5, 3).

```tachyon
fn add(x, y) { x + y }

fn main() { 5.add(3) }
```

**Output**

```text
8
```

### Use both spellings

Square 3, then add 2. The same calculation is add(square(3), 2).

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

List[Int] means a list of whole numbers. Use type annotations for inputs other than the default Int. Give a recursive function an explicit return type when it returns something other than Int.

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

### A function that prints

A `Unit` function finishes without giving back a value. A final print, assignment or loop leaves no extra result for main to display.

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

A var can hold a new list after each change. Sum adds up all the numbers.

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

The list has no item at position 10. Use get_or when a sensible default exists. Tachyon evaluates the default even when it finds the item.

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

Check for zero first. The underscore accepts any remaining value.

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

## Tensors

A tensor here is a nonempty rectangular grid of whole numbers. Rows and columns start at 0. The current version supports two dimensions and checks dimensions, indices and arithmetic.

### Build a grid

There are two rows and three columns. The second row starts with 4.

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

### Reshape a list

Fill a two-by-two grid row by row. The number of values must equal rows times columns.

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

### Transpose and flatten

Transpose swaps rows and columns. Flatten reads the new rows into the list [1, 3, 2, 4].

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

### Multiply matrices

Multiply each row by the column and add the products. The first result is 1 × 5 + 2 × 6. The left column count must equal the right row count.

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

## Future language ideas (proposed)

These partial examples describe ideas for future versions. The current compiler does not implement these features.

### Decimal values

Represent a number with a fractional part. Whole paise are safer for exact prices.

```text
let width: Float = 2.5
```

### Text interpolation

Insert a value into text. Today the braces inside a string are ordinary characters.

```text
let name = "Mira"
print("Hello, {name}!")
```

### Named constants

Give a fixed value a name while building the program.

```text
const MAX_TRIES = 3
```

### Generic functions

Pass any type in and get the same type back. T stands for that type.

```text
fn identity[T](x: T) -> T { x }
```

### Early return

Leave a function immediately for a free item. Today, write an if with an else branch.

```text
fn fee(free: Bool) {
    if free { return 0 }
    20
}
```

### Short, unnamed functions

Create a function inside an expression and save it for later use.

```text
let twice = fn(x) { x * 2 }
twice(4)
```

### Remember a nearby value

A closure can remember the value of minimum from where you wrote the function.

```text
let minimum = 5
let big = fn(x) { x >= minimum }
```

### Sort and limit

With suitable functions, keep paid orders, sort from oldest to newest and add the totals of up to ten orders. Sorting and taking a fixed count are proposed additions.

```text
orders.filter(paid)
    .sort_by(date)
    .take(10)
    .map(total)
    .sum()
```

### Pass an error to the caller

A question mark would extract a successful value or immediately return the error.

```text
fn adult(n: Int) -> Result[Bool, String] {
    let age = check_age(n)?
    Ok(age >= 18)
}
```

## Future modules and proofs (proposed)

These examples describe possible tools for sharing and checking code. A proof feature would need a formal verifier.

### Modules and exports

Group related code together. Make double visible outside its module.

```text
module prices
pub fn double(x: Int) -> Int { x * 2 }
```

### Imports

Bring functions into scope. Use a local name to avoid a clash.

```text
from prices import double
from stats import mean as average
```

### Tests

Run one example and check the answer against the expected value.

```text
test "square of three" {
    assert square(3) == 9
}
```

### Contracts

Specify what the caller must supply and what the function promises.

```text
fn half(n: Int) -> Int
    requires n >= 0
    ensures result >= 0
{ n / 2 }
```

### Proof request

Ask a verifier to prove the claim for every allowed input. Any claim the verifier cannot establish stays unproved.

```text
prove nonnegative(n: Int) {
    n >= 0 implies half(n) >= 0
}
```

## Future systems and ML (proposed)

These features still need runtime support, libraries or both. The proposed spellings may change.

### Read-only access

Read a value temporarily while the caller keeps ownership.

```text
fn size(data: borrow Bytes) -> Int {
    data.len()
}
```

### Transfer ownership

Give next control of the buffer. The compiler would reject further use of the old name.

```text
let next = move buffer
```

### Background work

Start a separate task and wait for the answer when you need it.

```text
let job = spawn square(9)
let answer = await job
```

### Stateful worker

Define a worker with its own count. It would handle one message at a time.

```text
actor Counter {
    state count = 0
    on Add(n: Int) { count = count + n }
}
```

### Send a message

Ask a counter to add 5 without waiting for a reply.

```text
let counter = spawn Counter()
send counter, Add(5)
```

### Supervision

Restart a failed worker. Keeping its old value would need a separate recovery plan.

```text
let counter = supervise(fn() {
    spawn Counter()
})
```

### Live upgrades

Switch code between messages after checking how to move the state safely.

```text
upgrade counter to CounterV2 using migrate
```

### Parallel lists

Resize independent images at the same time and keep the results in order.

```text
images.parallel_map(resize)
```

### Machine learning

A future library could find how quickly a calculation changes. For x squared at 3, the slope is 6.

```text
let slope = grad(fn(x) { x * x })
slope(3.0)
```
