# Examples

Runnable example scripts for the [`juia`](..) GUI automation library. Windows-only:
most drive a real, isolated Microsoft Edge instance; `win32_native_dialog.py` uses a
small self-contained native Win32 window. Every example asserts the observed
behaviour, so a script exiting with status 0 means every step worked.

| Script | What it shows |
| --- | --- |
| `examples/print_edge_tree.py` | Launch Edge, wait for its window and page, and print the UI Automation subtree (`Element.print_subtree`). |
| `examples/mouse_edge.py` | Physical click, `Invoke`, hover, slider drag, and wheel scroll -- each asserted through the page's own state. |
| `examples/expect_edge.py` | Auto-retrying `expect(...)` assertions with positive, negated, and settle-window checks after an async UI update. |
| `examples/keyboard_edge.py` | `enter_text`, appending without clearing, `KeySequence` chords, and the raw `keyboard` module; values read back via `ValuePattern`. |
| `examples/screenshot_edge.py` | Capture the window and a button as Pillow images and save them as PNGs. |
| `examples/edge_application_pom.py` | Declare a static POM against an `Application` handle and reuse it across two Edge restarts (live pid at resolution). |
| `examples/win32_native_dialog.py` | Drive a self-contained native Win32 dialog through `juia.win32`: find top-level and child HWNDs, read/write text, click or message a check box, and close. |

Run one through uv from the repo root:

```bash
uv run python examples/print_edge_tree.py
```

Run all of them with `examples/run_all.py`. It starts one warm Edge host, then
executes each script in its own process, one after another, streaming their
output, and exits non-zero if any example fails:

```bash
uv run python examples/run_all.py
```

See [`docs/development.md`](../docs/development.md) for the Windows
Sandbox limitation and the notes on WebView/Chromium content.
