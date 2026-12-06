# Examples

TODO: please make this README a very short and focused overview. Move all the additional information into a new file: docs/REFERENCE.md

Runnable example scripts for the [`juia`](..) GUI automation library. Windows-only:
they drive a real, isolated Microsoft Edge instance and assert the observed
behaviour, so a script exiting with status 0 means every step worked.

## Examples

| Script | What it shows |
| --- | --- |
| `examples/print_edge_tree.py` | Launch Edge, wait for its window and page, and print the UI Automation subtree (`Element.print_subtree`). |
| `examples/mouse_edge.py` | Physical click, `Invoke`, hover, slider drag, and wheel scroll -- each asserted through the page's own state. |
| `examples/keyboard_edge.py` | `enter_text`, appending without clearing, `KeySequence` chords, and the raw `keyboard` module; values read back via `ValuePattern`. |
| `examples/screenshot_edge.py` | Capture the window and a button as Pillow images and save them as PNGs. |
| `examples/edge_application_pom.py` | Declare a static POM against an `Application` handle and reuse it across two Edge restarts (live pid at resolution). |

`examples/edge.py` holds the shared helpers (`launch_edge`, `edge_window`,
`data_page`, `find_edge`). `examples/edge_application_pom.py` shows the
`Application`-scoped pattern; it requires a regular Windows desktop because
hardened environments such as Windows Sandbox hide UIA's process id (see the
caveat in `DESIGN.md`).

Run one through uv from the repo root:

```bash
uv run python examples/print_edge_tree.py
```

Run all of them with `examples/run_all.py`. It executes each script in its own
process, one after another, streaming their output, and exits non-zero if any
example fails:

```bash
uv run python examples/run_all.py
```

`examples/screenshot_edge.py` writes `screenshots/edge_window.png` and
`screenshots/edge_button.png` in the current directory.

## Notes on WebView / browser content (Chromium, Edge, WebView2)

Applications built on Chromium -- Microsoft Edge, and any native app hosting a
**WebView2** control -- expose their *web page* content to UI Automation
**lazily**. For performance, Chromium only builds the page's accessibility tree
once it detects an assistive-technology client, and it does so *after* the window
itself appears. Practical consequences:

- Immediately after the window shows up, the page's `DOCUMENT` (and everything
  under it -- buttons, text, inputs) may **not yet be in the UIA tree**. A
  screenshot of the tree taken too early will simply be missing the web content.
- Merely *querying* for the content is what nudges Chromium to build the tree, so
  the reliable pattern is **query, then wait for what you need** rather than
  sleeping a fixed amount of time.

With `juia`, that means resolving the content with a polling wait instead of
a fixed delay:

```python
window = edge_window()

# Wait until the page's DOCUMENT actually attaches (this both triggers Chromium's
# accessibility tree and waits for it to populate), then interact / dump.
window.child(ControlType.DOCUMENT).find(wait=Poll(timeout=20.0))
window.find().print_subtree()
```

`examples/print_edge_tree.py` uses exactly this approach.

> Tip: when launching Chromium/Edge yourself (e.g. in tests), the
> `--force-renderer-accessibility` command-line flag makes it build the tree
> eagerly. `examples/edge.py`'s `launch_edge` passes it, so the example scripts
> only need the initial wait for Edge to open. It is not available when attaching
> to an already-running app, so the "wait for the content" pattern above is the
> general solution.

## A note on output encoding

`Element.print_subtree()` prints pretty Unicode tree connectors by default and
writes UTF-8 directly, so it works on any Windows console -- even for element names
containing characters the console codepage cannot represent (for example, Edge's
window title contains a zero-width space inside "Microsoft Edge"). If you need
guaranteed plain-ASCII output (e.g. for a log file or a strict terminal), pass
`ascii_only=True`, which uses ASCII connectors and escapes non-ASCII characters in
identifiers.
