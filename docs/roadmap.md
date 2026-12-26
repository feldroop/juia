# Roadmap

## Highest Priority (Small Features)

- flexible string args in expects
- Initialize Documentation and agents.md
- Remove python properties for elements functions (e.g. not .value prop)
- Debug mode (slow timings + draw outlines and points)
- A function like "is_displayed" - just one clickable point, or with sample points?
- Actionability checks before interactions. Can be deactivated. (also available/implemented as expectations). Possible features: onscreen, enabled, clickable, actionable, editable, etc.
- Analyze existing waits, possibly add more default categories
- Tiny win32 API.
- Convenience APIs for menus (not built into UIA)
  - Need to research how/if this can be done in a generalized manner
- Provide more context on errors. Possibly also with polling.

## Road to 1.0 (Large Improvements)

- Evaluate how to balance everything being provider-dependent and dynamic with type support. There must be fully dynamic escape hatches to the typed facade.
- How to handle context dependent patterns like scrolling.
- Complete control-type and pattern coverage.
- All props as expectations
- Post-checks in functions where it makes sense (e.g. setters). It should be possible to deactivate them. Are there even cases where it just makes sense?
- Performance: profile, UIA caching, nested-locator cost, `found_index=0` fast path. Other perf ideas.
- Low-level COM, thread-safety and general review against Microsoft docs.
- Review: what can UIA and the other libs do that juia cannot do?
- Review: Documentation and coding guideline recommendations, for humans and for AI agents. Clean up API docs.
- Review/Clean up slop tests, add more real E2E tests.
- Add GitHub contribution infra (issue templates, PR templates, contribution guidelines, repo config, etc.)

## Post 1.0, Maybe Never

- A neat companion GUI with:
  - A GUI inspector, similar to [Accessibility Insights](https://accessibilityinsights.io/).
  - A recorder that translates UI interactions into code.
- Extended tree navigation
- XPath and UIA events (including event-backed waits).
- More robust screenshots, including transparency handling.
- WebDriver implementation and Appium driver
