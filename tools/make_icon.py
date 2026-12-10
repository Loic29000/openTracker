"""Génère opentracker/assets/opentracker.ico et opentracker.png (icône de l'application).

Usage : python tools/make_icon.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

OUT = Path(__file__).resolve().parents[1] / "opentracker" / "assets"


def draw(size: int) -> QImage:
    from opentracker.hud.icon import draw_icon
    return draw_icon(size)


def main() -> None:
    QGuiApplication.instance() or QGuiApplication(sys.argv)
    OUT.mkdir(parents=True, exist_ok=True)
    draw(256).save(str(OUT / "opentracker.png"))
    # .ico multi-tailles : Qt écrit l'image donnée ; on assemble les tailles à la main
    import struct
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    sizes = [16, 24, 32, 48, 64, 128, 256]
    pngs = []
    for s in sizes:
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        draw(s).save(buf, "PNG")
        pngs.append(bytes(ba.data()))
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, data = b"", b""
    for s, png in zip(sizes, pngs):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    (OUT / "opentracker.ico").write_bytes(header + entries + data)
    print("icône écrite dans", OUT)


if __name__ == "__main__":
    main()
