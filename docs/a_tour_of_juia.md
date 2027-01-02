# A Tour of `juia`

A brief tour of `juia` to help discover its features. The API documentation
covers the details.

## Contents

- [Locators and finding](#locators-and-finding)
- [Applications and lifecycle](#applications-and-lifecycle)
- [Typed controls and patterns](#typed-controls-and-patterns)
- [Properties](#properties)
- [Mouse and keyboard](#mouse-and-keyboard)
- [Entry points and navigation](#entry-points-and-navigation)
- [Waiting and expectations](#waiting-and-expectations)
- [Introspection and screenshots](#introspection-and-screenshots)
- [Native Win32 escape hatch](#native-win32-escape-hatch)
- [Errors and logging](#errors-and-logging)

The examples use one running window:

```python
from juia import ControlType, Locator

window = Locator.desktop().child(ControlType.WINDOW, name="MyApp")
```

## Locators and finding

Locators are lazy, AND-combined criteria. `find()` resolves one live element
(raising unless exactly one matches), `find_all()` returns current matches
(optionally waiting for a count range), and `exists()` checks presence. `wait=`
overrides the default timeout per call.

```python
from juia import Contains, ControlType, WaitConfig

window.child(ControlType.BUTTON, name="Save").find().invoke()
buttons = window.child(ControlType.BUTTON).find_all()
window.child(ControlType.TEXT, name=Contains("saved")).exists()

second = window.child(ControlType.BUTTON, found_index=1).find(wait=WaitConfig(timeout=10))
second.invoke()
```

## Applications and lifecycle

`Application` scopes locators to one logical app and resolves its current
process on use, so static page-object locators survive restarts after
`attach()`. `window()` targets top-level windows; `attach()` accepts a pid, a
`Popen`-like object, or an image path/name.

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

Lifecycle methods also include `kill()`, `is_running()`, `wait_for_exit()`,
and `exit_code`.

## Typed controls and patterns

`Button`, `Edit`, `CheckBox`, `Window`, and `Slider` add control-specific
methods and properties; other control types stay generic `Element`s. UIA
patterns are available through `element.patterns` (`invoke`, `value`, `toggle`,
`range_value`, `window`), with `supported()` and `supports(PatternId)`.

```python
from juia import Button, CheckBox, ControlType, Edit, Slider

button: Button = window.child(ControlType.BUTTON, name="OK").find()
button.invoke()

name: Edit = window.child(ControlType.EDIT, automation_id="name").find()
name.set_value("alice")

remember: CheckBox = window.child(ControlType.CHECK_BOX, name="Remember").find()
remember.toggle()

volume: Slider = window.child(ControlType.SLIDER, name="Volume").find()
volume.set_value(75)
```

## Properties

Properties are typed attributes on `Element` and raise when unsupported.
`supported_properties()` lists the standard properties; `get_property()` reads
any value raw. Element-reference accessors return `Element` objects.

```python
from juia import PropertyId

element = window.child(ControlType.BUTTON, name="OK").find()
print(element.name, element.is_enabled)
print(element.bounding_rectangle, element.clickable_point())
print(element.get_property(PropertyId.FULL_DESCRIPTION))
```

## Mouse and keyboard

Physical mouse actions use the clickable point: click, double-click,
right-click, hover, drag, and wheel scroll. They do not focus first; call
`focus()` when needed. Keyboard input uses `SendInput`, chords are atomic, and
`Element.enter()` focuses, optionally clears, and types. The `mouse` and
`keyboard` modules also expose raw input.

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

keyboard.chord(Key.CONTROL, Key.KEY_S)
```

`juia` enables Per-Monitor V2 DPI awareness at import, so geometry is in
physical pixels.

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

## Waiting and expectations

Polling uses `WaitConfig(timeout, interval, settle)`; `wait=` overrides
`config.waits` (`find`, `expect`, `expect_screenshot`, `poll`) for one call.

```python
from juia import WaitConfig, config

config.waits.find = WaitConfig(timeout=15)
config.waits.expect = WaitConfig(timeout=3)
```

`expect(target, message=None)` polls assertions on a live element or a locator,
including `to_have_value()`, `to_be_gone()`, `to_match_screenshot()`, and custom
`to_satisfy()`. Failures raise `ExpectationError`, prefixed by `message`.

```python
from juia import Contains, Matches, expect

expect(save_button, "save should unlock").to_be_enabled()
expect(name_field).to_have_value("alice")
expect(status_text).to_have_value(Matches(r"^Done$"))
expect(window).to_be_gone()
expect(slider).to_satisfy(lambda control: control.value > 50)
expect(save_button).to_match_screenshot(reference)
```

For arbitrary checks, `poll(produce, is_satisfied)` returns
`PollResult(value, satisfied)` without raising on timeout.

## Introspection and screenshots

`details()` dumps one element; `print_subtree()` and `collect_subtree()` inspect
the live tree. `take_screenshot()` captures an element as a Pillow image, while
`draw_bounding_rectangle()` and `draw_click_point()` highlight it for debugging.
`config.make_observable()` enables the watchable highlight-and-pacing preset (`config.reset()` restores the defaults).

```python
from juia import Color, config

button = window.child(ControlType.BUTTON, name="OK").find()
print(button.details())
button.draw_bounding_rectangle(Color.RED)
button.draw_click_point(Color.BLUE)

window.find().print_subtree(max_depth=3)
window.find().take_screenshot().save("myapp.png")
config.make_observable()
```

## Native Win32 escape hatch

For windows UIA cannot reach, `juia.win32` operates directly on HWNDs. It is a
separate escape hatch, not a backend or fallback, and only sees native windows
and controls. Finding is immediate (compose with `poll`); handles are live.

```python
from juia import win32

dialog = win32.find_windows(process_id=app.process_id, class_name="#32770")[0]
edit = win32.find_windows(within=dialog, class_name="Edit")[0]
edit.set_text("hello")
dialog.click()
```

`NativeWindow` exposes common properties, `activate()`, physical
`click`/`double_click`/`hover`, `set_text()`, `close()`, and raw
`send_message()`/`post_message()`. Message actions only work with cooperative
controls. See `examples/win32_native_dialog.py`.

## Errors and logging

Domain failures derive from `JuiaError`; `ElementNotFoundError` means nothing
matched and `ElementNotAvailableError` means a resolved handle went stale.
Logging uses stdlib `logging` under `juia.*`, silent until configured, at DEBUG.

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
