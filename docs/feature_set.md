# Feature Set

Implemented functionality. Not every UIA control, pattern, or property is covered
yet; for upcoming work see [roadmap.md](roadmap.md).

The examples use one running window; replace `MyApp` with the real window title.

```python
from juia import ControlType, Locator

window = Locator.desktop().child(ControlType.WINDOW, name="MyApp")
```

## Locators and finding

Locators are lazy specs: building one performs no COM. `find()` resolves to one
live element, raising if none or several match; `find_all()` returns all matches;
`exists()` checks presence. Criteria are flat, AND-combined kwargs.

```python
from juia import Contains, ControlType, WaitConfig

window.child(ControlType.BUTTON, name="Save").find().invoke()
buttons = window.child(ControlType.BUTTON).find_all()
window.child(ControlType.TEXT, name=Contains("saved")).exists()

second = window.child(ControlType.BUTTON, found_index=1).find(wait=WaitConfig(timeout=10))
second.invoke()
```

## Applications and lifecycle

`Application` scopes locators to one logical app and reads its current process
at resolution time, so static POM locators survive restarts after `attach()`.
`window()` targets top-level windows. `attach()` accepts a pid, a `Popen`-like
object, or an image path/name, and guards against pid reuse.

```python
from juia import Application, ControlType

app = Application()


class LoginPage:
    window = app.window(name="MyApp")
    username = window.child(ControlType.EDIT, automation_id="username")
    sign_in = window.child(ControlType.BUTTON, name="Sign in")


app.start(r"C:\Path\To\MyApp.exe")
LoginPage.username.find().value = "alice"
LoginPage.sign_in.find().invoke()
app.close()  # WM_CLOSE all windows, then kill if needed
```

`close()`, `kill()`, `is_running()`, `wait_for_exit()`, and `exit_code` act on
the current attachment.

## Typed controls and patterns

`Button`, `TextBox`, `CheckBox`, `Window`, and `Slider` add control-specific
methods; other control types stay generic `Element`s. Patterns are available
through `element.patterns` (`invoke`, `value`, `toggle`, `range_value`), with
`supported()` and `supports(PatternId)`.

```python
from juia import Button, CheckBox, ControlType, Slider, TextBox

button: Button = window.child(ControlType.BUTTON, name="OK").find()
button.invoke()

name: TextBox = window.child(ControlType.EDIT, automation_id="name").find()
name.value = "alice"

remember: CheckBox = window.child(ControlType.CHECK_BOX, name="Remember").find()
remember.toggle()

volume: Slider = window.child(ControlType.SLIDER, name="Volume").find()
volume.value = 75
```

## Properties

Standard UIA element properties are available as typed attributes on `Element`.
Not all properties must be supported, the accessors might raise an error.
`supported_properties()` lists the property ids the element reports as
supported.

```python
from juia import PropertyId

element = window.child(ControlType.BUTTON, name="OK").find()
print(element.name, element.is_enabled)
print(element.bounding_rectangle, element.clickable_point())
print(element.get_property(PropertyId.FULL_DESCRIPTION))
```

TODO: I already trimmed the changes above. Please significantly condense
the below modifications. This file should be a super focused "bird-eye-perspective" overview.

## Waiting and Timing

Polling waits take a `WaitConfig(timeout=..., interval=..., settle=...)`.
`settle` is how long a satisfied condition must remain satisfied before the
wait or expectation succeeds (default `0`). Process-wide defaults live in
`timing.defaults`: `find` (finders and locator resolution in `expect`),
`expect` (expectations), and `poll` (the public polling helper). Per-call
`wait=` overrides the default.

```python
from juia import WaitConfig, timing

timing.defaults.find = WaitConfig(timeout=15)  # slow app startup
timing.defaults.expect = WaitConfig(timeout=3)  # fail assertions sooner
```

Two non-polling waits stay outside expectations: `wait_until_responsive()`
probes the nearest ancestor window with `SendMessageTimeout`, and
`Application.wait_for_exit()` waits for a process. Both use their own
`timeout=` and raise `WaitTimeoutError` on timeout.

`poll()` is the public polling primitive for arbitrary conditions or values.
It returns a `PollResult(value, satisfied)` and never raises on timeout;
exceptions from the callbacks propagate.

```python
from juia import poll

result = poll(lambda: backend.is_ready(), bool)
if not result.satisfied:
    ...
```

## Expectations

`expect(element)` creates auto-retrying assertions for a live element. It also
accepts a locator as a convenience: the locator is resolved once, on the first
assertion, with `find()` (using `timing.defaults.find`), and that element is
reused for the lifetime of the expectation object. It never re-resolves a
stale handle. Failures raise `ExpectationError` (an `AssertionError`); omitting
`wait` uses `timing.defaults.expect`.

```python
from juia import WaitConfig, expect

expect(save_button).to_be_enabled()
expect(search_box).to_have_name("Search", wait=WaitConfig(timeout=3))
expect(error_label).not_to_have_name("Error", wait=WaitConfig(settle=0.2))

# Lazy, one-time resolution; both assertions use the same live element.
dialog = expect(app.window(name="Editor"))
dialog.to_be_enabled()
dialog.to_have_name("Editor")

# Handle staleness (the resolved element disappeared).
expect(status_label).to_be_gone()

# Arbitrary read-only condition; description is optional.
expect(slider).to_satisfy(
    lambda control: control.value > 50, description="to have a value above 50"
)
```

## Mouse and keyboard

Physical mouse actions use the element's clickable point: click, double-click,
right-click, hover, drag, and wheel scroll. They do not focus first; call
`focus()` explicitly when needed. Keyboard input is `SendInput`-based; chords are
atomic, and `Element.enter()` focuses and optionally clears first. The `mouse`
and `keyboard` modules also expose raw screen/global input.

```python
from juia import Key, KeySequence, Point, WheelDirection, keyboard

button = window.child(ControlType.BUTTON, name="OK").find()
button.click()
button.hover()
button.scroll(WheelDirection.DOWN, lines=3)
button.drag_to(Point(800, 600))

text = window.child(ControlType.EDIT, automation_id="name").find()
text.enter_text("Hello")
text.enter(KeySequence().chord(Key.CONTROL, Key.KEY_A).text("replacement"))

keyboard.hotkey(Key.CONTROL, Key.KEY_S)
```

juia enables Per-Monitor V2 DPI awareness at import, so all geometry is in
physical pixels.

## Introspection and screenshots

`details()` dumps one element; `print_subtree()` and `collect_subtree()` inspect
the live tree. `take_screenshot()` captures an element as a Pillow image, while
`draw_bounding_rectangle()` and `draw_click_point()` highlight it for debugging.

```python
from juia import Color

button = window.child(ControlType.BUTTON, name="OK").find()
print(button.details())
button.draw_bounding_rectangle(Color.RED)
button.draw_click_point(Color.BLUE)

window.find().print_subtree(max_depth=3)
window.find().take_screenshot().save("myapp.png")
```

## Entry points and navigation

`Element.from_point()`, `from_handle()`, and `focused()` enter the tree from
outside a locator. `parent()` walks up; `as_locator()` searches beneath a live
element.

```python
from juia import Element

Element.focused()
Element.from_point(500, 300)
window_element = Element.from_handle(hwnd)
window_element.parent()
window_element.as_locator().child(ControlType.BUTTON, name="OK").find().invoke()
```

## Errors and logging

Domain failures derive from `JuiaError`. `ElementNotFoundError` means a search
matched nothing; `ElementNotAvailableError` means a resolved handle went stale.
Logging uses stdlib `logging` under `juia.*`, is silent until configured, and
emits at DEBUG. COM uses one connection per thread, so pass locators rather than
live elements between threads.

```python
import logging

from juia import ElementNotFoundError, JuiaError

logging.getLogger("juia").setLevel(logging.DEBUG)

try:
    window.child(ControlType.BUTTON, name="Missing").find()
except ElementNotFoundError:
    ...
except JuiaError:
    ...
```
