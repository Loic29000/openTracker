"""Local server of the analysis app (http://127.0.0.1, never exposed on the
network). Every API call requires the session's random token, so that no
other site open in the browser can query it."""

from __future__ import annotations

import json
import logging
import secrets
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from opentracker.db import Database
from opentracker.parser import FORMATS

log = logging.getLogger("opentracker")
STATIC = Path(__file__).parent / "static"
STATIC_TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".svg": "image/svg+xml"}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class AnalysisApp:
    """Route logic, independent of the HTTP transport (testable)."""

    def __init__(self, db_path: str | Path, cfg: dict, table_open=None):
        self.db_path = str(db_path)
        self.cfg = cfg
        # function telling whether a Winamax table is open (calculator blocked)
        self.table_open = table_open or (lambda: False)
        # set by the tray: installs a downloaded update (closes and restarts openTracker)
        self.on_install = None
        self._local = threading.local()
        self.routes = {}

    def db(self) -> Database:
        db = getattr(self._local, "db", None)
        if db is None:
            db = self._local.db = Database(self.db_path)
        return db

    def release(self) -> None:
        """Closes the current thread's connection (end of an HTTP request): a
        connection left open stops SQLite from emptying its journal (WAL)."""
        db = getattr(self._local, "db", None)
        if db is not None:
            try:
                db.close()
            finally:
                self._local.db = None

    def _cached(self, name: str, compute):
        """A count asked on every request, cached for a few seconds."""
        cache = self.__dict__.setdefault("_counts", {})
        hit = cache.get(name)
        if hit and time.monotonic() - hit[0] < 5:
            return hit[1]
        value = compute()
        cache[name] = (time.monotonic(), value)
        return value

    def room_counts(self, db: Database) -> dict[str, int]:
        """Hands per poker room."""
        return self._cached("rooms", db.room_counts)

    def room(self, db: Database, wanted: str | None) -> str:
        """The poker room the analysis shows: the one asked for, otherwise the
        one with the most hands (Winamax when the database is empty)."""
        counts = self.room_counts(db)
        if wanted in counts:
            return wanted
        return max(counts, key=counts.get) if counts else "winamax"

    def format_counts(self, db: Database, room: str | None = None) -> dict[str, int]:
        """Hands per game format, in the room shown."""
        room = room or self.room(db, None)
        return self._cached(f"formats:{room}", lambda: db.format_counts(room))

    def game_format(self, db: Database, wanted: str | None, room: str | None = None) -> str:
        """The game format the analysis shows: the one asked for, otherwise
        cash games, or the most played format when there are none."""
        if wanted in FORMATS:
            return wanted
        counts = self.format_counts(db, room)
        if counts.get("cash") or not counts:
            return "cash"
        return max(counts, key=counts.get)

    def route(self, name: str):
        def deco(fn):
            self.routes[name] = fn
            return fn
        return deco

    def handle(self, method: str, path: str, query: dict[str, str], body: dict | None) -> tuple[str, object]:
        """Returns (type, content): type 'json' or 'text'."""
        from opentracker.web import routes  # registers the routes on the first request
        routes.install(self)
        key = f"{method} {path}"
        # Every analysis shows one game format: tournament chips never mix with euros
        db = self.db()
        room = self.room(db, query.get("room"))
        db.set_scope([self.game_format(db, query.get("fmt"), room)], room)
        fn = self.routes.get(key)
        if fn is None:
            # routes with an id: /api/hand/<id>
            for pattern, candidate in self.routes.items():
                if pattern.endswith("/*") and key.startswith(pattern[:-1]):
                    return candidate(self, key[len(pattern) - 1:], query, body)
            raise ApiError(HTTPStatus.NOT_FOUND, "unknown route")
        return fn(self, None, query, body)


def make_handler(app: AnalysisApp, token: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "openTracker"

        def log_message(self, fmt, *args):  # no noise in the console
            log.debug("web : " + fmt, *args)

        def _send(self, status: int, ctype: str, data: bytes, extra: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            extra = {"Cache-Control": "no-store", **(extra or {})}
            for k, v in extra.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _dispatch(self, method: str) -> None:
            url = urlparse(self.path)
            query = {k: v[-1] for k, v in parse_qs(url.query).items()}
            if url.path in ("/", "/index.html"):
                html = (STATIC / "index.html").read_bytes()
                return self._send(200, "text/html; charset=utf-8", html)
            if url.path.startswith("/static/"):
                name = url.path[len("/static/"):]
                ctype = STATIC_TYPES.get(Path(name).suffix.lower())
                path = STATIC / name
                if ctype and "/" not in name and "\\" not in name and path.is_file():
                    return self._send(200, ctype, path.read_bytes(), {"Cache-Control": "max-age=86400"})
                return self._send(404, "text/plain; charset=utf-8", b"not found")
            if not url.path.startswith("/api/"):
                return self._send(404, "text/plain; charset=utf-8", b"introuvable")
            if not secrets.compare_digest(query.pop("t", ""), token):
                return self._send(403, "text/plain; charset=utf-8", b"invalid token")
            body = None
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    return self._send(400, "text/plain; charset=utf-8", b"invalid JSON")
            try:
                try:
                    kind, content = app.handle(method, url.path, query, body)
                finally:
                    app.release()
            except ApiError as exc:
                data = json.dumps({"error": str(exc)}, ensure_ascii=False).encode()
                return self._send(exc.status, "application/json; charset=utf-8", data)
            except Exception as exc:  # never bring the server down
                log.exception("analysis app error")
                data = json.dumps({"error": f"erreur interne : {exc}"}, ensure_ascii=False).encode()
                return self._send(500, "application/json; charset=utf-8", data)
            if kind == "text":
                name = query.get("nom", "main.txt")
                return self._send(200, "text/plain; charset=utf-8", content.encode("utf-8"),
                                  {"Content-Disposition": f'inline; filename="{name}"'})
            data = json.dumps(content, ensure_ascii=False, default=str).encode()
            self._send(200, "application/json; charset=utf-8", data)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

    return Handler


class AnalysisServer:
    def __init__(self, db_path: str | Path, cfg: dict, table_open=None, port: int = 0):
        self.app = AnalysisApp(db_path, cfg, table_open)
        self.token = secrets.token_urlsafe(18)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(self.app, self.token))
        self.httpd.daemon_threads = True
        self.thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        host, port = self.httpd.server_address[:2]
        return f"http://{host}:{port}/?t={self.token}"

    def start(self) -> "AnalysisServer":
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="opentracker-web", daemon=True)
        self.thread.start()
        log.info("analysis app: %s", self.url.split("?")[0])
        return self

    def open(self, tab: str = "") -> None:
        webbrowser.open(self.url + (f"#{tab}" if tab else ""))

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
