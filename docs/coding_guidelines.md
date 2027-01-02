# Coding Guidelines

## Tooling

- `uv` for project management
- `ty` for type checking, preferably via `uv check`
- `ruff` for linting/formatting
- `pytest` for tests
- Current minimum Python version: `3.14`
- The E2E tests require Microsoft Edge.

## Static Code Analysis Tooling

- Write type hints for all function arguments and return types.
- Only deactivate specific lints or type checks if absolutely necessary, and add a short reason.
  Single line ignores with (optionally) multiple ignored rules can be done like this:
    - `ruff`: `# noqa: CODE, CODE - <reason>`. (e.g. `CODE` == `F401`)
    - `ty`: `# ty: ignore[rule-name, rule-name] - <reason>`. (e.g. `rule-name` == `invalid-assignment`)
- In tests, it is allowed to be more generous with deactivated lints and checks.
- TODOs are only allowed together with a link to an open issue.

## Code Style

- Follow Python conventions: `snake_case` modules/files, packages/folders,
  variables and functions, `CamelCase` classes, and `SCREAMING_CASE` module-level constants.
  Exceptions are `logger` and generated symbols.
- Use dataclasses over normal classes, when suitable.
- Default to making dataclasses `kw_only` and `frozen`.
- Use dataclasses instead of tuples, unless there is a good reason not to.
- Prefer concrete types, such as dedicated enums,
  over general classes like `int` and `str`, when it makes sense.
- We attempt to follow https://peps.python.org/pep-0008/.
- We prefer composition over inheritance. Inheritance can be used when it is idiomatic, but no complex OOP patterns like virtual functions and multiple inheritance. The hierarchies should be flat and focus on interface inheritance.

## Documentation

- Add docstrings when the purpose or arguments are not obvious from the signature.
- The public docs should always be written for consumers of the library.
  Not the person who is currently developing the code.
- Docs of private functions are library developer-focused and
  are allowed to contain implementation details, etc.
- The docs should focus on the contract, side effects, assumptions, preconditions, etc. of functions. 
- No unnecessary implementation details. There might be cases where the implementation behavior is 
  relevant for callers.
- No unnecessary, long enumerations in public docs.
- All API docstrings use plain Markdown.
- Comments and messages are English only.
- Do NOT add comments that are obvious from the code.
- We attempt to follow https://peps.python.org/pep-0257/ for docstrings.

### File Structure and Organization

- Module-level constants belong at the top of the module after the imports and a private logger object.
  Only constants that depend on a local definition may follow that definition.
- Files should be readable conveniently from top to bottom:
  helper functions should follow below the main classes and functions where they are used.
- When in doubt, favor keep-it-simple-stupid (KISS) over dont-repeat-yourself (DRY).
  Do not create cascades of helper functions that perform only minimal actions.

## Logging

- Use logging, not `print`. Use only `debug` logging.
- Do not log large structures without truncation.
