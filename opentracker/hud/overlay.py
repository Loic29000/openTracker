"""HUD panels (PySide6) laid over the Winamax tables."""

from __future__ import annotations

import html
import logging
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QMenu, QScrollArea, QVBoxLayout, QWidget

from opentracker.db import Database, PlayerNote
from opentracker.hud import win32
from opentracker.hud.layouts import Layouts, visual_index
from opentracker.i18n import _
from opentracker.parser import Hand
from opentracker.profile import classify
from opentracker.stats import STAT_BY_KEY, StatValue, compute_all
from opentracker.watcher import HistoryWatcher

log = logging.getLogger("opentracker")

# A table with no new hand and no window for this long is removed
TABLE_TIMEOUT_S = 15 * 60
WINDOW_GONE_GRACE_S = 10
WINDOW_SEARCH_INTERVAL_S = 1.0
HOVER_IDLE_OPACITY = 0.15  # panels with "show on hover", while the mouse is elsewhere


def stats_filter_args(cfg: dict, hand: Hand) -> dict:
    """Filter arguments of Database.totals for the table of `hand`."""
    filt = cfg.get("stats_filter") or {}
    return {"max_seats": hand.max_seats, "bb": hand.bb, "game_format": hand.format, "buyin": hand.buyin,
            "seats_mode": filt.get("seats", "all"), "stakes_mode": filt.get("stakes", "all"),
            "game_mode": filt.get("game", "same")}


# Palette shared with the analysis app (dark theme values)
TEXT, MUTED, FAINT, SEP = "#f2f2f7", "#98989f", "#8e8e93", "#48484a"
BLUE, GREEN, YELLOW, RED = "#0a84ff", "#30d158", "#ffd60a", "#ff453a"

# Light theme: darker colours so that they stay readable on a light background
# (older colours are kept so that saved configurations still look right)
_LIGHT = {BLUE: "#0062cc", GREEN: "#248a3d", YELLOW: "#a05a00", RED: "#d70015",
          TEXT: "#1c1c1e", MUTED: "#6c6c70", FAINT: "#8e8e93", SEP: "#c7c7cc",
          "#4fa3ff": "#1f6fd1", "#7ddc6f": "#2e8b3e", "#ffd84a": "#a87b00", "#ff6b6b": "#d03030",
          "#e8e8e8": "#1c1c1e", "#bbbbbb": "#6c6c70", "#777": "#999", "#888": "#777"}


def theme_color(color: str, cfg: dict) -> str:
    if cfg.get("hud_theme") == "light":
        return _LIGHT.get(color.lower(), color)
    return color


def panel_style(cfg: dict) -> str:
    """Style of the rounded card behind a panel or the popup."""
    if cfg.get("hud_theme") == "light":
        return "background:#ffffff; border:1px solid #d1d1d6; border-radius:9px;"
    return "background:#1c1c1e; border:1px solid #3a3a3c; border-radius:9px;"


def hud_font(size: int, bold: bool = False) -> QFont:
    """The interface font of the analysis app (Segoe UI on Windows, figures of equal width)."""
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", "Arial"])
    font.setPointSize(size)
    font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Medium)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def color_for(key: str, sv: StatValue, hands: float, cfg: dict) -> str:
    rules = cfg.get("colors", {}).get(key)
    if not rules or sv.value is None or hands < cfg.get("min_hands_for_colors", 0):
        return theme_color(TEXT, cfg)
    for threshold, color in rules:
        if sv.value < threshold:
            return theme_color(color, cfg)
    return theme_color(rules[-1][1], cfg)


def render_badge(note: PlayerNote | None) -> str:
    """Colour dot + tag, and ✎ if there's a note."""
    if not note or note.empty:
        return ""
    out = ""
    if note.tag:
        color = html.escape(note.color or TEXT)
        out += f"<span style='color:{color}'>● {html.escape((note.label or '')[:10])}</span> "
    if note.note.strip():
        out += f"<span style='color:{YELLOW}'>✎</span> "
    return out


def render_profile(totals: dict[str, float], cfg: dict) -> str:
    """Automatic profile badge, past the configured number of hands."""
    if not cfg.get("show_profile", True):
        return ""
    profile = classify(totals, cfg)
    if not profile:
        return ""
    color = html.escape(profile.color)
    return f"<span style='color:#111; background:{color}'>&nbsp;{html.escape(profile.label)}&nbsp;</span> "


def auto_notes_for(totals: dict[str, float], cfg: dict) -> list[dict]:
    if not cfg.get("show_auto_notes", True):
        return []
    from opentracker.autonotes import matches, rules
    try:
        return matches(totals, rules(cfg))
    except Exception:  # a hand-edited rule must not break the panel
        log.exception("automatic notes")
        return []


def render_auto_notes(found: list[dict], compact: bool = False) -> str:
    """Automatic notes: a coloured diamond each on the panel, their text in the popup."""
    if compact:
        return "".join(f"<span style='color:{html.escape(n['color'])}'>◆</span>" for n in found[:4]) + (" " if found else "")
    return " ".join(f"<span style='color:#111; background:{html.escape(n['color'])}'>&nbsp;{html.escape(n['label'])}&nbsp;</span>"
                    for n in found)


def too_few_cases(kind: str, sv: StatValue, cfg: dict) -> bool:
    """A percentage or ratio seen too few times to mean anything (option)."""
    least = cfg.get("hud_min_cases") or 0
    return kind in ("pct", "ratio") and least > 0 and sv.den < least


def stat_tooltip(player: str, totals: dict[str, float], cfg: dict) -> list[str]:
    """One line per stat of the panel: name, value, sample and description."""
    stats = compute_all(totals)
    lines = []
    for key in dict.fromkeys(k for line in cfg["hud_lines"] for k in line):
        sd = STAT_BY_KEY.get(key)
        if not sd:
            continue
        sv = stats[key]
        sample = f" ({sv.num:g}/{sv.den:g})" if sd.kind in ("pct", "ratio") else ""
        lines.append(f"{_(sd.label)}: {sv.format(sd.kind)}{sample}, {_(sd.description)}")
    return lines


def render_lines(player: str, totals: dict[str, float], cfg: dict, note: PlayerNote | None = None) -> str:
    stats = compute_all(totals)
    hands = totals.get("hands", 0)
    rows = [render_profile(totals, cfg) + render_badge(note) + render_auto_notes(auto_notes_for(totals, cfg), True)
            + f"<span style='color:{theme_color(MUTED, cfg)}'>{html.escape(player[:16])}</span>"]
    for line in cfg["hud_lines"]:
        parts = []
        for key in line:
            sd = STAT_BY_KEY.get(key)
            if not sd:
                continue
            sv = stats[key]
            text = sv.format(sd.kind)
            if sd.kind == "count":
                text = f"({text})"
            elif too_few_cases(sd.kind, sv, cfg):
                parts.append(f"<span style='color:{theme_color(SEP, cfg)}'>–</span>")
                continue
            parts.append(f"<span style='color:{color_for(key, sv, hands, cfg)}'>{text}</span>")
        rows.append(f"<span style='color:{theme_color(SEP, cfg)}'> / </span>".join(parts))
    return "<br>".join(rows)


_SUITS = {"s": ("♠", TEXT), "h": ("♥", RED), "d": ("♦", BLUE), "c": ("♣", GREEN)}


def render_cards(cards: str) -> str:
    """'Ah Kd' -> cards with coloured suit symbols (4 colours, like Winamax)."""
    out = []
    for card in cards.split():
        rank, suit = card[:-1], card[-1:].lower()
        symbol, color = _SUITS.get(suit, (suit, TEXT))
        out.append(f"<span style='color:{color}'>{html.escape(rank)}{symbol}</span>")
    return " ".join(out)


def render_shown(shown: list) -> str:
    """Popup lines for the last hands shown at showdown."""
    if not shown:
        return ""
    rows = [f"<tr><td colspan=3 style='font-size:large'><br><b>{_('Hands shown')}</b></td></tr>"]
    for sh in shown:
        color = GREEN if sh.net > 0 else RED if sh.net < 0 else TEXT
        if getattr(sh, "format", "cash") == "cash":
            result = f"{sh.net:+.2f} ({sh.net_bb:+.1f} bb)"
        else:  # chips: only the big blinds mean something
            result = f"{sh.net_bb:+.1f} bb"
        board = render_cards(sh.board) if sh.board else f"<span style='color:{FAINT}'>{_('no flop')}</span>"
        rows.append(
            f"<tr><td colspan=3><b>{render_cards(sh.cards)}</b>&nbsp; {board}"
            f"&nbsp; <span style='color:{color}'>{result}</span><br>"
            f"<span style='color:{MUTED}'>&nbsp;&nbsp;{html.escape(sh.line)}</span></td></tr>"
        )
    return "".join(rows)


POSITION_ORDER = ["UTG", "UTG+1", "UTG+2", "MP", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
POSITION_STATS = [("rfi", "RFI"), ("3bet", "3B"), ("fsteal", "FvS")]


def render_positions(by_pos: dict[str, dict[str, float]], cfg: dict) -> str:
    """RFI / 3-bet / fold vs steal table by position."""
    if not by_pos:
        return ""
    head = "".join(f"<td align=right><b>{label}</b></td>" for _key, label in POSITION_STATS)
    rows = [f"<tr><td colspan=3 style='font-size:large'><br><b>{_('By position')}</b></td></tr>",
            f"<tr><td colspan=3><table cellspacing=0 cellpadding=1><tr><td></td>"
            f"<td align=right>{_('Hands')}</td>{head}</tr>"]
    for pos in sorted(by_pos, key=lambda p: POSITION_ORDER.index(p) if p in POSITION_ORDER else 99):
        totals = by_pos[pos]
        stats = compute_all(totals)
        cells = []
        for key, _label in POSITION_STATS:
            sv = stats[key]
            if key == "fsteal" and pos not in ("SB", "BB"):
                cells.append("<td></td>")
                continue
            sample = f"<span style='color:{FAINT}'>({int(sv.den)})</span>" if sv.den else ""
            color = color_for(key, sv, totals.get("hands", 0), cfg)
            cells.append(f"<td align=right>&nbsp;<span style='color:{color}'>{sv.format('pct')}</span>{sample}</td>")
        rows.append(f"<tr><td>{pos}</td><td align=right>{int(totals.get('hands', 0))}</td>{''.join(cells)}</tr>")
    rows.append("</table></td></tr>")
    return "".join(rows)


def render_popup(player: str, totals: dict[str, float], cfg: dict, note: PlayerNote | None = None,
                 shown: list | None = None, by_pos: dict | None = None) -> str:
    stats = compute_all(totals)
    hands = totals.get("hands", 0)
    rows = [f"<tr><td colspan=3>{render_profile(totals, cfg)}{render_badge(note)}"
            f"<b style='font-size:x-large'>{html.escape(player)}</b></td></tr>"]
    if note and note.note.strip():
        text = html.escape(note.note).replace("\n", "<br>")
        rows.append(f"<tr><td colspan=3 style='color:{YELLOW}'>{text}</td></tr>")
    found = auto_notes_for(totals, cfg)
    if found:
        rows.append(f"<tr><td colspan=3>{render_auto_notes(found)}</td></tr>")
    for key in cfg["popup_stats"]:
        sd = STAT_BY_KEY.get(key)
        if not sd:
            continue
        sv = stats[key]
        sample = "" if sd.kind in ("count", "money", "bb100") else f"{int(sv.num)}/{int(sv.den)}"
        rows.append(
            f"<tr><td style='color:{MUTED}'>{_(sd.label)}</td><td align=right style='color:{color_for(key, sv, hands, cfg)}'>"
            f"&nbsp;&nbsp;<b>{sv.format(sd.kind)}</b></td>"
            f"<td style='color:{FAINT}'>&nbsp;{sample}</td></tr>"
        )
    # Two columns to stay compact: stats on the left, details on the right
    right = render_streets(totals, cfg) + render_positions(by_pos or {}, cfg) + render_shown(shown or [])
    left = f"<table cellspacing=0 cellpadding=2>{''.join(rows)}</table>"
    if not right:
        return left
    return (f"<table cellspacing=0 cellpadding=0><tr><td valign=top>{left}</td><td width=24></td>"
            f"<td valign=top><table cellspacing=0 cellpadding=2>{right}</table></td></tr></table>")


def fit_popup(anchor: tuple[int, int, int, int], size: tuple[int, int],
              screen: tuple[int, int, int, int], margin: int = 4) -> tuple[int, int, int, int]:
    """Position and size of the popup so that it fits entirely on the screen.

    `anchor` = (x, y, width, height) of the panel; returns (x, y, width, height).
    It goes below the panel, otherwise above, otherwise against the top of the
    screen; if it is still too big, it is shrunk (and then scrolls)."""
    ax, ay, aw, ah = anchor
    sx, sy, sw, sh = screen
    w = min(size[0], sw - 2 * margin)
    h = min(size[1], sh - 2 * margin)
    below, above = ay + ah + 2, ay - h - 2
    if below + h <= sy + sh - margin:
        y = below
    elif above >= sy + margin:
        y = above
    else:
        y = sy + sh - margin - h
    x = min(max(ax, sx + margin), sx + sw - margin - w)
    return x, max(y, sy + margin), w, h


def _pct_cell(sv, key: str, totals: dict, cfg: dict) -> str:
    if not sv.den:
        return f"<td align=right style='color:{SEP}'>-</td>"
    color = color_for(key, sv, totals.get("hands", 0), cfg)
    return (f"<td align=right>&nbsp;<span style='color:{color}'>{sv.value:.0f}</span>"
            f"<span style='color:{FAINT}'>({int(sv.den)})</span></td>")


def render_streets(totals: dict[str, float], cfg: dict) -> str:
    """Bet / fold / raise facing a bet by street, and fold by bet size."""
    stats = compute_all(totals)
    if not any(totals.get(k) for k in ("opp_bet_f", "opp_vs_bet_f", "opp_bet_t", "opp_vs_bet_t",
                                       "opp_bet_r", "opp_vs_bet_r")):
        return ""
    rows = [f"<tr><td colspan=3 style='font-size:large'><br><b>{_('By street')}</b></td></tr>",
            f"<tr><td colspan=3><table cellspacing=0 cellpadding=1><tr><td></td><td align=right>{_('Bet')}</td>"
            f"<td align=right>{_('Fold vs bet')}</td><td align=right>{_('Raise')}</td></tr>"]
    for s, name in (("f", "Flop"), ("t", "Turn"), ("r", "River")):
        cells = "".join(_pct_cell(stats[k], k, totals, cfg) for k in (f"bet_{s}", f"fvb_{s}", f"rvb_{s}"))
        rows.append(f"<tr><td>{name}</td>{cells}</tr>")
    rows.append("</table></td></tr>")
    for key, label in (("fv_small", _("Fold vs small bet (&lt; ½ pot)")), ("fv_med", _("Fold vs ½ to 1 pot bet")),
                       ("fv_big", _("Fold vs overbet")), ("overbet", _("Overbets (share of bets)"))):
        rows.append(f"<tr><td>{label}</td>{_pct_cell(stats[key], key, totals, cfg)}<td></td></tr>")
    return "".join(rows)


class StatsPopup(QWidget):
    """Detailed popup: always fully visible on screen (scrolls if needed).
    Left click or Escape closes it."""

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                            | Qt.WindowType.WindowStaysOnTopHint)
        # Rounded card: the window itself is transparent
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(self)
        card.setObjectName("card")
        card.setStyleSheet(
            "#card { background:#1c1c1e; border:1px solid #3a3a3c; border-radius:14px; }"
            f"QLabel {{ background:transparent; color:{TEXT}; padding:12px 14px; border:none; }}"
            "QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; border:none; }"
            "QScrollBar:vertical { background:transparent; width:10px; margin:10px 2px; }"
            "QScrollBar::handle:vertical { background:#48484a; border-radius:3px; min-height:24px; }"
            "QScrollBar::add-line, QScrollBar::sub-line { height:0; width:0; }"
            "QScrollBar:horizontal { height:0; }")
        outer.addWidget(card)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(1, 1, 1, 1)
        self.scroll = QScrollArea(card)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.viewport().setAutoFillBackground(False)
        inner.addWidget(self.scroll)
        self.label = QLabel()
        self.label.setFont(hud_font(10))
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.mousePressEvent = lambda _e: self.hide()
        self.scroll.setWidget(self.label)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

    def verticalScrollBar(self):
        return self.scroll.verticalScrollBar()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def set_html(self, text: str) -> None:
        self.label.setText(text)
        self.label.adjustSize()

    def place(self, anchor) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        hint = self.label.sizeHint()
        bar = self.verticalScrollBar().sizeHint().width()
        x, y, w, h = fit_popup((anchor.x(), anchor.y(), anchor.width(), anchor.height()),
                               (hint.width() + 6, hint.height() + 6),
                               (avail.x(), avail.y(), avail.width(), avail.height()))
        if h < hint.height() + 6:  # it will scroll: room for the scrollbar
            w = min(w + bar, avail.width() - 8)
        self.setGeometry(x, y, w, h)


class HudPanel(QWidget):
    def __init__(self, table: "TableHud", visual: int, cfg: dict):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.table = table
        self.visual = visual
        self.cfg = cfg
        self.player = ""
        self.totals: dict[str, float] = {}
        self.note: PlayerNote | None = None
        self._drag_from: QPoint | None = None
        self._moved = False
        self._popup: "StatsPopup | None" = None

        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(cfg.get("opacity", 0.85))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        # The rounded card (the window around it is transparent)
        self.card = QFrame(self)
        self.card.setObjectName("card")
        self.card.setStyleSheet(f"#card {{ {panel_style(cfg)} }}")
        outer.addWidget(self.card)
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(7, 3, 7, 4)
        self.label = QLabel(self.card)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setStyleSheet("border:none; background:transparent;")
        # A QLabel's rich text grabs clicks: leave them to the panel so it can
        # be dragged and opened with a double-click.
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.label.setFont(hud_font(cfg.get("font_size", 9)))
        layout.addWidget(self.label)
        self.setWindowTitle("openTracker HUD")

    def set_player(self, player: str, totals: dict[str, float], note: PlayerNote | None = None) -> None:
        self.player = player
        self.totals = totals
        self.note = note
        self.label.setText(render_lines(player, totals, self.cfg, note))
        tips = [note.note.strip()] if note and note.note.strip() else []
        tips += [n["label"] for n in auto_notes_for(totals, self.cfg)]
        if self.cfg.get("hud_stat_tooltips"):
            tips += stat_tooltip(player, totals, self.cfg)
        self.setToolTip(html.escape("\n".join(tips)))
        self.apply_opacity()
        self.adjustSize()
        if self._popup and self._popup.isVisible():
            self._popup.set_html(self.popup_html())
            self._popup.place(self.frameGeometry())

    def apply_opacity(self, hovered: bool = False) -> None:
        """With "show on hover", panels stay faint until the mouse is over them."""
        opacity = self.cfg.get("opacity", 0.85)
        if self.cfg.get("hud_hover_only") and not hovered:
            opacity = HOVER_IDLE_OPACITY
        if abs(self.windowOpacity() - opacity) > 0.01:
            self.setWindowOpacity(opacity)

    def enterEvent(self, event):
        self.apply_opacity(hovered=True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.apply_opacity()
        super().leaveEvent(event)

    def popup_html(self) -> str:
        db = self.table.manager.db
        shown, by_pos = [], {}
        try:
            shown = db.last_shown(self.player, self.cfg.get("shown_hands_count", 8))
            hand = self.table.last_hand
            filters = stats_filter_args(self.cfg, hand) if hand else {}
            by_pos = db.position_totals(self.player, **filters)
        except Exception:
            log.exception("could not read the popup details")
        return render_popup(self.player, self.totals, self.cfg, self.note, shown, by_pos)

    # -- tags and notes (right-click) --------------------------------------
    def contextMenuEvent(self, event):
        if not self.player:
            return
        from opentracker.hud.notes_dialog import apply_tag, tag_choices
        menu = QMenu(self)
        menu.addSection(self.player)
        current = self.note.tag if self.note else None
        for key, label, color in tag_choices(self.cfg):
            if key == "perso":
                continue
            action = menu.addAction(f"● {_(label)}" if color else _("No tag"))
            action.setCheckable(True)
            action.setChecked(key == current)
            action.triggered.connect(lambda _=False, k=key: self._set_tag(k, apply_tag))
        menu.addSeparator()
        menu.addAction(_("Custom tag and note…"), self.edit_note)
        menu.exec(event.globalPos())

    def _set_tag(self, key, apply_tag) -> None:
        db = self.table.manager.db
        note = apply_tag(db.note(self.player), key, self.cfg)
        self.table.manager.save_note(note)

    def edit_note(self) -> None:
        from opentracker.hud.notes_dialog import NoteDialog
        dialog = NoteDialog(self.table.manager.db.note(self.player), self.cfg)
        dialog.move(self.frameGeometry().bottomLeft() + QPoint(0, 4))
        if dialog.exec():
            self.table.manager.save_note(dialog.result_note())

    # -- dragging with the mouse ------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._moved = False

    def mouseMoveEvent(self, event):
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)
            self._moved = True

    def mouseReleaseEvent(self, event):
        if self._drag_from is not None and self._moved:
            self.table.panel_moved(self)
        self._drag_from = None

    def mouseDoubleClickEvent(self, event):
        self.toggle_popup()

    def toggle_popup(self) -> None:
        if self._popup and self._popup.isVisible():
            self._popup.hide()
            return
        if not self._popup:
            self._popup = StatsPopup()
        self._popup.set_html(self.popup_html())
        self._popup.place(self.frameGeometry())
        self._popup.show()

    def close_all(self) -> None:
        if self._popup:
            self._popup.close()
        self.close()


class TableHud:
    def __init__(self, manager: "HudManager", table: str, max_seats: int, room: str = "winamax",
                 tournament_id: str | None = None):
        self.manager = manager
        self.cfg = manager.cfg
        self.table = table
        self.room = room
        self.tournament_id = tournament_id
        self.max_seats = max_seats
        self.hwnd: int | None = None
        self.panels: dict[int, HudPanel] = {}  # Winamax seat -> panel
        self.hero_seat: int | None = None
        self.last_hand_at = time.time()
        self.window_missing_since: float | None = None
        self.last_hand: Hand | None = None
        self._last_search = 0.0
        self._free_origin = QPoint(60 + 40 * (len(manager.tables) % 5), 60 + 40 * (len(manager.tables) % 5))

    # -- data ------------------------------------------------------------
    def update(self, hand: Hand) -> None:
        self.last_hand_at = time.time()
        self.last_hand = hand
        # 888poker and iPoker number the seats of every table up to 10:
        # the panels are then laid out on 10 seats
        self.max_seats = max([hand.max_seats or self.max_seats, *hand.seats])
        self.tournament_id = hand.tournament_id
        if hand.hero:
            self.hero_seat = hand.seat_of(hand.hero)
        seated = {seat: name for seat, (name, _stack) in hand.seats.items()}
        if not self.cfg.get("show_hero") and hand.hero:
            seated = {s: n for s, n in seated.items() if n != hand.hero}
        totals = self.manager.db.totals(seated.values(), **stats_filter_args(self.cfg, hand))
        notes = self.manager.db.notes(seated.values())

        for seat in list(self.panels):
            if seat not in seated:
                self.panels.pop(seat).close_all()
        for seat, name in seated.items():
            panel = self.panels.get(seat)
            vis = visual_index(seat, self.hero_seat, self.max_seats, self.cfg.get("hero_at_bottom", True))
            if panel is None:
                panel = HudPanel(self, vis, self.cfg)
                self.panels[seat] = panel
            panel.visual = vis
            panel.set_player(name, totals.get(name, {}), notes.get(name))
        self.attach_window()
        self.reposition(force=True)

    # -- table window ---------------------------------------------------------
    def attach_window(self) -> None:
        if not win32.IS_WINDOWS:
            return
        if self.hwnd and win32.is_window(self.hwnd):
            return
        now = time.time()
        if now - self._last_search < WINDOW_SEARCH_INTERVAL_S:
            return
        self._last_search = now
        info = win32.find_table_window(self.table, self.cfg.get("window_title_contains", ""), self.tournament_id)
        self.hwnd = info.hwnd if info else None
        titles = [w.title for w in win32.list_windows()
                  if any(k in w.title.lower() for k in win32.ROOM_TITLE_WORDS) or self.table.lower() in w.title.lower()]
        self.manager.diagnostics.window_search(self.table, info.title if info else None, titles)
        if self.hwnd:
            for panel in self.panels.values():
                win32.set_owner(int(panel.winId()), self.hwnd)

    def table_area(self) -> tuple[float, float, float, float] | None:
        """(x, y, width, height) of the table in Qt coordinates."""
        if not self.hwnd:
            return None
        rect = win32.client_rect(self.hwnd)
        if not rect or rect.width <= 0:
            return None
        area = _physical_to_logical(rect.x, rect.y, rect.width, rect.height)
        return fit_table(*area, self.cfg.get("table_aspect_ratio", 0))

    def reposition(self, force: bool = False) -> None:
        if self.manager.hidden:
            for p in self.panels.values():
                if p.isVisible():
                    p.hide()
            return
        if win32.IS_WINDOWS:
            if self.hwnd and not win32.is_window(self.hwnd):
                self.hwnd = None
            if not self.hwnd:
                self.attach_window()
            if self.hwnd and win32.is_minimized(self.hwnd):
                for p in self.panels.values():
                    p.hide()
                return
            self.window_missing_since = None if self.hwnd else (self.window_missing_since or time.time())

        if self.cfg.get("hud_active_table_only") and self.hwnd and self.manager.active_hwnd \
                and self.manager.active_hwnd != self.hwnd:
            for p in self.panels.values():
                if p.isVisible():
                    p.hide()
            return

        area = self.table_area()
        if area is None:
            # No window found: a floating HUD that can be moved
            if not force:
                return
            x0, y0, w, h = self._free_origin.x(), self._free_origin.y(), 800, 560
        else:
            x0, y0, w, h = area
        for panel in self.panels.values():
            if panel._drag_from is not None:
                continue
            rx, ry = self.manager.layouts.position(self.max_seats, panel.visual, self.room)
            target = QPoint(int(x0 + rx * w), int(y0 + ry * h))
            if self.cfg.get("hud_keep_on_screen", True):
                target = keep_on_screen(target, panel.size())
            if panel.pos() != target:
                panel.move(target)
            if not panel.isVisible():
                panel.show()
                if self.hwnd:
                    win32.set_owner(int(panel.winId()), self.hwnd)

    def panel_moved(self, panel: HudPanel) -> None:
        area = self.table_area()
        if area is None:
            x0, y0, w, h = self._free_origin.x(), self._free_origin.y(), 800, 560
        else:
            x0, y0, w, h = area
        pos = panel.pos()
        self.manager.layouts.set_position(
            self.max_seats, panel.visual, (pos.x() - x0) / w, (pos.y() - y0) / h, self.room
        )
        self.manager.reposition_all(force=True)

    def expired(self) -> bool:
        if self.window_missing_since and time.time() - self.window_missing_since > WINDOW_GONE_GRACE_S \
                and time.time() - self.last_hand_at > WINDOW_GONE_GRACE_S:
            return True
        return time.time() - self.last_hand_at > TABLE_TIMEOUT_S and not self.hwnd

    def close(self) -> None:
        for p in self.panels.values():
            p.close_all()
        self.panels.clear()


def clamp_rect(x: int, y: int, w: int, h: int, screen: tuple[int, int, int, int]) -> tuple[int, int]:
    """Moves a w×h box at (x, y) the least needed to be inside the screen."""
    sx, sy, sw, sh = screen
    x = max(sx, min(x, sx + sw - w))
    y = max(sy, min(y, sy + sh - h))
    return x, y


def keep_on_screen(target: QPoint, size) -> QPoint:
    screen = QGuiApplication.screenAt(target) or QGuiApplication.primaryScreen()
    if screen is None:
        return target
    g = screen.availableGeometry()
    x, y = clamp_rect(target.x(), target.y(), size.width(), size.height(), (g.x(), g.y(), g.width(), g.height()))
    return QPoint(x, y)


def fit_table(x: float, y: float, w: float, h: float, ratio: float) -> tuple[float, float, float, float]:
    """Area where the table is drawn. Winamax keeps the table's proportions when
    the window is widened (or narrowed) and centres it: panel positions are
    relative to this area, not to the whole window."""
    if not ratio or w <= 0 or h <= 0:
        return x, y, w, h
    if w / h > ratio:  # window too wide: bands on the left and right
        tw = h * ratio
        return x + (w - tw) / 2, y, tw, h
    th = w / ratio  # window too tall: bands at the top and bottom
    return x, y + (h - th) / 2, w, th


def _physical_to_logical(x: int, y: int, w: int, h: int) -> tuple[float, float, float, float]:
    """Converts physical Win32 pixels to Qt coordinates (screens at 125 %, 150 %...)."""
    for screen in QGuiApplication.screens():
        geo = screen.geometry()
        dpr = screen.devicePixelRatio()
        native_w, native_h = geo.width() * dpr, geo.height() * dpr
        if geo.x() <= x < geo.x() + native_w and geo.y() <= y < geo.y() + native_h:
            return geo.x() + (x - geo.x()) / dpr, geo.y() + (y - geo.y()) / dpr, w / dpr, h / dpr
    dpr = QGuiApplication.primaryScreen().devicePixelRatio()
    return x / dpr, y / dpr, w / dpr, h / dpr


class HudManager(QObject):
    def __init__(self, db: Database, watcher: HistoryWatcher, cfg: dict, layouts_path: Path,
                 diagnostics=None):
        super().__init__()
        from opentracker.diagnostics import Diagnostics
        self.db = db
        self.watcher = watcher
        self.cfg = cfg
        self.layouts_path = layouts_path
        self.layouts = Layouts(layouts_path)
        self.tables: dict[str, TableHud] = {}
        self.diagnostics = diagnostics or watcher.diagnostics or Diagnostics()
        self.hidden = False
        self.session_hands = 0
        self.active_hwnd: int | None = None  # table in front, for "active table only"

        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.poll_timer.start(cfg.get("poll_interval_ms", 1000))

        self.follow_timer = QTimer(self)
        self.follow_timer.timeout.connect(self.reposition_all)
        self.follow_timer.start(150)

        # Settings changed elsewhere (analysis app, text editor): reloaded automatically
        self._config_mtime = self._read_config_mtime()
        self.config_timer = QTimer(self)
        self.config_timer.timeout.connect(self.check_config_file)
        self.config_timer.start(2000)

        # Regularly empty the database journal (otherwise it grows forever)
        self.checkpoint_timer = QTimer(self)
        self.checkpoint_timer.timeout.connect(self.db.checkpoint)
        self.checkpoint_timer.start(10 * 60 * 1000)

    @staticmethod
    def _read_config_mtime() -> float:
        from opentracker.config import config_path
        try:
            return config_path().stat().st_mtime
        except OSError:
            return 0.0

    def check_config_file(self) -> None:
        mtime = self._read_config_mtime()
        if mtime and mtime != self._config_mtime:
            self._config_mtime = mtime
            from opentracker.config import load_config
            try:
                self.reload_config(load_config())
            except Exception:
                log.exception("could not reload the configuration")

    def poll(self) -> None:
        try:
            hands = self.watcher.poll()
        except Exception:  # never crash the HUD
            log.exception("error while reading hand histories")
            return
        latest: dict[str, Hand] = {}
        for hand in hands:
            # one HUD per table, every room; two rooms may use the same table name
            key = hand.table if hand.room == "winamax" else f"{hand.room}:{hand.table}"
            latest[key] = hand
        for table, hand in latest.items():
            if hand.tournament_id:
                # Moved to another table of the same tournament: the old one is gone
                for other in [t for t, h in self.tables.items() if t != table and h.last_hand
                              and h.last_hand.tournament_id == hand.tournament_id]:
                    self.tables.pop(other).close()
                    log.info("table closed: %s (moved to %s)", other, table)
            hud = self.tables.get(table)
            if hud is None:
                hud = TableHud(self, hand.table, hand.max_seats, hand.room, hand.tournament_id)
                self.tables[table] = hud
                log.info("new table: %s (%s-max)", table, hand.max_seats)
            try:
                hud.update(hand)
            except Exception:
                log.exception("display error on table %s", table)
        if hands:
            self.session_hands += len(hands)
            log.info("%d new hand(s)", len(hands))
        for table in [t for t, h in self.tables.items() if h.expired()]:
            self.tables.pop(table).close()
            log.info("table closed: %s", table)

    # -- menu actions -------------------------------------------------------
    def set_hidden(self, hidden: bool) -> None:
        self.hidden = hidden
        if not hidden:
            self.reposition_all(force=True)

    def reload_config(self, cfg: dict) -> None:
        self.cfg.clear()
        self.cfg.update(cfg)
        formats = cfg.get("game_formats")
        self.watcher.formats = set(formats) if formats is not None else None
        self.refresh_all()
        log.info("configuration reloaded")

    def reset_layouts(self) -> None:
        try:
            self.layouts_path.unlink(missing_ok=True)
        except OSError:
            pass
        self.layouts = Layouts(self.layouts_path)
        self.reposition_all(force=True)
        log.info("panel positions reset")

    def refresh_all(self) -> None:
        for hud in self.tables.values():
            for panel in hud.panels.values():
                panel.close_all()
            hud.panels.clear()
            if hud.last_hand:
                hud.update(hud.last_hand)

    def save_note(self, note: PlayerNote) -> None:
        """Saves and updates every panel of this player (multi-tabling)."""
        try:
            self.db.save_note(note)
        except Exception:
            log.exception("could not save the note (%s)", note.player)
            return
        saved = self.db.note(note.player)
        for hud in self.tables.values():
            for panel in hud.panels.values():
                if panel.player == note.player:
                    panel.set_player(panel.player, panel.totals, saved)

    def reposition_all(self, force: bool = False) -> None:
        if self.cfg.get("hud_active_table_only"):
            front = win32.foreground_root()
            hwnds = {hud.hwnd for hud in self.tables.values() if hud.hwnd}
            if front in hwnds:
                self.active_hwnd = front  # elsewhere (lobby, another app): the last table stays
            elif self.active_hwnd not in hwnds:
                self.active_hwnd = None
        for hud in self.tables.values():
            hud.reposition(force=force)


INSTANCE_NAME = "opentracker-poker-hud"


def notify_running_instance(message: bytes = b"show") -> bool:
    """If openTracker is already running, asks it to open its window. True if so."""
    from PySide6.QtNetwork import QLocalSocket
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_NAME)
    if not sock.waitForConnected(300):
        return False
    sock.write(message)
    sock.flush()
    sock.waitForBytesWritten(300)
    sock.disconnectFromServer()
    return True


def set_windows_app_id() -> None:
    """openTracker's icon (not Python's) in the Windows taskbar."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("openTracker.Poker.HUD")
        except Exception:
            pass


def run_hud(db: Database, watcher: HistoryWatcher, cfg: dict, layouts_path: Path,
            history_dirs: list[Path] | None = None, open_window: bool = True) -> int:
    set_windows_app_id()
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    from opentracker.hud.tray import Tray, app_icon
    app.setWindowIcon(app_icon())
    if notify_running_instance():
        log.info("openTracker is already running: opening its window instead")
        return 0
    # A downloaded update installs before anything else starts
    from opentracker import updates
    ready = updates.pending() if not updates.can_self_update() else None
    if ready:
        try:
            if updates.launch_install(ready):
                log.info("installing openTracker %s", ready["version"])
                return 0
        except Exception:
            log.exception("could not start the update")
    manager = HudManager(db, watcher, cfg, layouts_path)
    tray = Tray(app, manager, history_dirs or [])

    # Single instance: a second launch (shortcut, double-click) opens the window
    from PySide6.QtNetwork import QLocalServer
    QLocalServer.removeServer(INSTANCE_NAME)
    server = QLocalServer()

    def on_connection():
        sock = server.nextPendingConnection()
        if sock is not None:
            sock.waitForReadyRead(300)
            sock.readAll()
            tray.open_analysis()
    server.newConnection.connect(on_connection)
    server.listen(INSTANCE_NAME)
    app._opentracker_refs = (manager, tray, server)  # keeps the objects alive
    if open_window:
        QTimer.singleShot(300, tray.open_analysis)
    log.info("HUD started. Open a Winamax table; menu in the taskbar, Ctrl+C to quit.")
    # Lets Ctrl+C work in the console
    import signal
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    tick = QTimer()
    tick.timeout.connect(lambda: None)
    tick.start(300)
    return app.exec()


__all__ = ["run_hud", "render_lines", "render_popup"]
