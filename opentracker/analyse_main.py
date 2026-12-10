"""Entry point of the standalone analysis app: opens the analysis window directly.

General options (--db, --history) and analysis options (--no-import, --browser)
are accepted in any order.
"""

import sys

from opentracker.cli import main

SUB_OPTIONS = ("--no-import", "--browser", "--sans-import", "--navigateur")
SUB_WITH_VALUE = ("--tab", "--onglet")


def build_argv(argv: list[str]) -> list[str]:
    sub, rest, i = [], [], 0
    while i < len(argv):
        a = argv[i]
        if a in SUB_OPTIONS:
            sub.append(a)
        elif a in SUB_WITH_VALUE and i + 1 < len(argv):
            sub += [a, argv[i + 1]]
            i += 1
        elif a not in ("analysis", "analyse"):
            rest.append(a)
        i += 1
    return rest + ["analysis"] + sub


if __name__ == "__main__":
    try:
        sys.exit(main(build_argv(sys.argv[1:])))
    except SystemExit:
        raise
    except Exception as exc:  # no console: show the error in a dialog
        import logging
        logging.getLogger("opentracker").exception("analysis: startup error")
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            _app = QApplication.instance() or QApplication([])
            from opentracker.i18n import _
            QMessageBox.critical(None, "openTracker", _("Startup error:\n{error}", error=exc))
        except Exception:
            pass
        sys.exit(1)
