# Bound queries and invoice access

The [example](../experimental/queries/src/main.ty) builds a small invoice table and serves a typed request. Each request supplies values for a fixed set of filters. The [store](../experimental/queries/src/store.ty) has no query text parser, database driver or network dependency.

```text
./bin/tachyon run experimental/queries --production --stdio-only
./bin/tachyon test experimental/queries --dev --stdio-only
./bin/tachyon test experimental/queries --production --stdio-only
```

The demo prints `Read 1 row.` followed by `Invoice 1, paid true`.

## A lookup

```tachyon
let query = Query(tenant: 1, filter: ByCode("O'Connor"), amounts: false, after: 0, limit: 10)
let rows = select(db, viewer, query)?
```

Use the declarations in the example project. The caller must supply the active database and a principal from an authenticated session. Accept only `Query` fields from the requesting client. Bind a literal code, a positive invoice number, a payment status or an explicit request for all authorised rows. The characters in `O'Connor`, `100%` and `team_*` are ordinary text. A code comparison uses exact, case-sensitive equality.

## What a request can see

- An unknown user, a suspended account, a stale revision or a different tenant gets an access error. The store checks permission before scanning rows.
- `OwnRows` can see only invoices owned by the authenticated user in that tenant. A request for an amount fails. A lookup outside that user's rows gives the same empty list as a missing invoice.
- `Accounts` can see that tenant's invoices. The caller must request amounts explicitly. Every other amount is `Hidden`.
- A result contains the invoice number, payment status and amount projection. Codes, private notes and account identifiers stay out of results. `audit(result)` returns a row count or a fixed refusal, with no query or private fields.
- `revoke(db, user)?` returns a replacement database. Publish it before the next request and retire older copies. A retained snapshot still has its original grants. Assign a new revision if access is restored.

## Limits and trust

`load` accepts up to 4,096 invoices and 256 unique user grants. Require increasing invoice numbers within each tenant. Limit each code to 1–128 bytes with no ASCII controls, each private note to 1,024 bytes, and each result to 1–100 rows. Use the last returned invoice number for the next page's exclusive `after` cursor. A lookup checks a grant then scans at most one table. Stop when the page fills.

The application controls the database, permissions, principal and code that can access them. Tachyon records are ordinary values. A caller holding raw records can read them or construct different ones. These checks apply to requests through this API. Authentication, durable transactions, process isolation, general SQL support and enforcement across arbitrary application code remain separate work. The table is read-only between policy changes.
