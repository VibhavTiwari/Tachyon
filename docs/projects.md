# Your first Tachyon project

Use an Apple Silicon Mac or an x86-64 Linux computer. Start in the repository root after [cloning Tachyon](../README.md#run-the-example). The first command builds the compiler from the bundled seed. All of the commands below work offline after cloning.

## Run the orders report

```sh
work=$(mktemp -d)
cp -R examples/report "$work/report"
./bin/tachyon test "$work/report"
./bin/tachyon run "$work/report" -- "$work/report/orders.csv" "$work/daily.csv"
cat "$work/daily.csv"
```

Two paid orders add up to 20,000 paise. The unpaid order contributes zero.

```text
date,paid_paise
2026-12-28,20000
```

The argument after `run` selects the project. Everything after `--` goes to the program. To keep an executable, use the following commands in the same terminal.

```sh
./bin/tachyon "$work/report" --production --incremental -o "$work/orders"
"$work/orders" "$work/report/orders.csv" "$work/daily.csv"
```

## Edit the program and check it

Open `$work/report/src/main.ty` in your editor. Change `"Report saved."` to `"Daily report saved."`. Save it, then run the previous two commands again. The program should print your new message. The totals should stay the same.

Next, change `20000` to `20001` in the named test at the bottom of `src/totals.ty`. Run this one test.

```sh
./bin/tachyon test "$work/report" --filter "paid orders add to the daily total"
```

The command should fail. It tells you which file and line to inspect, then shows the expected and actual amounts. Change it back to `20000` and run the tests in production mode.

```sh
./bin/tachyon test "$work/report" --production
```

## How the files fit together

The [manifest](../examples/report/Tachyon.toml) contains `entry = "main"`. This selects `src/main.ty`. A different entry name selects a different file. The manifest accepts one entry setting, blank lines and whole-line comments beginning with `#`.

| Source | Responsibility |
| --- | --- |
| [main.ty](../examples/report/src/main.ty) | Take the two paths, open the input and save a completed report |
| [reader.ty](../examples/report/src/reader.ty) | Check the header and process one record at a time |
| [csv.ty](../examples/report/src/csv.ty) | Split each record into fields, including quoted commas and doubled quotes |
| [totals.ty](../examples/report/src/totals.ty) | Validate dates and amounts, then add paid orders without overflowing |

A project has one flat `src` directory. Use regular files whose names contain letters, digits and underscores and start with a letter or underscore. The loader copies the files into separate frames before compilation. The compiler starts at the entry file and visits each imported module once. It checks every function in those modules. Files outside the import graph do not contribute code or tests.

See [module imports](modules.md) to use a namespace, import a record by another name, share traits or publish a library of data types.

## Try a bad row

Add a malformed order to the copy. Keep the previous output for comparison.

```sh
cp "$work/daily.csv" "$work/before.csv"
printf '2026-12-28,paid,12x\n' >>"$work/report/orders.csv"
"$work/orders" "$work/report/orders.csv" "$work/daily.csv"
cmp "$work/before.csv" "$work/daily.csv"
```

The report command exits with status 1 and identifies row 5. The comparison succeeds because the previous file is intact.

## CSV rules

The first line must be `date,status,amount_paise`. Each subsequent line contains an ISO calendar date, `paid` or `unpaid`, and a nonnegative whole number of paise. The reader accepts LF and CRLF endings. Quoted fields can contain commas and escaped quotes. Each record fits on one physical line. Embedded line breaks and extra columns are rejected.

The report lists dates in order of first appearance. A day with only unpaid orders has a total of zero. A header alone produces just the output header. The program holds one input line, the totals by date and the finished output in memory. See [file operations](files.md) for platform limits and replacement rules.

## Build a client of a local request library

The [desk client](../examples/desk/src/main.ty) imports `serve` from a [separate package](../libraries/requests/src/requests.ty). Copy the client into a fresh working directory so the lock file and cache stay outside your checkout. Use a private registry you control.

```sh
work=$(mktemp -d)
cp -R examples/desk "$work/client"
./bin/tachyon publish libraries/requests requests 1.0.0 "$work/registry"
./bin/tachyon resolve "$work/client" "$work/registry"
printf 'a\t2\nb\t3\na\t2\n' > "$work/jobs.tsv"
./bin/tachyon run "$work/client" --production -- "$work/jobs.tsv"
```

Each row adds a positive whole number to a counter. Repeating a request ID with the same amount returns its original reply, so the example prints 2, 5 and 2. Reusing that ID with another amount rejects the batch before printing any replies. IDs take 1 to 64 ASCII letters, digits, underscores or hyphens. Separate the ID and amount with one tab.

The library handles 1 to 1,024 rows and up to 256 distinct IDs. This client chooses 64. The history lasts for one call only. A new call starts at zero. The [integration test](../tests-native/requests.ty) uses a disposable signing key, resolves an updated library with a different conflict message and restores the old version. The rebuilt client must match the original binary byte for byte.

On a shared x86-64 Linux host, launching the three-row client and waiting for it to exit took a median 354 µs in development and 377 µs in production across 31 runs per mode after four warm-ups. These times include input and output. In ten 1,024-row runs per mode with 64 unique IDs, the highest observed process memory readings from Linux `VmHWM` were 160 KiB and 168 KiB respectively. Sampling can miss a late peak. Both modes also cross-compiled for Linux ARM64 and RISC-V, macOS ARM64 and Android ARM64. The file-based client requires calls unavailable on the Windows and iOS targets.
