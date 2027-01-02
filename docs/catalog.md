# A loopback price catalog

Run the [example](../experimental/catalog/src/main.ty) on x86-64 Linux or an Apple Silicon Mac.

```
./bin/tachyon run experimental/catalog --production
./bin/tachyon test experimental/catalog --dev
./bin/tachyon test experimental/catalog --production
```

The program prints `Item 8 costs 240 cents.` It creates a read-only index, opens a TCP connection to its own ephemeral port on 127.0.0.1, looks up the item and closes the three handles. No process keeps listening after the example exits.

## Use the library

The [catalog module](../experimental/catalog/src/catalog.ty) exposes four operations. Keep the record and enum declarations in your entry module as shown in the example.

1. Call `load_prices(rows)?` once on the server. An empty catalog is valid. The loader accepts up to 4,096 unique, nonzero item numbers and checks that every price is an unsigned 32-bit amount in cents.
2. Call `send_query(client, item, 1000)?` on a fresh connection. The client sends one item number and closes the writing half of its socket.
3. Call `answer(catalog, peer, 1000)?` on the accepted connection. The server validates the entire request, looks up its item and sends one reply.
4. Call `read_reply(client, item, 1000)?` on the client. Match `Found(cents)` or `Missing`. A free item returns `Found(0)`.

The last argument of each network operation is its own polling budget in milliseconds, from 1 through 30,000. The server shares one budget across reading and replying. Connection setup is separate. Close both handles even on errors. Reserve the first ten workspace bytes exclusively while a call is active. The example allocates two 64-bit words once. Do not interleave calls using this scratch space.

## Wire format

A single byte gives the payload length. Payloads begin with a one-byte tag, followed by unsigned 32-bit fields in network byte order.

| Message | Payload length | Tag | Fields |
| --- | ---: | ---: | --- |
| Lookup | 5 | 1 | Item |
| Found | 9 | 2 | Item, cents |
| Missing | 5 | 3 | Item |

Both ends require the sender to finish its stream immediately after the frame. Invalid lengths, tags, short frames, trailing data, mismatched keys and unfinished requests fail. No packet controls memory allocation.

Use public data only. Other local processes can reach the listener. This example provides no authentication, encryption, persistence, concurrent scheduling or SQL. The in-memory index lasts for the lifetime of the value.
