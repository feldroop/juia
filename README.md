# ⚙️ juia - Just UI Automation ⚙️

`juia` is a GUI automation library for Windows, designed for automated testing
of native applications.
It aims to be a modern successor to the [`pywinauto`](https://github.com/pywinauto/pywinauto) library. Other inspirations are [`FlaUI`](https://github.com/FlaUI/FlaUI) and [`playwright`](https://playwright.dev/).

Please consult the [feature set](docs/FEATURE_SET.md) docs for the current state of the library, and the [roadmap](docs/ROADMAP.md) for upcoming features.

> [!WARNING]
> `juia` is currently in an early proof-of-concept stage.

## Design Goals 🥅

- **Ease-of-Use**: Strongly typed, simple, modern Python API. 🏝️
- **Scalability**: The target use-case is testing large applications and writing static [page object models](https://playwright.dev/docs/pom). 📈
- **Debuggability**: Provide context about UI state on errors, helpful messages, good logging, and a dedicated debug mode. 🔬
- **Robustness**: Built-in, configurable library behavior to prevent test flakiness. 🪵
- **Performance**: Do not make test execution slower than it has to be. 🏎️
- **No Abstraction Loss**: Deliberately single-platform, single-backend ([Microsoft UI Automation](https://learn.microsoft.com/en-us/windows/win32/winauto/entry-uiauto-win32)). 🪟
- **Excellent Documentation**: Separate concise, focused human-targeted docs from AI-targeted detailed instructions/guidelines. 📜

## Code Example 🤖

```python
from juia import Application, ControlType

# controlling your app lifecycle through juia allows
# dynamically scoping locators to the process id of
# the currently running app instance (optional feature).
my_app = Application()


# static page object model with locators
class LoginPage:
    window = my_app.window(name="MyApp")
    username = window.child(ControlType.EDIT, automation_id="username")
    sign_in = window.child(ControlType.BUTTON, name="Sign in")


my_app.start(r"C:\Path\To\MyApp.exe")
LoginPage.username.find().value = "alice"
LoginPage.sign_in.find().invoke()
```

More examples can be found in [`examples/`](examples/README.md).

## Development 💻

- `uv` for project management
- `ty` for type checking
- `ruff` for linting/formatting
- `pytest` for tests
- Current Python version: `3.14`
- The E2E tests require Microsoft Edge.

## License ⚖️

MIT
