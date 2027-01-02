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
