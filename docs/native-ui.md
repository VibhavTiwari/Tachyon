# A terminal interface in Tachyon

Run a small reading tracker in a terminal.

```text
./bin/tachyon run experimental/native-ui --production
```

Type `name Laps`, press Enter, then enter `+` twice. The latest frame shows

```text
[Laps]
[##--------] 2/10
+ | - | reset | name TEXT | quit
```

Use `-` to undo one step, `reset` to clear the count and `quit` to stop. The count stays between zero and ten. Invalid commands leave it unchanged. Closing the input stream exits cleanly. Nothing is saved to disk.

## Reuse the components

Copy [terminal.ty](../experimental/native-ui/src/terminal.ty) into a project's `src` directory. This module builds text without touching the terminal.

```tachyon
module main
from terminal import panel
from terminal import meter
from terminal import actions

permissions scoped {}

fn screen() -> Result[String, String] {
    let bar = meter(3, 4, 8)?
    let buttons = actions(["next", "back"])?
    panel("Lessons", [bar, buttons])
}

fn main() {
    match screen() {
        Ok(frame) => print(frame)
        Err(problem) => print(problem)
    }
}
```

The [tracker](../experimental/native-ui/src/main.ty) turns each line into an `Event`. Its `update` function produces a new `Goal`, a request to stop, or a message. The separate `view` function composes the next frame. Only the outer loop reads input or prints frames.

This experimental interface uses line input and text output. It has no graphical windows, web renderer or raw keyboard mode. A panel takes 1–12 rows. Its title and each row must have 1–64 printable ASCII bytes with at least one visible character. Controls, escape sequences and non-ASCII text are rejected before rendering. The bound applies to rendered fields, after the runtime reads a line. The terminal's own input echo is outside the application. An action row takes up to eight labels. A meter takes 1–32 cells and a goal of 1–1,000,000.

Run both versions of the component and event tests.

```text
./bin/tachyon test experimental/native-ui --dev
./bin/tachyon test experimental/native-ui --production
```
