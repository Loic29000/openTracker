# Contributing to openTracker

Thanks for wanting to make openTracker better! Every kind of help is welcome: a bug report, an
idea, a fixed stat, a translation, better docs or code.

## Report a bug

1. Check that there isn't already an [issue](https://github.com/loic29000/openTracker/issues) for it.
2. Create the diagnostic report: right-click the tray icon → *Create a diagnostic report* (or
   `openTracker.exe diagnostic`). It is anonymised (names replaced by `Hero`, `Player1`…), but
   **read it through before attaching it**.
3. Open a *Bug report* issue and describe what you expected and what happened.

**Never publish raw hand histories**: they contain your name and your opponents'. If a hand
causes trouble, replace the names (`Hero`, `Player1`…) before pasting it.

## Run from source

```bat
git clone https://github.com/loic29000/openTracker.git
cd openTracker
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m opentracker
python -m pytest
```

`run_hud.bat` (with a console) and `run_hud_silent.bat` (tray icon only) start the HUD from the
sources. `build_exe.bat` builds `dist\openTracker\openTracker.exe` with PyInstaller.

## Propose code

- One change = one focused pull request, with tests in `tests/`.
- Tests must pass on Windows and Linux (`QT_QPA_PLATFORM=offscreen` runs Qt without a screen);
  they run automatically on every pull request.
- A new sample hand goes in `tests/fixtures/`, **anonymised**.
- Code, comments, commit messages and interface text are in English. Every string shown to the
  user goes through `_()` (or `N_()` for constants defined at import time, translated when shown)
  in Python, and `t()` in the web app. Static HTML text is picked up automatically.
- A new configuration option always gets a default in `opentracker/config.py`, so older
  configuration files stay valid.

## Translate openTracker

Translations are JSON files in `opentracker/locales/`, one per language, mapping each English
string to its translation. English is the source and needs no file.

Available today: `fr`, `es`, `de`, `it`, `pt` (Brazilian), `nl`, `pl`, `ru`, `tr`, `sv`, `ja`,
`zh` (Simplified) and `ko`. Apart from French, the first versions were machine-assisted: if you
are a native speaker and something sounds wrong or unnatural, a pull request that fixes the
JSON file is very welcome, even for a single string.

To add a new language:

1. Copy `opentracker/locales/fr.json` to `opentracker/locales/<code>.json` (a two-letter
   ISO 639-1 code such as `uk`, `cs`, `fi`), and translate every value. Keep the keys exactly as
   they are, and keep placeholders such as `{hands}` or `{percent}` untouched.
2. Add the language's own name to `LANGUAGE_NAMES` in `opentracker/i18n.py`
   (for example `"uk": "Українська"`).
3. Check it:

   ```bat
   python tools/i18n_check.py          :: summary for every language
   python tools/i18n_check.py es       :: strings still missing from es.json
   python -m pytest tests/test_i18n.py
   ```

4. Try it: set `"language": "es"` in `config.json`, or pick it in the tray menu → *Language*, or
   start with `set OPENTRACKER_LANGUAGE=es`.

When code adds new strings, `tools/i18n_check.py <code> --json` prints the missing ones as a JSON
object ready to fill in. Missing strings simply show in English.

## What openTracker won't do

openTracker stays an **analysis** tool: it reads the hand histories already written by the
Winamax client. Contributions that help a player decide during a hand (action advice, a live
solver, study tools usable with a table open), read the screen or interact with the Winamax
software won't be accepted: they would break Winamax's rules and put users' accounts at risk.

## Release a version (maintainer)

A release is prepared in a pull request and published when it is merged:

1. Set the default `__version__` in `opentracker/__init__.py` (e.g. `"1.3.0"`).
2. Add the release notes in `docs/releases/v1.3.0.md` (English, then French).
3. Merge into `main`. The *Windows release* workflow runs the tests, builds `openTracker.exe`
   with that version number and publishes release `v1.3.0` with those notes and
   `openTracker-v1.3.0-windows.zip`.

Editing `docs/releases/vX.Y.Z.md` on `main` later updates the notes of that release. A tag
pushed by hand (`git push origin v1.3.0`) still builds and attaches the archive.

## License

By contributing, you agree that your contribution is distributed under the project's
[GNU GPL v3](LICENSE) license.
