# Roadmap

## Highest Priority (Small Features)

- Analyze existing waits, compare to playwright, add more specific expectations (not just for props), allow locator expect
- find_all behavior
- Result narrowing: select: `first`/`last`/`nth` instead of just `found_index`.
- Provide more context on errors.
- Actionability checks before interactions.
- Debug mode (slow timings + draw outlines and points)
- A function like "is_displayed" - just one clickable point, or with sample points?
- Tiny win32 API.
- Convenience APIs for menus (not built into UIA)
  - Need to research how/if this can be done in a generalized manner

## Road to 1.0 (Large Improvements)

- Documentation and coding guideline recommendations, for humans and for AI agents. Clean up API docs.
- Evaluate how to balance everything being provider-dependent and dynamic with type support.
- How to handle context dependent patterns like scrolling.
- Complete control-type and pattern coverage.
- All props as expectations
- Performance: profile, UIA caching, nested-locator cost, `found_index=0` fast path. Other perf ideas.
- Low-level COM, thread-safety and general review against Microsoft docs.
- Clean up slop tests, add more real E2E tests.

## Post 1.0, Maybe Never

- A neat companion GUI with:
  - A GUI inspector, similar to [Accessibility Insights](https://accessibilityinsights.io/).
  - A recorder that translates UI interactions into code.
- Extended tree navigation
- XPath and UIA events (including event-backed waits).
- More robust screenshots, including transparency handling.
- WebDriver implementation and Appium driver
