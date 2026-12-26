# Development notes

## Tooling

- `uv` for project management
- `ty` for type checking
- `ruff` for linting/formatting
- `pytest` for tests
- Current Python version: `3.14`
- The E2E tests require Microsoft Edge.

## Notes on Specific Setups

### Windows Sandbox

Windows Sandbox reports UIA `ProcessId = 0` for every element (the Win32 window
owner still reports the real pid). Process-scoped queries therefore match
nothing: `Application`-scoped locators -- `Application.window()` and POMs built
on it -- cannot resolve there, even though attaching and process lifecycle
methods work.

Detect the condition by comparing the two pids and skipping pid-scoped work when
they differ:

```python
pid = ctypes.c_ulong()
ctypes.windll.user32.GetWindowThreadProcessId(
    ctypes.c_void_p(window.native_window_handle), ctypes.byref(pid)
)
if window.process_id != pid.value:
    ...  # UIA process ids are hidden; process-scoped locators cannot match.
```

### WebView / Chromium content (Edge, WebView2)

Applications built on Chromium -- Microsoft Edge and any native app hosting a
**WebView2** control -- expose their *web page* content to UI Automation
**lazily**. For performance, Chromium only builds the page's accessibility tree
once it detects an assistive-technology client, and it does so *after* the window
itself appears.

- Immediately after the window shows up, the page's `DOCUMENT` (and everything
  under it -- buttons, text, inputs) may **not yet be in the UIA tree**. A tree
  dump taken too early is simply missing the web content.
- Merely *querying* for the content is what nudges Chromium to build the tree, so
  the reliable pattern is **query, then wait for what you need** rather than
  sleeping a fixed amount of time.

Resolve the content with a polling wait instead of a fixed delay:

```python
from juia import WaitConfig

app_window = Locator.desktop().child(ControlType.WINDOW, name=Matches("My App.*"))

# Wait until the page's DOCUMENT attaches (this both triggers Chromium's
# accessibility tree and waits for it to populate), then interact / dump.
app_window.child(ControlType.DOCUMENT).find(wait=WaitConfig(timeout=20.0))
app_window.find().print_subtree()
```

When launching Chromium/Edge yourself, the `--force-renderer-accessibility`
command-line flag makes it build the tree eagerly. It is not available when
attaching to an already-running app, so the "wait for the content" pattern above
is the general solution.

Chromium also applies `ValuePattern.SetValue` asynchronously: after writing a
text field's value, poll for the change before asserting it:

```python
from juia import expect

field.set_value(expected)
expect(field).to_satisfy(lambda edit: edit.value == expected)
```

### Occluded windows

Chromium's native window occlusion tracking treats a fully covered window as
hidden. While hidden, Chromium exposes only the browser chrome to UIA, not the
page -- so `find` cannot see the `DOCUMENT` or its controls even though the
window itself is present. Launch with
`--disable-features=CalculateNativeWinOcclusion` to keep the tree available
regardless of window stacking.

Physical input and screenshots still need the window in the foreground (for
example via `Element.focus()`), because they target screen coordinates.
