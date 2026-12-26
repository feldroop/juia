# Feature Set

The goal of this document is to give a brief overview of `juia`
and help discover features of the library.
More details can be found in the respective APi documentation.

The examples use one running window, as defined below.

```python
from juia import ControlType, Locator

window = Locator.desktop().child(ControlType.WINDOW, name="MyApp")
```

## Locators and finding

Locators are lazy specs: building one performs no COM. `find()` resolves to one
live element, raising if none or several match; `find_all()` returns all current
matches (possibly empty), and `find_all(min_count=N, max_count=M)` waits for a
count in that inclusive range or raises; `exists()` checks presence. Criteria are
flat, AND-combined kwargs.

```python
from juia import Contains, ControlType, WaitConfig

window.child(ControlType.BUTTON, name="Save").find().invoke()
buttons = window.child(ControlType.BUTTON).find_all()
window.child(ControlType.TEXT, name=Contains("saved")).exists()

second = window.child(ControlType.BUTTON, found_index=1).find(wait=WaitConfig(timeout=10))
last = window.child(ControlType.BUTTON, found_index=-1).find()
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
LoginPage.username.find().set_value("alice")
LoginPage.sign_in.find().invoke()
app.close()  # WM_CLOSE all windows, then kill if needed
```

`close()`, `kill()`, `is_running()`, `wait_for_exit()`, and `exit_code` act on
the current attachment.

## Native Win32 escape hatch

TODO: make this paragraph much more minimal and focused.

For UI that cannot be driven through UIA, `juia.win32` addresses raw HWNDs. It is
not a backend or a fallback: there are no locators or patterns, finding returns an
immediate snapshot, and only HWND-level windows/standard controls are visible.
Use `poll(...)` to wait. Handles are live and not durable across window reuse.

```python
from juia import Contains, win32

win = win32.find_windows(
    process_id=app.process_id, class_name="SunAwtFrame", text=Contains("ImageJ")
)[0]
win.text, win.class_name, win.control_id, win.process_id
win.rectangle, win.is_visible, win.is_enabled

win.activate()
win.click(offset=(40, 12))
win.hover(offset=(40, 12))
win.set_text("only cooperative controls")
win.send_message(0x0000, timeout=1.0)
win.close()  # posts WM_CLOSE; does not wait

edits = win32.find_windows(within=win, class_name="Edit", control_id=101)
```

`find_windows` filters by `within` (all native descendants), `process_id`,
`class_name`, `text`, `control_id`, `is_visible`, and `is_enabled`. String criteria
accept the same matchers as UIA locators. `click`, `double_click`, and `hover` are
physical mouse input; `activate` restores/foregrounds and verifies the result.
`set_text`, `text`, and `send_message` use timeout-bounded Win32 messages;
`post_message` queues without waiting. Messages only work where the target
cooperates. Errors are `NativeWindowError` (with
`NativeWindowNotAvailableError` for a stale HWND and `NativeWindowTimeoutError`
for message timeouts). See `examples/win32_native_dialog.py` for a runnable,
self-contained demo.

## Typed controls and patterns

`Button`, `TextBox`, `CheckBox`, `Window`, and `Slider` add control-specific
methods and properties (`Window.close()`, for example); other control types stay
generic `Element`s. Patterns are available through `element.patterns`
(`invoke`, `value`, `toggle`, `range_value`, `window`), with `supported()` and
`supports(PatternId)`.

```python
from juia import Button, CheckBox, ControlType, Slider, TextBox

button: Button = window.child(ControlType.BUTTON, name="OK").find()
button.invoke()

name: TextBox = window.child(ControlType.EDIT, automation_id="name").find()
name.set_value("alice")

remember: CheckBox = window.child(ControlType.CHECK_BOX, name="Remember").find()
remember.toggle()

volume: Slider = window.child(ControlType.SLIDER, name="Volume").find()
volume.set_value(75)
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

## Waiting and expectations

All polling uses `WaitConfig(timeout, interval, settle)` and `wait=` overrides
the process-wide defaults in `timing.defaults` (`find`, `expect`, `poll`). A
non-zero `settle` must be less than `timeout`.

```python
from juia import WaitConfig, timing

timing.defaults.find = WaitConfig(timeout=15)
timing.defaults.expect = WaitConfig(timeout=3)
```

`expect(target, message=None)` wraps a live element or a locator (resolved once
on first use) and polls assertions, including `to_have_value()`,
`to_be_gone()`, `to_match_screenshot()` and custom `to_satisfy(...)`. Failures
raise `ExpectationError`; `message` prefixes it with a custom label.

```python
from juia import Contains, Matches, expect

expect(save_button, "save should unlock").to_be_enabled()
expect(name_field).to_have_value("alice")
expect(status_text).to_have_value(Matches(r"^Done$"))
expect(window).to_be_gone()
expect(slider).to_satisfy(lambda control: control.value > 50)
expect(save_button).to_match_screenshot(reference)
```

Use `poll(produce, is_satisfied)` for arbitrary values; it returns
`PollResult(value, satisfied)` without raising on timeout. The non-polling
`wait_until_responsive()` and `Application.wait_for_exit()` keep their own
`timeout=`.

## Mouse and keyboard

Physical mouse actions use the element's clickable point: click, double-click,
right-click, hover, drag, and wheel scroll. They do not focus first; call
`focus()` explicitly when needed. Keyboard input is `SendInput`-based; chords are
atomic, and `Element.enter()` focuses and optionally clears first (waiting for
the ValuePattern clear to land before typing). The `mouse` and `keyboard` modules
also expose raw screen/global input.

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
the live tree. `take_screenshot()` captures an element as a Pillow image, while `draw_bounding_rectangle()`
and `draw_click_point()` highlight it for debugging.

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
