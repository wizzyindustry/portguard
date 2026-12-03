# Contributing to PortGuard

Thank you for helping! PortGuard is meant to be easy to read and audit, so small, clear
changes are preferred over clever ones.

## Ways to help

- **Translations.** See [Adding a language](#adding-a-language).
- **Testing.** Run [docs/MANUAL_TEST_PLAN.md](docs/MANUAL_TEST_PLAN.md) on your OS and
  report the results in an issue.
- **Documentation**, especially for beginners: screenshots, clearer wording.
- **Code**: bugs labelled `good first issue` are a good start.

## Development setup

```sh
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python tools/build_translations.py
python -m portguard
```

Before opening a pull request, run the same checks as CI:

```sh
ruff check portguard tests tools
mypy --platform linux && mypy --platform win32
pytest
```

## Ground rules for code

These come from the project's core principles and are checked in review:

1. **Never lock the user out.** Default behaviour blocks only USB mass storage. Anything
   that could disable keyboards, mice or the boot disk needs an explicit safety check.
2. **Only documented OS mechanisms.** No custom drivers, and no renaming or deleting of
   system files.
3. **Every change is reversible.** Record the original value in `state.json` (via
   `SavedState.remember`) *before* changing anything, and restore it on unlock/restore.
   Add a test that compares the system snapshot before and after.
4. **Least privilege.** The GUI (`portguard/app`) never changes the system. Only
   `portguard/helper` runs elevated, and only through its fixed verbs. New verbs or
   arguments need a strict `fullmatch` regex and tests that reject malformed input.
   Never build shell strings: use `CommandRunner.run([...])` with an argument list.
5. **Document it.** Any new registry key, file, rule or command must be added to
   [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) in the same pull request.
6. **Honest UI.** Don't claim protection the OS can't give.
7. **No network access** except the existing opt-in update check, and no telemetry.

## Tests

- Backends are tested with fake OS layers (`tests/fakes.py`): a dict-based registry, a
  temporary directory acting as `/`, and a fake command runner. Assert the **exact**
  values/files written, and that restoring returns the system to the snapshot taken before.
- Linux sysfs tests use directory names containing `:` and are skipped on Windows. CI runs
  them on Linux.

## Adding a language

1. Copy `portguard/app/i18n/portguard_sw.ts` to `portguard_<code>.ts` (for example
   `portguard_fr.ts`) and change `language="sw"` in its second line.
2. Translate it with Qt Linguist (`pyside6-linguist portguard/app/i18n/portguard_fr.ts`) or
   any `.ts` editor.
3. Add the code to `LANGUAGES` in `portguard/app/prefs.py` and an entry to the language
   combo box in `portguard/app/pages.py`.
4. Run `python tools/build_translations.py` and check the result in the app.
5. Optionally translate the polkit message in
   `packaging/linux/org.portguard.manage.policy` and the `.desktop` file.

When you add or change user-visible strings, run
`python tools/build_translations.py --update` so the `.ts` files pick them up.

## Pull requests

- One topic per pull request, with a clear description of *what* and *why*.
- Add an entry under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).
- Fill in the pull request template checklist.
- By contributing you agree that your contribution is licensed under the project's
  license (see [LICENSE](LICENSE)).

## Releasing (maintainers)

1. Update `__version__` in `portguard/__init__.py` ([semantic versioning](https://semver.org/)).
2. Move the **Unreleased** changelog entries under a new version heading.
3. Run the manual test plan on at least one Windows and one Linux machine.
4. Tag and push: `git tag v0.2.0 && git push origin v0.2.0`. The release workflow builds
   every installer, computes SHA-256 checksums and publishes the GitHub Release.
