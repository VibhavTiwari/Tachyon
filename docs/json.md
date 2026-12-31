# Bounded JSON

The [JSON module](../experimental/json/src/json.ty) checks a complete document, normalises its spelling and selects individual fields or array elements. Pass a UTF-8 string. The returned value is JSON text, preserving the distinction between the number `1`, the string `"1"` and a missing field.

```text
./bin/tachyon run experimental/json --production -- '{"paid":true,"amount":12.50}'
./bin/tachyon run experimental/json --production -- '{"paid":true,"amount":12.50}' '"amount"'
./bin/tachyon run experimental/json --production -- '[99,null]' 1
```

The three answers are `{"amount":12.50,"paid":true}`, `12.50` and `null`. A missing member produces an error and a nonzero exit. To select an object key, give the selector as a quoted JSON string. Use an unquoted zero-based integer for an array.

## Library calls

- `canonical(source)` returns `Result[String, String]`. The parser removes insignificant whitespace and sorts object fields by their encoded ASCII keys. Arrays keep their order.
- `select(source, selector)` has the same result type. It checks the entire input before returning a member. A bad trailing element fails even if the requested value was first. Pass the returned text into another call to navigate further.

Numbers retain their original sign, exponent spelling and every digit. `1`, `1.0` and `1e0` can therefore have different output. The project defines its own stable representation and does not implement RFC 8785 signing canonicalisation.

[Strings](../experimental/json/src/strings.ty) encode non-ASCII and control characters with lowercase hexadecimal Unicode escapes. Supplementary characters use surrogate pairs. Unpaired surrogates, raw controls, invalid escapes and duplicate keys are rejected. For example, `"a"` and `"\u0061"` denote the same key. Distinct Unicode scalar sequences stay distinct. Input strings must already be valid UTF-8.

## Scope and checks

Each input and canonical output is limited to 65,536 bytes. Nest at most 32 containers. Each container can hold up to 256 members. Each string supports up to 4,096 segments. A segment is one plain printable ASCII run, one escape or one non-ASCII scalar. Errors report zero-based byte positions where applicable. The CLI also inherits OS command-line length limits. For large files use a streaming reader.

```text
./bin/tachyon test experimental/json --dev
./bin/tachyon test experimental/json --production
```

The tests cover malformed syntax, exact numbers, Unicode, escaped duplicate keys, limits, stable rewriting and selection. An additional Linux x86-64 check round-tripped 1,000 generated inputs through an independent JSON reader and confirmed that a second pass preserved the same text.
