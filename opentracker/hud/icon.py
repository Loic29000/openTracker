"""Icône d'openTracker : un jeton de poker avec une courbe de progression.

Le même dessin sert à l'exécutable (tools/make_icon.py) et à l'icône de la
barre des tâches (grisée quand le HUD est masqué)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

ACCENT = "#21b5a0"
ACCENT_PAUSED = "#7b8590"


def draw_icon(size: int, paused: bool = False) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = size / 2
    accent = QColor(ACCENT_PAUSED if paused else ACCENT)
    p.setPen(Qt.PenStyle.NoPen)

    # bord du jeton (couleur) et ses 8 encoches blanches
    p.setBrush(accent)
    p.drawEllipse(QPointF(c, c), size * 0.48, size * 0.48)
    p.setBrush(QColor("#ffffff"))
    for i in range(8):
        a = 2 * math.pi * i / 8
        p.save()
        p.translate(c + size * 0.405 * math.cos(a), c + size * 0.405 * math.sin(a))
        p.rotate(math.degrees(a))
        p.drawRoundedRect(QRectF(-size * 0.06, -size * 0.045, size * 0.12, size * 0.09),
                          size * 0.02, size * 0.02)
        p.restore()

    # centre sombre
    p.setBrush(QColor("#1b1e23"))
    p.drawEllipse(QPointF(c, c), size * 0.33, size * 0.33)

    # courbe de progression
    pen = QPen(QColor("#ffffff"), max(1.5, size * 0.065))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    pts = [(-0.19, 0.10), (-0.07, -0.01), (0.02, 0.06), (0.18, -0.12)]
    path = QPainterPath(QPointF(c + pts[0][0] * size, c + pts[0][1] * size))
    for x, y in pts[1:]:
        path.lineTo(QPointF(c + x * size, c + y * size))
    p.drawPath(path)
    p.end()
    return img
