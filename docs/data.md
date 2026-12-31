# CPU data and model experiments

Run these commands from a trusted checkout. The [data project](../experimental/data) compiles to a binary. All data parsing, training and inference run in Tachyon. The optional [interactive prompt](../experimental/host/src/data.ty) builds native expressions and uses the local package registry.

## Filter, join and sum a stream

```sh
data=experimental/data
./bin/tachyon run "$data" -- group "$data/countries.csv" <"$data/transactions.csv"
```

The first table maps keys 1 and 2 to group 10 and key 3 to group 20. The second table contains amounts. The program drops nulls, unknown keys and nonpositive amounts. It adds the remaining amounts to their group in order of first successful match.

```text
group,total
10,43
20,24
```

To read JSON Lines, pass `group-json` and one object per line.

```sh
printf '%s\n' '{"amount":12,"key":1}' '{"key":2,"amount":null}' |
    ./bin/tachyon run experimental/data -- group-json experimental/data/countries.csv
```

The result has one group, 10, with a total of 12.

The [reader](../experimental/data/src/table.ty) supports two narrow formats.

- CSV starts with `key,amount`. Each field contains a signed integer or is empty. Double quotes around a field are optional. JSON Lines requires exactly `key` and `amount` in either order. Each value must be an integer or `null`. Extra keys, repeated keys, escaped names and nested objects fail.
- A number has magnitude at most 1,000,000,000. Each input line has at most 1,024 bytes before LF. The stream uses a 64 KiB read buffer and batches of 128 rows. The file can end without a newline.
- Use a lookup file with a `key,group` header. Keys are unique. IDs are nonnegative and an empty group means missing. The parser reads fixed blocks, rejects a 65th byte before copying it into the line buffer and accepts at most 4,096 data rows.

## Choose and inspect a query plan

```sh
./bin/tachyon run experimental/data -- explain csv count 1 joined experimental/data/countries.csv
./bin/tachyon run experimental/data -- query csv count 1 joined experimental/data/countries.csv <experimental/data/transactions.csv
printf 'key,amount\n1,4\n1,-3\n2,7\n' | ./bin/tachyon run experimental/data -- query csv min -3 ordered
```

The first command shows the plan without opening the lookup file or reading the stream. The second counts two purchases in group 10 and one in group 20. The third finds a minimum of −3 for key 1 and 7 for key 2.

Use `query FORMAT OP MINIMUM LAYOUT [LOOKUP]`. Choose `csv` or `json` and one of `sum`, `count`, `min` or `max`. Both plans skip rows with missing fields or an amount below the inclusive minimum. The minimum has the same range as an amount.

- `joined` needs a lookup path. The program assigns each group a compact slot, filters before probing the key map and reports only matching groups in first-match order. It reads the whole input before printing totals. The original `group` and `group-json` commands use this plan with `sum` and a minimum of 1.
- `ordered` groups directly by key. Non-null keys must never decrease, even on rows the amount filter drops. The program holds one active group and prints each completed group as it goes. A late error can follow valid output. Check the exit status and discard the entire output on failure.

Both plans scan the input once without temporary files. Their fixed workspaces occupy 134,208 bytes for joined queries and 68,672 bytes for ordered queries. These figures exclude the executable, runtime, stack, bounded lookup maps and group order list. Neither plan sorts an unordered file or joins two unbounded tables.

## Train a small model

```sh
work=$(mktemp -d)
data=experimental/data
./bin/tachyon "$data" --production -o "$work/run"
"$work/run" train 42 "$work/model.tn" <"$data/points.csv"
"$work/run" predict 2 3 <"$work/model.tn"
```

Use a new model path inside a private directory. Training rejects an existing readable file. The check cannot exclude a concurrent writer. The [fixture](../experimental/data/points.csv) contains 121 distinct points from the rule `2*x + 3*y`. The model never reads that rule. A correct prediction for 2 and 3 is 13.

- Input starts with `x,y,target` followed by 10 to 4,096 integer rows. Features are in the range −10 to 10 and targets in −50 to 50. Training keeps the small dataset in memory. Row indices 0, 5, 10 and so on form the validation set. The remaining rows train the model and determine the constant mean baseline.
- The [network](../experimental/data/src/dense.ty) has two inputs, a two-unit ReLU layer and one linear output. It uses no biases. Each scalar carries a value and a derivative. The product rule accumulates both contributions when two paths share an input. At zero the ReLU derivative is defined to be zero. Six forward passes compute a full gradient per example. This method is intended for small models.
- The seed ranges from 0 to 65,535. Ten passes of stochastic gradient descent use a learning rate of 0.03. Inputs and targets are divided by ten for training. Both layers together scale linearly when the inputs are multiplied by a positive constant, so inference uses the original units.
- Only a quantised model that beats the baseline on held-out mean squared error is saved. Seed 42 on x86-64 Linux yielded roughly `3.32e-10` against `121.335625` on 25 held-out rows. Reloading the model predicted `12.999991942126`. This synthetic example checks the training and reload path. It says little about real-world accuracy.

## Portable model format

The [decoder](../experimental/data/src/model.ty) accepts the following two ASCII lines. The second line here implements `2 * max(x,0) + 3 * max(y,0)`.

```text
TachyonDense1,i32e6,2,2,relu,1,6
1000000,0,0,1000000,2000000,3000000
```

The fixed header specifies the format, weight type, input width, hidden width, activation, output width and weight count. Each signed integer is a weight in millionths, truncated toward zero and limited to ±1,000,000,000. Each hidden unit receives two consecutive weights. The final two multiply the hidden outputs. The decoder validates the exact header before constructing the weight list. It never allocates from a file-supplied dimension. It rejects wrong counts, out-of-range integers, extra rows and oversized lines. Inference accepts two integer inputs from −10 to 10 and uses Float64. There is no executable payload or general model importer.

## Save and replay an experiment

```sh
./bin/tachyon data repl 42 experimental/data/points.csv
```

Try these lines in the prompt.

```text
seed
let n = 3
derivative_of_square(Float64(n))
model(2, n)
:metrics
:export trial
:quit
```

Each expression builds and runs a fresh native program. Earlier `let` lines run again. Use deterministic expressions without side effects. Code executes with your permissions and reads standard input from an empty stream. A failed expression leaves the last successful program available for export.

A new export directory contains the tested project, seed package, exact lock, offline dependency cache, training sources, model, dataset and SHA-256 manifest. Keep the hidden cache. Run `./bin/tachyon data replay trial` from the checkout. It verifies the snapshot, rebuilds both modes, runs the tests, retrains and compares the model, metrics and last output byte for byte. A digest detects drift in a trusted snapshot. Review all code before running an export from someone else.

## Validation

`./bin/tachyon data test` exercises both modes, compares all six weight gradients and two shared input derivatives with centred finite differences to within `1e-7`, checks invalid files, reloads all 25 held-out predictions and changes a dataset to make replay fail.

`./bin/tachyon data test --large` also exercises Linux with an 8 MiB process address-space limit. A 12,600,000-byte stream of 600,000 JSON records produced totals of 1,200,000 and 600,000 in both modes. The file exceeds the memory available to this process.

`./bin/tachyon data test --physical` sizes a separate Linux production run from `MemTotal`. A Tachyon producer pipes a repeating 15-record fixture into the native program. JSON indentation pads each record to 1 KiB including its newline. This checks bounded streaming with three join keys. It does not measure high-cardinality joins or realistic throughput. The scanner skips aligned blocks of spaces while counting every byte against the line limit.

The [query tests](../experimental/data/queries.ty) compile both modes and check all four reductions, nullable fields, negative amounts, batch boundaries and ordering errors. Run them with `./bin/tachyon run experimental/data/queries.ty --production -- "$PWD/build/query-tests"` using a fresh directory name under an existing `build` directory.

On x86-64 Linux the explicit `query json sum 1 joined` plan processed 10,350,000 records (10,598,400,000 bytes) in each mode with an 8 MiB address-space limit. The machine reported 10,451,398,656 bytes of RAM. Each 15-row cycle contributes 30 to group 10 and 15 to group 20. Both runs matched the independent totals of 20,700,000 and 10,350,000. Separate checks under the same limit matched 200,000 ordered keys and 4,096 distinct joined groups. Both modes rejected a 4,097th lookup row and an oversized 13 MB lookup line.
