# Import project and package declarations

Use the [project layout](projects.md) with an entry file and one module per file in `src`. A [resolved package](projects.md#build-a-client-of-a-local-request-library) uses the same syntax.

In `src/items.ty` define the data and operations together.

```tachyon
module items

pub type Item { cents: Int }
pub enum Choice { Missing, Found(Item) }
pub const FEE = 10

fn tax(n) { n + 1 }
pub fn amount(x: Item) { tax(x.cents) }
```

In `src/main.ty` use a module alias and two selective imports.

```tachyon
module main
import items as inv
from items import Item as Ticket, amount as price

fn main() {
    let item = Ticket(cents: 40)
    let result: inv.Choice = inv.Found(item)
    match result {
        inv.Choice.Missing => 0
        inv.Choice.Found(x) => x.price() + inv.FEE
    }
}
```

The answer is 51. `import items` lets you use `items.Item`, `items.Choice`, `items.Found`, `items.FEE` and `items.amount`. An alias such as `inv` names that module in just this file. Choose a namespace name distinct from your locals, fields and other imports. You can import individual cases as well, for example `from items import Found as Got`.

- `pub` makes a declaration visible. An exported enum also makes its cases visible. A private helper such as `tax` stays private. Imports never re-export a name.
- Importing a type twice preserves its identity. Different dependencies can use the same names for their own records, functions and cases.
- Dependency records can be generic. Existing entry-file records and enums retain their project-wide scope. Put a new reusable type in its own module.
- Export integer, text or Boolean constant values. Constant expressions and `const fn` calls are evaluated within their defining file. Use an imported constant in ordinary code.
- Imports precede permissions and other declarations. Pick one name per namespace or alias. Cycles, missing members and ambiguous bindings fail before code generation.

Run the example with `./bin/tachyon run PATH_TO_PROJECT --production`. No module lookup runs in the finished program.

## Publish a library of data types

A package can define just the data shared by its clients. Put this example in `schema/src/models.ty`.

```tachyon
module models

/// A score before the bonus.
/// example Score(points: 40)
pub type Score { points: Int }

/// example Rating.Good(3)
pub enum Rating { Poor, Good(Int) }

/// example BONUS
pub const BONUS = 2
```

Run `./bin/tachyon doc schema` to list the exports and type-check the examples as a client. Use `./bin/tachyon publish schema models 1.0.0 registry` with a local registry you control. A client that resolves `models 1.0.0` can write `import models as m` and use `m.Score(points: 40)`.

Start each public declaration on its own line. Keep a function's signature on one line. Each published module needs a public declaration. The index lists exported record, enum, constant and trait names without showing their bodies. Put trait examples on functions that use the trait. Overloads can have separate examples.

## Use composition and hide data

A record can hold another record. Let a module own its invariants by marking the protected fields `private`.

```tachyon
module wallet

pub type Balance { private amount: Int, label: String }

pub fn initial() { Balance(amount: 7, label: "Opening balance") }
pub fn read_amount(x: Balance) { x.amount }
```

In the entry file, an account contains a balance. The label can change without exposing the amount.

```tachyon
module main
import wallet as w

type Account { balance: w.Balance }

fn main() {
    let b = w.Balance(..w.initial(), label: "Savings")
    let account = Account(balance: b)
    print(account.balance.label)
    w.read_amount(account.balance)
}
```

The program prints `Savings` and `7`. Outside the defining module the compiler rejects direct reads, named construction and updates of `amount`. A copy with a public label change retains the original amount. These checks also apply to generic records. All fields of a dependency's unexported record are hidden by default. A private field needs a project module. This controls source access, with no runtime access check.

## Give different types a common interface

A trait lists the methods a generic function needs. Implement them as ordinary functions on a record or enum. Each type keeps its own data and implementation.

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

This prints 25 and 15. The compiler picks the direct call for each type. A trait creates no class, object wrapper or dispatch table.

- Use `self` as the first method input. Additional inputs need names and types, for example `fn price(self, units: Int) -> Int`. Call it with `item.price(2)` or `item.price(units: 2)`. Give each requirement its own name.
- The implementation is an ordinary function with explicit input and result types and matching `read` positions. Give it the declared labels after the receiver. A method cannot restrict the numeric domain of an input. A receiver's file supplies its methods. Make the functions public if the type is declared in a dependency.
- Use `pub trait Priced` to export a trait. A client can use `from contracts import Priced` or `import contracts` with `fn total[T: contracts.Priced](x: T)`. Use dot calls on the bounded argument to select its methods.
- `T: Priced + Named` combines two independent interfaces. Disjoint method names are required. A function can require up to sixteen traits per type parameter. Any missing method fails the call, including requirements the function never invokes.
- Keep shared behaviour in bounded functions such as `total`. Bounds apply to generic functions. There are no runtime trait objects, default method bodies, implicit inheritance or dynamic dispatch.

### Use the receiver's type in a trait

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

This prints `true` and then `false`. Lowercase `self` is the first input. Uppercase `Self` means that input's type, here `Point`. It can also appear in the result or inside another type, as in `fn pair(self) -> List[Self]`.

A `read` receiver borrows an existing value. Bind it to a local variable before calling the method. While an input is borrowed, a later argument cannot replace that value. All overloads of a function must agree on which positions borrow their inputs.
