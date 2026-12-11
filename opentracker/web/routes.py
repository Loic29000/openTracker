"""API routes of the analysis app."""

from __future__ import annotations

from http import HTTPStatus

from opentracker import analysis
from opentracker.i18n import _
from opentracker.parser import parse_hand
from opentracker.replay import anonymize, replay
from opentracker.web.server import AnalysisApp, ApiError


def _counter_help() -> dict[str, str]:
    """Help for each counter, taken from the built-in stats that use it (in the current language)."""
    from opentracker.stats import STAT_DEFS
    out: dict[str, str] = {"hands": _("number of hands"), "net": _("winnings in €"),
                           "net_bb": _("winnings in big blinds"), "n_bets": _("postflop bets"),
                           "n_overbets": _("postflop bets bigger than the pot")}
    for sd in STAT_DEFS:
        out.setdefault(sd.num, _("made — {stat}: {description}", stat=_(sd.label), description=_(sd.description)))
        if sd.den and "+" not in sd.den:
            out.setdefault(sd.den, _("opportunities — {stat}: {description}", stat=_(sd.label),
                                     description=_(sd.description)))
    return out


def _stat_info(s) -> dict:
    return {"key": s.key, "label": _(s.label), "description": _(s.description), "kind": s.kind}


def _hero(app: AnalysisApp, query: dict) -> str:
    hero = query.get("hero") or analysis.main_hero(app.db())
    if not hero:
        raise ApiError(HTTPStatus.NOT_FOUND, _("no hand of the hero in the database"))
    return hero


def _currency(db) -> str:
    """Money symbol of the cash games shown: € on Winamax, the symbol of the
    first cash hand's header in the other rooms ($ on PokerStars.com...)."""
    row = db.conn.execute("SELECT raw FROM hands WHERE COALESCE(format, 'cash') = 'cash' LIMIT 1").fetchone()
    # the stakes are on the first line, the third one on partypoker and 888poker,
    # in <gametype> / <currency> on iPoker
    head = (row[0] if row else "")[:700]
    head = head if head.startswith(("<ipoker>", "#Game", "*****")) else head.split("\n", 1)[0]
    if "€" in head or "EUR" in head:
        return "€"
    return "$" if "$" in head or "USD" in head else "£" if "£" in head or "GBP" in head else "€"


def _float(query: dict, key: str) -> float:
    try:
        return float(query.get(key) or 0)
    except ValueError:
        raise ApiError(HTTPStatus.BAD_REQUEST, _("invalid {name}", name=key))


def _downsample(values: list[float], n: int = 1200) -> list[float]:
    if len(values) <= n:
        return [round(v, 2) for v in values]
    step = (len(values) - 1) / (n - 1)
    return [round(values[round(i * step)], 2) for i in range(n)]


LIVE_GAP_MINUTES = 30


def live_session(hands, last, now=None) -> dict | None:
    """The session still going on (a hand in the last 30 minutes): your own
    results so far. Nothing about the other players."""
    from datetime import datetime, timedelta, timezone
    now = now or datetime.now(timezone.utc)
    if last is None or now - last.end > timedelta(minutes=LIVE_GAP_MINUTES):
        return None
    mine = [h for h in hands if h.played_at and h.played_at >= last.start]
    net_bb = sum(h.net_bb for h in mine)
    return {
        "start": last.start.astimezone().isoformat(timespec="minutes"),
        "minutes": max(1, round((last.end - last.start).total_seconds() / 60)),
        "hands": len(mine), "tables": len(last.tables),
        "net": round(sum(h.net for h in mine), 2), "net_bb": round(net_bb, 1),
        "bb100": round(100 * net_bb / len(mine), 1) if mine else 0.0,
        "sd": round(sum(h.net for h in mine if h.showdown), 2),
        "nsd": round(sum(h.net for h in mine if not h.showdown), 2),
        "won": round(100 * sum(1 for h in mine if h.net > 0) / len(mine), 1) if mine else 0.0,
    }


def _dashboard(app: AnalysisApp, hero: str) -> dict:
    """All the hero's stats: key figures, curves, groupings, leaks."""
    from opentracker.dashboard import POSITION_ORDER, Group, _fmt_stake, cumulative, hero_hands, sessions
    from opentracker.hud.overlay import color_for
    from opentracker.leaks import find_leaks
    from opentracker.stats import STAT_DEFS, compute_all
    db = app.db()
    hands = hero_hands(db, hero)
    groups: dict[str, dict[str, Group]] = {"position": {}, "limite": {}, "format": {}}
    total = Group()
    for h in hands:
        total.add(h)
        groups["position"].setdefault(h.position or "?", Group()).add(h)
        groups["limite"].setdefault(_fmt_stake(h.sb, h.bb), Group()).add(h)
        groups["format"].setdefault(f"{h.max_seats}-max", Group()).add(h)
    money, bbs = cumulative(hands, "net"), cumulative(hands, "net_bb")
    sess = sessions(db, hero)
    last = sess[-1] if sess else None
    totals = db.totals([hero])[hero]
    stats = compute_all(totals)
    stat_rows = []
    for sd in STAT_DEFS:
        sv = stats[sd.key]
        stat_rows.append({"key": sd.key, "label": _(sd.label), "description": _(sd.description),
                          "value": sv.format(sd.kind), "num": round(sv.num, 2), "den": round(sv.den, 2),
                          "kind": sd.kind, "color": color_for(sd.key, sv, totals.get("hands", 0), app.cfg)})

    def table(name: str, order: list[str] | None = None) -> list[dict]:
        items = groups[name]
        keys = sorted(items, key=lambda k: order.index(k) if k in order else 99) if order else list(items)
        return [{"name": k, "hands": items[k].hands, "net": round(items[k].net, 2),
                 "bb100": round(items[k].bb100, 1)} for k in keys]

    from opentracker.parser import TOURNAMENT_FORMATS
    from opentracker.tournaments import summarize
    tournaments = None
    if db.scope is None or any(f in TOURNAMENT_FORMATS for f in db.scope):
        rows = db.tournament_rows(hero)
        tournaments = summarize(rows) if rows else None
    return {
        "hero": hero,
        "live": live_session(hands, last),
        "tournaments": tournaments,
        "kpis": {"hands": total.hands, "net": round(total.net, 2), "bb100": round(total.bb100, 2),
                 "sd": round(money["sd"][-1], 2), "nsd": round(money["nsd"][-1], 2), "sessions": len(sess),
                 "last_session": {"start": last.start.astimezone().isoformat(timespec="minutes"),
                                  "hands": last.group.hands, "net": round(last.group.net, 2),
                                  "bb100": round(last.group.bb100, 1)} if last else None},
        "curves": {"money": {k: _downsample(v) for k, v in money.items()},
                   "bb": {k: _downsample(v) for k, v in bbs.items()}},
        "by_position": table("position", POSITION_ORDER), "by_stake": table("limite"),
        "by_format": table("format"),
        "stats": stat_rows,
        "leaks": [{"severity": l.severity, "message": l.message}
                  for l in find_leaks(totals, db.position_totals(hero))],
    }


SETTINGS_KEYS = ("hud_lines", "popup_stats", "colors", "font_size", "opacity", "hud_theme", "ui_theme",
                 "language", "show_hero", "show_profile", "min_hands_for_colors", "profile_min_hands", "shown_hands_count",
                 "session_guard", "day_start_hour", "check_updates", "show_auto_notes", "auto_notes",
                 "game_formats", "stats_filter", "auto_update", "hud_active_table_only", "hud_hover_only",
                 "hud_stat_tooltips", "hud_min_cases", "hud_keep_on_screen")
FILTER_CHOICES = {"game": ("same", "family", "all"), "seats": ("all", "same", "hu_apart"), "stakes": ("all", "same")}


def validate_settings(body: dict) -> dict:
    """Check the settings sent by the page before writing them to the configuration."""
    from opentracker.stats import STAT_BY_KEY
    out = {}
    for key, value in body.items():
        if key not in SETTINGS_KEYS:
            raise ValueError(_("unknown setting: {key}", key=key))
        if key == "hud_lines":
            if not isinstance(value, list) or not 1 <= len(value) <= 6:
                raise ValueError(_("1 to 6 panel lines"))
            lines = [[k for k in line if k in STAT_BY_KEY][:8] for line in value if isinstance(line, list)]
            value = [line for line in lines if line] or [["vpip", "pfr", "hands"]]
        elif key == "popup_stats":
            value = [k for k in value if k in STAT_BY_KEY][:60]
        elif key == "colors":
            clean = {}
            for stat, rules in (value or {}).items():
                if stat not in STAT_BY_KEY or not isinstance(rules, list):
                    continue
                good = []
                for rule in rules:
                    try:
                        threshold, color = float(rule[0]), str(rule[1])
                    except (TypeError, ValueError, IndexError):
                        continue
                    if len(color) == 7 and color.startswith("#"):
                        good.append([threshold, color])
                if good:
                    clean[stat] = sorted(good, key=lambda r: r[0])
            value = clean
        elif key == "font_size":
            value = max(6, min(20, int(value)))
        elif key == "opacity":
            value = max(0.3, min(1.0, float(value)))
        elif key in ("hud_theme", "ui_theme"):
            value = {"sombre": "dark", "clair": "light"}.get(value, value)
            if value not in ("dark", "light"):
                raise ValueError(_("theme: dark or light"))
        elif key == "language":
            from opentracker.i18n import available_languages
            if value != "auto" and value not in available_languages():
                raise ValueError(_("unknown language: {code}", code=value))
        elif key in ("show_hero", "show_profile", "show_auto_notes", "auto_update", "hud_active_table_only",
                     "hud_hover_only", "hud_stat_tooltips", "hud_keep_on_screen"):
            value = bool(value)
        elif key == "hud_min_cases":
            value = max(0, min(100, int(value or 0)))
        elif key == "check_updates":
            value = None if value is None else bool(value)
        elif key == "session_guard":
            from opentracker.session_guard import clean_limits
            value = clean_limits(value)
        elif key == "auto_notes":
            from opentracker.autonotes import clean_rules
            value = None if value is None else clean_rules(value)
        elif key == "day_start_hour":
            value = max(0, min(12, int(value)))
        elif key == "game_formats":
            from opentracker.parser import FORMATS
            if not isinstance(value, list) or not value or any(f not in FORMATS for f in value):
                raise ValueError(_("choose at least one game format"))
            value = [f for f in FORMATS if f in value]
        elif key == "stats_filter":
            if not isinstance(value, dict) or any(value.get(k, c[0]) not in c for k, c in FILTER_CHOICES.items()):
                raise ValueError(_("invalid stats filter"))
            value = {k: value.get(k, c[0]) for k, c in FILTER_CHOICES.items()}
        else:  # whole numbers
            value = max(0, min(10000, int(value)))
        out[key] = value
    return out


def _day_range(app: AnalysisApp, query: dict) -> dict:
    """UTC bounds of the playing days `day_from`..`day_to` (calendar)."""
    import re
    day_from, day_to = query.get("day_from", ""), query.get("day_to", "")
    for d in (day_from, day_to):
        if d and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            raise ApiError(HTTPStatus.BAD_REQUEST, _("invalid date"))
    if not day_from and not day_to:
        return {}
    start, end = analysis.day_bounds(day_from, day_to, int(app.cfg.get("day_start_hour", 5)))
    return {"start": start, "end": end}


def _study_allowed(app: AnalysisApp) -> None:
    if app.table_open():
        raise ApiError(HTTPStatus.LOCKED,
                       _("A Winamax table is open: study material (GTO, equity) is disabled while you play, "
                         "as required by Winamax rules. Close your tables to study."))


def install(app: AnalysisApp) -> None:
    if app.routes:
        return

    @app.route("GET /api/meta")
    def meta(app, _id, query, _body):
        db = app.db()
        hero = analysis.main_hero(db)
        stakes = [r[0] for r in db.conn.execute(
            "SELECT DISTINCT bb FROM hands WHERE hero = ? ORDER BY bb", (hero,)).fetchall()] if hero else []
        return "json", {
            "hero": hero, "hands": db.hand_count(), "stakes": stakes,
            "positions": [p for p in analysis.POSITIONS if db.conn.execute(
                "SELECT 1 FROM player_hands WHERE player = ? AND position = ? LIMIT 1", (hero, p)).fetchone()],
            "table_open": bool(app.table_open()),
            "last_hand": db.conn.execute("SELECT MAX(played_at) FROM hands").fetchone()[0],
            "ui_theme": app.cfg.get("ui_theme", "dark"),
            "format": db.scope[0] if db.scope else "cash",
            "formats": app.format_counts(db, db.rooms[0] if db.rooms else None),
            "room": db.rooms[0] if db.rooms else "winamax",
            "currency": _currency(db),
            "rooms": app.room_counts(db),
        }

    @app.route("GET /api/i18n")
    def i18n(app, _id, query, _body):
        from opentracker.i18n import available_languages, catalog, current_language
        return "json", {"language": current_language(), "setting": app.cfg.get("language", "auto"),
                        "languages": available_languages(), "catalog": catalog()}

    @app.route("GET /api/dashboard")
    def dashboard(app, _id, query, _body):
        return "json", _dashboard(app, _hero(app, query))

    @app.route("GET /api/hands")
    def hands(app, _id, query, _body):
        from opentracker.gto_review import _ensure_table, build_reviews
        gto = query.get("gto", "")
        if gto:
            _study_allowed(app)
        include_gto = not app.table_open()  # no GTO verdict during play
        hero = _hero(app, query)
        _ensure_table(app.db())
        if gto:
            build_reviews(app.db(), hero)
        return "json", analysis.hand_list(
            app.db(), _hero(app, query), position=query.get("position", ""), result=query.get("result", ""),
            min_pot_bb=_float(query, "min_pot_bb"), bb=_float(query, "bb"), showdown=query.get("showdown", ""),
            cards=query.get("cards", ""), sort=query.get("sort", "date"),
            limit=int(query.get("limit") or 200), offset=int(query.get("offset") or 0),
            mark=query.get("mark", ""), opponent=query.get("opponent", ""), gto=gto, include_gto=include_gto,
            spot=query.get("spot", ""), **_day_range(app, query))

    @app.route("GET /api/hand/*")
    def hand(app, hand_id, query, _body):
        raw = app.db().raw_hand(hand_id)
        if not raw:
            raise ApiError(HTTPStatus.NOT_FOUND, _("hand not found"))
        # decision figures (pot odds, MDF, SPR) only away from the tables
        return "json", replay(parse_hand(raw), metrics=not app.table_open())

    @app.route("GET /api/mark/*")
    def get_mark(app, hand_id, query, _body):
        return "json", app.db().mark(hand_id)

    @app.route("POST /api/mark")
    def save_mark(app, _id, query, body):
        body = body or {}
        if not body.get("hand_id") or not app.db().has_hand(body["hand_id"]):
            raise ApiError(HTTPStatus.NOT_FOUND, _("hand not found"))
        return "json", app.db().save_mark(body["hand_id"], list(body.get("tags") or []), body.get("comment", ""))

    @app.route("GET /api/mark_tags")
    def mark_tags(app, _id, query, _body):
        default = app.cfg.get("hand_mark_tags") or []
        used = app.db().mark_tags()
        return "json", {"tags": list(dict.fromkeys(default + sorted(used))), "counts": used}

    @app.route("GET /api/goals")
    def goals(app, _id, query, _body):
        from opentracker.progress import goals_report, suggest_goals
        from opentracker.stats import STAT_DEFS
        hero = _hero(app, query)
        return "json", {"goals": goals_report(app.db(), hero), "suggestions": suggest_goals(app.db(), hero),
                        "stats": [_stat_info(s) for s in STAT_DEFS if s.kind in ("pct", "ratio", "bb100")]}

    @app.route("POST /api/goals/add")
    def goal_add(app, _id, query, body):
        from opentracker.stats import STAT_BY_KEY
        body = body or {}
        if body.get("stat") not in STAT_BY_KEY:
            raise ApiError(HTTPStatus.BAD_REQUEST, _("unknown stat"))

        def num(key):
            v = body.get(key)
            return None if v in (None, "") else float(v)
        low, high = num("low"), num("high")
        if low is None and high is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, _("enter a minimum and/or a maximum"))
        if low is not None and high is not None and low > high:
            raise ApiError(HTTPStatus.BAD_REQUEST, _("the minimum is above the maximum"))
        return "json", {"id": app.db().add_goal(body["stat"], low, high, body.get("position") or "")}

    @app.route("POST /api/goals/delete")
    def goal_delete(app, _id, query, body):
        app.db().delete_goal(int((body or {}).get("id", 0)))
        return "json", {"ok": True}

    @app.route("GET /api/compare")
    def compare(app, _id, query, _body):
        from opentracker.progress import compare_periods
        q = lambda k: query.get(k) or None
        return "json", compare_periods(app.db(), _hero(app, query), (q("a_start"), q("a_end")),
                                       (q("b_start"), q("b_end")))

    @app.route("GET /api/opponents")
    def opponents(app, _id, query, _body):
        return "json", {"items": analysis.opponents(app.db(), _hero(app, query),
                                                    min_hands=int(query.get("min_hands") or 50))}

    @app.route("GET /api/player/*")
    def player(app, name, query, _body):
        from urllib.parse import unquote
        from opentracker.hud.overlay import render_popup
        name = unquote(name)
        db = app.db()
        totals = db.totals([name])[name]
        if not totals.get("hands"):
            raise ApiError(HTTPStatus.NOT_FOUND, _("unknown player"))
        note = db.note(name)
        html = render_popup(name, totals, app.cfg, note, db.last_shown(name, 10), db.position_totals(name))
        return "json", {"player": name, "popup": html, "note": note.note, "tag": note.tag, "label": note.label,
                        "color": note.color, "tags": app.cfg.get("player_tags", {})}

    @app.route("POST /api/note")
    def save_note(app, _id, query, body):
        from opentracker.db import PlayerNote
        from opentracker.hud.notes_dialog import apply_tag
        body = body or {}
        name = body.get("player")
        if not name:
            raise ApiError(HTTPStatus.BAD_REQUEST, _("missing player"))
        note = app.db().note(name)
        if "tag" in body:
            apply_tag(note, body.get("tag") or None, app.cfg)
        if "note" in body:
            note.note = (body.get("note") or "").strip()[:2000]
        app.db().save_note(note)
        return "json", {"ok": True}

    @app.route("GET /api/settings")
    def get_settings(app, _id, query, _body):
        from opentracker.config import load_config
        from opentracker.stats import STAT_DEFS
        cfg = load_config()
        from opentracker.watcher import import_dir
        return "json", {"settings": {k: cfg.get(k) for k in SETTINGS_KEYS},
                        "stats": [_stat_info(s) for s in STAT_DEFS], "import_dir": str(import_dir())}

    @app.route("POST /api/import_dir/open")
    def import_dir_open(app, _id, query, _body):
        """Opens the folder where other rooms' hand histories can be dropped."""
        import os
        import subprocess
        import sys
        from opentracker.watcher import import_dir
        path = import_dir()
        try:
            if sys.platform == "win32":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        except OSError:
            return "json", {"opened": False, "path": str(path)}
        return "json", {"opened": True, "path": str(path)}

    @app.route("POST /api/settings")
    def post_settings(app, _id, query, body):
        from opentracker.config import load_config, save_config
        try:
            changes = validate_settings(body or {})
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc))
        cfg = load_config()
        cfg.update(changes)
        save_config(cfg)
        app.cfg.update(changes)
        if "language" in changes:
            from opentracker.i18n import set_language
            set_language(changes["language"])
        return "json", {"saved": sorted(changes)}

    @app.route("GET /api/gto/spots")
    def gto_spots(app, _id, query, _body):
        from opentracker.gto import SPOTS
        _study_allowed(app)
        return "json", {"spots": [{"id": k, "title": _(v["title"]), "group": _(v["group"]), "position": v["position"]}
                                  for k, v in SPOTS.items()]}

    @app.route("GET /api/gto/spot")
    def gto_spot(app, _id, query, _body):
        from opentracker.gto import SPOTS, compare_rfi, spot_grid
        _study_allowed(app)
        spot_id = query.get("id", "")
        if spot_id not in SPOTS:
            raise ApiError(HTTPStatus.NOT_FOUND, _("unknown spot"))
        out = spot_grid(spot_id)
        if spot_id.startswith("rfi_"):
            fmt = int(query.get("format") or 6)
            # in 5-max, the first position (UTG) matches the 6-max HJ
            hero_pos = {6: out["position"], 5: {"HJ": "UTG", "UTG": None}.get(out["position"], out["position"])}[
                5 if fmt == 5 else 6]
            hero = analysis.main_hero(app.db())
            if hero and hero_pos:
                cells = analysis.hero_rfi_cells(app.db(), hero, hero_pos, fmt)
                out["hero"] = {"position": hero_pos, "format": fmt,
                               "cells": {k: round(100 * v["rfi"] / v["opp"]) for k, v in cells.items() if v["opp"]},
                               "samples": {k: v["opp"] for k, v in cells.items()},
                               "open_percent": round(100 * sum(v["rfi"] for v in cells.values())
                                                     / max(1, sum(v["opp"] for v in cells.values())), 1),
                               **compare_rfi(spot_id, cells)}
        return "json", out

    @app.route("GET /api/gto/hand/*")
    def gto_hand(app, hand_id, query, _body):
        from opentracker.gto_review import review_hand
        _study_allowed(app)
        raw = app.db().raw_hand(hand_id)
        if not raw:
            raise ApiError(HTTPStatus.NOT_FOUND, _("hand not found"))
        return "json", review_hand(parse_hand(raw), _hero(app, query))

    @app.route("GET /api/gto/review_summary")
    def gto_review_summary(app, _id, query, _body):
        from opentracker.gto_review import summary
        _study_allowed(app)
        return "json", summary(app.db(), _hero(app, query))

    @app.route("GET /api/gto/postflop")
    def gto_postflop(app, _id, query, _body):
        from opentracker.equity import parse_cards
        from opentracker.gto import postflop_advice
        _study_allowed(app)
        try:
            return "json", postflop_advice(parse_cards(query.get("board", "")))
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc))

    @app.route("GET /api/ranges")
    def ranges(app, _id, query, _body):
        return "json", analysis.ranges(app.db(), _hero(app, query), query.get("position", ""), _float(query, "bb"))

    @app.route("GET /api/sessions")
    def sessions(app, _id, query, _body):
        return "json", analysis.session_report(app.db(), _hero(app, query))

    @app.route("GET /api/session")
    def session(app, _id, query, _body):
        from opentracker.session_guard import LIMITS, current_session, reached
        db = app.db()
        hero = analysis.main_hero(db)
        state = current_session(db, hero) if hero else None
        limits = app.cfg.get("session_guard") or {}
        return "json", {"session": state.as_dict() if state else None, "limits": limits,
                        "reached": reached(state, limits),
                        "fields": [{"key": k, "label": _(label), "unit": unit} for k, (label, unit) in LIMITS.items()]}

    @app.route("GET /api/field")
    def field(app, _id, query, _body):
        from opentracker.field import compare
        return "json", compare(app.db(), _hero(app, query), bb=_float(query, "bb"),
                               min_sample=int(query.get("min_sample") or 20))

    @app.route("GET /api/calendar")
    def calendar(app, _id, query, _body):
        return "json", analysis.calendar(app.db(), _hero(app, query), int(app.cfg.get("day_start_hour", 5)))

    @app.route("GET /api/calendar/curve")
    def calendar_curve(app, _id, query, _body):
        bounds = _day_range(app, query)
        curve = analysis.period_curve(app.db(), _hero(app, query), bounds.get("start"), bounds.get("end"),
                                      "eur" if query.get("unit") == "eur" else "bb")
        return "json", {k: (_downsample(v) if isinstance(v, list) else v) for k, v in curve.items()}

    @app.route("GET /api/auto_notes")
    def auto_notes(app, _id, query, _body):
        from opentracker.autonotes import DEFAULT_RULES, describe, rules
        from opentracker.stats import STAT_DEFS
        current = rules(app.cfg)
        return "json", {"rules": [{**r, "label": _(r["label"]), "text": describe(r)} for r in current],
                        "custom": app.cfg.get("auto_notes") is not None, "default_count": len(DEFAULT_RULES),
                        "stats": [_stat_info(s) for s in STAT_DEFS if s.kind in ("pct", "ratio")]}

    @app.route("POST /api/auto_notes/preview")
    def auto_notes_preview(app, _id, query, body):
        """How many of your regular opponents each rule would label."""
        from opentracker.autonotes import clean_rules, matches
        try:
            rule_list = clean_rules((body or {}).get("rules") or [])
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc))
        db = app.db()
        names = [p for p, n in db.top_players(300) if n >= 50 and p != analysis.main_hero(db)]
        totals = db.totals(names)
        counts = {r["id"]: [] for r in rule_list}
        for name in names:
            for m in matches(totals.get(name, {}), [{**r, "enabled": True} for r in rule_list]):
                counts[m["id"]].append(name)
        return "json", {"players": len(names),
                        "rules": {k: {"count": len(v), "examples": v[:5]} for k, v in counts.items()}}

    @app.route("GET /api/updates")
    def updates(app, _id, query, _body):
        from opentracker.updates import check
        return "json", check(app.cfg)

    @app.route("POST /api/updates/check")
    def updates_check(app, _id, query, _body):
        from opentracker.updates import check
        return "json", check(app.cfg, force=True)

    @app.route("POST /api/updates/download")
    def updates_download(app, _id, query, _body):
        """Downloads the latest release in the background (Windows program)."""
        from opentracker import updates as up
        reason = up.can_self_update()
        if reason:
            raise ApiError(HTTPStatus.CONFLICT, _("This copy of openTracker can't update itself."))
        version, asset = up.latest_asset()
        if not up.is_newer(version) or not asset:
            raise ApiError(HTTPStatus.CONFLICT, _("No newer version to download."))
        up.DOWNLOADER.start(version, asset)
        return "json", up.check(app.cfg)

    @app.route("POST /api/updates/install")
    def updates_install(app, _id, query, _body):
        """Installs the downloaded version now: openTracker closes and restarts."""
        from opentracker import updates as up
        if app.table_open():
            raise ApiError(HTTPStatus.LOCKED, _("Close your Winamax tables first: the HUD would disappear mid-hand."))
        info = up.pending()
        if not info or up.can_self_update() or app.on_install is None:
            raise ApiError(HTTPStatus.CONFLICT, _("No update is ready to install."))
        app.on_install(info)
        return "json", {"installing": info["version"]}

    @app.route("POST /api/updates/open")
    def updates_open(app, _id, query, _body):
        """Opens the releases page in the default browser (a fixed address)."""
        import webbrowser
        from opentracker.updates import RELEASES_PAGE
        return "json", {"opened": bool(webbrowser.open(RELEASES_PAGE))}

    @app.route("GET /api/hud_share/presets")
    def hud_presets(app, _id, query, _body):
        from opentracker.hud_share import PRESETS
        return "json", {"presets": [{"id": k, "name": _(v["name"]), "description": _(v["description"])}
                                    for k, v in PRESETS.items()]}

    @app.route("GET /api/hud_share/export")
    def hud_export(app, _id, query, _body):
        from opentracker.hud_share import export
        return "json", export(app.cfg, query.get("name", ""))

    @app.route("POST /api/hud_share/import")
    def hud_import(app, _id, query, body):
        from opentracker.hud_share import PRESETS, FORMAT, VERSION, apply, validate
        body = body or {}
        package = body.get("package")
        if body.get("preset"):
            preset = PRESETS.get(body["preset"])
            if not preset:
                raise ApiError(HTTPStatus.NOT_FOUND, _("unknown preset"))
            package = {"format": FORMAT, "version": VERSION, "settings": preset["settings"]}
        try:
            changes = validate(package)
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc))
        return "json", {"saved": apply(app.cfg, changes)}

    @app.route("GET /api/hand_text/*")
    def hand_text(app, hand_id, query, _body):
        raw = app.db().raw_hand(hand_id)
        if not raw:
            raise ApiError(HTTPStatus.NOT_FOUND, _("hand not found"))
        return "text", (anonymize(parse_hand(raw)) if query.get("anon") else raw) + "\n"

    @app.route("POST /api/backup")
    def backup(app, _id, query, _body):
        from opentracker.backup import backup_database
        return "json", {"path": str(backup_database(app.db()))}

    @app.route("POST /api/report")
    def report(app, _id, query, _body):
        from opentracker import diagnostics
        out = diagnostics.make_report(diagnostics.default_report_dir(), {
            "mains_en_base": app.db().hand_count(), "origine": "application d'analyse"})
        return "json", {"path": str(out)}

    @app.route("GET /api/backups")
    def backups(app, _id, query, _body):
        from opentracker.backup import list_backups
        from opentracker.backup import last_backup_age_hours
        age = last_backup_age_hours()
        return "json", {"items": list_backups(), "auto": bool(app.cfg.get("auto_backup", True)),
                        "interval": app.cfg.get("backup_interval_hours", 24),
                        "age_hours": round(age, 1) if age is not None else None}

    @app.route("GET /api/allin_ev")
    def allin_ev(app, _id, query, _body):
        from opentracker.allin import hero_allin_report
        return "json", hero_allin_report(app.db(), _hero(app, query))

    @app.route("GET /api/custom_stats")
    def custom_stats(app, _id, query, _body):
        from opentracker.stats import ALL_COUNTERS, STAT_BY_KEY, compute_stat
        specs = app.cfg.get("custom_stats") or []
        hero = analysis.main_hero(app.db())
        totals = app.db().totals([hero])[hero] if hero else {}
        out = []
        for spec in specs:
            sd = STAT_BY_KEY.get(spec.get("key"))
            value = compute_stat(totals, sd).format(sd.kind) if sd else "invalide"
            out.append({**spec, "hero_value": value})
        help_ = _counter_help()
        return "json", {"stats": out, "counters": [{"key": k, "description": help_.get(k, "")}
                                                    for k in ALL_COUNTERS]}

    @app.route("POST /api/custom_stats/test")
    def custom_test(app, _id, query, body):
        from opentracker.stats import compute_stat, make_custom_stat
        try:
            sd = make_custom_stat(body or {})
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc))
        hero = analysis.main_hero(app.db())
        totals = app.db().totals([hero])[hero] if hero else {}
        sv = compute_stat(totals, sd)
        return "json", {"value": sv.format(sd.kind), "num": round(sv.num, 2), "den": round(sv.den, 2)}

    @app.route("POST /api/custom_stats/save")
    def custom_save(app, _id, query, body):
        from opentracker.config import load_config, save_config
        from opentracker.stats import make_custom_stat, set_custom_stats
        try:
            sd = make_custom_stat(body or {})
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc))
        spec = {"key": sd.key, "label": sd.label, "num": sd.num, "den": sd.den, "kind": sd.kind,
                "description": sd.description}
        cfg = load_config()
        specs = [s for s in cfg.get("custom_stats") or [] if s.get("key") != sd.key] + [spec]
        cfg["custom_stats"] = specs
        save_config(cfg)
        app.cfg["custom_stats"] = specs
        set_custom_stats(specs)
        return "json", spec

    @app.route("POST /api/custom_stats/delete")
    def custom_delete(app, _id, query, body):
        from opentracker.config import load_config, save_config
        from opentracker.stats import set_custom_stats
        key = (body or {}).get("key")
        cfg = load_config()
        specs = [s for s in cfg.get("custom_stats") or [] if s.get("key") != key]
        cfg["custom_stats"] = specs
        save_config(cfg)
        app.cfg["custom_stats"] = specs
        set_custom_stats(specs)
        return "json", {"deleted": key}

    @app.route("GET /api/equity/pushfold")
    def pushfold_chart(app, _id, query, _body):
        """Push/fold equilibrium chart of one seat: study material, refused
        while a Winamax table is open."""
        from opentracker.pushfold import MAX_BOUNTY, MAX_PLAYERS, MAX_SEAT_STACK, chart, normalise_payouts
        _study_allowed(app)
        try:
            players = int(query.get("players") or 9)
            stack = float(query.get("stack") or 10)
            ante = float(query.get("ante") or 0) / 100
            seat = int(query.get("seat") or 0)
            against = query.get("against")
            against = int(against) if against not in (None, "") else None
            if not 2 <= players <= MAX_PLAYERS:
                raise ValueError
            stacks = [float(x) for x in (query.get("stacks") or "").replace(";", ",").split(",") if x.strip()] or None
        except ValueError:
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           _("Choose 2 to 9 players, a stack from 1 to 25 bb, an ante from 0 to 50 % and a seat that can act."))
        try:
            payouts = [float(x) for x in (query.get("payouts") or "").replace(";", ",").split(",") if x.strip()] or None
            if payouts:
                normalise_payouts(payouts, players)
        except ValueError:
            raise ApiError(HTTPStatus.BAD_REQUEST, _("Enter the prizes as positive numbers, at most one per player."))
        if stacks and len(stacks) != players or stacks and not all(1 <= x <= MAX_SEAT_STACK for x in stacks):
            raise ApiError(HTTPStatus.BAD_REQUEST, _("Give each player a stack from 1 to 50 bb."))
        try:
            bounties = [float(x) for x in (query.get("bounties") or "").replace(";", ",").split(",") if x.strip()] or None
            if bounties and (len(bounties) != players or not all(
                    0 <= x <= (sum(payouts) if payouts else MAX_BOUNTY) for x in bounties)):
                raise ValueError
        except ValueError:
            raise ApiError(HTTPStatus.BAD_REQUEST, _("Give each player a bounty up to the whole prize pool, in the unit of the prizes.")
                           if payouts else _("Give each player a bounty from 0 to 100 bb."))
        try:
            return "json", chart(players, stack, ante, seat, against, stacks, payouts, bounties,
                                 progressive=query.get("pko") in ("1", "true"))
        except ValueError:
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           _("Choose 2 to 9 players, a stack from 1 to 25 bb, an ante from 0 to 50 % and a seat that can act."))

    @app.route("GET /api/equity/trainer")
    def pushfold_trainer(app, _id, query, _body):
        """A random push/fold question: study material, refused while a
        Winamax table is open."""
        from opentracker.pushfold import trainer_spot
        _study_allowed(app)
        try:
            return "json", trainer_spot(query.get("game") or "sng", query.get("level") or "medium",
                                        query.get("situation") or "both", model=query.get("model") or "chips",
                                        progressive="mixed" if query.get("pko") == "mixed"
                                        else query.get("pko") in ("1", "true"))
        except ValueError:
            raise ApiError(HTTPStatus.BAD_REQUEST, _("Unknown trainer setting."))

    @app.route("GET /api/bookmarks")
    def bookmarks_view(app, _id, _query, _body):
        from opentracker import bookmarks
        return "json", bookmarks.load()

    @app.route("POST /api/bookmarks")
    def bookmarks_save(app, _id, _query, body):
        """Replaces the bookmarks of the analysis pages."""
        from opentracker import bookmarks
        try:
            return "json", bookmarks.save((body or {}).get("items"))
        except ValueError:
            raise ApiError(HTTPStatus.BAD_REQUEST, _("Invalid bookmarks."))

    @app.route("POST /api/equity/trainer/result")
    def trainer_result(app, _id, _query, body):
        """Count one trainer answer in the history kept between sessions."""
        from opentracker import trainer_history
        _study_allowed(app)
        body = body or {}
        try:
            trainer_history.record(str(body.get("model")), str(body.get("kind")), str(body.get("seat")),
                                   bool(body.get("right")), float(body.get("cost", 0)))
        except (TypeError, ValueError):
            raise ApiError(HTTPStatus.BAD_REQUEST, _("Unknown trainer setting."))
        return "json", {"ok": True}

    @app.route("GET /api/equity/trainer/history")
    def trainer_history_view(app, _id, _query, _body):
        from opentracker import trainer_history
        _study_allowed(app)
        return "json", trainer_history.summary()

    @app.route("POST /api/equity/trainer/history/reset")
    def trainer_history_reset(app, _id, _query, _body):
        from opentracker import trainer_history
        _study_allowed(app)
        trainer_history.reset()
        return "json", trainer_history.summary()

    @app.route("POST /api/equity/icm")
    def icm_calc(app, _id, query, body):
        """ICM and risk premium of a tournament spot: study material, refused
        while a Winamax table is open."""
        from opentracker.icm import MAX_PLAYERS, risk_premiums
        _study_allowed(app)
        body = body or {}
        try:
            stacks = [float(v) for v in body.get("stacks", [])]
            payouts = [float(v) for v in body.get("payouts", [])]
        except (TypeError, ValueError):
            raise ApiError(HTTPStatus.BAD_REQUEST, _("Stacks and prizes must be numbers."))
        if not 2 <= len(stacks) <= MAX_PLAYERS or not payouts:
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           _("Enter 2 to {count} stacks and at least one prize.", count=MAX_PLAYERS))
        if any(v < 0 for v in stacks + payouts) or not any(v > 0 for v in stacks):
            raise ApiError(HTTPStatus.BAD_REQUEST, _("Stacks and prizes cannot be negative."))
        return "json", risk_premiums(stacks, payouts)

    @app.route("POST /api/equity")
    def equity_calc(app, _id, query, body):
        """Equity calculator: refused while a Winamax table is open
        (no decision help during a game, Winamax rules)."""
        from opentracker.equity import equity, parse_cards
        if app.table_open():
            raise ApiError(HTTPStatus.LOCKED,
                           _("A Winamax table is open: the calculator is disabled while you play. "
                             "Close your tables and try again."))
        body = body or {}
        try:
            hands = [parse_cards(h) or None for h in body.get("hands", [])]
            board = parse_cards(body.get("board", ""))
            return "json", equity(hands, board, trials=20000)
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, str(exc))
