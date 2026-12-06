# Roadmap

## Highest Priority

- Decide: Explicit locator + find() or library-managed element resolution.
- Make default wait/timing parameters globally configurable
- Bake in flakiness prevention, expect_* functions, wait and retry helpers.

## Road to 1.0

- Provide more context on errors.
- Actionability checks before interactions,
- Complete control-type and pattern coverage.
- Debug mode (slow timings + draw outlines and points)
- Performance: profile, UIA caching, nested-locator cost, `found_index=0` fast path.
- Test suite: remove low-value tests and add real-app coverage.
- Documentation and coding guideline recommendations, for humans and for AI agents. Clean up API docs.
- Low-level COM, thread-safety and general review against Microsoft docs.
- Result narrowing: `first`/`last`/`nth` instead of just `found_index`.
- Clean up slop tests, add more real E2E tests.

## Post 1.0, Maybe Never

- A neat companion GUI that with:
  - A GUI inspector, similar to [Accessibility Insights](https://accessibilityinsights.io/).
  - A recorder that translates UI interactions into code.
- Extended tree navigation
- XPath and UIA events (including event-backed waits).
- More robust screenshots, including transparency handling.
- Convenience APIs for menus (not built into UIA).
- (Optional) server/client architecture for remote testing.
