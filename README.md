# juia

juia (Just UIA) — a modern, statically-typed GUI automation library for Windows,
built as a thin wrapper around the latest Microsoft UI Automation (UIA) client
APIs (`CUIAutomation8` / `IUIAutomation6`).

## Design

- **Windows-only**, Python 3.14+, based on `comtypes`.
- **Thin wrapper around UIA**: names and the object model mirror UIA.
- **No dynamic attributes**: every method is statically defined and typed.
- **Composition over inheritance**: controls compose an `Element`; capabilities
  (patterns) are composed capability objects.
- **The entry point is always the Desktop.**

## Quick example

```python
from juia import Locator, ControlType

desktop = Locator.desktop()
calc = desktop.child(ControlType.WINDOW, name="Calculator")
calc.child(ControlType.BUTTON, automation_id="num5Button").invoke()
```

## Logging

juia logs through the standard `logging` module under `juia.*` logger names
(`juia.locator`, `juia.element`, ...) and configures nothing itself — attach
your own handlers to see records:

```python
import logging

logging.basicConfig(level=logging.DEBUG)
```

Everything is DEBUG — actions (clicks, typing, invokes) and forensics (find
summaries, property reads, COM failures) alike; WARNING is reserved for
recovered oddities. comtypes is chatty at DEBUG:
`logging.getLogger("comtypes").setLevel(logging.WARNING)`.

## Status

Phase 1 (core vertical slice): Desktop entry point, `Element`, `child`/`children`
finders, controls (Button, TextBox, CheckBox, Window), patterns
(Invoke, Value, Toggle), and basic waiting.

## Examples

See [`examples/`](examples/README.md) for runnable scripts that drive real
applications (Microsoft Edge) end-to-end — subtree printing, physical mouse
clicks, and keyboard typing.
