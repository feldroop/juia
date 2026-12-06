# Examples

Runnable example scripts for the [`juia`](..) GUI automation library. Windows-only
(they drive real applications via UI Automation).

## Examples

| Script | What it shows |
| --- | --- |
| `examples/print_edge_tree.py` | Launch Microsoft Edge, locate its window, and print the UI Automation subtree (`Element.print_subtree`). |
| `examples/interact_edge.py` | Drive Edge: physical click, keyboard typing, key chords, and readback via `ValuePattern`. |
| `examples/edge_application_pom.py` | Declare a static POM against an `Application` handle and reuse it across two Edge restarts (live pid-at-resolution). |

`examples/edge.py` holds the shared Edge launch / window-locator helpers used by
the scripts. `examples/edge_application_pom.py` shows the `Application`-scoped
pattern; it requires a regular Windows desktop because hardened environments
such as Windows Sandbox hide UIA's process id (see the caveat in `DESIGN.md`).

Run one through uv from the repo root:

```bash
uv run python examples/print_edge_tree.py
```

## Notes on WebView / browser content (Chromium, Edge, WebView2)

Applications built on Chromium — Microsoft Edge, and any native app hosting a
**WebView2** control — expose their *web page* content to UI Automation
**lazily**. For performance, Chromium only builds the page's accessibility tree
once it detects an assistive-technology client, and it does so *after* the window
itself appears. Practical consequences:

- Immediately after the window shows up, the page's `DOCUMENT` (and everything
  under it — buttons, text, inputs) may **not yet be in the UIA tree**. A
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
> eagerly. It is not available when attaching to an already-running app, so the
> "wait for the content" pattern above is the general solution.

## A note on output encoding

`Element.print_subtree()` prints pretty Unicode tree connectors by default and
writes UTF-8 directly, so it works on any Windows console — even for element names
containing characters the console codepage cannot represent (for example, Edge's
window title contains a zero-width space inside "Microsoft Edge"). If you need
guaranteed plain-ASCII output (e.g. for a log file or a strict terminal), pass
`ascii_only=True`, which uses ASCII connectors and escapes non-ASCII characters in
identifiers.
