# One board, several views

The [studio project](../experimental/studio/src/main.ty) is a working shoot planner and an example of a small typed component library. One immutable board holds the shot list. Each action returns a new selection and filter. The screen derives the visible rows, progress and remaining minutes.

## Render a page

Run these from a built checkout. Open the generated files in a browser to inspect the two states.

```text
./bin/tachyon experimental/studio --production -o build/studio
./build/studio > build/plan.html
./build/studio 's=1&v=0&e=open' > build/open.html
```

The first page starts at 65 minutes. The second marks the first shot complete, hides completed shots and shows 50 minutes. The files are snapshots. For live actions, run the binary as a CGI endpoint. It reads `QUERY_STRING` when `GATEWAY_INTERFACE` is set and emits a complete HTML response with headers. A GET form submits to the same URL. Each button represents one event. A bad request returns HTTP 400. No client script, cookie, session or database is required. The browser history holds the previous views.

The [browser renderer](../experimental/studio/src/browser.ty) owns markup, colours, layout and drawing. Every card uses a real keyboard-accessible button. Filters and cards expose their selected state with `aria-pressed`. A labelled progress bar tracks completed work. On narrow screens the illustration disappears and the controls wrap. All application text is escaped. Do not put secrets in the board or its URLs.

## Use the components

Replace `shoot()` with a board for your application. Reuse the declarations in the entry module plus [board.ty](../experimental/studio/src/board.ty) and [browser.ty](../experimental/studio/src/browser.ty). For example, inside a function that returns `Result[String,String]` you can write

```tachyon
let checklist = Board(
    title: "Launch",
    eyebrow: "Flight plan",
    items: [
        Item(title: "Test the build", category: "Checks", minutes: 15),
        Item(title: "Publish", category: "Release", minutes: 5)
    ]
)
let first = apply(checklist,begin(),Toggle(0))?
let open = apply(checklist,first,Show(Open))?
Ok(page(screen(checklist,open)?))
```

The result is a page with one visible item, Publish. Keep the board and item order fixed while handling actions. A `Toggle` uses the original zero-based key even when a filter hides other rows. `Show` accepts `All`, `Open` or `Closed`. `Reset` starts again. A board accepts 1 to 16 items, 1 to 1440 minutes per item and short, single-line labels of up to 128 UTF-8 bytes.

The generated form sends the previous selection as a decimal bit mask, the filter as 0, 1 or 2, then one action. The decoder accepts just this order and canonical decimal numbers. It rejects extra fields, missing fields, unknown bits, escaped aliases and out-of-range actions. Treat the whole query as user input. Anyone can select any valid state. This is a personal view over a public list and has no authority to change shared data.

```text
./bin/tachyon test experimental/studio --dev
./bin/tachyon test experimental/studio --production
```

The tests enumerate the 32 possible selections and three filters in the demo. They check the resulting state after every toggle and exercise invalid input and HTML escaping.

## Try it locally

Run `./build/studio serve` after building the project. Open the printed address on this computer. Press Tab to reach an item and Enter to toggle it. Choose Open to hide completed items, Done to review them, or Reset to start again.

The [preview](../experimental/studio/src/preview.ty) listens only on 127.0.0.1 on a system-selected port. It uses one connection per HTTP/1.1 GET, reads at most 8 KiB of headers, checks the host and port, and rejects request bodies. A peer gets two seconds. The preview stops once it has handled 128 connections, been idle for one minute or spent five minutes accepting connections. The user can stop it earlier with Ctrl+C. Reserve the workspace and lanes 25 and 26 for this call. The preview is for local public sample data only. It has no authentication, encryption or shared storage.

## Render the same state as native pixels

The [raster renderer](../experimental/studio/src/raster.ty) draws the board directly into memory. It uses the same `screen` and `apply` functions as the browser. It draws an 800-pixel-wide bitmap with a small uppercase alphabet, clips long labels by cell count and substitutes a question mark for unsupported characters.

```text
./build/studio frame > build/all.bmp
./build/studio frame 68 288 153 186 > build/remaining.bmp
```

The second command clicks the first row and then the Open filter. It produces an 800 × 566 image with four items and 50 minutes remaining. The first coordinate measures pixels from the left, the second from the top. Supply at most 64 pairs. A miss or an incomplete pair returns status 1 before sending any image.

To embed the renderer, send pointer coordinates to `hit(view, x, y)`. A hit returns `Some(event)`. Apply it to the model and rebuild the view. A miss returns `None`. Call `paint(view)` to get the byte count of a complete uncompressed BMP in the workspace. The 54-byte header is followed by top-down BGRX rows of 3,200 bytes each. Painting overwrites this region, including the unused byte of every pixel. Reserve 610,407 words for the largest frame, or start with an empty workspace and let `paint` reserve it once. Use separate storage for network I/O. This backend supplies pixels and hit testing. It does not create operating-system windows or connect to a device event loop.
