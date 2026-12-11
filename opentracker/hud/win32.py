"""Access to Windows windows (through ctypes, no dependency).

On other systems the functions return neutral values so that the rest of
the program works (floating HUD, tests).
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass

IS_WINDOWS = sys.platform == "win32"


@dataclass
class WindowInfo:
    hwnd: int
    title: str


@dataclass
class Rect:
    x: int
    y: int
    width: int
    height: int


if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    _EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [_EnumWindowsProc, wintypes.LPARAM]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    GA_ROOTOWNER = 3
    _SetWindowLongPtr = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
    _SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    _SetWindowLongPtr.restype = ctypes.c_void_p
    GWLP_HWNDPARENT = -8
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def list_windows() -> list[WindowInfo]:
    if not IS_WINDOWS:
        return []
    result: list[WindowInfo] = []

    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                result.append(WindowInfo(int(hwnd), buf.value))
        return True

    user32.EnumWindows(_EnumWindowsProc(callback), 0)
    return result


def tournament_ids(table_name: str) -> tuple[str, str] | None:
    """(tournament id, table number) of a tournament table name such as
    'Expresso(123456789)#0' or 'Sunday(123)#0012'."""
    m = re.search(r"\((\d+)\)#(\d+)\s*$", table_name)
    return (m.group(1), m.group(2)) if m else None


def pick_table_window(table_name: str, windows: list[WindowInfo], extra: str = "",
                      tournament_id: str | None = None) -> WindowInfo | None:
    """The window of a table among `windows`.

    Cash tables are found by name. A tournament window may show the table in
    another way than the hand history ('Expresso(123)#0'), so its tournament
    id is enough, preferably with its table number."""
    extra = extra.lower()
    windows = [w for w in windows if "opentracker" not in w.title.lower()
               and (not extra or extra in w.title.lower())]
    needle = table_name.lower()
    matches = [w for w in windows if needle in w.title.lower()]
    if not matches:
        # other rooms: "Alesia, 700000001" or "Oslo 6 Max" are shown as "Alesia" or "Oslo"
        short = re.split(r",|\s+\d+\s*max\b", needle)[0].strip()
        if len(short) >= 3 and short != needle and not short.isdigit():
            matches = [w for w in windows if re.search(rf"(?<!\w){re.escape(short)}(?!\w)", w.title.lower())]
    if not matches and tournament_id and not tournament_ids(table_name):
        tid = re.sub(r"^\D+", "", tournament_id)
        number = re.search(r"#\s*(\d+)\s*$", table_name) or re.fullmatch(r"\s*(\d+)\s*", table_name)
        if tid:
            table_name = f"({tid})#{number.group(1) if number else 0}"
    if not matches:
        ids = tournament_ids(table_name)
        if ids:
            tid, number = ids
            matches = [w for w in windows if re.search(rf"(?<!\d){tid}(?!\d)", w.title)]
            numbered = [w for w in matches
                        if re.search(rf"(?:#|\btable\s*|\btisch\s*|\bmesa\s*)0*{int(number)}\b", w.title, re.I)]
            matches = numbered or matches
    if not matches:
        return None
    # prefer the shortest title (avoids windows like "Historique - Nice 05 ...")
    return min(matches, key=lambda w: len(w.title))


def find_table_window(table_name: str, extra: str = "", tournament_id: str | None = None) -> WindowInfo | None:
    """Finds the window of a table (see pick_table_window)."""
    return pick_table_window(table_name, list_windows(), extra, tournament_id)


def is_window(hwnd: int) -> bool:
    return bool(IS_WINDOWS and user32.IsWindow(hwnd))


def is_minimized(hwnd: int) -> bool:
    return bool(IS_WINDOWS and user32.IsIconic(hwnd))


def client_rect(hwnd: int) -> Rect | None:
    """Client area of the window in physical screen pixels."""
    if not IS_WINDOWS:
        return None
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    origin = wintypes.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(origin)):
        return None
    return Rect(origin.x, origin.y, rect.right - rect.left, rect.bottom - rect.top)


def set_owner(child_hwnd: int, owner_hwnd: int) -> bool:
    """Makes `child` owned by `owner`: it stays above the table, follows its
    stacking order and disappears when it is minimised."""
    if not IS_WINDOWS:
        return False
    _SetWindowLongPtr(child_hwnd, GWLP_HWNDPARENT, owner_hwnd)
    return True


def foreground_root() -> int | None:
    """The window in front (or the window that owns it, for a HUD panel or a
    dialog), or None. Only its handle is read, nothing of its content."""
    if not IS_WINDOWS:
        return None
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        return int(user32.GetAncestor(hwnd, GA_ROOTOWNER) or hwnd)
    except Exception:
        return None


@dataclass
class WindowDetails:
    title: str
    class_name: str
    exe: str  # file name of the program that owns the window, lower case


def window_details() -> list[WindowDetails]:
    """Visible windows with their class and program: enough to recognise the
    tables of other poker rooms, without reading anything on screen."""
    if not IS_WINDOWS:
        return []
    result: list[WindowDetails] = []
    exes: dict[int, str] = {}

    def exe_of(hwnd) -> str:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in exes:
            name = ""
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if handle:
                try:
                    buf = ctypes.create_unicode_buffer(1024)
                    size = wintypes.DWORD(1024)
                    if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                        name = buf.value.replace("/", "\\").rsplit("\\", 1)[-1].lower()
                finally:
                    kernel32.CloseHandle(handle)
            exes[pid.value] = name
        return exes[pid.value]

    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            title = ""
            if length:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value
            cls = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls, 256)
            result.append(WindowDetails(title, cls.value, exe_of(hwnd)))
        return True

    user32.EnumWindows(_EnumWindowsProc(callback), 0)
    return result


# PokerStars tables have their own window class. The other clients are
# recognised by their program, and block study tools as long as they run.
POKERSTARS_TABLE_CLASS = "PokerStarsTableFrameClass"
GGPOKER_PROGRAMS = ("ggnet.exe", "ggpoker.exe", "ggpokersite.exe")
# Words in the program name of the iPoker, partypoker / PMU, 888poker and WPN clients
ROOM_PROGRAM_WORDS = ("ggnet", "ggpoker", "partypoker", "partygaming", "pmu", "888poker", "pacificpoker",
                      "americascardroom", "acrpoker", "blackchip", "truepoker", "yapoker", "betclic", "everest",
                      "turbopoker", "titanpoker", "ipoker")
# Words looked for in window titles when a table window isn't found (diagnostics)
ROOM_TITLE_WORDS = ("winamax", "pokerstars", "ggpoker", "betclic", "partypoker", "pmu", "888", "acr", "tournament",
                    "tournoi")


def room_program(exe: str) -> bool:
    exe = (exe or "").lower()
    return exe in GGPOKER_PROGRAMS or any(word in exe for word in ROOM_PROGRAM_WORDS)


def other_room_table_open() -> bool:
    """True if a PokerStars table is open or the client of another room runs."""
    if not IS_WINDOWS:
        return False
    try:
        return any(w.class_name == POKERSTARS_TABLE_CLASS or room_program(w.exe) for w in window_details())
    except Exception:
        return True  # when in doubt, block the study tools


def poker_table_open() -> bool:
    """True while you play: a Winamax or PokerStars table, or the GGPoker client."""
    return winamax_table_open() or other_room_table_open()


def winamax_table_open() -> bool:
    """True if a Winamax table window is open ("Winamax <table>").
    The lobby window is just called "Winamax"."""
    if not IS_WINDOWS:
        return False
    try:
        return any(w.title.startswith("Winamax ") and w.title.strip() != "Winamax" for w in list_windows())
    except Exception:
        return True  # when in doubt, block the calculator
