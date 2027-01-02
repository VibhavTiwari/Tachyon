# One board, several views

The [studio project](../experimental/studio/src/main.ty) is a working shoot planner and an example of a small typed component library. One immutable board holds the shot list. Each action returns a new selection and filter. The screen derives the visible rows, progress and remaining minutes.

## Share an interactive file

```text
./bin/tachyon experimental/studio --production -o build/studio
./build/studio offline > build/plan.html
```

Open `plan.html` directly in a browser. Select the flower market shot to see **1 of 5 done** and **45 min left**. Choose Open to hide it or Done to review it. Reset clears all selections and restores All. Use Tab to move between controls, arrow keys to switch filters and Space to toggle a checkbox.

This file contains the complete checklist and illustration. It needs no server, script, network connection or external assets. Each checkbox contributes its own count and duration to the total, including when hidden by a filter. Browsers without CSS `:has()` show the checklist and Reset with a compatibility notice. The file contains the original list only. Changing a selection in the browser never writes to the file. Share the file to give someone a fresh list.

The [offline renderer](../experimental/studio/src/offline.ty) accepts the same boards as the other views. Call `standalone(model)?` to get the HTML. The offline command accepts no extra arguments. Use the local preview for the session estimator.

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

## Create a typed form

Choose **Plan a session** below the board in the local preview. Enter a public title, two shots, 30 minutes per shot and three minutes of setup. The [estimator](../experimental/studio/src/estimate.ty) displays **1 h 3 min**. Enter `02` as the number of shots. The browser focuses that field, explains how to fix it and keeps the other values.

The [fields module](../experimental/studio/src/fields.ty) checks and renders a form from the same schema. Here is a different two-field form.

```tachyon
let schema = Form(version:7,fields:[
    Control(key:"topic",label:"Workshop",rule:ShortText(40)),
    Control(key:"count",label:"Seats",rule:Integer(Limits(low:1,high:20)))
])
let data = read_form(schema,"form=7&topic=Design&count=12")?
let controls = form_controls(data)
```

Use the entry module's field declarations and call this inside a function returning a `Result`. Place the controls inside a GET form, with a hidden `form` field carrying `schema.version` before the controls, then add a submit button. Use `novalidate` if you want Tachyon to report all issues in one response. `form=7` alone requests the initial blank controls. Change the version when you change the schema.

- `data.sent` distinguishes an initial view from a submission. Use the data only when it has been submitted and `data.errors == 0`. Match each value as `Whole(n)`, `Letters(scalars)` or `Problem(issue)`.
- `Letters` stores Unicode scalar values. Use `character_refs` to display them safely in HTML text or quoted text attributes. Combining marks count separately. Decoding rejects malformed UTF-8, control bytes and directional overrides. It decodes percent escapes only once.
- `Problem` distinguishes `Missing`, `TooLong`, `BadNumber` and `Outside`. A number must use ASCII digits and no extra leading zero. No implicit conversion of decimals, exponents, blanks or special floating-point values occurs.
- A form accepts 1 to 8 fields, up to 2,048 encoded query bytes total, labels up to 128 bytes, text limits of 1 to 128 scalars and whole numbers from 0 to 1,000,000. A single raw field can decode to at most 256 scalars before validation. The query limit applies even when each field meets its individual limit.
- Duplicate, missing, reordered or extra keys and a mismatched schema version are request errors. These examples calculate results without writing anything. Reloading the same valid URL repeats a calculation. They do not provide authenticated mutations or persistent conflict resolution.

## Open a native X11 window

The [window backend](../experimental/studio/src/x11.ty) connects to a dedicated X11 display on 127.0.0.1. It uses the board's existing actions, hit testing and pixel renderer. The server receives pixels directly in strips limited by its negotiated request size. Clicking a row changes the shared state. Filters and Reset redraw the board. The client restores exposed pixels, clears rows hidden by a filter and exits on a window manager close request or window destruction.

Use a trusted test machine with an isolated loopback network. The client connects only to loopback. An X server started with TCP enabled can listen on other interfaces, and the X11 connection carries the cookie and screen data without encryption. Keep TCP inaccessible to other hosts. Use a fresh, dedicated server. Do not enable TCP on a personal desktop or disable access controls.

Build the project and choose a free display number from 0 to 999. For display 74, create a fresh session in a directory you control.

```text
./bin/tachyon experimental/studio --production -o build/studio
./build/studio authority 74 build/session74
```

The second command makes a private directory. It reads 16 bytes from the operating system's random device and writes a single display-specific MIT-MAGIC-COOKIE-1 record to `build/session74/Xauthority`. It refuses to reuse an existing directory. Supply the same file to the dedicated X server and client. For example, on an isolated Linux test host with only a loopback interface, start this virtual display in a separate terminal.

```text
Xvfb :74 -screen 0 1024x768x24 -listen tcp -auth "$PWD/build/session74/Xauthority"
```

Start the client from the checkout root.

```text
./build/studio window 74 build/session74/Xauthority
```

Xvfb is a headless display. Use a dedicated visible X11 server with the same settings to interact directly. The window is 800 pixels wide and 646 pixels high for the five-item board. Close the window or interrupt the client, then stop the test server and discard the private session directory. The client never starts a server.

This first backend supports pointer actions on a little-endian 24-bit TrueColor screen with 32-bit BGRX pixels. It requires one IPv4 authority record for the selected loopback display. Unix-domain display sockets, shared desktop authority files, native keyboard navigation, dynamic layout on resize, Wayland, Cocoa and mobile windows remain separate work. See the [X11 core protocol](https://www.x.org/releases/X11R7.7/doc/xproto/x11protocol.html) for the connection, requests and events.
