# openTracker: notes for Claude

## Releases

The maintainer wants every release prepared by Claude, with written release notes:

- Work directly on `main`: commit and push there, no feature branch or pull request unless the
  maintainer asks for one. Run the tests before every push, since CI only runs afterwards.
- Releases are **not** created from the session: the release API is refused there. They come
  from the repository: `.github/workflows/release.yml` publishes a release when a push to
  `main` brings notes for a version that has no release yet, so push the notes last.
- In the commit that ships a version:
  1. set the default `__version__` in `opentracker/__init__.py` (semantic versioning);
  2. write `docs/releases/vX.Y.Z.md`: English first, then French after a `---`, user-facing
     changes grouped by theme, a "Fixes" section, anything to do by hand when updating, and a
     "Full changelog" compare link;
  3. add the version to the Roadmap table in `README.md`.
- To fix the notes of a published release, edit its `docs/releases/vX.Y.Z.md` and push to
  `main`: the workflow updates the release.
- After the push, follow the *Windows release* run and confirm the archive
  `openTracker-vX.Y.Z-windows.zip` is attached.

## Project rules

- Read hand history files only: no screen reading, no input to the Winamax client, no advice
  during a hand. Study tools stay locked while a Winamax table is open (`tests/test_fair_play.py`).
- Never commit real hand histories, player names or personal data; test hands are anonymised.
- User-facing strings go through `_()` / `t()` and must be translated in all 13 catalogs of
  `opentracker/locales` (`python tools/i18n_check.py`). Informal tone (tu, du, tú…).
- Run `python -m pytest -q` before pushing; CI runs it on Windows and Linux.
