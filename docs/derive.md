# Generate JSON and a command-line program from a record

Create a file called `note.ty` containing one record declaration.

```tachyon
type Note { id: Int, title: String, done: Bool }
```

Run these commands from the checkout root. Choose a new output filename for generation. The compiler checks the generated program before a single atomic creation. Other writers cannot be overwritten. Use a directory you control on a filesystem with hard links.

```
./bin/tachyon run tools/derive.ty --production -- note.ty build/note_cli.ty
./bin/tachyon run tools/derive.ty --production -- note.ty build/note_cli.ty --check
./bin/tachyon run build/note_cli.ty --production -- 42 "Bring tea" false
```

The second command checks the existing file byte for byte. An edited output, a changed schema or a missing file causes an error. It leaves the destination untouched. The last command prints one JSON object.

```json
{"id":42,"title":"Bring tea","done":false}
```

The generator writes ordinary Tachyon source. Read `to_json(row)` to see how the encoder works. `from_args()` builds a typed record from positional arguments in declaration order. The generated program needs neither the generator nor the original declaration at runtime.

- Choose an uppercase initial for the type and a lowercase initial for each field. Continue with ASCII letters, digits or underscores. Names can use up to 64 bytes.
- Use 1 to 32 distinct fields separated by commas or newlines of type `String`, `Bool` or `Int`. Keep the declaration within 8 KiB. Omit comments, extra declarations and trailing commas.
- Pass `true` or `false` for a Boolean and decimal digits with an optional leading minus for a signed 64-bit integer. Missing, extra or invalid arguments produce an error and exit status 1.
- Quotation marks, backslashes and ASCII control characters are escaped in JSON strings. Unicode text stays in UTF-8. Treat the output as JSON data. An HTML page needs its own context-specific escaping.

This is an explicit build step. The generator reads a restricted grammar, reconstructs the declaration and asks the local compiler to check the entire generated program before writing the output. It never runs code from the input.
