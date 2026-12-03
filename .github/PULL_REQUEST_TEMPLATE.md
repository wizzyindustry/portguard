## What and why

<!-- What does this change, and why is it needed? Link the issue: Fixes #123 -->

## Checklist

- [ ] `ruff check`, `mypy --platform linux`, `mypy --platform win32` and `pytest` pass
- [ ] Tests added/updated (for backend changes: exact values written **and** restored)
- [ ] Any new registry key, file, rule or command is documented in `docs/HOW_IT_WORKS.md`
- [ ] New helper arguments are validated with a strict `fullmatch` regex and have rejection tests
- [ ] No shell strings; no new network access; no telemetry
- [ ] Default mode still blocks only USB storage (keyboards/mice keep working)
- [ ] User-visible strings are translatable (`self.tr` / `QCoreApplication.translate`)
- [ ] `CHANGELOG.md` updated under **Unreleased**

## How was this tested?

<!-- Unit tests? Which OS / manual test plan sections? -->
