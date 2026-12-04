#!/usr/bin/env python3
"""
CutCraft Pro — Apple Final Cut Pro / macOS HIG フラッグシップUI版
内蔵フリー素材30点・SF Symbols風ベクターアイコン・Appleトグルスイッチ・カラーホイール・
フィルムストリップ＆スキマー付きタイムライン・Spotlight風コマンドパレット(Ctrl+K)・
ダーク/ライト外観切替・リアルタイム音声プレビュー対応
"""

import copy
import faulthandler
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from collections import OrderedDict
from dataclasses import dataclass, field, asdict, fields
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, List, Optional, Tuple

# Guard against OpenCV Qt5 plugin collision with PySide6 Qt6 on Linux
for _qt_env in ("QT_QPA_PLATFORM_PLUGIN_PATH", "QT_PLUGIN_PATH"):
    if "cv2" in os.environ.get(_qt_env, ""):
        os.environ.pop(_qt_env, None)

import numpy as np
from PySide6.QtCore import (
    QPoint,
    QPointF,
    QRectF,
    QEvent,
    QIODevice,
    QSaveFile,
    QSignalBlocker,
    QSize,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QCursor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import cv2

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    HAS_MULTIMEDIA = True
except Exception:
    HAS_MULTIMEDIA = False


# =============================================================================
# SF-Symbols-Style Crisp Vector Icon Factory (2x HiDPI QPainter Paths)
# =============================================================================

class AppleIcons:
    """外部画像に頼らず、SF Symbols風の極細・丸端ベクターアイコンを2x解像度で生成"""
    _cache: Dict[Tuple[str, str, int], QIcon] = {}

    @classmethod
    def get(cls, name: str, color: str = "#E5E5EA", size: int = 18) -> QIcon:
        key = (name, color, size)
        if key in cls._cache:
            return cls._cache[key]

        dpr = 2
        px = size * dpr
        pm = QPixmap(px, px)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.scale(dpr, dpr)

        pen = QPen(QBrush(QColor(color)), 1.65, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        s = float(size)
        m = s * 0.16

        if name == "play":
            p.setBrush(QBrush(QColor(color)))
            p.setPen(Qt.PenStyle.NoPen)
            path = QPainterPath()
            path.moveTo(s * 0.30, s * 0.20)
            path.lineTo(s * 0.80, s * 0.50)
            path.lineTo(s * 0.30, s * 0.80)
            path.closeSubpath()
            p.drawPath(path)
        elif name == "pause":
            p.setBrush(QBrush(QColor(color)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(s * 0.26, s * 0.22, s * 0.18, s * 0.56), 1.8, 1.8)
            p.drawRoundedRect(QRectF(s * 0.56, s * 0.22, s * 0.18, s * 0.56), 1.8, 1.8)
        elif name == "skip_back":
            p.drawLine(QPointF(s * 0.24, s * 0.24), QPointF(s * 0.24, s * 0.76))
            path = QPainterPath()
            path.moveTo(s * 0.74, s * 0.24)
            path.lineTo(s * 0.34, s * 0.50)
            path.lineTo(s * 0.74, s * 0.76)
            path.closeSubpath()
            p.setBrush(QBrush(QColor(color)))
            p.drawPath(path)
        elif name == "step_back":
            p.drawLine(QPointF(s * 0.64, s * 0.24), QPointF(s * 0.36, s * 0.50))
            p.drawLine(QPointF(s * 0.36, s * 0.50), QPointF(s * 0.64, s * 0.76))
        elif name == "step_fwd":
            p.drawLine(QPointF(s * 0.36, s * 0.24), QPointF(s * 0.64, s * 0.50))
            p.drawLine(QPointF(s * 0.64, s * 0.50), QPointF(s * 0.36, s * 0.76))
        elif name == "undo":
            p.drawArc(QRectF(s * 0.24, s * 0.36, s * 0.52, s * 0.44), 0, 180 * 16)
            p.drawLine(QPointF(s * 0.24, s * 0.52), QPointF(s * 0.14, s * 0.38))
            p.drawLine(QPointF(s * 0.24, s * 0.52), QPointF(s * 0.38, s * 0.46))
        elif name == "redo":
            p.drawArc(QRectF(s * 0.24, s * 0.36, s * 0.52, s * 0.44), 0, 180 * 16)
            p.drawLine(QPointF(s * 0.76, s * 0.52), QPointF(s * 0.86, s * 0.38))
            p.drawLine(QPointF(s * 0.76, s * 0.52), QPointF(s * 0.62, s * 0.46))
        elif name == "export":
            # Iconic Apple Share/Export arrow-up-out-of-box
            p.drawRoundedRect(QRectF(s * 0.22, s * 0.42, s * 0.56, s * 0.42), 2.5, 2.5)
            p.drawLine(QPointF(s * 0.50, s * 0.62), QPointF(s * 0.50, s * 0.16))
            p.drawLine(QPointF(s * 0.34, s * 0.30), QPointF(s * 0.50, s * 0.16))
            p.drawLine(QPointF(s * 0.66, s * 0.30), QPointF(s * 0.50, s * 0.16))
        elif name == "sidebar_left":
            p.drawRoundedRect(QRectF(m, s * 0.20, s - 2 * m, s * 0.60), 2.5, 2.5)
            p.drawLine(QPointF(s * 0.38, s * 0.20), QPointF(s * 0.38, s * 0.80))
        elif name == "sidebar_right":
            p.drawRoundedRect(QRectF(m, s * 0.20, s - 2 * m, s * 0.60), 2.5, 2.5)
            p.drawLine(QPointF(s * 0.62, s * 0.20), QPointF(s * 0.62, s * 0.80))
        elif name == "scissors":
            p.drawEllipse(QRectF(s * 0.16, s * 0.22, s * 0.22, s * 0.22))
            p.drawEllipse(QRectF(s * 0.16, s * 0.56, s * 0.22, s * 0.22))
            p.drawLine(QPointF(s * 0.36, s * 0.38), QPointF(s * 0.82, s * 0.72))
            p.drawLine(QPointF(s * 0.36, s * 0.62), QPointF(s * 0.82, s * 0.28))
        elif name == "trash":
            p.drawLine(QPointF(s * 0.22, s * 0.28), QPointF(s * 0.78, s * 0.28))
            p.drawRoundedRect(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.52), 2, 2)
            p.drawLine(QPointF(s * 0.40, s * 0.20), QPointF(s * 0.60, s * 0.20))
        elif name == "library":
            for r in range(2):
                for c in range(2):
                    p.drawRoundedRect(QRectF(s * (0.18 + c * 0.36), s * (0.18 + r * 0.36), s * 0.28, s * 0.28), 2, 2)
        elif name == "film":
            p.drawRoundedRect(QRectF(s * 0.16, s * 0.22, s * 0.68, s * 0.56), 2.5, 2.5)
            p.drawLine(QPointF(s * 0.32, s * 0.22), QPointF(s * 0.32, s * 0.78))
            p.drawLine(QPointF(s * 0.68, s * 0.22), QPointF(s * 0.68, s * 0.78))
        elif name == "pip":
            p.drawRoundedRect(QRectF(s * 0.16, s * 0.20, s * 0.68, s * 0.60), 2.5, 2.5)
            p.setBrush(QBrush(QColor(color)))
            p.drawRoundedRect(QRectF(s * 0.48, s * 0.48, s * 0.28, s * 0.22), 1.5, 1.5)
        elif name == "text":
            p.drawLine(QPointF(s * 0.22, s * 0.24), QPointF(s * 0.78, s * 0.24))
            p.drawLine(QPointF(s * 0.50, s * 0.24), QPointF(s * 0.50, s * 0.78))
        elif name == "music":
            p.drawLine(QPointF(s * 0.40, s * 0.72), QPointF(s * 0.40, s * 0.24))
            p.drawLine(QPointF(s * 0.74, s * 0.66), QPointF(s * 0.74, s * 0.18))
            p.drawLine(QPointF(s * 0.40, s * 0.24), QPointF(s * 0.74, s * 0.18))
            p.drawEllipse(QRectF(s * 0.24, s * 0.64, s * 0.16, s * 0.14))
            p.drawEllipse(QRectF(s * 0.58, s * 0.58, s * 0.16, s * 0.14))
        elif name == "volume":
            sp = QPainterPath()
            sp.moveTo(s * 0.18, s * 0.40)
            sp.lineTo(s * 0.36, s * 0.40)
            sp.lineTo(s * 0.54, s * 0.24)
            sp.lineTo(s * 0.54, s * 0.76)
            sp.lineTo(s * 0.36, s * 0.60)
            sp.lineTo(s * 0.18, s * 0.60)
            sp.closeSubpath()
            p.drawPath(sp)
            p.drawArc(QRectF(s * 0.52, s * 0.30, s * 0.28, s * 0.40), -55 * 16, 110 * 16)
        elif name == "mute":
            sp = QPainterPath()
            sp.moveTo(s * 0.18, s * 0.40)
            sp.lineTo(s * 0.36, s * 0.40)
            sp.lineTo(s * 0.54, s * 0.24)
            sp.lineTo(s * 0.54, s * 0.76)
            sp.lineTo(s * 0.36, s * 0.60)
            sp.lineTo(s * 0.18, s * 0.60)
            sp.closeSubpath()
            p.drawPath(sp)
            p.drawLine(QPointF(s * 0.64, s * 0.38), QPointF(s * 0.84, s * 0.62))
            p.drawLine(QPointF(s * 0.84, s * 0.38), QPointF(s * 0.64, s * 0.62))
        elif name == "search":
            p.drawEllipse(QRectF(s * 0.20, s * 0.20, s * 0.44, s * 0.44))
            p.drawLine(QPointF(s * 0.58, s * 0.58), QPointF(s * 0.80, s * 0.80))
        elif name == "sun_moon":
            p.drawEllipse(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60))
            p.setBrush(QBrush(QColor(color)))
            p.drawPie(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60), 90 * 16, 180 * 16)
        elif name == "camera":
            p.drawRoundedRect(QRectF(s * 0.16, s * 0.28, s * 0.68, s * 0.50), 2.5, 2.5)
            p.drawEllipse(QRectF(s * 0.38, s * 0.40, s * 0.24, s * 0.24))
        elif name == "bookmark":
            path = QPainterPath()
            path.moveTo(s * 0.28, s * 0.18)
            path.lineTo(s * 0.72, s * 0.18)
            path.lineTo(s * 0.72, s * 0.82)
            path.lineTo(s * 0.50, s * 0.64)
            path.lineTo(s * 0.28, s * 0.82)
            path.closeSubpath()
            p.drawPath(path)

        p.end()
        pm.setDevicePixelRatio(dpr)
        icon = QIcon(pm)
        cls._cache[key] = icon
        return icon


# =============================================================================
# Apple-Style Custom Controls: Pill Toggle Switch & Interactive Color Wheel
# =============================================================================

class AppleSwitch(QWidget):
    """macOS / iOS 純正風の角丸ピルトグルスイッチ"""
    toggled = Signal(bool)

    def __init__(self, label: str = "", checked: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._checked = checked
        self._label = label
        self._accent = QColor("#30D158")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMinimumHeight(24)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, val: bool) -> None:
        if self._checked != bool(val):
            self._checked = bool(val)
            self.update()

    def set_accent(self, hex_col: str) -> None:
        self._accent = QColor(hex_col)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        tw, th = 36, 20
        y0 = (self.height() - th) // 2
        track_col = self._accent if self._checked else QColor("#3A3A3D")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(track_col))
        p.drawRoundedRect(QRectF(0, y0, tw, th), th / 2.0, th / 2.0)

        kx = tw - th + 2 if self._checked else 2
        p.setBrush(QBrush(QColor("#FFFFFF")))
        p.drawEllipse(QRectF(kx, y0 + 2, th - 4, th - 4))

        if self._label:
            p.setPen(self.palette().windowText().color())
            p.setFont(self.font())
            p.drawText(QRectF(tw + 9, 0, self.width() - tw - 10, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._label)
        p.end()


class ColorWheelWidget(QWidget):
    """Final Cut Pro 風 インタラクティブ・カラーバランスホイール (色温度 & 色合い)"""
    balance_changed = Signal(int, int)  # (temperature -50..50, tint -50..50)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(144, 144)
        self._tx = 0.0  # -1..1
        self._ty = 0.0  # -1..1
        self._dragging = False
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))

    def set_values(self, temp: float, tint: float) -> None:
        self._tx = max(-1.0, min(1.0, temp / 50.0))
        self._ty = max(-1.0, min(1.0, -tint / 50.0))
        self.update()

    def _update_from_pos(self, pos: QPointF) -> None:
        cx, cy = self.width() / 2.0, self.height() / 2.0
        r = min(cx, cy) - 10.0
        dx = (pos.x() - cx) / max(1.0, r)
        dy = (pos.y() - cy) / max(1.0, r)
        dist = math.hypot(dx, dy)
        if dist > 1.0:
            dx, dy = dx / dist, dy / dist
        self._tx, self._ty = dx, dy
        self.update()
        self.balance_changed.emit(int(round(dx * 50)), int(round(-dy * 50)))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._update_from_pos(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self._update_from_pos(event.position())

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False

    def mouseDoubleClickEvent(self, event) -> None:
        self._tx = self._ty = 0.0
        self.update()
        self.balance_changed.emit(0, 0)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        r = min(cx, cy) - 10.0
        rect = QRectF(cx - r, cy - r, r * 2, r * 2)

        con = QConicalGradient(cx, cy, 0)
        for deg, col in ((0.0, "#FF6B35"), (0.17, "#FFD166"), (0.33, "#30D158"), (0.50, "#38BDF8"), (0.67, "#5E5CE6"), (0.83, "#FF375F"), (1.0, "#FF6B35")):
            con.setColorAt(deg, QColor(col))
        p.setPen(QPen(QBrush(QColor("#3A3A3D")), 1.5))
        p.setBrush(QBrush(con))
        p.drawEllipse(rect)

        rad = QRadialGradient(cx, cy, r)
        rad.setColorAt(0.0, QColor(34, 34, 38, 225))
        rad.setColorAt(0.65, QColor(34, 34, 38, 120))
        rad.setColorAt(1.0, QColor(34, 34, 38, 15))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(rad))
        p.drawEllipse(rect)

        # Crosshair
        p.setPen(QPen(QColor(255, 255, 255, 55), 1))
        p.drawLine(QPointF(cx - r + 6, cy), QPointF(cx + r - 6, cy))
        p.drawLine(QPointF(cx, cy - r + 6), QPointF(cx, cy + r - 6))

        # Puck
        px, py = cx + self._tx * r, cy + self._ty * r
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        p.setBrush(QBrush(QColor("#0A84FF")))
        p.drawEllipse(QPointF(px, py), 6.5, 6.5)
        p.end()


# =============================================================================
# Spotlight-Style Quick Command Palette (Ctrl+K)
# =============================================================================


class ToneCurveWidget(QWidget):
    """DaVinci Resolve / Premiere-style interactive 3-point Tone Curve (Shadows / Midtones / Highlights)."""
    curve_changed = Signal(float, float, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(112)
        self.setMaximumHeight(124)
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
        self.setToolTip("シャドウ・ミッド・ハイライトの点を上下にドラッグ（ダブルクリックでリセット）")
        self._vals = [0.0, 0.0, 0.0]
        self._xs = (0.25, 0.50, 0.75)
        self._active_idx: Optional[int] = None

    def set_values(self, sh: float, mid: float, hi: float) -> None:
        self._vals = [max(-45.0, min(45.0, float(sh))), max(-45.0, min(45.0, float(mid))), max(-45.0, min(45.0, float(hi)))]
        self.update()

    def _pt_coords(self) -> List[QPointF]:
        w, h = max(1, self.width() - 12), max(1, self.height() - 12)
        pts = []
        for x_norm, delta in zip(self._xs, self._vals):
            y_norm = max(0.04, min(0.96, x_norm + delta / 110.0))
            pts.append(QPointF(6 + x_norm * w, 6 + (1.0 - y_norm) * h))
        return pts

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            pts = self._pt_coords()
            dists = [math.hypot(pos.x() - pt.x(), pos.y() - pt.y()) for pt in pts]
            idx = int(np.argmin(dists))
            if dists[idx] < 28:
                self._active_idx = idx
                self._drag_to(pos)

    def mouseMoveEvent(self, event) -> None:
        if self._active_idx is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self._drag_to(event.position())

    def mouseReleaseEvent(self, event) -> None:
        self._active_idx = None

    def mouseDoubleClickEvent(self, event) -> None:
        self._vals = [0.0, 0.0, 0.0]
        self.update()
        self.curve_changed.emit(0.0, 0.0, 0.0)

    def _drag_to(self, pos: QPointF) -> None:
        if self._active_idx is None:
            return
        h = max(1, self.height() - 12)
        y_norm = 1.0 - max(0.04, min(0.96, (pos.y() - 6) / h))
        delta = max(-45.0, min(45.0, (y_norm - self._xs[self._active_idx]) * 110.0))
        self._vals[self._active_idx] = round(delta, 1)
        self.update()
        self.curve_changed.emit(self._vals[0], self._vals[1], self._vals[2])

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#121214"))
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        for i in (1, 2, 3):
            gx = 6 + (w - 12) * i / 4.0
            gy = 6 + (h - 12) * i / 4.0
            p.drawLine(int(gx), 6, int(gx), h - 6)
            p.drawLine(6, int(gy), w - 6, int(gy))
        p.setPen(QPen(QColor(255, 255, 255, 38), 1, Qt.PenStyle.DashLine))
        p.drawLine(6, h - 6, w - 6, 6)

        xs = np.array([0.0, 0.25, 0.5, 0.75, 1.0], dtype=np.float32)
        ys = np.array([
            0.0,
            max(0.02, min(0.98, 0.25 + self._vals[0] / 110.0)),
            max(0.02, min(0.98, 0.50 + self._vals[1] / 110.0)),
            max(0.02, min(0.98, 0.75 + self._vals[2] / 110.0)),
            1.0,
        ], dtype=np.float32)
        t_grid = np.linspace(0.0, 1.0, 64, dtype=np.float32)
        coeffs = np.polyfit(xs, ys, 4)
        y_grid = np.clip(np.polyval(coeffs, t_grid), 0.0, 1.0)
        path = QPainterPath()
        for i, (tx, ty) in enumerate(zip(t_grid, y_grid)):
            px = 6 + float(tx) * (w - 12)
            py = 6 + (1.0 - float(ty)) * (h - 12)
            if i == 0:
                path.moveTo(px, py)
            else:
                path.lineTo(px, py)
        p.setPen(QPen(QBrush(QColor("#0A84FF")), 2.2))
        p.drawPath(path)

        labels = ("S", "M", "H")
        for idx, pt in enumerate(self._pt_coords()):
            active = (idx == self._active_idx)
            p.setBrush(QBrush(QColor("#FFD60A") if active else QColor("#FFFFFF")))
            p.setPen(QPen(QColor("#0A84FF"), 2))
            p.drawEllipse(pt, 5.5 if active else 4.5, 5.5 if active else 4.5)
            p.setPen(QColor("#8E8E93"))
            p.setFont(QFont("Monospace", 7, QFont.Weight.Bold))
            p.drawText(QRectF(pt.x() - 8, h - 18, 16, 12), Qt.AlignmentFlag.AlignCenter, labels[idx])

        p.setPen(QColor("#2C2C2E"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(0, 0, w - 1, h - 1, 6, 6)
        p.end()


class CommandPaletteDialog(QDialog):
    def __init__(self, commands: List[Tuple[str, str, Callable]], parent=None) -> None:
        super().__init__(parent)
        self.commands = commands
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Popup)
        self.setFixedSize(460, 340)
        ly = QVBoxLayout(self)
        ly.setContentsMargins(12, 12, 12, 12)
        ly.setSpacing(8)

        self.search = QLineEdit()
        self.search.setObjectName("SearchField")
        self.search.setPlaceholderText("コマンドを検索... (例: 分割、書き出し、ライトモード、シネマ)")
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._run_current)
        ly.addWidget(self.search)

        self.lst = QListWidget()
        self.lst.itemActivated.connect(lambda _: self._run_current())
        ly.addWidget(self.lst, 1)

        self._filter("")
        self.search.setFocus()

    def _filter(self, q: str) -> None:
        ql = q.strip().lower()
        self.lst.clear()
        for title, hint, fn in self.commands:
            if not ql or ql in title.lower() or ql in hint.lower():
                it = QListWidgetItem(f"{title}    —  {hint}")
                it.setData(Qt.ItemDataRole.UserRole, fn)
                self.lst.addItem(it)
        if self.lst.count():
            self.lst.setCurrentRow(0)

    def _run_current(self) -> None:
        it = self.lst.currentItem()
        if it:
            fn = it.data(Qt.ItemDataRole.UserRole)
            self.accept()
            if callable(fn):
                fn()


# =============================================================================
# Apple HIG Themes (Dark Graphite & Sonoma Light)
# =============================================================================

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"
AUTOSAVE_PATH = Path.home() / ".cutcraft_autosave.json"

APPLE_ACCENTS: Dict[str, Tuple[str, str]] = {
    "Apple Blue": ("#0A84FF", "#2997FF"),
    "Apple Indigo": ("#5E5CE6", "#7D7AFF"),
    "Apple Mint": ("#30D158", "#4CD964"),
    "Apple Orange": ("#FF9F0A", "#FFB340"),
    "Apple Pink": ("#FF375F", "#FF5C7C"),
}

ASPECT_PRESETS: Dict[str, Tuple[int, int]] = {
    "16:9 HD (1280×720)": (1280, 720),
    "16:9 フルHD (1920×1080)": (1920, 1080),
    "9:16 縦動画 (720×1280)": (720, 1280),
    "1:1 正方形 (720×720)": (720, 720),
}

TRANSITION_TYPES = [("none", "なし"), ("dissolve", "クロスディゾルブ"), ("fade_black", "ブラックフェード"), ("flash_white", "ホワイトフラッシュ"), ("wipe_left", "左へワイプ"), ("slide_left", "スライド押し出し"), ("zoom_in", "ズームイン"), ("glitch_cut", "グリッチ切替")]
BLEND_MODES = [("normal", "通常"), ("screen", "スクリーン (光合成)"), ("plus", "加算 (発光)"), ("multiply", "乗算 (暗合成)"), ("overlay", "オーバーレイ")]
PROGRESS_BAR_STYLES = [("none", "プログレスバー: OFF"), ("bottom_blue", "下部 Apple Blue"), ("top_blue", "上部 Apple Blue"), ("bottom_neon", "下部 ネオングラデ")]
MOTION_PRESETS = [("none", "なし"), ("zoom_in", "ゆっくりズームイン (Ken Burns)"), ("zoom_out", "ゆっくりズームアウト"), ("pan_right", "左 → 右 パン"), ("pan_left", "右 → 左 パン"), ("shake", "手ブレ演出")]
FX_OVERLAYS = [("none", "なし"), ("grain", "フィルム粒子 (Film Grain)"), ("vhs", "VHS レトロ走査線"), ("glow", "シネマティック・グロー"), ("spotlight", "ウォーム・スポットライト")]
TELOP_ANIMATIONS = [("none", "なし"), ("fade", "フェード"), ("slide_up", "下からスライド"), ("pop", "ポップイン"), ("typewriter", "タイプライター")]

FILTER_PRESETS: Dict[str, Dict[str, float]] = {
    "標準": {"brightness": 0, "contrast": 1.0, "saturation": 1.0, "temperature": 0, "tint": 0, "sharpness": 0, "vignette": 0, "blur": 0, "grayscale": 0, "sepia": 0},
    "シネマ": {"brightness": -6, "contrast": 1.22, "saturation": 0.85, "temperature": -8, "tint": 4, "sharpness": 18, "vignette": 35, "blur": 0, "grayscale": 0, "sepia": 10},
    "ティール&オレンジ": {"brightness": -2, "contrast": 1.18, "saturation": 1.25, "temperature": 18, "tint": -12, "sharpness": 20, "vignette": 25, "blur": 0, "grayscale": 0, "sepia": 0},
    "鮮やか": {"brightness": 6, "contrast": 1.12, "saturation": 1.48, "temperature": 6, "tint": 0, "sharpness": 22, "vignette": 0, "blur": 0, "grayscale": 0, "sepia": 0},
    "白黒": {"brightness": 2, "contrast": 1.24, "saturation": 0.0, "temperature": 0, "tint": 0, "sharpness": 25, "vignette": 22, "blur": 0, "grayscale": 100, "sepia": 0},
    "レトロ": {"brightness": -4, "contrast": 1.08, "saturation": 0.72, "temperature": 22, "tint": 6, "sharpness": 0, "vignette": 40, "blur": 0, "grayscale": 0, "sepia": 52},
    "クール": {"brightness": 0, "contrast": 1.08, "saturation": 0.92, "temperature": -28, "tint": 5, "sharpness": 10, "vignette": 15, "blur": 0, "grayscale": 0, "sepia": 0},
    "ソフト": {"brightness": 10, "contrast": 0.90, "saturation": 0.95, "temperature": 8, "tint": 0, "sharpness": 0, "vignette": 12, "blur": 2, "grayscale": 0, "sepia": 6},
}

TELOP_PRESETS: Dict[str, Dict[str, object]] = {
    "定番白文字": {"color": "#FFFFFF", "bg_color": "#000000", "bg_opacity": 0.58, "font_size": 48, "bold": True, "outline": True, "pos_x": 50, "pos_y": 84, "anim": "fade"},
    "強調イエロー": {"color": "#FFE047", "bg_color": "#111111", "bg_opacity": 0.76, "font_size": 54, "bold": True, "outline": True, "pos_x": 50, "pos_y": 82, "anim": "pop"},
    "シネマ字幕": {"color": "#F3F4F6", "bg_color": "#000000", "bg_opacity": 0.0, "font_size": 40, "bold": False, "outline": True, "pos_x": 50, "pos_y": 89, "anim": "fade"},
    "見出しブルー": {"color": "#FFFFFF", "bg_color": "#0A84FF", "bg_opacity": 0.90, "font_size": 58, "bold": True, "outline": False, "pos_x": 50, "pos_y": 50, "anim": "slide_up"},
    "ニュース帯": {"color": "#FFFFFF", "bg_color": "#FF3B30", "bg_opacity": 0.92, "font_size": 42, "bold": True, "outline": False, "pos_x": 50, "pos_y": 14, "anim": "slide_up"},
    "タイプ演出": {"color": "#A7F3D0", "bg_color": "#09090B", "bg_opacity": 0.78, "font_size": 46, "bold": True, "outline": False, "pos_x": 50, "pos_y": 78, "anim": "typewriter"},
}

DEMO_STYLES = [
    ("aurora", "デモ: オーロラ波", (112, 42, 24), (48, 34, 168), (52, 184, 248), "SCENE 01"),
    ("cyber", "デモ: ネオングリッド", (42, 28, 16), (82, 54, 28), (120, 92, 40), "SCENE 02"),
    ("sunset", "デモ: サンセット", (118, 28, 62), (112, 102, 218), (118, 178, 255), "SCENE 03"),
]


def build_apple_qss(accent: str = "#0A84FF", accent_hover: str = "#2997FF", dark: bool = True) -> str:
    if dark:
        bg, surf, card, inset, bdr, bdr2 = "#0F0F12", "#18181B", "#212125", "#2A2A2F", "#28282D", "#38383E"
        txt, sub, rail_bg, inp_bg, play_bg, play_fg = "#F5F5F7", "#8E8E93", "#141417", "#131316", "#F5F5F7", "#121214"
        sheen = "rgba(255, 255, 255, 0.08)"
    else:
        bg, surf, card, inset, bdr, bdr2 = "#EAEAEF", "#F6F6F9", "#FFFFFF", "#EFEFF4", "#D8D8E0", "#C5C5CE"
        txt, sub, rail_bg, inp_bg, play_bg, play_fg = "#1D1D1F", "#6E6E73", "#F1F1F5", "#FFFFFF", "#1D1D1F", "#FFFFFF"
        sheen = "rgba(255, 255, 255, 0.85)"

    return f"""
QMainWindow, QDialog {{
    background-color: {bg}; color: {txt};
    font-family: -apple-system, "SF Pro Text", "Hiragino Sans", "Noto Sans JP", "Yu Gothic UI", "Segoe UI", sans-serif;
    font-size: 12.5px;
}}
QWidget {{ color: {txt}; }}
QFrame#TopBar {{ background-color: {surf}; border-bottom: 1px solid {bdr}; }}
QFrame#SegmentedBar, QFrame#AssetFilters {{ background-color: {bg}; border: 1px solid {bdr}; border-radius: 9px; }}
QFrame#IconRail {{ background-color: {rail_bg}; border-right: 1px solid {bdr}; }}
QFrame#PanelCard {{ background-color: {surf}; border: 1px solid {bdr}; border-top: 1px solid {sheen}; border-radius: 13px; }}
QFrame#ViewerCard {{ background-color: {surf}; border: 1px solid {bdr}; border-top: 1px solid {sheen}; border-radius: 13px; }}
QFrame#InsetGroup, QFrame#InsetCard {{ background-color: {card}; border: 1px solid {bdr}; border-top: 1px solid {sheen}; border-radius: 10px; }}
QFrame#TransportBar {{ background-color: {card}; border: 1px solid {bdr2}; border-top: 1px solid {sheen}; border-radius: 19px; }}
QLabel#GroupTitle {{ color: {sub}; font-size: 11px; font-weight: 600; letter-spacing: 0.3px; }}
QStatusBar {{ background-color: {rail_bg}; color: {sub}; border-top: 1px solid {bdr}; font-size: 11.5px; }}
QMenu {{ background-color: {card}; border: 1px solid {bdr2}; border-radius: 10px; padding: 5px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; color: {txt}; }}
QMenu::item:selected {{ background-color: {accent}; color: #FFFFFF; }}
QMenu::separator {{ height: 1px; background: {bdr}; margin: 4px 8px; }}
QSplitter::handle {{ background-color: {bg}; }}
QSplitter::handle:horizontal {{ width: 5px; }}
QSplitter::handle:vertical {{ height: 5px; }}
QScrollArea#InspectorScroll, QWidget#InspectorContent {{ background-color: {surf}; }}

QPushButton#RailBtn {{
    background-color: transparent; border: none; border-radius: 10px;
    color: {sub}; padding: 8px 2px; margin: 2px 6px; font-size: 10px; font-weight: 600;
}}
QPushButton#RailBtn:hover {{ background-color: {inset}; color: {txt}; }}
QPushButton#RailBtn:checked {{ background-color: {accent}; color: #FFFFFF; }}

QPushButton#SegBtn {{
    background-color: transparent; border: none; border-radius: 7px;
    color: {sub}; padding: 5px 10px; font-size: 11.5px; font-weight: 600;
}}
QPushButton#SegBtn:hover {{ color: {txt}; background-color: {inset}; }}
QPushButton#SegBtn:checked {{ background-color: {bdr2}; color: {txt}; }}
QFrame#AssetFilters QPushButton#SegBtn {{ padding: 5px 4px; }}

QPushButton {{
    background-color: {inset}; color: {txt}; border: 1px solid {bdr2};
    border-radius: 7px; padding: 5px 11px; font-weight: 500;
}}
QPushButton:hover {{ background-color: {bdr2}; }}
QPushButton:pressed {{ background-color: {card}; }}
QPushButton:checked {{ background-color: {accent}; border-color: {accent}; color: #FFFFFF; }}
QPushButton::menu-indicator {{ image: none; width: 0px; }}

QPushButton#GhostBtn {{
    background-color: transparent; border: 1px solid transparent; border-radius: 7px;
    color: {txt}; padding: 5px 8px; font-weight: 500;
}}
QPushButton#GhostBtn:hover {{ background-color: {inset}; }}
QPushButton#GhostBtn:checked {{ background-color: {accent}; color: #FFFFFF; }}

QPushButton#PrimaryBtn {{
    background-color: {accent}; color: #FFFFFF; border: none; border-radius: 8px;
    font-weight: 600; padding: 6px 15px;
}}
QPushButton#PrimaryBtn:hover {{ background-color: {accent_hover}; }}
QPushButton:disabled, QPushButton#PrimaryBtn:disabled {{ background-color: {inset}; color: {sub}; }}

QPushButton#PlayCircleBtn {{
    background-color: {play_bg}; color: {play_fg}; border: none; border-radius: 15px;
    min-width: 34px; max-width: 34px; min-height: 30px; max-height: 30px; padding: 0px;
}}
QPushButton#DangerBtn {{
    background-color: rgba(255, 69, 58, 0.14); color: #FF453A;
    border: 1px solid rgba(255, 69, 58, 0.35); border-radius: 7px;
}}
QPushButton#DangerBtn:hover {{ background-color: rgba(255, 69, 58, 0.26); }}

QLineEdit#SearchField {{
    background-color: {inp_bg}; border: 1px solid {bdr}; border-radius: 14px;
    padding: 5px 12px; color: {txt};
}}
QLineEdit#SearchField:focus {{ border-color: {accent}; }}
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QTextEdit {{
    background-color: {inp_bg}; border: 1px solid {bdr2}; border-radius: 7px;
    padding: 5px 8px; color: {txt};
}}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus, QTextEdit:focus {{ border-color: {accent}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}

QListWidget {{
    background-color: {inp_bg}; border: 1px solid {bdr}; border-radius: 10px; padding: 6px; outline: none;
}}
QListWidget::item {{
    padding: 5px 6px; border-radius: 8px; margin: 2px; background-color: {card};
    border: 1px solid transparent; color: {txt};
}}
QListWidget::item:selected {{ background-color: {inset}; border: 1.5px solid {accent}; color: {txt}; }}
QListWidget::item:hover:!selected {{ background-color: {inset}; }}

QSlider::groove:horizontal {{ height: 3px; background: {bdr2}; border-radius: 1.5px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 1.5px; }}
QSlider::handle:horizontal {{
    background: #FFFFFF; border: 1px solid #8E8E93; width: 13px; height: 13px; margin: -5px 0; border-radius: 6.5px;
}}
QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {bdr2}; border-radius: 3px; min-height: 24px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar:horizontal {{ background: transparent; height: 6px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {bdr2}; border-radius: 3px; min-width: 24px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; }}
QProgressBar {{ background-color: {inp_bg}; border: 1px solid {bdr}; border-radius: 6px; height: 12px; text-align: center; font-size: 10px; }}
QProgressBar::chunk {{ background-color: {accent}; border-radius: 5px; }}
"""


# =============================================================================
# Data Models
# =============================================================================

@dataclass
class ClipFilters:
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0
    temperature: float = 0.0
    tint: float = 0.0
    sharpness: float = 0.0
    vignette: float = 0.0
    blur: int = 0
    grayscale: float = 0.0
    sepia: float = 0.0
    curve_shadows: float = 0.0
    curve_midtones: float = 0.0
    curve_highlights: float = 0.0
    split_tone: float = 0.0
    chromatic: float = 0.0
    halation: float = 0.0
    lut_path: str = ""
    lut_intensity: float = 1.0


@dataclass
class VideoClip:
    id: str
    name: str
    clip_type: str = "demo"
    file_path: str = ""
    demo_style: str = "aurora"
    freeze_time: float = 0.0
    source_duration: float = 5.0
    trim_start: float = 0.0
    trim_end: float = 5.0
    speed: float = 1.0
    speed_ramp: str = "none"
    label_color: str = ""
    reverse: bool = False
    volume: float = 1.0
    muted: bool = False
    fade_in: float = 0.2
    fade_out: float = 0.2
    transition_in: str = "dissolve"
    transition_dur: float = 0.5
    motion: str = "none"
    fx_overlay: str = "none"
    scale: float = 1.0
    pan_x: float = 0.0
    pan_y: float = 0.0
    rotation: int = 0
    flip_h: bool = False
    mosaic_enabled: bool = False
    mosaic_x: int = 50
    mosaic_y: int = 50
    mosaic_w: int = 24
    mosaic_h: int = 24
    mosaic_mode: str = "pixel"
    crop_l: int = 0
    crop_r: int = 0
    crop_t: int = 0
    crop_b: int = 0
    filters: ClipFilters = field(default_factory=ClipFilters)

    @property
    def duration(self) -> float:
        return max(0.1, self.trim_end - self.trim_start) / max(0.25, self.speed)

    def source_time(self, local_t: float) -> float:
        if self.clip_type == "freeze":
            return self.freeze_time
        progress = max(0.0, min(1.0, local_t / self.duration))
        if self.speed_ramp == "ramp_up":
            progress = progress ** 1.85
        elif self.speed_ramp == "ramp_down":
            progress = 1.0 - (1.0 - progress) ** 1.85
        elif self.speed_ramp == "hero_slow":
            centered = 2.0 * progress - 1.0
            progress = 0.5 + 0.5 * math.copysign(abs(centered) ** 1.75, centered)
        elif self.speed_ramp == "pulse":
            progress = max(0.0, min(1.0, progress + 0.08 * math.sin(progress * math.pi * 4.0)))
        span = self.trim_end - self.trim_start
        return self.trim_end - progress * span if self.reverse else self.trim_start + progress * span


@dataclass
class OverlayItem:
    id: str
    name: str
    media_type: str = "image"
    file_path: str = ""
    start: float = 0.5
    duration: float = 4.0
    pos_x: int = 78
    pos_y: int = 24
    scale: int = 28
    opacity: float = 0.95
    border_radius: int = 8
    drop_shadow: bool = True
    rotation: int = 0
    border_width: int = 0
    blend_mode: str = "normal"
    chroma_key: bool = False
    chroma_tol: int = 55
    keyframes: List[Dict[str, float]] = field(default_factory=list)


@dataclass
class TextOverlay:
    id: str
    text: str = "ここにテロップを入力"
    start: float = 0.0
    duration: float = 3.5
    font_size: int = 48
    color: str = "#FFFFFF"
    bg_color: str = "#000000"
    bg_opacity: float = 0.58
    pos_x: int = 50
    pos_y: int = 84
    bold: bool = True
    outline: bool = True
    anim: str = "fade"
    title_style: str = "classic"


@dataclass
class BgmTrack:
    name: str
    file_path: str
    duration: float = 30.0
    volume: float = 0.45
    offset: float = 0.0
    fade_in: float = 0.5
    fade_out: float = 1.0
    muted: bool = False
    auto_ducking: bool = False


@dataclass
class SfxItem:
    id: str
    name: str
    file_path: str
    start: float = 0.0
    duration: float = 0.8
    volume: float = 0.85


@dataclass
class TimelineMarker:
    id: str
    time: float
    label: str = "マーカー"


@dataclass
class ProjectState:
    aspect_key: str = "16:9 HD (1280×720)"
    clips: List[VideoClip] = field(default_factory=list)
    overlays: List[OverlayItem] = field(default_factory=list)
    texts: List[TextOverlay] = field(default_factory=list)
    bgm: Optional[BgmTrack] = None
    sfx_list: List[SfxItem] = field(default_factory=list)
    markers: List[TimelineMarker] = field(default_factory=list)
    track_enabled: Dict[str, bool] = field(default_factory=lambda: {"T1": True, "V2": True, "V1": True, "A1": True, "A2": True})
    cinema_bars: bool = False
    visualizer_mode: str = "none"
    watermark_text: str = ""
    split_layout: str = "single"
    audio_eq: str = "flat"
    progress_bar: str = "none"

    @property
    def resolution(self) -> Tuple[int, int]:
        return ASPECT_PRESETS.get(self.aspect_key, (1280, 720))

    def total_duration(self) -> float:
        if self.bgm and not (self.clips or self.overlays or self.texts or self.sfx_list):
            return max(0.1, self.bgm.duration - self.bgm.offset)
        return max(
            sum(c.duration for c in self.clips),
            max((o.start + o.duration for o in self.overlays), default=0.0),
            max((t.start + t.duration for t in self.texts), default=0.0),
            max((s.start + s.duration for s in self.sfx_list), default=0.0),
            0.1,
        )

    def clip_layout(self) -> List[Tuple[VideoClip, float, float]]:
        cursor, out = 0.0, []
        for c in self.clips:
            d = c.duration
            out.append((c, cursor, cursor + d))
            cursor += d
        return out

    def find_clip_at(self, t: float) -> Optional[Tuple[int, VideoClip, float, float]]:
        layout = self.clip_layout()
        for idx, (c, s, e) in enumerate(layout):
            if s <= t < e:
                return idx, c, s, e
        if layout and t >= layout[-1][2] - 0.05:
            c, s, e = layout[-1]
            return len(layout) - 1, c, s, e
        return None


# =============================================================================
# Assets, SRT & Live Audio Engine
# =============================================================================

def scan_builtin_assets() -> List[Dict[str, str]]:
    items: List[Dict[str, str]] = []
    if not ASSETS_DIR.exists():
        return items
    for sub, cat in (("videos", "映像"), ("stickers", "スタンプ"), ("bgm", "BGM"), ("sfx", "SE")):
        folder = ASSETS_DIR / sub
        if folder.exists():
            for p in sorted(folder.iterdir()):
                if p.is_file() and not p.name.startswith("."):
                    items.append({"category": cat, "sub": sub, "name": p.stem.replace("_", " "), "file_name": p.name, "path": str(p)})
    return items


def make_asset_card_icon(meta: Dict[str, str]) -> QIcon:
    w, h = 108, 60
    sub, path = meta["sub"], meta["path"]
    canvas = QPixmap(w, h)
    canvas.fill(QColor("#141416"))
    p = QPainter(canvas)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    cp = QPainterPath()
    cp.addRoundedRect(QRectF(0, 0, w, h), 7, 7)
    p.setClipPath(cp)

    drew = False
    if sub == "stickers" and os.path.exists(path):
        pix = QPixmap(path)
        if not pix.isNull():
            for y in range(0, h, 8):
                for x in range(0, w, 8):
                    p.fillRect(x, y, 8, 8, QColor("#242426") if ((x // 8 + y // 8) % 2 == 0) else QColor("#1A1A1C"))
            sc = pix.scaled(w - 10, h - 10, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((w - sc.width()) // 2, (h - sc.height()) // 2, sc)
            drew = True
    elif sub == "videos" and os.path.exists(path):
        cap = safe_open_video(path)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_POS_MSEC, 600)
            ok, fr = cap.read()
            cap.release()
            if ok and fr is not None:
                rgb = cv2.cvtColor(cv2.resize(fr, (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                p.drawImage(0, 0, QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888).copy())
                drew = True

    if not drew:
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor("#28B84E") if sub == "bgm" else QColor("#32ADE6"))
        g.setColorAt(1, QColor("#165A2B") if sub == "bgm" else QColor("#164E6B"))
        p.fillRect(0, 0, w, h, g)
        p.setPen(QPen(QColor(255, 255, 255, 200), 2))
        for i, bx in enumerate(range(12, w - 10, 6)):
            hh = 5 + ((i * 7 + (3 if sub == "bgm" else 5)) % 18)
            p.drawLine(bx, h // 2 - hh, bx, h // 2 + hh)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor(20, 20, 22, 185)))
    p.drawRoundedRect(QRectF(5, 5, 36, 15), 5, 5)
    p.setPen(QColor("#F5F5F7"))
    p.setFont(QFont("Sans Serif", 7, QFont.Weight.DemiBold))
    p.drawText(QRectF(5, 5, 36, 15), Qt.AlignmentFlag.AlignCenter, meta["category"][:3])
    p.end()
    return QIcon(canvas)


def parse_srt_file(path: str) -> List[Tuple[float, float, str]]:
    data = Path(path).read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raw = data.decode("utf-16")
    else:
        try:
            raw = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raw = data.decode("cp932")
    timing = re.compile(r"([0-9]+):([0-5]?[0-9]):([0-5]?[0-9])[,.]([0-9]{1,3})(?![0-9])")

    def milliseconds(stamp: re.Match) -> int:
        hour, minute, second, fraction = stamp.groups()
        return ((int(hour) * 60 + int(minute)) * 60 + int(second)) * 1000 + int(fraction.ljust(3, "0"))

    out = []
    for block in re.split(r"\n[ \t]*\n", raw.replace("\r\n", "\n").replace("\r", "\n").strip()):
        lines = block.splitlines()
        index = 1 if lines and lines[0].strip().isdigit() else 0
        if index >= len(lines) or "-->" not in lines[index]:
            continue
        left, right = lines[index].split("-->", 1)
        start = timing.fullmatch(left.strip())
        end = timing.match(right.strip())
        text = "\n".join(lines[index + 1:]).strip()
        if start and end and text:
            start_ms, end_ms = milliseconds(start), milliseconds(end)
            if end_ms > start_ms:
                out.append((start_ms / 1000, (end_ms - start_ms) / 1000, text))
    return out


def write_srt_file(path: str, texts: List[TextOverlay]) -> None:
    def fmt(seconds: float) -> str:
        whole_seconds, milliseconds = divmod(round(seconds * 1000), 1000)
        minutes, seconds = divmod(whole_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"

    Path(path).write_text("\n".join(f"{i}\n{fmt(t.start)} --> {fmt(t.start+t.duration)}\n{t.text}\n" for i, t in enumerate(sorted(texts, key=lambda x: x.start), 1)), encoding="utf-8")


BGM_DUCK_GAIN = 0.42


def _sfx_is_playable(effect: SfxItem) -> bool:
    return effect.duration > 0 and effect.volume > 0.01 and os.path.exists(effect.file_path)


class LiveAudioPreview:
    """Lazy-initialized QtMultimedia audio engine — zero startup cost and safe on headless/restricted audio systems."""
    def __init__(self, parent=None) -> None:
        self._parent = parent
        self.enabled = HAS_MULTIMEDIA
        self._initialized = False
        self._bgm_player = self._bgm_out = self._sfx_player = self._sfx_out = self._aud_player = self._aud_out = None
        self._loaded_bgm_path = ""
        self._triggered_sfx: set = set()
        self._current_sfx: Optional[SfxItem] = None

    def _ensure_init(self) -> bool:
        if not self.enabled:
            return False
        if self._initialized:
            return True
        self._initialized = True
        try:
            self._bgm_out, self._bgm_player = QAudioOutput(self._parent), QMediaPlayer(self._parent)
            self._bgm_player.setAudioOutput(self._bgm_out)
            self._sfx_out, self._sfx_player = QAudioOutput(self._parent), QMediaPlayer(self._parent)
            self._sfx_player.setAudioOutput(self._sfx_out)
            self._aud_out, self._aud_player = QAudioOutput(self._parent), QMediaPlayer(self._parent)
            self._aud_player.setAudioOutput(self._aud_out)
            return True
        except Exception:
            self.enabled = False
            return False

    def audition(self, path: str) -> bool:
        if not self._ensure_init() or not self._aud_player or not os.path.exists(path):
            return False
        self._aud_player.stop()
        self._aud_player.setSource(QUrl.fromLocalFile(path))
        self._aud_out.setVolume(0.75)
        self._aud_player.play()
        return True

    def stop_all(self) -> None:
        if not self.enabled:
            return
        if self._bgm_player:
            self._bgm_player.pause()
        if self._sfx_player:
            self._sfx_player.stop()
        self._current_sfx = None
        self._triggered_sfx.clear()

    def sync_playback(self, project: ProjectState, t: float, is_playing: bool, muted: bool) -> None:
        if not self.enabled:
            return
        if not is_playing:
            self.stop_all()
            return
        if not self._ensure_init():
            return
        a1_on = project.track_enabled.get("A1", True)
        a2_on = project.track_enabled.get("A2", True)
        if a1_on and project.bgm and os.path.exists(project.bgm.file_path) and not project.bgm.muted and not muted:
            if self._loaded_bgm_path != project.bgm.file_path:
                self._bgm_player.setSource(QUrl.fromLocalFile(project.bgm.file_path))
                self._loaded_bgm_path = project.bgm.file_path
            duck = 1.0
            if a2_on and project.bgm.auto_ducking and any(
                s.start <= t < s.start + s.duration and _sfx_is_playable(s) for s in project.sfx_list
            ):
                duck = BGM_DUCK_GAIN
            self._bgm_out.setVolume(max(0.0, min(1.0, project.bgm.volume * duck)))
            target_ms = int(max(0.0, t + project.bgm.offset) * 1000)
            if abs(self._bgm_player.position() - target_ms) > 450:
                self._bgm_player.setPosition(target_ms)
            if self._bgm_player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self._bgm_player.play()
        elif self._bgm_player:
            self._bgm_player.pause()
        effect = self._current_sfx
        if effect and (not a2_on or muted or not effect.start <= t < effect.start + effect.duration):
            self._sfx_player.stop()
            self._current_sfx = None
        if a2_on and not muted:
            for sfx in project.sfx_list:
                if sfx.start <= t < sfx.start + min(0.16, sfx.duration) and sfx.id not in self._triggered_sfx and _sfx_is_playable(sfx):
                    self._triggered_sfx.add(sfx.id)
                    self._sfx_player.stop()
                    self._sfx_player.setSource(QUrl.fromLocalFile(sfx.file_path))
                    self._sfx_out.setVolume(max(0.0, min(1.0, sfx.volume)))
                    self._sfx_player.play()
                    self._current_sfx = sfx


# =============================================================================
# Video Frame Engine (Filmstrip Cache + Compositor)
# =============================================================================

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def safe_imread(path: str, flags: int = cv2.IMREAD_COLOR) -> Optional[np.ndarray]:
    """Windows Japanese-path-safe image loader using np.fromfile + cv2.imdecode."""
    try:
        data = np.fromfile(path, dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, flags)
    except Exception:
        return cv2.imread(path, flags)


def safe_open_video(path: str) -> cv2.VideoCapture:
    """Prefer relative path inside APP_DIR on Windows to avoid non-ASCII parent path issues."""
    try:
        rel = os.path.relpath(path, str(APP_DIR))
        if not rel.startswith("..") and os.path.exists(rel):
            cap = cv2.VideoCapture(rel)
            if cap.isOpened():
                return cap
    except Exception:
        pass
    return cv2.VideoCapture(path)


class VideoFrameCache:
    """High-speed bounded LRU video frame & filmstrip cache with sequential-read fast path."""
    MAX_CACHED_FRAMES = 90
    MAX_CACHED_FRAME_BYTES = 128 * 1024 * 1024
    MAX_CACHED_STRIPS = 128

    def __init__(self) -> None:
        self._caps: Dict[str, Tuple[cv2.VideoCapture, float, int]] = {}
        self._frames: "OrderedDict[Tuple[str, int], np.ndarray]" = OrderedDict()
        self._frame_bytes = 0
        self._images: Dict[str, np.ndarray] = {}
        self._strips: "OrderedDict[tuple, List[QPixmap]]" = OrderedDict()

    def get_frame(self, path: str, sec: float) -> Optional[np.ndarray]:
        if not path or not os.path.exists(path):
            return None
        if Path(path).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
            key = f"bgr::{path}"
            if key not in self._images:
                img = safe_imread(path, cv2.IMREAD_COLOR)
                if img is not None:
                    self._images[key] = img
            return self._images.get(key)

        source = self._caps.get(path)
        if source is None:
            cap = safe_open_video(path)
            if not cap.isOpened():
                cap.release()
                return None
            fps = cap.get(cv2.CAP_PROP_FPS)
            fps = fps if math.isfinite(fps) and fps > 0 else 30.0
            frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            source = (cap, fps, int(frame_count) if math.isfinite(frame_count) else 0)
            self._caps[path] = source
        cap, fps, frame_count = source
        frame_index = math.floor(max(0.0, sec) * fps + 1e-9)
        if frame_count > 0:
            frame_index = min(frame_index, frame_count - 1)
        fkey = (path, frame_index)
        cached = self._frames.get(fkey)
        if cached is not None:
            self._frames.move_to_end(fkey)
            return cached
        # Read sequentially only when the decoder is already at the requested frame.
        if cap.get(cv2.CAP_PROP_POS_FRAMES) != frame_index:
            if not cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index):
                return None
        ok, frame = cap.read()
        if not ok or frame is None:
            return None
        if frame.nbytes <= self.MAX_CACHED_FRAME_BYTES:
            self._frames[fkey] = frame
            self._frame_bytes += frame.nbytes
            while len(self._frames) > self.MAX_CACHED_FRAMES or self._frame_bytes > self.MAX_CACHED_FRAME_BYTES:
                _, evicted = self._frames.popitem(last=False)
                self._frame_bytes -= evicted.nbytes
        return frame

    def get_image_rgba(self, path: str) -> Optional[np.ndarray]:
        if not path or not os.path.exists(path):
            return None
        if path not in self._images:
            img = safe_imread(path, cv2.IMREAD_UNCHANGED)
            if img is None:
                return None
            if img.ndim == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
            elif img.shape[2] == 3:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
            self._images[path] = img
        return self._images[path]

    def get_filmstrip(self, clip: VideoClip, count: int = 4) -> List[QPixmap]:
        """Final Cut Pro 風の連続フィルムストリップ用サムネイル列をキャッシュ"""
        key = (clip.id, clip.file_path, clip.clip_type, clip.trim_start, clip.trim_end,
               clip.demo_style, clip.reverse, clip.speed_ramp, clip.freeze_time, count)
        if key in self._strips:
            self._strips.move_to_end(key)
            return self._strips[key]
        out: List[QPixmap] = []
        for i in range(count):
            st = clip.source_time(clip.duration * (i + 0.5) / count)
            bgr = render_demo_frame_bgr(clip, st, 64, 36) if clip.clip_type == "demo" else None
            if bgr is None and clip.file_path:
                raw = self.get_frame(clip.file_path, st)
                if raw is not None:
                    bgr = cv2.resize(raw, (64, 36), interpolation=cv2.INTER_AREA)
            if bgr is not None:
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                out.append(QPixmap.fromImage(QImage(rgb.data, 64, 36, 64 * 3, QImage.Format.Format_RGB888).copy()))
        self._strips[key] = out
        if len(self._strips) > self.MAX_CACHED_STRIPS:
            self._strips.popitem(last=False)
        return out

    def close_all(self) -> None:
        for cap, _, _ in self._caps.values():
            try:
                cap.release()
            except Exception:
                pass
        self._caps.clear()
        self._frames.clear()
        self._frame_bytes = 0
        self._images.clear()
        self._strips.clear()


def probe_media_duration(path: str) -> float:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            res = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path], capture_output=True, text=True, timeout=8, creationflags=_WIN_NO_WINDOW)
            if float(res.stdout.strip()) > 0:
                return float(res.stdout.strip())
        except Exception:
            pass
    cap = safe_open_video(path)
    if cap.isOpened():
        fps, frames = cap.get(cv2.CAP_PROP_FPS) or 30.0, cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
        cap.release()
        if fps > 0 and frames > 0:
            return frames / fps
    return 4.0


def has_audio_stream(path: str) -> bool:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not os.path.exists(path):
        return False
    try:
        res = subprocess.run([ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", path], capture_output=True, text=True, timeout=6, creationflags=_WIN_NO_WINDOW)
        return bool(res.stdout.strip())
    except Exception:
        return False


def render_demo_frame_bgr(clip: VideoClip, source_t: float, w: int, h: int) -> np.ndarray:
    _, _, c1, c2, c3, label = next((s for s in DEMO_STYLES if s[0] == clip.demo_style), DEMO_STYLES[0])
    mix = np.clip(0.55 * np.linspace(0, 1, h, dtype=np.float32)[:, None] + 0.45 * np.linspace(0, 1, w, dtype=np.float32)[None, :], 0, 1)
    frame = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        frame[:, :, ch] = np.where(mix < 0.5, c1[ch] * (1 - mix * 2) + c2[ch] * (mix * 2), c2[ch] * (1 - (mix - 0.5) * 2) + c3[ch] * ((mix - 0.5) * 2))
    img = np.clip(frame, 0, 255).astype(np.uint8)
    if w >= 240:
        cv2.putText(img, label, (w // 2 - 80, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.95, (255, 255, 255), 2, cv2.LINE_AA)
    return img


def apply_chroma_key_rgba(rgba: np.ndarray, tol: int) -> np.ndarray:
    out = rgba.copy()
    r, g, b = out[:, :, 0].astype(np.int16), out[:, :, 1].astype(np.int16), out[:, :, 2].astype(np.int16)
    out[(g > 70) & ((g - np.maximum(r, b)) > max(15, 95 - tol)), 3] = 0
    return out


def apply_fx_overlay(img: np.ndarray, fx: str, t: float) -> np.ndarray:
    if fx == "none":
        return img
    h, w = img.shape[:2]
    if fx == "grain":
        return np.clip(img.astype(np.int16) + np.random.default_rng(int(t * 30) % 10000).integers(-18, 19, (h, w, 1), dtype=np.int16), 0, 255).astype(np.uint8)
    if fx == "vhs":
        out = img.copy()
        out[:, 3:, 2], out[:, :-3, 0] = img[:, :-3, 2], img[:, 3:, 0]
        out[::3, :, :] = (out[::3, :, :].astype(np.float32) * 0.72).astype(np.uint8)
        return out
    if fx == "glow":
        return cv2.addWeighted(img, 0.78, cv2.GaussianBlur(img, (0, 0), 9.0), 0.34, 0)
    if fx == "spotlight":
        yy, xx = np.ogrid[:h, :w]
        r2 = ((xx - w * 0.5) / max(1.0, w * 0.55)) ** 2 + ((yy - h * 0.45) / max(1.0, h * 0.55)) ** 2
        warm = img.astype(np.float32) * np.clip(1.18 - r2 * 0.55, 0.32, 1.18).astype(np.float32)[:, :, None]
        warm[:, :, 2] = np.clip(warm[:, :, 2] * 1.06, 0, 255)
        return np.clip(warm, 0, 255).astype(np.uint8)
    return img



_CUBE_LUT_CACHE: Dict[str, Tuple[int, np.ndarray]] = {}
_TONE_CURVE_CACHE: Dict[Tuple[float, float, float], np.ndarray] = {}
_VIGNETTE_CACHE: Dict[Tuple[int, int, int], np.ndarray] = {}


def load_cube_lut(path: str) -> Optional[Tuple[int, np.ndarray]]:
    """Pure-NumPy .cube 3D LUT parser (supports standard 17x17x17, 33x33x33, 65x65x65 LUTs)."""
    if not path or not os.path.exists(path):
        return None
    if path in _CUBE_LUT_CACHE:
        return _CUBE_LUT_CACHE[path]
    size = 0
    vals: List[List[float]] = []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                if s.upper().startswith("LUT_3D_SIZE"):
                    size = int(s.split()[-1])
                elif s[0].isdigit() or s[0] in ("-", "."):
                    parts = s.split()
                    if len(parts) >= 3:
                        vals.append([float(parts[0]), float(parts[1]), float(parts[2])])
        if size >= 2 and len(vals) == size * size * size:
            # .cube order: R changes fastest, then G, then B -> reshape (B, G, R, 3)
            arr = np.clip(np.array(vals, dtype=np.float32).reshape((size, size, size, 3)), 0.0, 1.0)
            _CUBE_LUT_CACHE[path] = (size, arr)
            return size, arr
    except Exception:
        return None
    return None


def apply_cube_lut_bgr(img_bgr: np.ndarray, lut_path: str, intensity: float = 1.0) -> np.ndarray:
    loaded = load_cube_lut(lut_path)
    if loaded is None or intensity <= 0.01:
        return img_bgr
    size, lut = loaded
    scale = (size - 1) / 255.0
    r_idx = np.clip(np.rint(img_bgr[:, :, 2] * scale).astype(np.int32), 0, size - 1)
    g_idx = np.clip(np.rint(img_bgr[:, :, 1] * scale).astype(np.int32), 0, size - 1)
    b_idx = np.clip(np.rint(img_bgr[:, :, 0] * scale).astype(np.int32), 0, size - 1)
    mapped_rgb = (lut[b_idx, g_idx, r_idx] * 255.0).astype(np.uint8)
    mapped_bgr = mapped_rgb[:, :, ::-1]
    if intensity >= 0.99:
        return mapped_bgr
    return cv2.addWeighted(mapped_bgr, float(intensity), img_bgr, float(1.0 - intensity), 0)


def get_clip_bgr_at_local(clip: VideoClip, local_t: float, w: int, h: int, cache: VideoFrameCache, bypass_grade: bool = False) -> np.ndarray:
    source_t = clip.source_time(local_t)
    got = None if clip.clip_type == "demo" else cache.get_frame(clip.file_path, source_t)
    img = render_demo_frame_bgr(clip, source_t, w, h) if clip.clip_type == "demo" else (got if got is not None else np.zeros((h, w, 3), dtype=np.uint8))

    if clip.rotation == 90:
        img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    elif clip.rotation == 180:
        img = cv2.rotate(img, cv2.ROTATE_180)
    elif clip.rotation == 270:
        img = cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if clip.flip_h:
        img = cv2.flip(img, 1)

    prog = max(0.0, min(1.0, local_t / max(0.1, clip.duration)))
    ds, dpx, dpy = clip.scale, clip.pan_x, clip.pan_y
    if clip.motion == "zoom_in":
        ds *= (1.0 + 0.18 * prog)
    elif clip.motion == "zoom_out":
        ds *= (1.18 - 0.18 * prog)
    elif clip.motion == "pan_right":
        ds, dpx = max(ds, 1.16), dpx - 6.0 + 12.0 * prog
    elif clip.motion == "pan_left":
        ds, dpx = max(ds, 1.16), dpx + 6.0 - 12.0 * prog
    elif clip.motion == "shake":
        ds, dpx, dpy = max(ds, 1.08), dpx + math.sin(local_t * 22.0) * 1.4, dpy + math.cos(local_t * 17.0) * 1.2

    cl, cr, ct, cb = getattr(clip, "crop_l", 0), getattr(clip, "crop_r", 0), getattr(clip, "crop_t", 0), getattr(clip, "crop_b", 0)
    if cl > 0 or cr > 0 or ct > 0 or cb > 0:
        oh, ow = img.shape[:2]
        x0 = min(ow - 8, int(ow * cl / 100.0))
        x1 = max(x0 + 8, ow - int(ow * cr / 100.0))
        y0 = min(oh - 8, int(oh * ct / 100.0))
        y1 = max(y0 + 8, oh - int(oh * cb / 100.0))
        img = img[y0:y1, x0:x1]
    ih, iw = img.shape[:2]
    bs = min(w / max(1, iw), h / max(1, ih)) * max(1.0, ds)
    nw, nh = max(1, int(iw * bs)), max(1, int(ih * bs))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if bs < 1 else cv2.INTER_LINEAR)
    canvas = np.zeros((h, w, 3), dtype=np.uint8)
    cx, cy = (w - nw) // 2 + int(w * dpx / 100.0), (h - nh) // 2 + int(h * dpy / 100.0)
    sx0, sy0, dx0, dy0 = max(0, -cx), max(0, -cy), max(0, cx), max(0, cy)
    cw, ch = min(nw - sx0, w - dx0), min(nh - sy0, h - dy0)
    if cw > 0 and ch > 0:
        canvas[dy0:dy0 + ch, dx0:dx0 + cw] = resized[sy0:sy0 + ch, sx0:sx0 + cw]
    img = canvas
    if bypass_grade:
        return img

    f = clip.filters
    if abs(f.curve_shadows) > 0.3 or abs(f.curve_midtones) > 0.3 or abs(f.curve_highlights) > 0.3:
        tkey = (round(f.curve_shadows, 1), round(f.curve_midtones, 1), round(f.curve_highlights, 1))
        lut = _TONE_CURVE_CACHE.get(tkey)
        if lut is None:
            xs = np.array([0.0, 0.25, 0.5, 0.75, 1.0], dtype=np.float32)
            ys = np.array([0.0, max(0.0, min(1.0, 0.25 + tkey[0] / 110.0)), max(0.0, min(1.0, 0.50 + tkey[1] / 110.0)), max(0.0, min(1.0, 0.75 + tkey[2] / 110.0)), 1.0], dtype=np.float32)
            coeffs = np.polyfit(xs, ys, 4)
            lut = np.clip(np.polyval(coeffs, np.linspace(0.0, 1.0, 256, dtype=np.float32)) * 255.0, 0, 255).astype(np.uint8)
            if len(_TONE_CURVE_CACHE) > 64:
                _TONE_CURVE_CACHE.clear()
            _TONE_CURVE_CACHE[tkey] = lut
        img = cv2.LUT(img, lut)
    if f.brightness != 0 or abs(f.contrast - 1.0) > 0.01:
        img = cv2.addWeighted(img, float(f.contrast), img, 0.0, float(f.brightness))
    if abs(f.split_tone) > 0.5:
        flt = img.astype(np.float32)
        luma = (0.114 * flt[:, :, 0] + 0.587 * flt[:, :, 1] + 0.299 * flt[:, :, 2]) / 255.0
        amt = f.split_tone / 100.0
        sh_w = np.clip(1.0 - luma * 1.6, 0.0, 1.0) * amt * 36.0
        hi_w = np.clip((luma - 0.38) * 1.6, 0.0, 1.0) * amt * 34.0
        flt[:, :, 0] = np.clip(flt[:, :, 0] + sh_w * 0.95 - hi_w * 0.65, 0, 255)
        flt[:, :, 1] = np.clip(flt[:, :, 1] + sh_w * 0.25 + hi_w * 0.25, 0, 255)
        flt[:, :, 2] = np.clip(flt[:, :, 2] - sh_w * 0.55 + hi_w * 0.95, 0, 255)
        img = flt.astype(np.uint8)
    if abs(f.temperature) > 0.5 or abs(f.tint) > 0.5:
        flt = img.astype(np.float32)
        flt[:, :, 2] = np.clip(flt[:, :, 2] + f.temperature * 0.9 + f.tint * 0.3, 0, 255)
        flt[:, :, 0] = np.clip(flt[:, :, 0] - f.temperature * 0.9 + f.tint * 0.3, 0, 255)
        flt[:, :, 1] = np.clip(flt[:, :, 1] - f.tint * 0.6, 0, 255)
        img = flt.astype(np.uint8)
    if abs(f.saturation - 1.0) > 0.01:
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * float(f.saturation), 0, 255)
        img = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    if f.sharpness > 1.0:
        amt = f.sharpness / 55.0
        img = cv2.addWeighted(img, 1.0 + amt, cv2.GaussianBlur(img, (0, 0), 2.0), -amt, 0)
    if f.grayscale > 0.5:
        a = min(1.0, f.grayscale / 100.0)
        img = cv2.addWeighted(cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR), a, img, 1.0 - a, 0)
    if f.sepia > 0.5:
        sepia = np.clip(cv2.transform(img, np.array([[0.131, 0.534, 0.272], [0.168, 0.686, 0.349], [0.189, 0.769, 0.393]], dtype=np.float32)), 0, 255).astype(np.uint8)
        a = min(1.0, f.sepia / 100.0)
        img = cv2.addWeighted(sepia, a, img, 1.0 - a, 0)
    if f.blur >= 1:
        k = int(f.blur) * 2 + 1
        img = cv2.GaussianBlur(img, (k, k), 0)
    if f.vignette > 1.0:
        vkey = (w, h, int(round(f.vignette)))
        mask = _VIGNETTE_CACHE.get(vkey)
        if mask is None:
            yy, xx = np.ogrid[:h, :w]
            mask = np.clip(1.0 - (((xx - w / 2.0) / max(1.0, w / 2.0)) ** 2 + ((yy - h / 2.0) / max(1.0, h / 2.0)) ** 2) * (vkey[2] / 100.0) * 0.85, 0.12, 1.0).astype(np.float32)[:, :, None]
            if len(_VIGNETTE_CACHE) > 24:
                _VIGNETTE_CACHE.clear()
            _VIGNETTE_CACHE[vkey] = mask
        img = (img.astype(np.float32) * mask).astype(np.uint8)
    if getattr(f, "chromatic", 0.0) > 0.5:
        shift = max(1, int(round(f.chromatic * (w / 1280.0) * 0.18)))
        out_ca = img.copy()
        out_ca[:, shift:, 2] = img[:, :-shift, 2]   # Red shift right
        out_ca[:, :-shift, 0] = img[:, shift:, 0]   # Blue shift left
        img = out_ca
    if getattr(f, "halation", 0.0) > 0.5:
        amt = min(1.0, f.halation / 100.0)
        bright_mask = np.clip((img[:, :, 2].astype(np.float32) - 185.0) / 70.0, 0.0, 1.0)
        glow = cv2.GaussianBlur(bright_mask, (0, 0), max(3.0, w * 0.008))
        flt = img.astype(np.float32)
        flt[:, :, 2] = np.clip(flt[:, :, 2] + glow * 135.0 * amt, 0, 255)
        flt[:, :, 1] = np.clip(flt[:, :, 1] + glow * 42.0 * amt, 0, 255)
        img = flt.astype(np.uint8)
    if getattr(f, "lut_path", ""):
        img = apply_cube_lut_bgr(img, f.lut_path, getattr(f, "lut_intensity", 1.0))
    if getattr(clip, "mosaic_enabled", False):
        mw = max(12, int(w * getattr(clip, "mosaic_w", 24) / 100.0))
        mh = max(12, int(h * getattr(clip, "mosaic_h", 24) / 100.0))
        mx0 = max(0, min(w - 1, int(w * getattr(clip, "mosaic_x", 50) / 100.0) - mw // 2))
        my0 = max(0, min(h - 1, int(h * getattr(clip, "mosaic_y", 50) / 100.0) - mh // 2))
        mx1, my1 = min(w, mx0 + mw), min(h, my0 + mh)
        if mx1 > mx0 + 4 and my1 > my0 + 4:
            roi = img[my0:my1, mx0:mx1]
            if getattr(clip, "mosaic_mode", "pixel") == "pixel":
                sm = cv2.resize(roi, (max(4, (mx1 - mx0) // 14), max(4, (my1 - my0) // 14)), interpolation=cv2.INTER_LINEAR)
                img[my0:my1, mx0:mx1] = cv2.resize(sm, (mx1 - mx0, my1 - my0), interpolation=cv2.INTER_NEAREST)
            else:
                img[my0:my1, mx0:mx1] = cv2.GaussianBlur(roi, (31, 31), 0)
    return apply_fx_overlay(img, clip.fx_overlay, local_t)


def blend_transition(prev_bgr: np.ndarray, curr_bgr: np.ndarray, kind: str, progress: float) -> np.ndarray:
    p, (h, w) = max(0.0, min(1.0, progress)), curr_bgr.shape[:2]
    if kind == "dissolve":
        return cv2.addWeighted(prev_bgr, 1.0 - p, curr_bgr, p, 0)
    if kind == "fade_black":
        return (prev_bgr.astype(np.float32) * (1.0 - p * 2.0)).astype(np.uint8) if p < 0.5 else (curr_bgr.astype(np.float32) * ((p - 0.5) * 2.0)).astype(np.uint8)
    if kind == "wipe_left":
        out, sx = prev_bgr.copy(), int(w * (1.0 - p))
        if sx < w:
            out[:, sx:] = curr_bgr[:, sx:]
        return out
    if kind == "flash_white":
        base = prev_bgr if p < 0.5 else curr_bgr
        flash = 1.0 - abs(p - 0.5) * 2.0
        return np.clip(base.astype(np.float32) + flash * 245.0, 0, 255).astype(np.uint8)
    if kind == "slide_left":
        shift = int(w * p)
        out = np.zeros_like(curr_bgr)
        if w - shift > 0:
            out[:, : w - shift] = prev_bgr[:, shift:]
        if shift > 0:
            out[:, w - shift :] = curr_bgr[:, :shift]
        return out
    if kind == "glitch_cut":
        out = prev_bgr.copy() if p < 0.5 else curr_bgr.copy()
        bands = 8
        bh = max(1, h // bands)
        sh = int(w * 0.08 * (1.0 - abs(p - 0.5) * 2.0))
        for b in range(bands):
            y0, y1 = b * bh, min(h, (b + 1) * bh)
            if b % 2 == 0 and sh > 1:
                out[y0:y1] = np.roll(out[y0:y1], sh if (b % 4 == 0) else -sh, axis=1)
        return cv2.addWeighted(out, 0.85, curr_bgr if p >= 0.5 else prev_bgr, 0.15, 0)
    if kind == "zoom_in":
        sc = 1.0 + (1.0 - p) * 0.28
        nw, nh = int(w * sc), int(h * sc)
        z = cv2.resize(curr_bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x0, y0 = (nw - w) // 2, (nh - h) // 2
        return cv2.addWeighted(prev_bgr, 1.0 - p, z[y0:y0 + h, x0:x0 + w], p, 0)
    return curr_bgr


def eval_overlay_keyframes(ov: OverlayItem, local_t: float) -> Tuple[float, float, float, float]:
    """Cubic ease-in-out keyframe interpolation for OverlayItem (pos_x, pos_y, scale, opacity)."""
    if not ov.keyframes:
        return float(ov.pos_x), float(ov.pos_y), float(ov.scale), float(ov.opacity)
    kfs = sorted(ov.keyframes, key=lambda k: k["t"])
    if local_t <= kfs[0]["t"]:
        k = kfs[0]
        return k["pos_x"], k["pos_y"], k["scale"], k["opacity"]
    if local_t >= kfs[-1]["t"]:
        k = kfs[-1]
        return k["pos_x"], k["pos_y"], k["scale"], k["opacity"]
    for i in range(len(kfs) - 1):
        a, b = kfs[i], kfs[i + 1]
        if a["t"] <= local_t <= b["t"]:
            u = (local_t - a["t"]) / max(1e-5, b["t"] - a["t"])
            e = u * u * (3.0 - 2.0 * u)
            return (
                a["pos_x"] + (b["pos_x"] - a["pos_x"]) * e,
                a["pos_y"] + (b["pos_y"] - a["pos_y"]) * e,
                a["scale"] + (b["scale"] - a["scale"]) * e,
                a["opacity"] + (b["opacity"] - a["opacity"]) * e,
            )
    return float(ov.pos_x), float(ov.pos_y), float(ov.scale), float(ov.opacity)


def composite_frame_qimage(project: ProjectState, t: float, cache: VideoFrameCache, preview_scale: float = 1.0, show_safe_area: bool = False, highlight_text_id: Optional[str] = None, bypass_grade: bool = False) -> Tuple[QImage, np.ndarray]:
    full_w, full_h = project.resolution
    w, h = max(320, int(full_w * preview_scale)), max(180, int(full_h * preview_scale))
    v1_on = project.track_enabled.get("V1", True)
    active = project.find_clip_at(t) if v1_on else None
    if active:
        idx, clip, start, end = active
        local_t, dur = max(0.0, t - start), max(0.1, end - start)
        bgr = get_clip_bgr_at_local(clip, local_t, w, h, cache, bypass_grade=bypass_grade)
        if idx > 0 and clip.transition_in != "none" and clip.transition_dur > 0.05 and local_t < clip.transition_dur:
            prev_c = project.clips[idx - 1]
            bgr = blend_transition(get_clip_bgr_at_local(prev_c, max(0.0, prev_c.duration - 0.05), w, h, cache, bypass_grade=bypass_grade), bgr, clip.transition_in, local_t / clip.transition_dur)
        fa = 0.0
        if clip.fade_in > 0 and local_t < clip.fade_in and (idx == 0 or clip.transition_in == "none"):
            fa = max(fa, 1.0 - local_t / clip.fade_in)
        if clip.fade_out > 0 and local_t > dur - clip.fade_out:
            fa = max(fa, 1.0 - max(0.0, dur - local_t) / clip.fade_out)
        if fa > 0.005:
            bgr = (bgr.astype(np.float32) * (1.0 - min(1.0, fa))).astype(np.uint8)
    else:
        bgr = np.zeros((h, w, 3), dtype=np.uint8)

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    rgb = np.ascontiguousarray(rgb)
    qimg = QImage(rgb.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()
    painter = QPainter(qimg)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    if not active and not project.clips:
        painter.setPen(QColor("#8E8E93"))
        f_e = QFont("Sans Serif", max(14, int(19 * preview_scale)))
        f_e.setBold(True)
        painter.setFont(f_e)
        painter.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "左の素材ライブラリから動画またはフリー素材を追加してください")

    if project.track_enabled.get("V2", True):
        for ov in project.overlays:
            if ov.start <= t <= ov.start + ov.duration:
                rgba = None
                if ov.media_type == "image":
                    bgra = cache.get_image_rgba(ov.file_path)
                    if bgra is not None:
                        rgba = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA)
                else:
                    ob = cache.get_frame(ov.file_path, max(0.0, t - ov.start))
                    if ob is not None:
                        rgba = cv2.cvtColor(ob, cv2.COLOR_BGR2RGBA)
                if rgba is not None:
                    if ov.chroma_key:
                        rgba = apply_chroma_key_rgba(rgba, ov.chroma_tol)
                    oq = QImage(rgba.data, rgba.shape[1], rgba.shape[0], rgba.shape[1] * 4, QImage.Format.Format_RGBA8888).copy()
                    slay = getattr(project, "split_layout", "single")
                    if slay == "side_by_side":
                        rect = QRectF(w / 2.0, 0, w / 2.0, h)
                        painter.save()
                        painter.drawImage(rect, oq)
                        painter.setPen(QPen(QColor("#141416"), max(2, int(3 * preview_scale))))
                        painter.drawLine(int(w / 2.0), 0, int(w / 2.0), h)
                        painter.restore()
                    elif slay == "top_bottom":
                        rect = QRectF(0, h / 2.0, w, h / 2.0)
                        painter.save()
                        painter.drawImage(rect, oq)
                        painter.setPen(QPen(QColor("#141416"), max(2, int(3 * preview_scale))))
                        painter.drawLine(0, int(h / 2.0), w, int(h / 2.0))
                        painter.restore()
                    else:
                        ov_px, ov_py, ov_sc, ov_op = eval_overlay_keyframes(ov, max(0.0, t - ov.start))
                        tw = max(24, int(w * ov_sc / 100.0))
                        th = max(24, int(tw * (oq.height() / max(1, oq.width()))))
                        rect = QRectF(int(w * ov_px / 100.0) - tw / 2.0, int(h * ov_py / 100.0) - th / 2.0, tw, th)
                        painter.save()
                        painter.setOpacity(max(0.0, min(1.0, ov_op)))
                        bm = getattr(ov, "blend_mode", "normal")
                        cm_map = {
                            "screen": QPainter.CompositionMode.CompositionMode_Screen,
                            "plus": QPainter.CompositionMode.CompositionMode_Plus,
                            "multiply": QPainter.CompositionMode.CompositionMode_Multiply,
                            "overlay": QPainter.CompositionMode.CompositionMode_Overlay,
                        }
                        if bm in cm_map:
                            painter.setCompositionMode(cm_map[bm])
                        rot = getattr(ov, "rotation", 0)
                        if rot != 0:
                            painter.translate(rect.center())
                            painter.rotate(float(rot))
                            draw_rect = QRectF(-rect.width() / 2.0, -rect.height() / 2.0, rect.width(), rect.height())
                        else:
                            draw_rect = rect
                        if getattr(ov, "drop_shadow", True) and ov.scale < 96 and not ov.chroma_key and bm == "normal":
                            rad = ov.border_radius * preview_scale
                            for sp, al in ((10, 32), (6, 52), (3, 75)):
                                sr = draw_rect.adjusted(-sp * 0.4 * preview_scale, sp * 0.55 * preview_scale, sp * 0.4 * preview_scale, sp * 0.95 * preview_scale)
                                painter.setPen(Qt.PenStyle.NoPen)
                                painter.setBrush(QBrush(QColor(0, 0, 0, al)))
                                painter.drawRoundedRect(sr, rad + 2, rad + 2)
                        if ov.border_radius > 0 and ov.scale < 98:
                            cp = QPainterPath()
                            cp.addRoundedRect(draw_rect, ov.border_radius * preview_scale, ov.border_radius * preview_scale)
                            painter.setClipPath(cp)
                        painter.drawImage(draw_rect, oq)
                        bw_px = getattr(ov, "border_width", 0)
                        if bw_px > 0 and ov.scale < 98:
                            painter.setClipping(False)
                            painter.setBrush(Qt.BrushStyle.NoBrush)
                            painter.setPen(QPen(QBrush(QColor("#FFFFFF")), max(1.0, bw_px * preview_scale)))
                            painter.drawRoundedRect(draw_rect, ov.border_radius * preview_scale, ov.border_radius * preview_scale)
                        painter.restore()

    if project.track_enabled.get("T1", True):
        for txt in project.texts:
            if txt.start <= t <= txt.start + txt.duration and txt.text.strip():
                el, rem, ad = t - txt.start, (txt.start + txt.duration) - t, min(0.45, txt.duration * 0.35)
                alpha, y_off, sf, disp = 1.0, 0.0, 1.0, txt.text
                if txt.anim == "fade" and ad > 0:
                    alpha = el / ad if el < ad else (rem / ad if rem < ad else 1.0)
                elif txt.anim == "slide_up" and ad > 0 and el < ad:
                    ease = 1.0 - (1.0 - el / ad) ** 3
                    alpha, y_off = ease, (1.0 - ease) * 34 * preview_scale
                elif txt.anim == "pop" and ad > 0 and el < ad:
                    p = el / ad
                    sf, alpha = 0.6 + 0.48 * math.sin(p * math.pi * 0.65), min(1.0, p * 2.0)
                elif txt.anim == "typewriter":
                    disp = txt.text[: max(1, int(math.ceil(len(txt.text) * min(1.0, el / max(0.3, min(txt.duration * 0.75, len(txt.text) * 0.08))))))]

                lines = disp.split("\n")
                fpx = max(14, int(txt.font_size * preview_scale * sf))
                font = QFont()
                font.setPixelSize(fpx)
                font.setBold(txt.bold)
                painter.setFont(font)
                fm = QFontMetrics(font)
                lh, mw = int(fm.height() * 1.18), max((fm.horizontalAdvance(ln) for ln in lines), default=40)
                th, px, py = lh * len(lines), int(fpx * 0.45), int(fpx * 0.25)
                cx, cy = int(w * txt.pos_x / 100.0), int(h * txt.pos_y / 100.0 + y_off)
                bg_rect = QRectF(cx - mw / 2.0 - px, cy - th / 2.0 - py, mw + px * 2, th + py * 2)

                painter.save()
                painter.setOpacity(max(0.0, min(1.0, alpha)))
                tstyle = getattr(txt, "title_style", "classic")
                if tstyle == "lower_third":
                    lt_rect = bg_rect.adjusted(-14 * preview_scale, -4 * preview_scale, 14 * preview_scale, 4 * preview_scale)
                    painter.setPen(QPen(QColor(255, 255, 255, 40), max(1, int(1 * preview_scale))))
                    painter.setBrush(QBrush(QColor(18, 18, 22, 215)))
                    painter.drawRoundedRect(lt_rect, 8 * preview_scale, 8 * preview_scale)
                    bar_w = max(4.0, 6.0 * preview_scale)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(QColor("#0A84FF")))
                    painter.drawRoundedRect(QRectF(lt_rect.left(), lt_rect.top() + 3, bar_w, lt_rect.height() - 6), 3, 3)
                elif tstyle == "cinematic":
                    line_y1, line_y2 = bg_rect.top() - 4 * preview_scale, bg_rect.bottom() + 4 * preview_scale
                    painter.setPen(QPen(QColor(255, 255, 255, 175), max(1, int(1.5 * preview_scale))))
                    painter.drawLine(QPointF(bg_rect.left() - 18 * preview_scale, line_y1), QPointF(bg_rect.right() + 18 * preview_scale, line_y1))
                    painter.drawLine(QPointF(bg_rect.left() - 18 * preview_scale, line_y2), QPointF(bg_rect.right() + 18 * preview_scale, line_y2))
                elif tstyle == "neon_badge":
                    nr = bg_rect.adjusted(-8 * preview_scale, -3 * preview_scale, 8 * preview_scale, 3 * preview_scale)
                    painter.setBrush(QBrush(QColor(12, 10, 26, 200)))
                    painter.setPen(QPen(QColor(191, 90, 242, 150), max(2, int(4.5 * preview_scale))))
                    painter.drawRoundedRect(nr, 12 * preview_scale, 12 * preview_scale)
                    painter.setPen(QPen(QColor("#64D2FF"), max(1, int(1.8 * preview_scale))))
                    painter.drawRoundedRect(nr, 12 * preview_scale, 12 * preview_scale)
                elif tstyle == "apple_glass":
                    gr = bg_rect.adjusted(-12 * preview_scale, -4 * preview_scale, 12 * preview_scale, 4 * preview_scale)
                    grad = QLinearGradient(gr.topLeft(), gr.bottomLeft())
                    grad.setColorAt(0.0, QColor(48, 48, 54, 215))
                    grad.setColorAt(1.0, QColor(24, 24, 28, 225))
                    painter.setBrush(QBrush(grad))
                    painter.setPen(QPen(QColor(255, 255, 255, 72), max(1, int(1.4 * preview_scale))))
                    painter.drawRoundedRect(gr, 16 * preview_scale, 16 * preview_scale)
                elif txt.bg_opacity > 0.01:
                    bc = QColor(txt.bg_color)
                    bc.setAlphaF(min(1.0, max(0.0, txt.bg_opacity)))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(bc))
                    painter.drawRoundedRect(bg_rect, 10 * preview_scale, 10 * preview_scale)
                if highlight_text_id and txt.id == highlight_text_id:
                    painter.setPen(QPen(QColor("#0A84FF"), max(1, int(2 * preview_scale)), Qt.PenStyle.DashLine))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(bg_rect.adjusted(-4, -4, 4, 4), 10 * preview_scale, 10 * preview_scale)
                for il, ln in enumerate(lines):
                    lr = QRectF(cx - mw / 2.0 - 20, cy - th / 2.0 + il * lh, mw + 40, lh)
                    if txt.outline:
                        painter.setPen(QColor(0, 0, 0, 230))
                        off = max(1, int(fpx * 0.055))
                        for dx, dy in ((-off, 0), (off, 0), (0, -off), (0, off), (-off, -off), (off, off)):
                            painter.drawText(lr.translated(dx, dy), Qt.AlignmentFlag.AlignCenter, ln)
                    painter.setPen(QColor(txt.color))
                    painter.drawText(lr, Qt.AlignmentFlag.AlignCenter, ln)
                painter.restore()

    vis_mode = getattr(project, "visualizer_mode", "none")
    if vis_mode != "none":
        n_bars = 36
        vals = []
        bgm = project.bgm
        if bgm and bgm.file_path and os.path.exists(bgm.file_path) and bgm.file_path.lower().endswith(".wav"):
            peaks = _VIS_WAVE_CACHE.get_peaks(bgm.file_path, 240)
            dur = max(0.5, bgm.duration)
            c_idx = int((t / dur) * len(peaks)) % len(peaks)
            for bi in range(n_bars):
                offset = bi - n_bars // 2
                p_val = float(peaks[(c_idx + offset) % len(peaks)])
                shimmer = 0.72 + 0.28 * abs(math.sin(t * 7.5 + bi * 0.55))
                vals.append(max(0.08, min(1.0, p_val * shimmer)))
        else:
            for bi in range(n_bars):
                vals.append(0.18 + 0.65 * abs(math.sin(t * 5.2 + bi * 0.42) * math.cos(t * 2.1 - bi * 0.19)))

        painter.save()
        margin_x = int(w * 0.14)
        span_w = max(40, w - margin_x * 2)
        bar_w = max(3.0, (span_w / float(n_bars)) * 0.62)
        step_x = span_w / float(n_bars)
        max_h = h * 0.16
        base_y = h - (int(h * 0.145) if getattr(project, "cinema_bars", False) else int(h * 0.055))
        grad = QLinearGradient(margin_x, 0, w - margin_x, 0)
        grad.setColorAt(0.0, QColor("#0A84FF"))
        grad.setColorAt(0.5, QColor("#64D2FF"))
        grad.setColorAt(1.0, QColor("#BF5AF2"))
        if vis_mode == "bars":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(grad))
            for bi, v in enumerate(vals):
                bh = max(4.0, v * max_h)
                bx = margin_x + bi * step_x
                painter.drawRoundedRect(QRectF(bx, base_y - bh, bar_w, bh), bar_w * 0.45, bar_w * 0.45)
        elif vis_mode == "mirror":
            cy_v = base_y - max_h * 0.55
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(grad))
            for bi, v in enumerate(vals):
                bh = max(3.0, v * max_h * 0.55)
                bx = margin_x + bi * step_x
                painter.drawRoundedRect(QRectF(bx, cy_v - bh, bar_w, bh * 2.0), bar_w * 0.45, bar_w * 0.45)
        elif vis_mode == "wave":
            cy_v = base_y - max_h * 0.45
            wp = QPainterPath()
            for bi, v in enumerate(vals):
                bx = margin_x + bi * step_x
                by = cy_v + (v - 0.5) * max_h * (1.0 if bi % 2 == 0 else -1.0)
                if bi == 0:
                    wp.moveTo(bx, by)
                else:
                    wp.lineTo(bx, by)
            painter.setPen(QPen(QBrush(grad), max(2.0, 3.2 * preview_scale), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(wp)
        painter.restore()

    wm_txt = getattr(project, "watermark_text", "").strip()
    if wm_txt:
        painter.save()
        wf = QFont()
        wf.setPixelSize(max(12, int(20 * preview_scale)))
        wf.setBold(True)
        painter.setFont(wf)
        wm_y = h - (int(h * 0.15) if getattr(project, "cinema_bars", False) else int(h * 0.04))
        painter.setPen(QColor(255, 255, 255, 135))
        painter.drawText(QRectF(0, wm_y - 26 * preview_scale, w - 18 * preview_scale, 28 * preview_scale), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, wm_txt)
        painter.restore()

    if getattr(project, "cinema_bars", False):
        bar_h = int(h * 0.125)
        painter.fillRect(0, 0, w, bar_h, QColor("#000000"))
        painter.fillRect(0, h - bar_h, w, bar_h, QColor("#000000"))

    pb_style = getattr(project, "progress_bar", "none")
    if pb_style != "none":
        tot = max(0.1, project.total_duration())
        frac = max(0.0, min(1.0, t / tot))
        bh = max(4, int(h * 0.011))
        py_bar = 0 if pb_style == "top_blue" else (h - bh)
        painter.fillRect(0, py_bar, w, bh, QColor(255, 255, 255, 45))
        if pb_style == "bottom_neon":
            pg = QLinearGradient(0, 0, w, 0)
            pg.setColorAt(0.0, QColor("#0A84FF"))
            pg.setColorAt(0.5, QColor("#64D2FF"))
            pg.setColorAt(1.0, QColor("#BF5AF2"))
            painter.fillRect(0, py_bar, int(w * frac), bh, QBrush(pg))
        else:
            painter.fillRect(0, py_bar, int(w * frac), bh, QColor("#0A84FF"))

    if show_safe_area:
        # Action & Title Safe margins
        painter.setPen(QPen(QColor(255, 255, 255, 85), 1, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for pct in (0.05, 0.10):
            painter.drawRect(int(w * pct), int(h * pct), int(w * (1 - 2 * pct)), int(h * (1 - 2 * pct)))
        # Rule of Thirds (3x3) composition grid
        painter.setPen(QPen(QColor(255, 214, 10, 72), 1, Qt.PenStyle.SolidLine))
        for frac in (1.0 / 3.0, 2.0 / 3.0):
            painter.drawLine(int(w * frac), 0, int(w * frac), h)
            painter.drawLine(0, int(h * frac), w, int(h * frac))
    painter.end()
    return qimg, rgb


# =============================================================================
# Scopes, Viewer & Final Cut Pro Filmstrip + Skimmer Timeline
# =============================================================================



def detect_bgm_beats(path: str, max_duration: float, min_gap: float = 0.42) -> List[float]:
    """Pure NumPy/wave energy-flux onset detector for automatic BGM beat markers."""
    if not path or not os.path.exists(path) or not path.lower().endswith(".wav"):
        return []
    try:
        with wave.open(path, "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sw != 2 or sr <= 0:
            return []
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1)
        hop = max(1, int(sr * 0.025))  # 25ms frames
        n_frames = len(arr) // hop
        if n_frames < 8:
            return []
        frames = arr[: n_frames * hop].reshape(n_frames, hop)
        energy = np.sqrt(np.mean(frames * frames, axis=1))
        flux = np.maximum(0.0, np.diff(energy, prepend=energy[0]))
        win = 16
        kernel = np.ones(win, dtype=np.float32) / win
        local_avg = np.convolve(flux, kernel, mode="same")
        thresh = local_avg * 1.65 + float(np.std(flux)) * 0.65
        beats: List[float] = []
        last_t = -min_gap
        for i in range(1, len(flux) - 1):
            t = i * (hop / float(sr))
            if t > max_duration:
                break
            if flux[i] > thresh[i] and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]:
                if t - last_t >= min_gap:
                    beats.append(round(t, 2))
                    last_t = t
        return beats[:60]
    except Exception:
        return []


class TimelineMinimap(QWidget):
    """Compact Final Cut Pro / Premiere overview minimap bar for instant long-timeline navigation."""
    seek_requested = Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(22)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("タイムライン全体マップ — クリック／ドラッグで任意の位置へジャンプ")
        self.project: Optional[ProjectState] = None
        self.current_time = 0.0
        self.dark_mode = True
        self._dragging = False

    def bind(self, project: ProjectState, t: float, dark: bool = True) -> None:
        self.project, self.current_time, self.dark_mode = project, t, dark
        self.update()

    def _emit_from_x(self, x: float) -> None:
        if not self.project:
            return
        dur = max(0.5, self.project.total_duration())
        frac = max(0.0, min(1.0, (x - 4.0) / max(1.0, self.width() - 8.0)))
        self.seek_requested.emit(frac * dur)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._emit_from_x(event.position().x())

    def mouseMoveEvent(self, event) -> None:
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            self._emit_from_x(event.position().x())

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#141416") if self.dark_mode else QColor("#E5E5EA"))
        p.setPen(QColor("#2C2C2E") if self.dark_mode else QColor("#C7C7CC"))
        p.drawRoundedRect(0, 0, w - 1, h - 1, 5, 5)
        if not self.project:
            p.end()
            return
        dur = max(0.5, self.project.total_duration())
        inner_w = max(1.0, w - 8.0)

        # Draw mini strips for T1, V2, V1, A1
        for txt in self.project.texts:
            x1 = 4.0 + (txt.start / dur) * inner_w
            bw = max(2.0, (txt.duration / dur) * inner_w)
            p.fillRect(QRectF(x1, 3, bw, 3), QColor("#BF5AF2"))
        for ov in self.project.overlays:
            x1 = 4.0 + (ov.start / dur) * inner_w
            bw = max(2.0, (ov.duration / dur) * inner_w)
            p.fillRect(QRectF(x1, 7, bw, 3), QColor("#FF9F0A"))
        for _, s, e in self.project.clip_layout():
            x1 = 4.0 + (s / dur) * inner_w
            bw = max(2.0, ((e - s) / dur) * inner_w - 1.0)
            p.fillRect(QRectF(x1, 11, bw, 4), QColor("#0A84FF"))
        if self.project.bgm:
            bw = min(inner_w, (self.project.bgm.duration / dur) * inner_w)
            p.fillRect(QRectF(4.0, 16, bw, 3), QColor("#30D158"))

        # Markers
        p.setPen(QPen(QBrush(QColor("#FFD60A")), 1.2))
        for m in self.project.markers:
            mx = 4.0 + (m.time / dur) * inner_w
            p.drawLine(int(mx), 2, int(mx), h - 2)

        # Playhead
        px = 4.0 + (self.current_time / dur) * inner_w
        p.setPen(QPen(QColor("#FF453A"), 2))
        p.drawLine(int(px), 1, int(px), h - 1)
        p.end()


class ShortcutGuideDialog(QDialog):
    """Apple-styled 2-column Keyboard Shortcut Cheat Sheet."""
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("CutCraft Pro — ショートカット一覧")
        self.setMinimumSize(640, 440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        title = QLabel("CutCraft Pro クイックリファレンス")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        lay.addWidget(title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(7)
        items = [
            ("Space / K", "再生 / 一時停止"),
            ("J / L", "逆再生 / 早送りシャトル"),
            ("← / →", "1秒戻る / 進む"),
            (", / .", "1フレーム戻る / 進む"),
            ("A / B", "選択ツール / ブレードツール切替"),
            ("S", "再生位置でクリップ分割"),
            ("Shift + S", "ライブホバースキマー ON/OFF"),
            ("W", "Before/After ワイプ比較 ON/OFF"),
            ("I / O / Alt+X", "ループ範囲のイン点 / アウト点 / 解除"),
            ("Ctrl + L", "区間ループ再生 ON/OFF"),
            ("M / [ / ]", "マーカー追加 / 前・次のマーカー移動"),
            ("F", "フリーズフレーム挿入 (2秒)"),
            ("Ctrl + K", "Spotlight 風コマンドパレット"),
            ("Ctrl + ホイール", "タイムライン拡大縮小 / プレビュー素材拡大縮小"),
            ("Ctrl + D / Del", "選択アイテムを複製 / 削除"),
            ("Ctrl + Z / Y", "元に戻す / やり直す"),
            ("スライダーWクリック", "パラメータを初期値にリセット"),
            ("スコープクリック", "RGB / ルマ波形 / RGBパレード切替"),
        ]
        for idx, (k, desc) in enumerate(items):
            col_off = (idx // 9) * 2
            row = idx % 9
            kl = QLabel(k)
            kl.setStyleSheet(
                "background-color: #2C2C2E; color: #F5F5F7; border: 1px solid #3A3A3C;"
                "border-radius: 5px; padding: 3px 8px; font-family: Monospace; font-size: 11px; font-weight: 600;"
            )
            kl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dl = QLabel(desc)
            dl.setStyleSheet("font-size: 12px;")
            grid.addWidget(kl, row, col_off)
            grid.addWidget(dl, row, col_off + 1)
        lay.addLayout(grid)
        lay.addStretch()
        btn = QPushButton("閉じる")
        btn.setFixedWidth(100)
        btn.clicked.connect(self.accept)
        h = QHBoxLayout()
        h.addStretch()
        h.addWidget(btn)
        lay.addLayout(h)



class AudioMixerDialog(QDialog):
    """Apple-style 3-Bus Studio Audio Mixer (V1 Video / A1 BGM / A2 SFX + Auto-Ducking)."""
    def __init__(self, win: "CutCraftProWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("CutCraft Pro — オーディオミキサー")
        self.setMinimumSize(400, 340)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        hdr = QLabel("3チャンネル・オーディオミキサー")
        hdr.setStyleSheet("font-size: 15px; font-weight: 700;")
        lay.addWidget(hdr)

        cols = QHBoxLayout()
        cols.setSpacing(16)

        cur_clip = win._current_clip()
        v1_val = int(round((cur_clip.volume if cur_clip else 1.0) * 100))
        a1_val = int(round((win.project.bgm.volume if win.project.bgm else 0.45) * 100))
        a2_val = int(round((win.project.sfx_list[0].volume if win.project.sfx_list else 0.85) * 100))

        def make_strip(title: str, color: str, init_v: int, max_v: int, on_change, muted: bool, on_mute) -> QFrame:
            card = QFrame()
            card.setObjectName("InsetCard")
            vl = QVBoxLayout(card)
            vl.setContentsMargins(10, 10, 10, 10)
            vl.setSpacing(8)
            tl = QLabel(title)
            tl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tl.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 12px;")
            vl.addWidget(tl)
            val_lbl = QLabel(f"{init_v}%")
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            val_lbl.setStyleSheet("font-family: Monospace; font-size: 11.5px; color: #8E8E93;")
            vl.addWidget(val_lbl)
            sl = ResettableSlider(Qt.Orientation.Vertical, default_val=100 if max_v > 100 else 50)
            sl.setRange(0, max_v)
            sl.setValue(init_v)
            sl.setMinimumHeight(130)
            sl.valueChanged.connect(lambda v: (val_lbl.setText(f"{v}%"), on_change(v)))
            h_sl = QHBoxLayout()
            h_sl.addStretch()
            h_sl.addWidget(sl)
            h_sl.addStretch()
            vl.addLayout(h_sl)
            mb = QPushButton("ミュート")
            mb.setCheckable(True)
            mb.setChecked(muted)
            mb.toggled.connect(on_mute)
            vl.addWidget(mb)
            return card

        def set_v1(v: int) -> None:
            for c in win.project.clips:
                c.volume = v / 100.0
            win._sync_inspector()

        def mute_v1(m: bool) -> None:
            for c in win.project.clips:
                c.muted = m
            win._sync_inspector()

        def set_a1(v: int) -> None:
            if win.project.bgm:
                win.project.bgm.volume = v / 100.0
                win._sync_inspector()
                win.audio.sync_playback(win.project, win.current_time, win.is_playing, win.muted_preview)

        def mute_a1(m: bool) -> None:
            if win.project.bgm:
                win.project.bgm.muted = m
                win._sync_inspector()
                win.audio.sync_playback(win.project, win.current_time, win.is_playing, win.muted_preview)

        def set_a2(v: int) -> None:
            for s in win.project.sfx_list:
                s.volume = v / 100.0

        def mute_a2(m: bool) -> None:
            win.project.track_enabled["A2"] = not m
            win._refresh_timeline()

        cols.addWidget(make_strip("V1 動画", "#0A84FF", v1_val, 150, set_v1, bool(cur_clip and cur_clip.muted), mute_v1))
        cols.addWidget(make_strip("A1 BGM", "#30D158", a1_val, 100, set_a1, bool(win.project.bgm and win.project.bgm.muted), mute_a1))
        cols.addWidget(make_strip("A2 効果音", "#64D2FF", a2_val, 100, set_a2, not win.project.track_enabled.get("A2", True), mute_a2))
        lay.addLayout(cols)

        eq_row = QHBoxLayout()
        eq_row.addWidget(QLabel("マスター音声EQ (書き出し反映):"))
        eq_combo = QComboBox()
        eq_items = [("flat", "フラット (原音)"), ("voice_clear", "声くっきり (ボーカル強調)"), ("bass_boost", "重低音ブースト"), ("radio", "ラジオ・ローファイ風")]
        for _, elbl in eq_items:
            eq_combo.addItem(elbl)
        eq_combo.setCurrentIndex(next((i for i, (k, _) in enumerate(eq_items) if k == getattr(win.project, "audio_eq", "flat")), 0))
        eq_combo.currentIndexChanged.connect(lambda idx: (setattr(win.project, "audio_eq", eq_items[idx][0]), win._toast(f"マスターEQ: {eq_items[idx][1]}")))
        eq_row.addWidget(eq_combo, 1)
        lay.addLayout(eq_row)

        duck_sw = AppleSwitch("BGM自動ダッキング (効果音再生時にBGMを自動で下げる)", bool(win.project.bgm and win.project.bgm.auto_ducking))
        duck_sw.toggled.connect(lambda c: (setattr(win.project.bgm, "auto_ducking", c) if win.project.bgm else None, win._toast("BGM自動ダッキング ON" if c else "BGM自動ダッキング OFF")))
        lay.addWidget(duck_sw)

        b_close = QPushButton("閉じる")
        b_close.setFixedWidth(96)
        b_close.clicked.connect(self.accept)
        br = QHBoxLayout()
        br.addStretch()
        br.addWidget(b_close)
        lay.addLayout(br)



SPEED_RAMP_PRESETS = [
    ("none", "一定速度 (通常)"),
    ("ramp_up", "徐々に加速 (スロー→高速)"),
    ("ramp_down", "徐々に減速 (高速→スロー)"),
    ("hero_slow", "ヒーロー緩急 (速→スロー→速)"),
    ("pulse", "リズムパルス (緩急ループ)"),
]

CLIP_LABEL_COLORS = {
    "": ("デフォルト (ブルー)", "#2D76D6"),
    "emerald": ("エメラルド", "#30D158"),
    "amber": ("アンバー", "#FF9F0A"),
    "purple": ("パープル", "#BF5AF2"),
    "rose": ("ローズ", "#FF375F"),
    "cyan": ("シアン", "#64D2FF"),
}



TITLE_STYLES = [
    ("classic", "標準テロップ"),
    ("apple_glass", "Apple ガラスカード"),
    ("lower_third", "ニュース風ロアーサード"),
    ("cinematic", "映画シネマタイトル"),
    ("neon_badge", "ネオンサイバー枠"),
]


class AutoEditWizardDialog(QDialog):
    """One-click Smart Auto-Edit Wizard: applies cohesive grade, speed ramps, transitions, beat sync & title."""
    VIBES = [
        ("youtube", "YouTube ハイテンポ解説", "鮮やか補正 + ロアーサードOP + ビート同期 + 自動ダッキング"),
        ("cinema", "シネマティック Vlog", "映画トーン + 2.39:1黒帯 + ヒーロー緩急ランプ + シネマタイトル"),
        ("cyber", "サイバーテック PV", "ネオンカラー + ビート自動カット + 発光ネオン枠タイトル"),
        ("viral", "ショート動画 バイラル", "高コントラスト + ポップ字幕 + リズムパルス緩急 + テンポ演出"),
    ]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("CutCraft Pro — ワンクリック自動演出ウィザード")
        self.setMinimumSize(480, 360)
        self.selected_vibe = "cinema"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)

        t = QLabel("作品の雰囲気を選ぶだけで、色補正・黒帯・速度ランプ・タイトル・ビート同期を一括適用します")
        t.setWordWrap(True)
        t.setStyleSheet("font-size: 12.5px; color: #AEAEB2;")
        lay.addWidget(t)

        self._group = QButtonGroup(self)
        for idx, (key, title, desc) in enumerate(self.VIBES):
            b = QPushButton(f"{title}\n{desc}")
            b.setCheckable(True)
            b.setMinimumHeight(54)
            b.setStyleSheet("text-align: left; padding: 8px 14px; font-weight: 600;")
            if key == self.selected_vibe:
                b.setChecked(True)
            b.clicked.connect(lambda checked=False, k=key: setattr(self, "selected_vibe", k))
            self._group.addButton(b, idx)
            lay.addWidget(b)

        lay.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        bc = QPushButton("キャンセル")
        bc.clicked.connect(self.reject)
        bo = QPushButton("✨ 自動演出を適用")
        bo.setObjectName("PrimaryBtn")
        bo.clicked.connect(self.accept)
        row.addWidget(bc)
        row.addWidget(bo)
        lay.addLayout(row)


class ScriptTelopDialog(QDialog):
    """Batch-generate timed T1 subtitles from a pasted script (1 line = 1 telop)."""
    def __init__(self, total_dur: float, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("台本からテロップを一括生成")
        self.setMinimumSize(460, 380)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        lbl = QLabel("1行につき1テロップとしてタイムラインに自動配置します")
        lbl.setStyleSheet("font-size: 12.5px; font-weight: 600;")
        lay.addWidget(lbl)

        self.edit = QTextEdit()
        self.edit.setPlaceholderText("例:\nこんにちは！今日は最新レビューをお届けします\nまず最初にデザインからチェック\n使いやすさも大幅に進化しています\nチャンネル登録よろしくお願いします！")
        lay.addWidget(self.edit, 1)

        form = QFormLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.addItems([f"動画全体 ({total_dur:.1f}秒) に均等配置", "1行あたり固定秒数で順番に配置"])
        form.addRow("タイミング", self.mode_combo)
        self.sec_spin = QDoubleSpinBox()
        self.sec_spin.setRange(0.5, 15.0)
        self.sec_spin.setValue(2.5)
        self.sec_spin.setSingleStep(0.5)
        form.addRow("固定秒数", self.sec_spin)
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(list(TELOP_PRESETS.keys()))
        form.addRow("スタイル", self.preset_combo)
        lay.addLayout(form)

        row = QHBoxLayout()
        row.addStretch()
        b_cancel = QPushButton("キャンセル")
        b_cancel.clicked.connect(self.reject)
        b_ok = QPushButton("一括生成")
        b_ok.setObjectName("PrimaryBtn")
        b_ok.clicked.connect(self.accept)
        row.addWidget(b_cancel)
        row.addWidget(b_ok)
        lay.addLayout(row)


class ResettableSlider(QSlider):
    """Pro NLE slider: double-click resets cleanly to its default value."""
    def __init__(self, orientation, default_val: int = 0, parent=None) -> None:
        super().__init__(orientation, parent)
        self._default_val = default_val
        self.setToolTip("ダブルクリックで初期値にリセット")

    def mouseDoubleClickEvent(self, event) -> None:
        self.setValue(self._default_val)
        event.accept()


class ToastOverlay(QLabel):
    """macOS-style frosted glass floating HUD toast notification."""
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            "background-color: rgba(28, 28, 30, 228); color: #F5F5F7;"
            "border: 1px solid rgba(255, 255, 255, 34); border-radius: 15px;"
            "padding: 7px 18px; font-size: 12px; font-weight: 600;"
        )
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, duration_ms: int = 1650) -> None:
        self.setText(text)
        self.adjustSize()
        if self.parentWidget():
            pw = self.parentWidget().width()
            ph = self.parentWidget().height()
            self.move(max(12, (pw - self.width()) // 2), max(14, ph - self.height() - 16))
        self.raise_()
        self.show()
        self._timer.start(duration_ms)


class AudioWaveformCache:
    """Computes real normalized RMS peak envelopes for WAV/MP3 audio clips."""
    def __init__(self) -> None:
        self._cache: Dict[str, np.ndarray] = {}

    def get_peaks(self, path: str, bins: int = 140) -> np.ndarray:
        key = f"{path}|{bins}"
        if key in self._cache:
            return self._cache[key]
        peaks = self._compute(path, bins)
        self._cache[key] = peaks
        return peaks

    def _compute(self, path: str, bins: int) -> np.ndarray:
        if not path or not os.path.exists(path):
            return np.zeros(bins, dtype=np.float32)
        try:
            if path.lower().endswith(".wav"):
                with wave.open(path, "rb") as wf:
                    ch = wf.getnchannels()
                    sw = wf.getsampwidth()
                    nframes = wf.getnframes()
                    raw = wf.readframes(nframes)
                if sw == 2:
                    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                elif sw == 1:
                    arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
                else:
                    return self._fallback_wave(path, bins)
                if ch > 1:
                    arr = arr.reshape(-1, ch).mean(axis=1)
                if arr.size < bins:
                    return np.zeros(bins, dtype=np.float32)
                step = max(1, arr.size // bins)
                trimmed = arr[: step * bins].reshape(bins, step)
                rms = np.sqrt(np.mean(trimmed * trimmed, axis=1))
                mx = float(rms.max())
                return (rms / mx).astype(np.float32) if mx > 1e-6 else np.zeros(bins, dtype=np.float32)
            ff = shutil.which("ffmpeg")
            if ff:
                res = subprocess.run(
                    [ff, "-v", "error", "-i", path, "-ac", "1", "-ar", "4000", "-f", "s16le", "-"],
                    capture_output=True,
                    timeout=6,
                )
                if res.returncode == 0 and res.stdout:
                    arr = np.frombuffer(res.stdout, dtype=np.int16).astype(np.float32) / 32768.0
                    if arr.size >= bins:
                        step = max(1, arr.size // bins)
                        rms = np.sqrt(np.mean(arr[: step * bins].reshape(bins, step) ** 2, axis=1))
                        mx = float(rms.max())
                        return (rms / mx).astype(np.float32) if mx > 1e-6 else np.zeros(bins, dtype=np.float32)
        except Exception:
            pass
        return self._fallback_wave(path, bins)

    @staticmethod
    def _fallback_wave(path: str, bins: int) -> np.ndarray:
        x = np.linspace(0.0, 18.0, bins, dtype=np.float32)
        return np.clip(0.25 + 0.55 * np.abs(np.sin(x) * np.cos(x * 0.37)), 0.08, 1.0)



_VIS_WAVE_CACHE = AudioWaveformCache()

VISUALIZER_MODES = [
    ("none", "ビジュアライザー: OFF"),
    ("bars", "スペクトラムバー"),
    ("mirror", "ミラー波形バー"),
    ("wave", "ネオンサウンドウェーブ"),
]


def detect_scene_changes(clip: VideoClip, threshold: float = 0.58) -> List[float]:
    """Pure OpenCV HSV histogram scene-cut detector (like DaVinci Resolve Scene Cut Detection)."""
    if clip.clip_type != "video" or not clip.file_path or not os.path.exists(clip.file_path):
        return []
    cap = safe_open_video(clip.file_path)
    if not cap.isOpened():
        return []
    cuts: List[float] = []
    prev_hist = None
    t = clip.trim_start
    step = 0.35
    try:
        while t < clip.trim_end:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            sm = cv2.resize(frame, (160, 90))
            hsv = cv2.cvtColor(sm, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist)
            if prev_hist is not None:
                corr = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL))
                if corr < threshold:
                    cuts.append(round((t - clip.trim_start) / max(0.25, clip.speed), 2))
            prev_hist = hist
            t += step
    finally:
        cap.release()
    return cuts[:30]


class ThumbnailStudioDialog(QDialog):
    """Built-in YouTube 1280x720 Thumbnail Designer using the current graded video frame."""
    ACCENTS = {
        "Apple Blue": ("#0A84FF", "#FFFFFF"),
        "クリムゾン": ("#FF375F", "#FFFFFF"),
        "サンセット": ("#FF9F0A", "#141416"),
        "エメラルド": ("#30D158", "#141416"),
        "ネオン紫": ("#BF5AF2", "#FFFFFF"),
    }

    def __init__(self, base_qimg: QImage, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("CutCraft Pro — サムネイルスタジオ (1280×720)")
        self.setMinimumSize(760, 560)
        self._base = base_qimg.scaled(1280, 720, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        self._base = self._base.copy((self._base.width() - 1280) // 2, (self._base.height() - 720) // 2, 1280, 720)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)

        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(320)
        self.preview.setStyleSheet("background: #000000; border-radius: 10px;")
        lay.addWidget(self.preview, 1)

        form = QFormLayout()
        self.title_edit = QLineEdit("神アップデート！\\n最強オフライン動画編集")
        self.title_edit.textChanged.connect(self._render)
        form.addRow("見出し (\nで2行)", self.title_edit)

        row2 = QHBoxLayout()
        self.badge_combo = QComboBox()
        self.badge_combo.addItems(["NEW", "徹底解説", "衝撃", "神回", "比較検証", "なし"])
        self.badge_combo.currentIndexChanged.connect(self._render)
        self.color_combo = QComboBox()
        self.color_combo.addItems(list(self.ACCENTS.keys()))
        self.color_combo.currentIndexChanged.connect(self._render)
        self.sw_border = AppleSwitch("発光枠＆ビネット", True)
        self.sw_border.toggled.connect(self._render)
        row2.addWidget(self.badge_combo)
        row2.addWidget(self.color_combo)
        row2.addWidget(self.sw_border)
        form.addRow("バッジ / 色", row2)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        bc = QPushButton("閉じる")
        bc.clicked.connect(self.reject)
        bs = QPushButton("1280×720 PNG保存")
        bs.setObjectName("PrimaryBtn")
        bs.clicked.connect(self._save)
        btns.addWidget(bc)
        btns.addWidget(bs)
        lay.addLayout(btns)
        self._composed = self._base.copy()
        self._render()

    def _render(self) -> None:
        img = self._base.copy()
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        acc_hex, txt_hex = self.ACCENTS[self.color_combo.currentText()]
        if self.sw_border.isChecked():
            # Bottom dark cinema gradient for ultra-legible punchy text
            g = QLinearGradient(0, 320, 0, 720)
            g.setColorAt(0.0, QColor(0, 0, 0, 0))
            g.setColorAt(1.0, QColor(0, 0, 0, 215))
            p.fillRect(0, 320, 1280, 400, g)
            p.setPen(QPen(QColor(acc_hex), 14))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(12, 12, 1256, 696, 18, 18)

        badge = self.badge_combo.currentText()
        if badge != "なし":
            br = QRectF(42, 38, 220, 64)
            p.setBrush(QBrush(QColor(acc_hex)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(br, 14, 14)
            bf = QFont()
            bf.setPixelSize(34)
            bf.setBold(True)
            p.setFont(bf)
            p.setPen(QColor(txt_hex))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, badge)

        lines = self.title_edit.text().replace("\\n", "\n").splitlines()[:2]
        tf = QFont()
        tf.setPixelSize(82 if len(lines) <= 1 else 72)
        tf.setBold(True)
        p.setFont(tf)
        base_y = 560 if len(lines) <= 1 else 490
        for idx, ln in enumerate(lines):
            r = QRectF(48, base_y + idx * 96, 1184, 96)
            p.setPen(QColor(0, 0, 0, 240))
            for dx, dy in ((-5, 0), (5, 0), (0, -5), (0, 5), (-4, -4), (4, 4)):
                p.drawText(r.translated(dx, dy), Qt.AlignmentFlag.AlignCenter, ln)
            p.setPen(QColor("#FFFFFF" if idx == 0 else acc_hex))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, ln)
        p.end()
        self._composed = img
        self.preview.setPixmap(QPixmap.fromImage(img).scaled(680, 382, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def _save(self) -> None:
        base = Path.home() / "Desktop" if (Path.home() / "Desktop").exists() else Path.home()
        path, _ = QFileDialog.getSaveFileName(self, "サムネイルを保存", str(base / "youtube_thumbnail.png"), "PNG (*.png);;JPEG (*.jpg)")
        if path:
            self._composed.save(path)
            self.accept()


class StoryboardDialog(QDialog):
    """Visual Storyboard Card Grid for reordering and reviewing V1 clips at a glance."""
    def __init__(self, win: "CutCraftProWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("CutCraft Pro — ストーリーボード表示")
        self.setMinimumSize(780, 480)
        self.root_lay = QVBoxLayout(self)
        self.root_lay.setContentsMargins(18, 14, 18, 14)
        self.root_lay.setSpacing(10)

        hdr = QLabel("クリップ全体の流れをサムネイルカードで確認・並び替えできます")
        hdr.setStyleSheet("font-size: 12.5px; color: #AEAEB2;")
        self.root_lay.addWidget(hdr)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.root_lay.addWidget(self.scroll, 1)

        row = QHBoxLayout()
        row.addStretch()
        bc = QPushButton("閉じる")
        bc.setFixedWidth(96)
        bc.clicked.connect(self.accept)
        row.addWidget(bc)
        self.root_lay.addLayout(row)
        self._rebuild()

    def _rebuild(self) -> None:
        cont = QWidget()
        grid = QGridLayout(cont)
        grid.setSpacing(12)
        for idx, clip in enumerate(self.win.project.clips):
            card = QFrame()
            card.setObjectName("InsetCard")
            vl = QVBoxLayout(card)
            vl.setContentsMargins(10, 10, 10, 10)
            vl.setSpacing(6)

            thumb = QLabel()
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setFixedSize(210, 118)
            thumb.setStyleSheet("background: #000000; border-radius: 6px;")
            bgr = get_clip_bgr_at_local(clip, clip.duration * 0.5, 210, 118, self.win.cache)
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            qi = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.shape[1] * 3, QImage.Format.Format_RGB888).copy()
            thumb.setPixmap(QPixmap.fromImage(qi))
            vl.addWidget(thumb)

            nm = QLabel(f"#{idx + 1}  {clip.name}")
            nm.setStyleSheet("font-weight: 700; font-size: 12px;")
            info = QLabel(f"{clip.duration:.1f}s  •  {clip.speed:.2g}x  •  {clip.transition_in}")
            info.setStyleSheet("color: #8E8E93; font-family: Monospace; font-size: 10.5px;")
            vl.addWidget(nm)
            vl.addWidget(info)

            br = QHBoxLayout()
            b_l = QPushButton("◀")
            b_l.setEnabled(idx > 0)
            b_l.clicked.connect(lambda checked=False, i=idx: self._move(i, i - 1))
            b_r = QPushButton("▶")
            b_r.setEnabled(idx < len(self.win.project.clips) - 1)
            b_r.clicked.connect(lambda checked=False, i=idx: self._move(i, i + 1))
            b_d = QPushButton("削除")
            b_d.setObjectName("DangerBtn")
            b_d.clicked.connect(lambda checked=False, i=idx: self._delete(i))
            br.addWidget(b_l)
            br.addWidget(b_r)
            br.addWidget(b_d)
            vl.addLayout(br)
            grid.addWidget(card, idx // 3, idx % 3)
        self.scroll.setWidget(cont)

    def _move(self, src_i: int, dst_i: int) -> None:
        self.win._push_undo()
        c = self.win.project.clips.pop(src_i)
        self.win.project.clips.insert(dst_i, c)
        self.win._refresh_all()
        self._rebuild()

    def _delete(self, idx: int) -> None:
        if 0 <= idx < len(self.win.project.clips):
            self.win._push_undo()
            self.win.project.clips.pop(idx)
            self.win._refresh_all()
            self._rebuild()



SPLIT_LAYOUTS = [
    ("single", "通常 1画面"),
    ("side_by_side", "左右 2分割"),
    ("top_bottom", "上下 2分割"),
]


class SfxSynthDialog(QDialog):
    """Built-in Offline Sound Effect & Jingle Synthesizer — generates real WAV and drops onto A2."""
    PRESETS = [
        ("boom", "シネマティック・ブーム (重低音衝撃)"),
        ("riser", "サイバー・ライザー (盛り上げ上昇音)"),
        ("pop", "ポップ通知音 (テロップ出現)"),
        ("chime", "クリスタル・チャイム (きらめき和音)"),
        ("retro", "レトロ8bit コイン/決定音"),
        ("glitch", "デジタル・グリッチ (ノイズ転換)"),
    ]

    def __init__(self, win: "CutCraftProWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("CutCraft Pro — 効果音シンセスタジオ")
        self.setMinimumSize(460, 300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        hdr = QLabel("オフラインでオリジナル効果音(WAV)を即座に合成してタイムラインへ配置")
        hdr.setStyleSheet("font-size: 12.5px; color: #AEAEB2;")
        lay.addWidget(hdr)

        form = QFormLayout()
        self.kind_combo = QComboBox()
        for _, lbl in self.PRESETS:
            self.kind_combo.addItem(lbl)
        form.addRow("サウンド種別", self.kind_combo)

        self.pitch_sl = ResettableSlider(Qt.Orientation.Horizontal, default_val=100)
        self.pitch_sl.setRange(50, 200)
        self.pitch_sl.setValue(100)
        self.pitch_lbl = QLabel("100%")
        self.pitch_sl.valueChanged.connect(lambda v: self.pitch_lbl.setText(f"{v}%"))
        pr = QHBoxLayout()
        pr.addWidget(self.pitch_sl, 1)
        pr.addWidget(self.pitch_lbl)
        form.addRow("音程 (ピッチ)", pr)

        self.dur_spin = QDoubleSpinBox()
        self.dur_spin.setRange(0.2, 4.0)
        self.dur_spin.setSingleStep(0.1)
        self.dur_spin.setValue(0.9)
        form.addRow("長さ (秒)", self.dur_spin)
        lay.addLayout(form)
        lay.addStretch()

        row = QHBoxLayout()
        b_aud = QPushButton("試聴")
        b_aud.clicked.connect(self._audition)
        row.addWidget(b_aud)
        row.addStretch()
        bc = QPushButton("閉じる")
        bc.clicked.connect(self.reject)
        bo = QPushButton("生成してA2へ配置")
        bo.setObjectName("PrimaryBtn")
        bo.clicked.connect(self._create_and_insert)
        row.addWidget(bc)
        row.addWidget(bo)
        lay.addLayout(row)

    def _synthesize_to_wav(self, out_path: Path) -> None:
        sr = 44100
        dur = self.dur_spin.value()
        n = max(1000, int(sr * dur))
        t = np.linspace(0.0, dur, n, dtype=np.float32)
        pitch = self.pitch_sl.value() / 100.0
        kind = self.PRESETS[self.kind_combo.currentIndex()][0]

        if kind == "boom":
            freq = np.linspace(110.0 * pitch, 32.0 * pitch, n, dtype=np.float32)
            phase = 2.0 * np.pi * np.cumsum(freq) / sr
            sig = np.sin(phase) * np.exp(-t * (3.2 / max(0.3, dur)))
        elif kind == "riser":
            freq = np.linspace(160.0 * pitch, 1450.0 * pitch, n, dtype=np.float32)
            phase = 2.0 * np.pi * np.cumsum(freq) / sr
            env = (t / max(0.1, dur)) ** 1.6
            sig = (0.7 * np.sin(phase) + 0.3 * np.sin(phase * 2.0)) * env
        elif kind == "pop":
            freq = np.linspace(480.0 * pitch, 980.0 * pitch, n, dtype=np.float32)
            phase = 2.0 * np.pi * np.cumsum(freq) / sr
            sig = np.sin(phase) * np.exp(-t * 14.0)
        elif kind == "chime":
            sig = (
                0.45 * np.sin(2.0 * np.pi * 523.25 * pitch * t)
                + 0.35 * np.sin(2.0 * np.pi * 659.25 * pitch * t)
                + 0.30 * np.sin(2.0 * np.pi * 783.99 * pitch * t)
                + 0.25 * np.sin(2.0 * np.pi * 1046.5 * pitch * t)
            ) * np.exp(-t * (2.6 / max(0.3, dur)))
        elif kind == "retro":
            half = n // 2
            f1 = np.sign(np.sin(2.0 * np.pi * 987.77 * pitch * t[:half]))
            f2 = np.sign(np.sin(2.0 * np.pi * 1318.5 * pitch * t[half:]))
            sig = np.concatenate([f1, f2]) * 0.45 * np.exp(-t * (2.8 / max(0.3, dur)))
        else:
            rng = np.random.default_rng(42)
            noise = rng.uniform(-1.0, 1.0, n).astype(np.float32)
            gate = (np.sin(2.0 * np.pi * 24.0 * pitch * t) > 0).astype(np.float32)
            sig = noise * gate * 0.65 * np.exp(-t * 2.2)

        mx = float(np.max(np.abs(sig)))
        if mx > 1e-6:
            sig = sig / mx * 0.88
        pcm = (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16)
        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

    def _audition(self) -> None:
        tmp = Path(tempfile.gettempdir()) / "cutcraft_synth_preview.wav"
        self._synthesize_to_wav(tmp)
        self.win.audio.audition(str(tmp))

    def _create_and_insert(self) -> None:
        out_dir = Path(tempfile.gettempdir()) / "cutcraft_custom_sfx"
        out_dir.mkdir(parents=True, exist_ok=True)
        kind = self.PRESETS[self.kind_combo.currentIndex()][0]
        out_wav = out_dir / f"synth_{kind}_{int(time.time() * 1000)}.wav"
        self._synthesize_to_wav(out_wav)
        self.win._add_sfx_file(str(out_wav))
        self.win._toast(f"カスタム効果音 ({kind}) を合成してA2へ配置しました")
        self.accept()


class ProjectStatsDialog(QDialog):
    """Apple-styled Project Health & Timeline Analytics Dashboard."""
    def __init__(self, win: "CutCraftProWindow") -> None:
        super().__init__(win)
        self.setWindowTitle("CutCraft Pro — プロジェクト統計・診断")
        self.setMinimumSize(460, 340)
        p = win.project
        dur = p.total_duration()
        w, h = p.resolution
        n_clips = len(p.clips)
        cpm = (n_clips / max(0.1, dur / 60.0)) if n_clips else 0.0
        est_mb = max(0.5, dur * (0.95 if w <= 1280 else 1.8))
        missing = [c.name for c in p.clips if c.clip_type == "video" and c.file_path and not os.path.exists(c.file_path)]

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        hdr = QLabel("プロジェクト分析ダッシュボード")
        hdr.setStyleSheet("font-size: 15px; font-weight: 700;")
        lay.addWidget(hdr)

        grid = QGridLayout()
        grid.setSpacing(10)
        metrics = [
            ("総再生時間", f"{int(dur // 60):02d}:{dur % 60:04.1f}"),
            ("出力解像度", f"{w} × {h}"),
            ("クリップ数", f"{n_clips} 本 ({cpm:.1f} カット/分)"),
            ("テロップ / オーバーレイ", f"{len(p.texts)} 件 / {len(p.overlays)} 件"),
            ("BGM / 効果音", f"{'設定済み' if p.bgm else 'なし'} / {len(p.sfx_list)} 件"),
            ("推定MP4容量 (高画質)", f"約 {est_mb:.1f} MB"),
        ]
        for idx, (k, v) in enumerate(metrics):
            card = QFrame()
            card.setObjectName("InsetCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            kl = QLabel(k)
            kl.setStyleSheet("color: #8E8E93; font-size: 11px;")
            vl = QLabel(v)
            vl.setStyleSheet("font-size: 13.5px; font-weight: 700;")
            cl.addWidget(kl)
            cl.addWidget(vl)
            grid.addWidget(card, idx // 2, idx % 2)
        lay.addLayout(grid)

        health = QLabel("✓ すべてのメディアリンクは正常です" if not missing else f"⚠ リンク切れ素材: {', '.join(missing)}")
        health.setStyleSheet("color: #30D158; font-weight: 600; padding: 6px 2px;" if not missing else "color: #FF453A; font-weight: 600;")
        lay.addWidget(health)
        lay.addStretch()

        br = QHBoxLayout()
        br.addStretch()
        bc = QPushButton("閉じる")
        bc.setFixedWidth(96)
        bc.clicked.connect(self.accept)
        br.addWidget(bc)
        lay.addLayout(br)



class BgmComposerDialog(QDialog):
    """Built-in Offline Procedural BGM Composer — generates chord-progression WAV tracks on the fly."""
    STYLES = [
        ("lofi", "Lo-Fi Chill (ローファイ・チル)"),
        ("cinema", "Cinematic Ambient (シネマティック)"),
        ("synth", "Cyber Synthwave (シンセウェーブ)"),
        ("piano", "Emotional Piano (エモーショナルピアノ)"),
    ]

    def __init__(self, win: "CutCraftProWindow") -> None:
        super().__init__(win)
        self.win = win
        self.setWindowTitle("CutCraft Pro — オフラインBGM自動作曲")
        self.setMinimumSize(460, 300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        hdr = QLabel("ジャンル・BPM・長さを選ぶだけで、著作権フリーのオリジナルBGM(WAV)を自動生成します")
        hdr.setWordWrap(True)
        hdr.setStyleSheet("font-size: 12.5px; color: #AEAEB2;")
        lay.addWidget(hdr)

        form = QFormLayout()
        self.style_combo = QComboBox()
        for _, lbl in self.STYLES:
            self.style_combo.addItem(lbl)
        form.addRow("ジャンル", self.style_combo)

        self.bpm_spin = QSpinBox()
        self.bpm_spin.setRange(65, 145)
        self.bpm_spin.setValue(92)
        form.addRow("テンポ (BPM)", self.bpm_spin)

        self.dur_spin = QSpinBox()
        self.dur_spin.setRange(8, 60)
        self.dur_spin.setValue(20)
        self.dur_spin.setSuffix(" 秒")
        form.addRow("曲の長さ", self.dur_spin)
        lay.addLayout(form)
        lay.addStretch()

        row = QHBoxLayout()
        b_aud = QPushButton("試聴")
        b_aud.clicked.connect(self._audition)
        row.addWidget(b_aud)
        row.addStretch()
        bc = QPushButton("閉じる")
        bc.clicked.connect(self.reject)
        bo = QPushButton("作曲してA1 BGMに設定")
        bo.setObjectName("PrimaryBtn")
        bo.clicked.connect(self._compose_and_apply)
        row.addWidget(bc)
        row.addWidget(bo)
        lay.addLayout(row)

    def _render_bgm_wav(self, out_path: Path) -> None:
        sr = 32000
        dur = float(self.dur_spin.value())
        bpm = float(self.bpm_spin.value())
        style = self.STYLES[self.style_combo.currentIndex()][0]
        n = int(sr * dur)
        t = np.linspace(0.0, dur, n, dtype=np.float32)
        beat_sec = 60.0 / bpm
        bar_sec = beat_sec * 4.0

        # Chord progressions in Hz (I - V - vi - IV or vi - IV - I - V)
        progs = {
            "lofi": [(261.63, 329.63, 392.00, 493.88), (220.00, 261.63, 329.63, 392.00), (174.61, 220.00, 261.63, 329.63), (196.00, 246.94, 293.66, 392.00)],
            "cinema": [(146.83, 220.00, 293.66, 349.23), (116.54, 174.61, 233.08, 293.66), (130.81, 196.00, 261.63, 329.63), (110.00, 164.81, 220.00, 261.63)],
            "synth": [(110.00, 220.00, 261.63, 329.63), (87.31, 174.61, 220.00, 261.63), (98.00, 196.00, 246.94, 293.66), (82.41, 164.81, 196.00, 246.94)],
            "piano": [(261.63, 329.63, 392.00), (196.00, 246.94, 293.66), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63)],
        }
        chords = progs[style]
        sig = np.zeros(n, dtype=np.float32)

        n_bars = int(math.ceil(dur / bar_sec))
        for b in range(n_bars):
            i0 = int(b * bar_sec * sr)
            i1 = min(n, int((b + 1) * bar_sec * sr))
            if i1 <= i0:
                continue
            tb = t[i0:i1] - b * bar_sec
            chord = chords[b % len(chords)]
            env = np.minimum(1.0, tb / 0.12) * np.exp(-tb * (0.45 if style == "piano" else 0.18))
            pad = np.zeros_like(tb)
            for f in chord:
                pad += np.sin(2.0 * np.pi * f * tb)
                if style == "synth":
                    pad += 0.35 * np.sin(2.0 * np.pi * f * 2.0 * tb)
            sig[i0:i1] += (pad / max(1, len(chord))) * env * 0.55

        # Add gentle rhythmic pulse / kick for lofi & synth
        if style in ("lofi", "synth"):
            beat_phase = (t % beat_sec)
            kick = np.sin(2.0 * np.pi * (68.0 * np.exp(-beat_phase * 14.0)) * beat_phase) * np.exp(-beat_phase * 16.0)
            sig += kick * (0.32 if style == "synth" else 0.22)

        # Fade in / out cleanly
        fi = min(n // 4, int(sr * 0.6))
        fo = min(n // 4, int(sr * 1.0))
        sig[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
        sig[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
        mx = float(np.max(np.abs(sig)))
        if mx > 1e-6:
            sig = sig / mx * 0.85
        pcm = (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16)
        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

    def _audition(self) -> None:
        tmp = Path(tempfile.gettempdir()) / "cutcraft_bgm_preview.wav"
        self._render_bgm_wav(tmp)
        self.win.audio.audition(str(tmp))

    def _compose_and_apply(self) -> None:
        out_dir = Path(tempfile.gettempdir()) / "cutcraft_composed_bgm"
        out_dir.mkdir(parents=True, exist_ok=True)
        style = self.STYLES[self.style_combo.currentIndex()][0]
        out_wav = out_dir / f"composed_{style}_{self.bpm_spin.value()}bpm_{int(time.time())}.wav"
        self._render_bgm_wav(out_wav)
        self.win._set_bgm_file(str(out_wav))
        self.win._toast(f"オリジナルBGM ({style} / {self.bpm_spin.value()}BPM) を作曲してA1へ設定しました")
        self.accept()


class HistogramWidget(QWidget):
    """Multi-mode Video Scopes: click to cycle RGB Histogram / Luma Waveform / RGB Parade."""
    MODES = ("RGB", "LUMA", "PARADE", "VECTOR")

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(84)
        self.setMaximumHeight(92)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("クリックでスコープ切替: RGBヒストグラム / ルマ波形 / RGBパレード / ベクトルスコープ")
        self._mode_idx = 0
        self._r = self._g = self._b = np.zeros(64, dtype=np.float32)
        self._luma_img: Optional[QImage] = None
        self._parade_img: Optional[QImage] = None
        self._vector_img: Optional[QImage] = None
        self._last_rgb: Optional[np.ndarray] = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._mode_idx = (self._mode_idx + 1) % len(self.MODES)
            if self._last_rgb is not None:
                self._rebuild_scope(self._last_rgb)
            self.update()

    def update_from_rgb(self, rgb: Optional[np.ndarray]) -> None:
        if rgb is None or rgb.size == 0:
            return
        self._last_rgb = rgb
        self._rebuild_scope(rgb)
        self.update()

    def _rebuild_scope(self, rgb: np.ndarray) -> None:
        mode = self.MODES[self._mode_idx]
        sm = rgb[::4, ::4]
        if mode == "RGB":
            for ch, attr in ((0, "_r"), (1, "_g"), (2, "_b")):
                h, _ = np.histogram(sm[:, :, ch], bins=64, range=(0, 256))
                setattr(self, attr, h.astype(np.float32) / max(1.0, float(h.max())))
        elif mode == "LUMA":
            luma = (0.299 * sm[:, :, 0] + 0.587 * sm[:, :, 1] + 0.114 * sm[:, :, 2]).astype(np.uint8)
            cols = min(96, luma.shape[1])
            xs = np.linspace(0, luma.shape[1] - 1, cols).astype(np.int32)
            rows = 48
            grid = np.zeros((rows, cols, 3), dtype=np.uint8)
            sub = luma[:, xs]
            bins = np.clip((sub.astype(np.int32) * (rows - 1)) // 255, 0, rows - 1)
            for c in range(cols):
                cnt = np.bincount(bins[:, c], minlength=rows).astype(np.float32)
                norm = np.clip(cnt / max(1.0, cnt.max() * 0.45), 0.0, 1.0)
                inv = norm[::-1]
                grid[:, c, 0] = (inv * 120).astype(np.uint8)
                grid[:, c, 1] = (inv * 238).astype(np.uint8)
                grid[:, c, 2] = (inv * 190).astype(np.uint8)
            self._luma_img = QImage(grid.data, cols, rows, cols * 3, QImage.Format.Format_RGB888).copy()
        else:
            cols = 32
            rows = 48
            xs = np.linspace(0, sm.shape[1] - 1, cols).astype(np.int32)
            grid = np.zeros((rows, cols * 3, 3), dtype=np.uint8)
            colors = ((255, 78, 66), (56, 218, 98), (38, 148, 255))
            for ch in range(3):
                sub = sm[:, xs, ch]
                bins = np.clip((sub.astype(np.int32) * (rows - 1)) // 255, 0, rows - 1)
                for c in range(cols):
                    cnt = np.bincount(bins[:, c], minlength=rows).astype(np.float32)
                    inv = np.clip(cnt / max(1.0, cnt.max() * 0.45), 0.0, 1.0)[::-1]
                    x_out = ch * cols + c
                    grid[:, x_out, 0] = (inv * colors[ch][0]).astype(np.uint8)
                    grid[:, x_out, 1] = (inv * colors[ch][1]).astype(np.uint8)
                    grid[:, x_out, 2] = (inv * colors[ch][2]).astype(np.uint8)
            self._parade_img = QImage(grid.data, cols * 3, rows, cols * 9, QImage.Format.Format_RGB888).copy()
        if mode == "VECTOR":
            sz = 64
            r = sm[:, :, 0].astype(np.float32)
            g = sm[:, :, 1].astype(np.float32)
            b = sm[:, :, 2].astype(np.float32)
            cb = (-0.1687 * r - 0.3313 * g + 0.5 * b) / 128.0
            cr = (0.5 * r - 0.4187 * g - 0.0813 * b) / 128.0
            vx = np.clip(((cb * 0.92 + 1.0) * 0.5 * (sz - 1)).astype(np.int32), 0, sz - 1)
            vy = np.clip(((1.0 - (cr * 0.92 + 1.0) * 0.5) * (sz - 1)).astype(np.int32), 0, sz - 1)
            grid = np.zeros((sz, sz, 3), dtype=np.uint8)
            grid[vy, vx, 0] = np.clip(sm[:, :, 0] * 0.85 + 38, 0, 255).astype(np.uint8)
            grid[vy, vx, 1] = np.clip(sm[:, :, 1] * 0.85 + 38, 0, 255).astype(np.uint8)
            grid[vy, vx, 2] = np.clip(sm[:, :, 2] * 0.85 + 38, 0, 255).astype(np.uint8)
            self._vector_img = QImage(grid.data, sz, sz, sz * 3, QImage.Format.Format_RGB888).copy()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#121214"))
        # Subtle IRE reference graticules (25%, 50%, 75%)
        p.setPen(QPen(QColor(255, 255, 255, 20), 1, Qt.PenStyle.DotLine))
        for frac in (0.25, 0.5, 0.75):
            yy = int(h * frac)
            p.drawLine(4, yy, w - 4, yy)

        mode = self.MODES[self._mode_idx]
        if mode == "RGB":
            for bins, col in ((self._r, QColor(255, 69, 58, 130)), (self._g, QColor(48, 209, 88, 130)), (self._b, QColor(10, 132, 255, 145))):
                path = QPainterPath()
                path.moveTo(0, h)
                for i, v in enumerate(bins):
                    path.lineTo((i / 63.0) * w, h - v * (h - 8))
                path.lineTo(w, h)
                path.closeSubpath()
                p.fillPath(path, col)
        elif mode == "LUMA" and self._luma_img is not None:
            p.drawImage(QRectF(2, 2, w - 4, h - 4), self._luma_img)
        elif mode == "PARADE" and self._parade_img is not None:
            p.drawImage(QRectF(2, 2, w - 4, h - 4), self._parade_img)
        elif mode == "VECTOR":
            rad = min(w, h) * 0.42
            cx, cy = w * 0.5, h * 0.5
            if self._vector_img is not None:
                p.drawImage(QRectF(cx - rad, cy - rad, rad * 2, rad * 2), self._vector_img)
            p.setPen(QPen(QColor(255, 255, 255, 45), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), rad, rad)
            p.drawEllipse(QPointF(cx, cy), rad * 0.5, rad * 0.5)
            p.drawLine(int(cx - rad), int(cy), int(cx + rad), int(cy))
            p.drawLine(int(cx), int(cy - rad), int(cx), int(cy + rad))
            p.setPen(QPen(QColor(255, 214, 10, 120), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(cx, cy), QPointF(cx - rad * 0.46, cy - rad * 0.82))

        p.setPen(QColor("#2C2C2E"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(0, 0, w - 1, h - 1, 6, 6)

        # Compact mode pill badge in top-right
        badge = QRectF(w - 52, 5, 46, 15)
        p.setBrush(QBrush(QColor(28, 28, 30, 210)))
        p.setPen(QColor(255, 255, 255, 40))
        p.drawRoundedRect(badge, 4, 4)
        p.setPen(QColor("#D1D1D6"))
        p.setFont(QFont("Monospace", 7, QFont.Weight.Bold))
        p.drawText(badge, Qt.AlignmentFlag.AlignCenter, mode)
        p.end()


class StereoVUMeter(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(82, 16)
        self._l = self._r = 0.0

    def set_levels(self, lv: float, rv: float) -> None:
        self._l, self._r = max(0.0, min(1.0, lv)), max(0.0, min(1.0, rv))
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#141416"))
        p.setPen(QColor("#2E2E30"))
        p.drawRoundedRect(0, 0, w - 1, h - 1, 4, 4)
        for row, val in ((3, self._l), (9, self._r)):
            bw = int((w - 6) * val)
            if bw > 0:
                g = QLinearGradient(3, 0, w - 3, 0)
                g.setColorAt(0.0, QColor("#30D158"))
                g.setColorAt(0.75, QColor("#FFD60A"))
                g.setColorAt(1.0, QColor("#FF453A"))
                p.fillRect(3, row, bw, 4, g)
        p.end()


class PreviewLabel(QLabel):
    clicked_toggle_play = Signal()
    item_dragged = Signal(int, int)
    item_scaled = Signal(int)
    wheel_scale_delta = Signal(int)
    split_pos_changed = Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(440, 260)
        self.setStyleSheet("background-color: #000000; border-radius: 8px;")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.can_drag_item = False
        self.split_mode = False
        self.split_ratio = 0.5
        self._dragging = False
        self._dragging_split = False
        self._resizing_overlay = False
        self._resize_start_dist = 1.0
        self._resize_start_scale = 28
        self.overlay_box_norm: Optional[Tuple[float, float, float, float]] = None
        self.overlay_scale_val: int = 28
        self._snap_x = False
        self._snap_y = False
        self._drag_hud_text = ""
        self._press_pos = QPoint()

    def _pix_rect(self) -> QRectF:
        pix = self.pixmap()
        if not pix or pix.isNull():
            return QRectF(0, 0, self.width(), self.height())
        ox = (self.width() - pix.width()) / 2.0
        oy = (self.height() - pix.height()) / 2.0
        return QRectF(ox, oy, float(pix.width()), float(pix.height()))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._dragging = False
            self._dragging_split = False
            self._resizing_overlay = False
            pr = self._pix_rect()
            if self.split_mode:
                sx = pr.left() + pr.width() * self.split_ratio
                if abs(event.position().x() - sx) <= 16:
                    self._dragging_split = True
                    return
            if self.overlay_box_norm and pr.width() > 2:
                cx, cy, bw, bh = self.overlay_box_norm
                bx = pr.left() + cx * pr.width()
                by = pr.top() + cy * pr.height()
                hw, hh = (bw * pr.width()) / 2.0, (bh * pr.height()) / 2.0
                corners = ((bx - hw, by - hh), (bx + hw, by - hh), (bx - hw, by + hh), (bx + hw, by + hh))
                for corner_x, corner_y in corners:
                    if math.hypot(event.position().x() - corner_x, event.position().y() - corner_y) <= 12:
                        self._resizing_overlay = True
                        self._resize_start_dist = max(12.0, math.hypot(event.position().x() - bx, event.position().y() - by))
                        self._resize_start_scale = self.overlay_scale_val
                        return

    def mouseMoveEvent(self, event) -> None:
        pr = self._pix_rect()
        if self.split_mode and not (event.buttons() & Qt.MouseButton.LeftButton):
            sx = pr.left() + pr.width() * self.split_ratio
            self.setCursor(QCursor(Qt.CursorShape.SplitHCursor if abs(event.position().x() - sx) <= 16 else Qt.CursorShape.ArrowCursor))

        if event.buttons() & Qt.MouseButton.LeftButton:
            if self._dragging_split and pr.width() > 1:
                self.split_ratio = max(0.05, min(0.95, (event.position().x() - pr.left()) / pr.width()))
                self.split_pos_changed.emit(self.split_ratio)
                self.update()
                return
            if self._resizing_overlay and self.overlay_box_norm and pr.width() > 1:
                cx, cy, _, _ = self.overlay_box_norm
                bx = pr.left() + cx * pr.width()
                by = pr.top() + cy * pr.height()
                cur_dist = max(8.0, math.hypot(event.position().x() - bx, event.position().y() - by))
                new_scale = int(max(10, min(100, round(self._resize_start_scale * (cur_dist / self._resize_start_dist)))))
                self.item_scaled.emit(new_scale)
                self.update()
                return
            if self.can_drag_item:
                if (event.position().toPoint() - self._press_pos).manhattanLength() > 4:
                    self._dragging = True
                if self._dragging and pr.width() > 1:
                    rx = (event.position().x() - pr.left()) / pr.width()
                    ry = (event.position().y() - pr.top()) / pr.height()
                    px = int(max(5, min(95, round(rx * 100))))
                    py = int(max(5, min(95, round(ry * 100))))
                    self._snap_x = abs(px - 50) <= 2
                    self._snap_y = abs(py - 50) <= 2
                    if self._snap_x:
                        px = 50
                    if self._snap_y:
                        py = 50
                    self._drag_hud_text = f"X: {px}%   Y: {py}%"
                    self.item_dragged.emit(px, py)
                    self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if not self._dragging and not self._dragging_split and not self._resizing_overlay:
                self.clicked_toggle_play.emit()
            self._dragging = False
            self._dragging_split = False
            self._resizing_overlay = False
            self._snap_x = self._snap_y = False
            self._drag_hud_text = ""
            self.update()

    def wheelEvent(self, event) -> None:
        if (event.modifiers() & Qt.KeyboardModifier.ControlModifier) and self.can_drag_item:
            step = 3 if event.angleDelta().y() > 0 else -3
            self.wheel_scale_delta.emit(step)
            event.accept()
        else:
            super().wheelEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        pr = self._pix_rect()
        if pr.width() <= 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Magnetic Center Snap Crosshair Guides while dragging Telop/Overlay
        if self._dragging and (self._snap_x or self._snap_y):
            p.setPen(QPen(QBrush(QColor("#FFD60A")), 1.5, Qt.PenStyle.DashLine))
            if self._snap_x:
                cx = pr.left() + pr.width() * 0.5
                p.drawLine(int(cx), int(pr.top()), int(cx), int(pr.bottom()))
            if self._snap_y:
                cy = pr.top() + pr.height() * 0.5
                p.drawLine(int(pr.left()), int(cy), int(pr.right()), int(cy))
        # Floating X/Y Coordinate HUD Pill while dragging
        if self._dragging and self._drag_hud_text:
            pill = QRectF(pr.center().x() - 64, pr.top() + 10, 128, 22)
            p.setBrush(QBrush(QColor(20, 20, 22, 215)))
            p.setPen(QColor(255, 214, 10, 180))
            p.drawRoundedRect(pill, 7, 7)
            p.setPen(QColor("#F5F5F7"))
            p.setFont(QFont("Monospace", 8, QFont.Weight.Bold))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, self._drag_hud_text)

        # On-Canvas Overlay Selection Bounding Box + 4 Corner Resize Handles
        if self.overlay_box_norm and not self.split_mode:
            cx, cy, bw, bh = self.overlay_box_norm
            bx = pr.left() + cx * pr.width()
            by = pr.top() + cy * pr.height()
            rw, rh = bw * pr.width(), bh * pr.height()
            box = QRectF(bx - rw / 2.0, by - rh / 2.0, rw, rh)
            p.setPen(QPen(QBrush(QColor("#0A84FF")), 1.6, Qt.PenStyle.SolidLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(box)
            p.setBrush(QBrush(QColor("#FFFFFF")))
            p.setPen(QPen(QBrush(QColor("#0A84FF")), 1.6))
            for hx, hy in ((box.left(), box.top()), (box.right(), box.top()), (box.left(), box.bottom()), (box.right(), box.bottom())):
                p.drawEllipse(QPointF(hx, hy), 5, 5)

        # Interactive Before/After Split-Screen Wipe Handle
        if self.split_mode:
            sx = pr.left() + pr.width() * self.split_ratio
            p.setPen(QPen(QColor(255, 255, 255, 235), 2))
            p.drawLine(int(sx), int(pr.top()), int(sx), int(pr.bottom()))
            cy = pr.center().y()
            p.setBrush(QBrush(QColor(28, 28, 30, 225)))
            p.setPen(QPen(QBrush(QColor("#FFFFFF")), 1.8))
            p.drawEllipse(QPointF(sx, cy), 14, 14)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(QFont("Sans Serif", 8, QFont.Weight.Bold))
            p.drawText(QRectF(sx - 14, cy - 10, 28, 20), Qt.AlignmentFlag.AlignCenter, "◀▶")
            # Floating ORIGINAL / GRADED glass pills
            for text, x_pos in (("ORIGINAL", pr.left() + 10), ("GRADED", pr.right() - 78)):
                pill = QRectF(x_pos, pr.top() + 10, 68, 20)
                p.setBrush(QBrush(QColor(20, 20, 22, 195)))
                p.setPen(QColor(255, 255, 255, 45))
                p.drawRoundedRect(pill, 6, 6)
                p.setPen(QColor("#F5F5F7"))
                p.setFont(QFont("Monospace", 7, QFont.Weight.Bold))
                p.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
        p.end()


class TimelineWidget(QWidget):
    seek_requested = Signal(float)
    item_selected = Signal(str, str)
    clip_trimmed = Signal(str, float, float)
    clip_reordered = Signal(str, int)
    overlay_updated = Signal(str, float, float)
    text_updated = Signal(str, float, float)
    sfx_moved = Signal(str, float)
    track_toggled = Signal(str)
    zoom_delta = Signal(float, float)
    skim_changed = Signal(float)
    skim_ended = Signal()
    blade_cut_requested = Signal(str, float)
    context_action = Signal(str)
    drag_started = Signal()

    HEADER_W = 114
    END_PADDING = 48
    DEFAULT_ZOOM = 72.0
    MAX_ZOOM = 180.0
    ZOOM_STEPS_PER_DOUBLE = 20
    RULER_H = 28
    LANE_H = 40
    EDGE_PX = 9

    def __init__(self, cache: VideoFrameCache, wave_cache: AudioWaveformCache, parent=None) -> None:
        super().__init__(parent)
        self.cache = cache
        self.wave_cache = wave_cache
        self.project: Optional[ProjectState] = None
        self.current_time, self.zoom, self.snap_enabled, self.dark_mode = 0.0, self.DEFAULT_ZOOM, True, True
        self.loop_in: Optional[float] = None
        self.loop_out: Optional[float] = None
        self.loop_enabled = False
        self.tool_mode = "select"
        self.selected_type: Optional[str] = None
        self.selected_id: Optional[str] = None
        self._hover_x: Optional[float] = None
        self._snap_guide_sec: Optional[float] = None
        self._mode = self._active_id = self._drop_insert_idx = None
        self._press_x = self._orig_a = self._orig_b = 0.0
        self._undo_pushed = False
        self.setMinimumHeight(self.RULER_H + self.LANE_H * 5 + 8)
        self.setMouseTracking(True)

    def bind(
        self,
        project: ProjectState,
        t: float,
        zoom: float,
        snap: bool,
        st: Optional[str],
        sid: Optional[str],
        dark: bool = True,
        loop_in: Optional[float] = None,
        loop_out: Optional[float] = None,
        loop_enabled: bool = False,
        tool_mode: str = "select",
    ) -> None:
        self.project, self.current_time, self.zoom, self.snap_enabled, self.selected_type, self.selected_id, self.dark_mode = project, t, zoom, snap, st, sid, dark
        self.loop_in, self.loop_out, self.loop_enabled, self.tool_mode = loop_in, loop_out, loop_enabled, tool_mode
        self.setMinimumWidth(round(self._sec_to_x(project.total_duration())) + self.END_PADDING)
        self.update()

    def set_lane_height(self, lh: int) -> None:
        self.LANE_H = lh
        self.setMinimumHeight(self.RULER_H + self.LANE_H * 5 + 8)
        self.update()

    def _x_to_sec(self, x: float) -> float:
        return max(0.0, (x - self.HEADER_W) / self.zoom)

    def _sec_to_x(self, sec: float) -> float:
        return self.HEADER_W + sec * self.zoom

    def _snap_time(self, sec: float) -> float:
        self._snap_guide_sec = None
        if not self.snap_enabled or not self.project:
            return sec
        targets = [0.0, self.current_time] + [v for _, s, e in self.project.clip_layout() for v in (s, e)] + [m.time for m in self.project.markers]
        if self.loop_in is not None:
            targets.append(self.loop_in)
        if self.loop_out is not None:
            targets.append(self.loop_out)
        nearest = min(targets, key=lambda target: abs(sec - target))
        if abs(sec - nearest) * self.zoom < 10.0:
            self._snap_guide_sec = nearest
            return nearest
        return sec

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta:
                self.zoom_delta.emit(delta / 120.0, event.position().x())
                event.accept()
                return
        super().wheelEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_x = None
        self.skim_ended.emit()
        self.update()

    def _item_width(self, duration: float) -> float:
        width = duration * self.zoom
        return width - min(2.0, width * 0.1)

    def _hit_edge(self, offset: float, width: float) -> str:
        edge = min(self.EDGE_PX, width / 4.0)
        if offset <= edge:
            return "left"
        if width - offset <= edge:
            return "right"
        return "body"

    def _hit_test(self, x: float, y: float) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        if not self.project:
            return None, None, None
        if x < self.HEADER_W:
            if y > self.RULER_H:
                lane = int((y - self.RULER_H) // self.LANE_H)
                keys = ["T1", "V2", "V1", "A1", "A2"]
                if 0 <= lane < len(keys):
                    return "header_toggle", keys[lane], None
            return None, None, None
        if y <= self.RULER_H:
            return "ruler", None, None
        lane = int((y - self.RULER_H) // self.LANE_H)
        if lane == 0:
            for t in reversed(self.project.texts):
                x0, width = self._sec_to_x(t.start), self._item_width(t.duration)
                if x0 <= x < x0 + width:
                    return "text", t.id, self._hit_edge(x - x0, width)
        elif lane == 1:
            for o in reversed(self.project.overlays):
                x0, width = self._sec_to_x(o.start), self._item_width(o.duration)
                if x0 <= x < x0 + width:
                    return "overlay", o.id, self._hit_edge(x - x0, width)
        elif lane == 2:
            for c, s, e in self.project.clip_layout():
                x0, width = self._sec_to_x(s), self._item_width(e - s)
                if x0 <= x < x0 + width:
                    return "clip", c.id, self._hit_edge(x - x0, width)
        elif lane == 4:
            for sf in reversed(self.project.sfx_list):
                x0, width = self._sec_to_x(sf.start), self._item_width(sf.duration)
                if x0 <= x < x0 + width:
                    return "sfx", sf.id, "body"
        return "empty", None, None

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        bg_main = QColor("#18181A") if self.dark_mode else QColor("#EFEFF2")
        lane_a = QColor("#1B1B1E") if self.dark_mode else QColor("#F6F6F8")
        lane_b = QColor("#171719") if self.dark_mode else QColor("#ECECF0")
        ruler_bg = QColor("#1F1F22") if self.dark_mode else QColor("#E4E4E8")
        hdr_bg = QColor("#1C1C1E") if self.dark_mode else QColor("#EBEBEF")
        line_c = QColor("#262629") if self.dark_mode else QColor("#D5D5DA")
        txt_c = QColor("#D1D1D6") if self.dark_mode else QColor("#2C2C2E")

        p.fillRect(0, 0, w, h, bg_main)
        lanes = [
            ("T1", "T1 字幕", QColor("#5E5CE6"), self.RULER_H),
            ("V2", "V2 PiP", QColor("#FF9F0A"), self.RULER_H + self.LANE_H),
            ("V1", "V1 映像", QColor("#0A84FF"), self.RULER_H + self.LANE_H * 2),
            ("A1", "A1 BGM", QColor("#30D158"), self.RULER_H + self.LANE_H * 3),
            ("A2", "A2 SE", QColor("#64D2FF"), self.RULER_H + self.LANE_H * 4),
        ]
        for idx, (_, _, _, y) in enumerate(lanes):
            p.fillRect(self.HEADER_W, y, w - self.HEADER_W, self.LANE_H, lane_a if idx % 2 == 0 else lane_b)
            p.setPen(line_c)
            p.drawLine(0, y + self.LANE_H, w, y + self.LANE_H)

        p.fillRect(self.HEADER_W, 0, w - self.HEADER_W, self.RULER_H, ruler_bg)
        p.setPen(line_c)
        p.drawLine(0, self.RULER_H, w, self.RULER_H)

        if self.project:
            visible = event.rect()
            tick_seconds = math.ceil(64.0 / self.zoom)
            intervals = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 21600, 43200, 86400)
            step = next((interval for interval in intervals if interval >= tick_seconds), tick_seconds)
            first_tick = math.floor(self._x_to_sec(visible.left() - 64) / step) * step
            last_tick = math.ceil(self._x_to_sec(visible.right()))
            p.setFont(QFont("Monospace", 8))
            for s in range(first_tick, last_tick + 1, step):
                x = self._sec_to_x(s)
                p.setPen(QColor("#525257") if self.dark_mode else QColor("#AEAEB2"))
                p.drawLine(int(x), 14, int(x), self.RULER_H)
                p.setPen(QColor("#8E8E93"))
                minutes, seconds = divmod(s, 60)
                hours, minutes = divmod(minutes, 60)
                label = f"{minutes:02d}:{seconds:02d}"
                p.drawText(int(x) + 4, 18, f"{hours}:{label}" if hours else label)
                p.setPen(QColor("#222225") if self.dark_mode else QColor("#DFDFE4"))
                p.drawLine(int(x), self.RULER_H + 1, int(x), h)

            for m in self.project.markers:
                mx = self._sec_to_x(m.time)
                p.setPen(QPen(QColor("#FFD60A"), 1, Qt.PenStyle.DotLine))
                p.drawLine(int(mx), self.RULER_H, int(mx), h)
                p.setBrush(QBrush(QColor("#FFD60A")))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(QRectF(mx - 3, 4, 6, 10), 2, 2)

            # T1
            op_t1 = 1.0 if self.project.track_enabled.get("T1", True) else 0.35
            p.setOpacity(op_t1)
            for txt in self.project.texts:
                rect = QRectF(self._sec_to_x(txt.start), self.RULER_H + 4, self._item_width(txt.duration), self.LANE_H - 8)
                sel = (self.selected_type == "text" and self.selected_id == txt.id)
                p.setBrush(QBrush(QColor("#5E5CE6") if sel else QColor("#4442A6")))
                p.setPen(QPen(QColor("#FFD60A") if sel else QColor("#7D7AFF"), 2 if sel else 1))
                p.drawRoundedRect(rect, 6, 6)
                p.setPen(QColor("#FFFFFF"))
                p.setFont(QFont("Sans Serif", 8, QFont.Weight.DemiBold))
                p.drawText(rect.adjusted(8, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, txt.text)

            # V2
            p.setOpacity(1.0 if self.project.track_enabled.get("V2", True) else 0.35)
            for ov in self.project.overlays:
                rect = QRectF(self._sec_to_x(ov.start), self.RULER_H + self.LANE_H + 4, self._item_width(ov.duration), self.LANE_H - 8)
                sel = (self.selected_type == "overlay" and self.selected_id == ov.id)
                p.setBrush(QBrush(QColor("#FF9F0A") if sel else QColor("#B36B00")))
                p.setPen(QPen(QColor("#FFD60A") if sel else QColor("#FFB340"), 2 if sel else 1))
                p.drawRoundedRect(rect, 6, 6)
                p.setPen(QColor("#141416") if sel else QColor("#FFFFFF"))
                p.setFont(QFont("Sans Serif", 8, QFont.Weight.DemiBold))
                p.drawText(rect.adjusted(8, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, ov.name)
                if ov.keyframes:
                    for kf in ov.keyframes:
                        kx = self._sec_to_x(ov.start + kf["t"])
                        ky = rect.bottom() - 6
                        dm = QPainterPath()
                        dm.moveTo(kx, ky - 4.5)
                        dm.lineTo(kx + 4.5, ky)
                        dm.lineTo(kx, ky + 4.5)
                        dm.lineTo(kx - 4.5, ky)
                        dm.closeSubpath()
                        p.setBrush(QBrush(QColor("#FFD60A")))
                        p.setPen(QPen(QColor("#141416"), 1))
                        p.drawPath(dm)

            # V1 Continuous Filmstrip Clips (Final Cut Pro Signature!)
            p.setOpacity(1.0 if self.project.track_enabled.get("V1", True) else 0.35)
            layout = self.project.clip_layout()
            for clip, start, end in layout:
                cw = self._item_width(end - start)
                rect = QRectF(self._sec_to_x(start), self.RULER_H + self.LANE_H * 2 + 3, cw, self.LANE_H - 6)
                if rect.right() + 2 < visible.left() or rect.left() - 2 > visible.right():
                    continue
                sel = (self.selected_type == "clip" and self.selected_id == clip.id)

                p.save()
                clip_path = QPainterPath()
                clip_path.addRoundedRect(rect, 6, 6)
                p.setClipPath(clip_path)
                p.fillRect(rect, QColor("#174A8F"))

                # Tile continuous filmstrip thumbnails across the clip!
                strip = self.cache.get_filmstrip(clip, count=4) if rect.width() >= 48 else []
                if strip:
                    tw = max(48.0, rect.height() * 16.0 / 9.0)
                    si = max(0, int((visible.left() - rect.left()) / tw))
                    tx = rect.left() + si * tw
                    while tx < rect.right() and tx <= visible.right():
                        p.drawPixmap(QRectF(tx, rect.top(), tw, rect.height()).toRect(), strip[si % len(strip)])
                        tx += tw
                        si += 1
                    # Subtle top/bottom gradient scrim so title text is ultra-legible
                    scrim = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                    scrim.setColorAt(0.0, QColor(12, 16, 26, 175))
                    scrim.setColorAt(0.55, QColor(12, 16, 26, 75))
                    scrim.setColorAt(1.0, QColor(12, 16, 26, 185))
                    p.fillRect(rect, scrim)
                p.restore()

                if clip.fade_in > 0.05:
                    fi_px = min(rect.width() * 0.42, clip.fade_in * self.zoom)
                    fp = QPainterPath()
                    fp.moveTo(rect.left(), rect.top())
                    fp.lineTo(rect.left() + fi_px, rect.top())
                    fp.lineTo(rect.left(), rect.bottom())
                    fp.closeSubpath()
                    p.fillPath(fp, QColor(0, 0, 0, 95))
                    p.setPen(QPen(QBrush(QColor(255, 255, 255, 190)), 1.3))
                    p.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.left() + fi_px, rect.top()))
                if clip.fade_out > 0.05:
                    fo_px = min(rect.width() * 0.42, clip.fade_out * self.zoom)
                    fp = QPainterPath()
                    fp.moveTo(rect.right() - fo_px, rect.top())
                    fp.lineTo(rect.right(), rect.top())
                    fp.lineTo(rect.right(), rect.bottom())
                    fp.closeSubpath()
                    p.fillPath(fp, QColor(0, 0, 0, 95))
                    p.setPen(QPen(QBrush(QColor(255, 255, 255, 190)), 1.3))
                    p.drawLine(QPointF(rect.right() - fo_px, rect.top()), QPointF(rect.right(), rect.bottom()))

                p.setBrush(Qt.BrushStyle.NoBrush)
                lbl_col = CLIP_LABEL_COLORS.get(clip.label_color, ("", "#2D76D6"))[1]
                if clip.speed_ramp != "none":
                    p.setPen(QPen(QBrush(QColor("#64D2FF")), 1.5))
                    p.drawLine(QPointF(rect.left() + 6, rect.top() + 3), QPointF(rect.right() - 6, rect.top() + 3))
                p.setPen(QPen(QBrush(QColor("#FFD60A") if sel else QColor(lbl_col)), 2.2 if sel else (1.8 if clip.label_color else 1.0)))
                p.drawRoundedRect(rect, 6, 6)

                p.setPen(QColor("#FFFFFF"))
                p.setFont(QFont("Sans Serif", 8, QFont.Weight.DemiBold))
                p.drawText(rect.adjusted(8, 2, -8, -14), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, clip.name)
                p.setPen(QColor(235, 240, 250, 220))
                p.setFont(QFont("Monospace", 7))
                p.drawText(rect.adjusted(8, 15, -8, -1), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"{clip.duration:.1f}s  {clip.speed:.2g}x")

            if self._mode == "clip_move" and self._drop_insert_idx is not None:
                ix = self._sec_to_x(layout[self._drop_insert_idx][1]) if self._drop_insert_idx < len(layout) else (self._sec_to_x(layout[-1][2]) if layout else self.HEADER_W)
                p.setPen(QPen(QColor("#FFD60A"), 3))
                p.drawLine(int(ix), self.RULER_H + self.LANE_H * 2, int(ix), self.RULER_H + self.LANE_H * 3)

            # A1 BGM with Real RMS Audio Waveform + Fade Envelope Ramps
            p.setOpacity(1.0 if self.project.track_enabled.get("A1", True) else 0.35)
            if self.project.bgm:
                bgm_dur = min(self.project.bgm.duration, self.project.total_duration())
                rect = QRectF(self._sec_to_x(0.0), self.RULER_H + self.LANE_H * 3 + 4, bgm_dur * self.zoom, self.LANE_H - 8)
                p.setBrush(QBrush(QColor("#155930")))
                p.setPen(QPen(QColor("#30D158"), 1))
                p.drawRoundedRect(rect, 6, 6)
                peaks = self.wave_cache.get_peaks(self.project.bgm.file_path, 160)
                p.setPen(QPen(QBrush(QColor(110, 231, 155, 165)), 1.6))
                cy = rect.center().y()
                bar_step = 3
                span_w = max(1.0, rect.width() - 8.0)
                wave_start = int(rect.left()) + 4
                first_bar = wave_start + max(0, math.ceil((visible.left() - wave_start) / bar_step)) * bar_step
                for wx in range(first_bar, min(int(rect.right()) - 4, visible.right() + 1), bar_step):
                    frac = (wx - (rect.left() + 4)) / span_w
                    idx = min(len(peaks) - 1, max(0, int(frac * len(peaks))))
                    hh = max(2, int(float(peaks[idx]) * (rect.height() * 0.42)))
                    p.drawLine(wx, int(cy - hh), wx, int(cy + hh))
                # Fade-In / Fade-Out visual ramps
                fi_w = min(rect.width() * 0.45, self.project.bgm.fade_in * self.zoom)
                fo_w = min(rect.width() * 0.45, self.project.bgm.fade_out * self.zoom)
                if fi_w > 2:
                    fp = QPainterPath()
                    fp.moveTo(rect.left(), rect.top())
                    fp.lineTo(rect.left() + fi_w, rect.top())
                    fp.lineTo(rect.left(), rect.bottom())
                    fp.closeSubpath()
                    p.fillPath(fp, QColor(0, 0, 0, 80))
                    p.setPen(QPen(QBrush(QColor("#A7F3D0")), 1.2))
                    p.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.left() + fi_w, rect.top()))
                if fo_w > 2:
                    fp = QPainterPath()
                    fp.moveTo(rect.right() - fo_w, rect.top())
                    fp.lineTo(rect.right(), rect.top())
                    fp.lineTo(rect.right(), rect.bottom())
                    fp.closeSubpath()
                    p.fillPath(fp, QColor(0, 0, 0, 80))
                    p.setPen(QPen(QBrush(QColor("#A7F3D0")), 1.2))
                    p.drawLine(QPointF(rect.right() - fo_w, rect.top()), QPointF(rect.right(), rect.bottom()))
                p.setPen(QColor("#FFFFFF"))
                p.setFont(QFont("Sans Serif", 8, QFont.Weight.DemiBold))
                p.drawText(rect.adjusted(8, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.project.bgm.name)

            # A2 SFX with Real RMS Audio Waveforms
            p.setOpacity(1.0 if self.project.track_enabled.get("A2", True) else 0.35)
            for sfx in self.project.sfx_list:
                rect = QRectF(self._sec_to_x(sfx.start), self.RULER_H + self.LANE_H * 4 + 4, self._item_width(sfx.duration), self.LANE_H - 8)
                if rect.right() + 2 < visible.left() or rect.left() - 2 > visible.right():
                    continue
                sel = (self.selected_type == "sfx" and self.selected_id == sfx.id)
                p.setBrush(QBrush(QColor("#2489B8") if sel else QColor("#145270")))
                p.setPen(QPen(QColor("#FFD60A") if sel else QColor("#64D2FF"), 2 if sel else 1))
                p.drawRoundedRect(rect, 6, 6)
                peaks = self.wave_cache.get_peaks(sfx.file_path, 48)
                p.setPen(QPen(QBrush(QColor(186, 230, 253, 155)), 1.4))
                cy = rect.center().y()
                span_w = max(1.0, rect.width() - 8.0)
                wave_start = int(rect.left()) + 4
                first_bar = wave_start + max(0, math.ceil((visible.left() - wave_start) / 3)) * 3
                for wx in range(first_bar, min(int(rect.right()) - 4, visible.right() + 1), 3):
                    frac = (wx - (rect.left() + 4)) / span_w
                    idx = min(len(peaks) - 1, max(0, int(frac * len(peaks))))
                    hh = max(2, int(float(peaks[idx]) * (rect.height() * 0.40)))
                    p.drawLine(wx, int(cy - hh), wx, int(cy + hh))
                p.setPen(QColor("#FFFFFF"))
                p.setFont(QFont("Sans Serif", 8, QFont.Weight.DemiBold))
                p.drawText(rect.adjusted(7, 0, -7, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, sfx.name)

            p.setOpacity(1.0)

            # In / Out Loop Range Highlight Bar on Ruler
            if self.loop_in is not None and self.loop_out is not None and self.loop_out > self.loop_in:
                lx1, lx2 = self._sec_to_x(self.loop_in), self._sec_to_x(self.loop_out)
                p.fillRect(QRectF(lx1, 0, lx2 - lx1, self.RULER_H), QColor(255, 214, 10, 65 if self.loop_enabled else 32))
                p.setPen(QPen(QColor("#FFD60A"), 2))
                p.drawLine(int(lx1), 0, int(lx2), 0)
                p.drawLine(int(lx1), 0, int(lx1), self.RULER_H)
                p.drawLine(int(lx2), 0, int(lx2), self.RULER_H)

            # Magnetic Snap Guide Line during drag
            if self._snap_guide_sec is not None and self._mode:
                sx = self._sec_to_x(self._snap_guide_sec)
                p.setPen(QPen(QBrush(QColor("#FFD60A")), 1.6, Qt.PenStyle.DashLine))
                p.drawLine(int(sx), self.RULER_H, int(sx), h)

            # Final Cut Pro Hover Skimmer Line + Floating Timecode Pill
            if self._hover_x is not None and self._hover_x > self.HEADER_W:
                p.setPen(QPen(QBrush(QColor(255, 69, 58, 145)), 1.3))
                p.drawLine(int(self._hover_x), self.RULER_H, int(self._hover_x), h)
                skim_t = self._x_to_sec(self._hover_x)
                pill = QRectF(self._hover_x - 21, self.RULER_H + 3, 42, 14)
                p.setBrush(QBrush(QColor(28, 28, 30, 215)))
                p.setPen(QColor(255, 69, 58, 165))
                p.drawRoundedRect(pill, 4, 4)
                p.setPen(QColor("#FF9F9A"))
                p.setFont(QFont("Monospace", 7, QFont.Weight.Bold))
                p.drawText(pill, Qt.AlignmentFlag.AlignCenter, f"{skim_t:04.1f}s")

            # Precision Playhead
            px = self._sec_to_x(self.current_time)
            p.setPen(QPen(QBrush(QColor("#F5F5F7") if self.dark_mode else QColor("#1D1D1F")), 1.6))
            p.drawLine(int(px), 17, int(px), h)
            cap = QRectF(px - 22, 3, 44, 15)
            p.setBrush(QBrush(QColor("#FF453A")))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(cap, 4, 4)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(QFont("Monospace", 7, QFont.Weight.Bold))
            p.drawText(cap, Qt.AlignmentFlag.AlignCenter, f"{self.current_time:04.1f}s")

        # Sticky Track Headers with Interactive On/Off Indicator Dots
        p.fillRect(0, 0, self.HEADER_W, h, hdr_bg)
        p.setPen(line_c)
        p.drawLine(self.HEADER_W, 0, self.HEADER_W, h)
        p.setPen(QColor("#8E8E93"))
        p.setFont(QFont("Sans Serif", 8, QFont.Weight.DemiBold))
        p.drawText(QRectF(0, 0, self.HEADER_W, self.RULER_H), Qt.AlignmentFlag.AlignCenter, "トラック")
        for key, label, col, y in lanes:
            en = self.project.track_enabled.get(key, True) if self.project else True
            p.setBrush(QBrush(col if en else QColor("#48484A")))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(12, y + self.LANE_H // 2 - 4, 8, 8)
            p.setPen(txt_c if en else QColor("#636366"))
            p.setFont(QFont("Sans Serif", 8, QFont.Weight.DemiBold))
            p.drawText(QRectF(27, y, self.HEADER_W - 28, self.LANE_H), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
        p.end()

    def mousePressEvent(self, event) -> None:
        if not self.project:
            return
        pos = event.position()
        kind, item_id, edge = self._hit_test(pos.x(), pos.y())
        if kind == "header_toggle" and item_id and event.button() == Qt.MouseButton.LeftButton:
            self.track_toggled.emit(item_id)
            return
        if event.button() == Qt.MouseButton.RightButton:
            if kind in ("clip", "overlay", "text", "sfx") and item_id:
                self.item_selected.emit(kind, item_id)
                menu = QMenu(self)
                if kind == "clip":
                    menu.addAction("再生位置で分割 (S)", lambda: self.context_action.emit("split"))
                    menu.addAction("開始を再生位置にカット", lambda: self.context_action.emit("trim_in"))
                    menu.addAction("終了を再生位置にカット", lambda: self.context_action.emit("trim_out"))
                    menu.addAction("フリーズフレーム挿入 (F)", lambda: self.context_action.emit("freeze"))
                    lbl_menu = menu.addMenu("クリップ色ラベル")
                    for ck, (cname, _) in CLIP_LABEL_COLORS.items():
                        lbl_menu.addAction(cname, lambda checked=False, k=ck: self.context_action.emit(f"label:{k}"))
                    menu.addSeparator()
                menu.addAction("複製 (Ctrl+D)", lambda: self.context_action.emit("duplicate"))
                menu.addAction("削除 (Del)", lambda: self.context_action.emit("delete"))
                menu.exec(event.globalPosition().toPoint())
            return
        if event.button() != Qt.MouseButton.LeftButton or kind is None:
            return
        self._press_x, self._undo_pushed = pos.x(), False
        if kind in ("ruler", "empty"):
            self._mode = "scrub"
            self.seek_requested.emit(self._snap_time(self._x_to_sec(pos.x())))
            return
        if kind == "text" and item_id:
            t = next((x for x in self.project.texts if x.id == item_id), None)
            if t:
                self.item_selected.emit("text", item_id)
                self._active_id, self._orig_a, self._orig_b = item_id, t.start, t.duration
                self._mode = "txt_l" if edge == "left" else ("txt_r" if edge == "right" else "txt_move")
        elif kind == "overlay" and item_id:
            o = next((x for x in self.project.overlays if x.id == item_id), None)
            if o:
                self.item_selected.emit("overlay", item_id)
                self._active_id, self._orig_a, self._orig_b = item_id, o.start, o.duration
                self._mode = "ov_l" if edge == "left" else ("ov_r" if edge == "right" else "ov_move")
        elif kind == "sfx" and item_id:
            s = next((x for x in self.project.sfx_list if x.id == item_id), None)
            if s:
                self.item_selected.emit("sfx", item_id)
                self._active_id, self._orig_a = item_id, s.start
                self._mode = "sfx_move"
        elif kind == "clip" and item_id:
            if self.tool_mode == "blade":
                self.blade_cut_requested.emit(item_id, self._snap_time(self._x_to_sec(pos.x())))
                return
            c = next((x for x in self.project.clips if x.id == item_id), None)
            if c:
                self.item_selected.emit("clip", item_id)
                self._active_id, self._orig_a, self._orig_b = item_id, c.trim_start, c.trim_end
                self._mode = "clip_l" if edge == "left" else ("clip_r" if edge == "right" else "clip_move")
                if self._mode == "clip_move":
                    self.seek_requested.emit(self._x_to_sec(pos.x()))

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        self._hover_x = pos.x()
        if not self._mode:
            kind, _, edge = self._hit_test(pos.x(), pos.y())
            if kind == "header_toggle":
                self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            elif edge in ("left", "right"):
                self.setCursor(QCursor(Qt.CursorShape.SizeHorCursor))
            elif kind == "clip" and self.tool_mode == "blade":
                self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
            elif kind in ("clip", "overlay", "text", "sfx"):
                self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            else:
                self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
            if pos.x() > self.HEADER_W:
                self.skim_changed.emit(self._x_to_sec(pos.x()))
            self.update()
            return
        if not self.project:
            return
        if self._mode == "scrub":
            self.seek_requested.emit(self._snap_time(self._x_to_sec(pos.x())))
            return
        dx_sec = (pos.x() - self._press_x) / self.zoom
        if abs(pos.x() - self._press_x) > 3 and not self._undo_pushed:
            self._undo_pushed = True
            self.drag_started.emit()
        if self._mode in ("txt_move", "txt_l", "txt_r") and self._active_id:
            if self._mode == "txt_move":
                self.text_updated.emit(self._active_id, self._snap_time(max(0.0, round(self._orig_a + dx_sec, 1))), self._orig_b)
            elif self._mode == "txt_l":
                et = self._orig_a + self._orig_b
                ns = max(0.0, min(et - 0.3, round(self._orig_a + dx_sec, 1)))
                self.text_updated.emit(self._active_id, ns, round(et - ns, 1))
            else:
                self.text_updated.emit(self._active_id, self._orig_a, max(0.3, round(self._orig_b + dx_sec, 1)))
        elif self._mode in ("ov_move", "ov_l", "ov_r") and self._active_id:
            if self._mode == "ov_move":
                self.overlay_updated.emit(self._active_id, self._snap_time(max(0.0, round(self._orig_a + dx_sec, 1))), self._orig_b)
            elif self._mode == "ov_l":
                et = self._orig_a + self._orig_b
                ns = max(0.0, min(et - 0.3, round(self._orig_a + dx_sec, 1)))
                self.overlay_updated.emit(self._active_id, ns, round(et - ns, 1))
            else:
                self.overlay_updated.emit(self._active_id, self._orig_a, max(0.3, round(self._orig_b + dx_sec, 1)))
        elif self._mode == "sfx_move" and self._active_id:
            self.sfx_moved.emit(self._active_id, self._snap_time(max(0.0, round(self._orig_a + dx_sec, 2))))
        elif self._mode in ("clip_l", "clip_r") and self._active_id:
            c = next((x for x in self.project.clips if x.id == self._active_id), None)
            if c:
                ds = dx_sec * c.speed * (-1 if c.reverse else 1)
                editing_source_start = (self._mode == "clip_l") != c.reverse
                if editing_source_start:
                    self.clip_trimmed.emit(c.id, max(0.0, min(self._orig_b - 0.2, round(self._orig_a + ds, 2))), self._orig_b)
                else:
                    self.clip_trimmed.emit(c.id, self._orig_a, min(c.source_duration, max(self._orig_a + 0.2, round(self._orig_b + ds, 2))))
        elif self._mode == "clip_move" and self._active_id:
            t, layout = self._x_to_sec(pos.x()), self.project.clip_layout()
            self._drop_insert_idx = next((i for i, (_, s, e) in enumerate(layout) if t < (s + e) / 2.0), len(layout))
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._mode == "clip_move" and self._active_id and self._drop_insert_idx is not None and abs(event.position().x() - self._press_x) > 10:
            self.clip_reordered.emit(self._active_id, self._drop_insert_idx)
        self._mode = self._active_id = self._drop_insert_idx = None
        self._snap_guide_sec = None
        self.update()


# =============================================================================
# Exporter & Dialog
# =============================================================================

def _atempo_chain(speed: float) -> str:
    s, parts = max(0.25, min(4.0, speed)), []
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s *= 2.0
    parts.append(f"atempo={s:.3f}")
    return ",".join(parts)


class ExportWorker(QThread):
    progress = Signal(int, str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, project: ProjectState, output_path: str, fmt: str, fps: int, crf: int) -> None:
        super().__init__()
        self.project, self.output_path, self.fmt, self.fps, self.crf = copy.deepcopy(project), output_path, fmt, fps, crf
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def _check_cancelled(self) -> None:
        if self._cancelled:
            raise RuntimeError("キャンセルしました。")

    def _run_ffmpeg(self, ff: str, args: List[str], error: str) -> None:
        self._check_cancelled()
        with subprocess.Popen(
            [ff, "-v", "error", "-nostdin", "-y", *args],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=_WIN_NO_WINDOW,
        ) as proc:
            while True:
                try:
                    _, stderr = proc.communicate(timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    if self._cancelled:
                        proc.kill()
                        proc.communicate()
                        self._check_cancelled()
        self._check_cancelled()
        if proc.returncode:
            detail = stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"{error}\n{detail}" if detail else error)

    def _publish(self, source: str) -> None:
        self._check_cancelled()
        destination = Path(self.output_path)
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as placeholder:
            staging = Path(placeholder.name)
        try:
            shutil.copy2(source, staging)
            self._check_cancelled()
            staging.replace(destination)
        finally:
            staging.unlink(missing_ok=True)

    def _build_combined_audio(self, ff: str, tmp: str, total_dur: float, out_ext: str = "m4a") -> Optional[str]:
        inputs, fparts, labels, idx, segs, any_a = [], [], [], 0, [], False
        sfx = [effect for effect in self.project.sfx_list if _sfx_is_playable(effect)] if self.project.track_enabled.get("A2", True) else []
        for i, c in enumerate(self.project.clips):
            sw = os.path.join(tmp, f"a_{i}.wav")
            if self.project.track_enabled.get("V1", True) and c.clip_type == "video" and not c.muted and c.volume > 0.01 and has_audio_stream(c.file_path):
                any_a = True
                ch = [f"atrim=start={c.trim_start:.3f}:end={c.trim_end:.3f}", "asetpts=PTS-STARTPTS"]
                if c.reverse:
                    ch.append("areverse")
                ch.extend([_atempo_chain(c.speed), f"volume={c.volume:.2f}",
                           "apad", f"atrim=duration={c.duration:.6f}"])
                cmd = ["-i", c.file_path, "-vn", "-af", ",".join(ch), "-ar", "44100", "-ac", "2", sw]
            else:
                cmd = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{c.duration:.6f}", sw]
            self._run_ffmpeg(ff, cmd, f"クリップ「{c.name}」の音声処理に失敗しました。")
            segs.append(sw)
        if any_a and segs:
            cm, lst = os.path.join(tmp, "clips_a.wav"), os.path.join(tmp, "alst.txt")
            Path(lst).write_text("\n".join("file '" + s.replace("'", "'\\''") + "'" for s in segs), encoding="utf-8")
            self._run_ffmpeg(ff, ["-f", "concat", "-safe", "0", "-i", lst, "-c:a", "pcm_s16le", cm],
                             "クリップ音声の結合に失敗しました。")
            inputs.extend(["-i", cm])
            fparts.append(f"[{idx}:a]apad=whole_dur={total_dur:.3f}[a{idx}]")
            labels.append(f"[a{idx}]")
            idx += 1
        if self.project.track_enabled.get("A1", True) and self.project.bgm and os.path.exists(self.project.bgm.file_path) and not self.project.bgm.muted and self.project.bgm.volume > 0.01:
            b = self.project.bgm
            inputs.extend(["-ss", f"{b.offset:.2f}", "-t", f"{total_dur:.3f}", "-i", b.file_path])
            bf = [f"volume={b.volume:.2f}"]
            if b.auto_ducking and sfx:
                windows = []
                for effect in sfx:
                    start = max(0.0, round(effect.start * 1000) / 1000)
                    windows.append(f"gte(t,{start:.6f})*lt(t,{start + effect.duration:.6f})")
                active = "+".join(windows)
                bf = [
                    "asetpts=PTS-STARTPTS",
                    "asetnsamples=n=256:p=0",
                    f"volume='{b.volume:.2f}*if({active},{BGM_DUCK_GAIN},1)':eval=frame",
                ]
            if b.fade_in > 0.05:
                bf.append(f"afade=t=in:st=0:d={b.fade_in:.2f}")
            if b.fade_out > 0.05 and total_dur > b.fade_out:
                bf.append(f"afade=t=out:st={max(0.0, total_dur - b.fade_out):.2f}:d={b.fade_out:.2f}")
            fparts.append(f"[{idx}:a]{','.join(bf)}[a{idx}]")
            labels.append(f"[a{idx}]")
            idx += 1
        for sf in sfx:
            inputs.extend(["-i", sf.file_path])
            ms = max(0, int(round(sf.start * 1000)))
            fparts.append(f"[{idx}:a]atrim=duration={sf.duration:.6f},asetpts=PTS-STARTPTS,volume={sf.volume:.2f},adelay={ms}:all=1[a{idx}]")
            labels.append(f"[a{idx}]")
            idx += 1
        if not labels:
            return None
        ca = ["-c:a", "libmp3lame", "-b:a", "192k"] if out_ext == "mp3" else (["-c:a", "libopus", "-b:a", "160k"] if out_ext == "opus" else ["-c:a", "aac", "-b:a", "192k"])
        out_a = os.path.join(tmp, f"final.{out_ext}")
        master = []
        if len(labels) > 1:
            master.append(f"amix=inputs={len(labels)}:duration=longest:normalize=0")
        master.append(f"atrim=duration={total_dur:.3f}")
        eq = {
            "voice_clear": "highpass=f=80,equalizer=f=2800:t=q:w=1:g=3",
            "bass_boost": "bass=f=120:g=5",
            "radio": "highpass=f=300,lowpass=f=3400",
        }.get(self.project.audio_eq)
        if eq:
            master.append(eq)
        fparts.append(f"{''.join(labels)}{','.join(master)}[aout]")
        fc = ";".join(fparts)
        self._run_ffmpeg(ff, [*inputs, "-filter_complex", fc, "-map", "[aout]", *ca, out_a],
                         "音声ミックスの書き出しに失敗しました。")
        return out_a

    def run(self) -> None:
        cache, tmp = VideoFrameCache(), tempfile.mkdtemp(prefix="cutcraft_pro_")
        proc, encoder_log, wr = None, None, None
        try:
            self._check_cancelled()
            w, h = self.project.resolution
            total, ff = self.project.total_duration(), shutil.which("ffmpeg")
            if not ff and self.fmt != "mp4":
                raise RuntimeError(f"{self.fmt.upper()}書き出しには FFmpeg が必要です。")
            if self.fmt == "mp3":
                aud = self._build_combined_audio(ff, tmp, total, out_ext="mp3")
                if not aud:
                    raise RuntimeError("書き出せる音声トラックがありません。")
                self._publish(aud)
                self.progress.emit(100, "完了")
                self.finished_ok.emit(self.output_path)
                return
            efps = min(15, self.fps) if self.fmt == "gif" else self.fps
            nframes, raw_v = max(1, int(round(total * efps))), os.path.join(tmp, "v.mkv" if self.fmt == "webm" else "v.mp4")
            if ff:
                enc = ["-c:v", "libvpx-vp9", "-crf", str(self.crf + 8), "-b:v", "0", "-pix_fmt", "yuv420p"] if self.fmt == "webm" else ["-c:v", "libx264", "-preset", "medium", "-crf", str(self.crf), "-pix_fmt", "yuv420p"]
                encoder_log = tempfile.TemporaryFile()
                proc = subprocess.Popen([ff, "-v", "error", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(efps), "-i", "-", *enc, raw_v], stdin=subprocess.PIPE, stderr=encoder_log, creationflags=_WIN_NO_WINDOW)
                try:
                    for i in range(nframes):
                        self._check_cancelled()
                        qi = composite_frame_qimage(self.project, i / float(efps), cache, preview_scale=1.0)[0].convertToFormat(QImage.Format.Format_RGBA8888)
                        rgba_arr = np.frombuffer(memoryview(qi.constBits()).tobytes()[: w * h * 4], dtype=np.uint8).reshape((h, w, 4))
                        proc.stdin.write(np.ascontiguousarray(rgba_arr[:, :, :3]).tobytes())
                        if i % max(1, efps // 4) == 0:
                            self.progress.emit(int(5 + (i / nframes) * 75), f"レンダリング中 ({i + 1}/{nframes})")
                    proc.stdin.close()
                except BrokenPipeError:
                    # FFmpeg explains the pipe failure in its stderr output.
                    pass
                while proc.poll() is None:
                    self._check_cancelled()
                    try:
                        proc.wait(timeout=0.2)
                    except subprocess.TimeoutExpired:
                        pass
                self._check_cancelled()
                if proc.returncode:
                    encoder_log.seek(0)
                    detail = encoder_log.read().decode("utf-8", errors="replace").strip()
                    raise RuntimeError(f"映像の書き出しに失敗しました。\n{detail}")
                self.progress.emit(82, "出力ファイルを作成中…")
                if self.fmt == "gif":
                    result = os.path.join(tmp, "out.gif")
                    self._run_ffmpeg(ff, ["-i", raw_v, "-vf", f"fps={efps},scale={min(640, w)}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse", result],
                                     "GIFへの変換に失敗しました。")
                else:
                    ma = self._build_combined_audio(ff, tmp, total, out_ext="opus" if self.fmt == "webm" else "m4a")
                    result = raw_v
                    if ma:
                        result = os.path.join(tmp, f"muxed.{self.fmt}")
                        self._run_ffmpeg(ff, ["-i", raw_v, "-i", ma, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "copy", result],
                                         "映像と音声の結合に失敗しました。")
            else:
                result = os.path.join(tmp, "cv_out.mp4")
                wr = cv2.VideoWriter(result, cv2.VideoWriter_fourcc(*"mp4v"), float(efps), (w, h))
                if not wr.isOpened():
                    raise RuntimeError("OpenCV VideoWriter の初期化に失敗しました。")
                for i in range(nframes):
                    self._check_cancelled()
                    qi = composite_frame_qimage(self.project, i / float(efps), cache, preview_scale=1.0)[0].convertToFormat(QImage.Format.Format_RGBA8888)
                    rgba_arr = np.frombuffer(memoryview(qi.constBits()).tobytes()[: w * h * 4], dtype=np.uint8).reshape((h, w, 4))
                    wr.write(cv2.cvtColor(rgba_arr, cv2.COLOR_RGBA2BGR))
                    if i % max(1, efps // 4) == 0:
                        self.progress.emit(int(5 + (i / nframes) * 90), f"レンダリング中 ({i + 1}/{nframes})")
                wr.release()
                wr = None
            self._publish(result)
            self.progress.emit(100, "完了")
            self.finished_ok.emit(self.output_path)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if proc is not None:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                try:
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
            if encoder_log is not None:
                encoder_log.close()
            if wr is not None:
                wr.release()
            cache.close_all()
            shutil.rmtree(tmp, ignore_errors=True)


class ExportDialog(QDialog):
    def __init__(self, project: ProjectState, parent=None) -> None:
        super().__init__(parent)
        self.project, self.worker = project, None
        self._closing = False
        self._result_path = self._error = ""
        ffmpeg_available = bool(shutil.which("ffmpeg"))
        self.setWindowTitle("書き出し")
        self.setMinimumWidth(480)
        ly = QVBoxLayout(self)
        ly.setSpacing(12)
        b = QLabel("FFmpeg 検出済み — MP4 / WebM / GIF / MP3・全トラック音声ミックス対応" if ffmpeg_available else "FFmpeg 未検出 — OpenCV でMP4映像のみ書き出し")
        b.setStyleSheet("color: #64D2FF; background: #1E2530; padding: 9px 12px; border-radius: 8px;")
        ly.addWidget(b)
        pr_row = QHBoxLayout()
        pr_row.setSpacing(5)
        for plbl, f_idx, fps_idx, q_idx in (
            ("YouTube 60p", 0, 2, 1),
            ("SNS軽量 MP4", 0, 0, 3),
            ("シネマ 24p", 0, 1, 0),
            ("GIF アニメ", 2, 0, 2),
            ("音声 MP3", 3, 0, 1),
        ):
            if f_idx != 0 and not ffmpeg_available:
                continue
            pb = QPushButton(plbl)
            pb.setObjectName("GhostBtn")
            pb.clicked.connect(lambda checked=False, fi=f_idx, fpsi=fps_idx, qi=q_idx: (self.fmt_c.setCurrentIndex(fi), self.fps_c.setCurrentIndex(fpsi), self.q_c.setCurrentIndex(qi)))
            pr_row.addWidget(pb)
        ly.addLayout(pr_row)
        fm = QFormLayout()
        self.fmt_c = QComboBox()
        if ffmpeg_available:
            self.fmt_c.addItems(["MP4 (H.264 + AAC)", "WebM (VP9 + Opus)", "アニメーション GIF", "音声のみ (MP3)"])
        else:
            self.fmt_c.addItem("MP4 (映像のみ)")
        fm.addRow("形式:", self.fmt_c)
        pr = QHBoxLayout()
        base = Path.home() / "Desktop" if (Path.home() / "Desktop").exists() else Path.home()
        self.pe = QLineEdit(str(base / "cutcraft_output.mp4"))
        bb = QPushButton("選択...")
        bb.clicked.connect(self._browse)
        pr.addWidget(self.pe)
        pr.addWidget(bb)
        fm.addRow("保存先:", pr)
        self.fps_c = QComboBox()
        self.fps_c.addItems(["30 fps", "24 fps", "60 fps"])
        fm.addRow("フレームレート:", self.fps_c)
        self.q_c = QComboBox()
        self.q_c.addItems(["最高画質 (CRF 16)", "高画質 (CRF 19)", "標準 (CRF 22)", "軽量 (CRF 27)"])
        self.q_c.setCurrentIndex(1)
        fm.addRow("画質:", self.q_c)
        ly.addLayout(fm)
        self.st = QLabel("準備完了")
        ly.addWidget(self.st)
        self.pb = QProgressBar()
        ly.addWidget(self.pb)
        br = QHBoxLayout()
        br.addStretch()
        self.bc = QPushButton("キャンセル")
        self.bc.clicked.connect(self.reject)
        self.bs = QPushButton("書き出し")
        self.bs.setObjectName("PrimaryBtn")
        self.bs.clicked.connect(self._start)
        br.addWidget(self.bc)
        br.addWidget(self.bs)
        ly.addLayout(br)
        self.fmt_c.currentIndexChanged.connect(self._format_changed)
        self.q_c.setEnabled(ffmpeg_available)

    def _fmt(self) -> str:
        return ["mp4", "webm", "gif", "mp3"][self.fmt_c.currentIndex()]

    def _format_changed(self) -> None:
        fmt = self._fmt()
        path = Path(self.pe.text().strip())
        if path.name and not path.is_dir():
            self.pe.setText(str(path.with_suffix(f".{fmt}")))
        self.fps_c.setEnabled(fmt in ("mp4", "webm"))
        self.q_c.setEnabled(fmt in ("mp4", "webm"))

    def _browse(self) -> None:
        ext = self._fmt()
        p, _ = QFileDialog.getSaveFileName(self, "保存先", self.pe.text(), f"*.{ext}",
                                          options=QFileDialog.Option.DontConfirmOverwrite)
        if p:
            self.pe.setText(str(Path(p).with_suffix(f".{ext}")))

    def _start(self) -> None:
        raw_path = self.pe.text().strip()
        try:
            path = Path(raw_path).expanduser()
        except RuntimeError:
            self.st.setText("有効な保存先のファイル名を入力してください。")
            return
        if not raw_path or path.is_dir() or not path.parent.is_dir():
            self.st.setText("有効な保存先のファイル名を入力してください。")
            return
        path = path.with_suffix(f".{self._fmt()}")
        if path.exists() and QMessageBox.question(
            self, "上書き確認", f"既存のファイルを上書きしますか？\n{path}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        self.pe.setText(str(path))
        self._result_path = self._error = ""
        self.bs.setEnabled(False)
        self.pb.setValue(0)
        self.st.setText("書き出しを開始しています…")
        self.worker = ExportWorker(self.project, str(path), self._fmt(), [30, 24, 60][self.fps_c.currentIndex()], [16, 19, 22, 27][self.q_c.currentIndex()])
        self.worker.progress.connect(self._update_progress)
        self.worker.finished_ok.connect(self._export_succeeded)
        self.worker.failed.connect(self._export_failed)
        self.worker.finished.connect(self._export_stopped)
        self.worker.start()

    def _update_progress(self, value: int, message: str) -> None:
        if not self._closing:
            self.pb.setValue(value)
            self.st.setText(message)

    def _export_succeeded(self, path: str) -> None:
        self._result_path = path

    def _export_failed(self, message: str) -> None:
        self._error = message

    def _export_stopped(self) -> None:
        self.worker.deleteLater()
        self.worker = None
        if self._closing:
            super().reject()
        elif self._result_path:
            QMessageBox.information(self, "書き出し完了", f"保存しました:\n{self._result_path}")
            self.accept()
        else:
            self.bs.setEnabled(True)
            self.st.setText("書き出しに失敗しました。")
            QMessageBox.warning(self, "書き出しエラー", self._error)

    def reject(self) -> None:
        if self.worker is not None:
            self._closing = True
            self.worker.cancel()
            self.st.setText("キャンセルしています…")
            self.bc.setEnabled(False)
            return
        super().reject()


def make_inset_group(title: str) -> Tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("InsetGroup")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(12, 10, 12, 11)
    lay.setSpacing(8)
    hdr = QLabel(title)
    hdr.setObjectName("GroupTitle")
    lay.addWidget(hdr)
    return card, lay


def project_media_references(project: ProjectState):
    for clip in project.clips:
        if clip.clip_type in ("video", "image") or (clip.clip_type == "freeze" and clip.file_path):
            yield clip, "file_path"
        if clip.filters.lut_path:
            yield clip.filters, "lut_path"
    for item in (*project.overlays, *project.sfx_list):
        yield item, "file_path"
    if project.bgm:
        yield project.bgm, "file_path"


def project_missing_media(project: ProjectState) -> Dict[str, List[Tuple[object, str]]]:
    missing: Dict[str, List[Tuple[object, str]]] = {}
    for item, attr in project_media_references(project):
        path = getattr(item, attr)
        if path and not Path(path).is_file():
            missing.setdefault(path, []).append((item, attr))
    return missing


class RelinkMediaDialog(QDialog):
    def __init__(self, missing: Dict[str, List[Tuple[object, str]]], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("素材を再リンク")
        self.resize(650, 350)
        self.replacements: Dict[str, str] = {}
        self.items_by_path: Dict[str, QListWidgetItem] = {}
        layout = QVBoxLayout(self)
        hint = QLabel("見つからない素材があります。新しい場所を指定すると、タイムラインの編集を引き継げます。")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.missing_list = QListWidget()
        for path in missing:
            item = QListWidgetItem(path)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.missing_list.addItem(item)
            self.items_by_path[path] = item
        self.missing_list.setCurrentRow(0)
        self.missing_list.itemDoubleClicked.connect(lambda _: self._choose_file())
        layout.addWidget(self.missing_list)

        actions = QHBoxLayout()
        for label, action in (("ファイルを選択…", self._choose_file), ("同じ名前をフォルダで探す…", self._search_folder)):
            button = QPushButton(label)
            button.clicked.connect(action)
            actions.addWidget(button)
        layout.addLayout(actions)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        controls = QHBoxLayout()
        controls.addStretch()
        cancel = QPushButton("キャンセル")
        cancel.clicked.connect(self.reject)
        controls.addWidget(cancel)
        self.apply_button = QPushButton()
        self.apply_button.clicked.connect(self.accept)
        controls.addWidget(self.apply_button)
        layout.addLayout(controls)
        self._refresh_status()

    def _missing_paths(self):
        return self.items_by_path.keys() - self.replacements.keys()

    def _refresh_status(self) -> None:
        count = len(self._missing_paths())
        self.summary.setText(f"再リンク {len(self.replacements)}件  ・  未接続 {count}件")
        self.apply_button.setText("適用して続ける" if self.replacements else "未接続のまま続ける")

    def _set_replacement(self, old_path: str, new_path: str) -> None:
        self.replacements[old_path] = new_path
        item = self.items_by_path[old_path]
        item.setText(f"再リンク済み  {new_path}")
        item.setToolTip(f"{old_path}\n→ {new_path}")
        self._refresh_status()

    def _choose_file(self) -> None:
        item = self.missing_list.currentItem()
        if item is None:
            return
        old_path = item.data(Qt.ItemDataRole.UserRole)
        name = PurePosixPath(old_path.replace("\\", "/")).name
        path, _ = QFileDialog.getOpenFileName(self, f"素材を探す — {name}")
        if path:
            self._set_replacement(old_path, path)

    def _search_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "移動先のフォルダを選択")
        if not folder:
            return
        names: Dict[str, List[str]] = {}
        for path in self._missing_paths():
            name = PurePosixPath(path.replace("\\", "/")).name
            names.setdefault(name, []).append(path)
        before = len(self.replacements)
        for name, paths in names.items():
            candidate = Path(folder) / name
            if len(paths) == 1 and candidate.is_file():
                self._set_replacement(paths[0], str(candidate))
        if len(self.replacements) == before:
            self.summary.setText("一致するファイルがありません。ファイル単位で選択できます。")


# =============================================================================
# Main Window — Flagship Apple Final Cut Pro / macOS HIG Studio
# =============================================================================

class CutCraftProWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("CutCraft Pro")
        available = self.screen().availableGeometry()
        self.resize(min(1540, available.width() - 20), min(950, available.height() - 48))
        self.move(available.center() - QPoint(self.width() // 2, self.height() // 2))
        self.setAcceptDrops(True)

        self._id_counter = 1
        self.project = ProjectState()
        self._project_path: Optional[Path] = None
        self.cache = VideoFrameCache()
        self.wave_cache = AudioWaveformCache()
        self.audio = LiveAudioPreview(self)
        self.builtin_assets = scan_builtin_assets()
        self._asset_icons: Dict[str, QIcon] = {}
        self.undo_stack: List[Tuple[ProjectState, Optional[str], Optional[str]]] = []
        self.redo_stack: List[Tuple[ProjectState, Optional[str], Optional[str]]] = []
        self._edit_group = None

        self.dark_mode = True
        self.accent_name = "Apple Blue"
        self.current_time, self.is_playing, self.play_speed, self.shuttle_dir = 1.2, False, 1.0, 1
        self.muted_preview = self.show_safe_area = self.bypass_grade = False
        self.split_compare = False
        self.skimmer_enabled = True
        self._skim_time: Optional[float] = None
        self._last_skim_render = 0.0
        self.loop_in: Optional[float] = None
        self.loop_out: Optional[float] = None
        self.loop_enabled = False
        self.tool_mode = "select"
        self.preview_scale = 0.58
        self._copied_attrs: Optional[Dict] = None
        self._cinema_focus = False
        self.snap_enabled = True
        self.selected_type: Optional[str] = None
        self.selected_id: Optional[str] = None
        self._active_asset_cat = "すべて"
        self._last_tick = 0.0
        self._updating_ui = False

        self.play_timer = QTimer(self)
        self.play_timer.setInterval(33)
        self.play_timer.timeout.connect(self._on_play_tick)

        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(60000)
        self.autosave_timer.timeout.connect(self._autosave)
        self.autosave_timer.start()

        self._build_ui()
        self._apply_theme()
        self._bind_shortcuts()
        self._apply_template("youtube", confirm=False)
        self.undo_stack.clear()
        self._sync_history_buttons()
        QApplication.instance().focusChanged.connect(self._finish_property_edit)
        for control in (self.preview_label, self.color_wheel, self.tone_curve):
            control.installEventFilter(self)
        if AUTOSAVE_PATH.is_file():
            self.statusBar().showMessage("自動保存があります。メニューの「自動保存から復元」から開けます。", 8000)

    def _uid(self, prefix: str) -> str:
        v = f"{prefix}_{self._id_counter}"
        self._id_counter += 1
        return v

    def _history_snapshot(self):
        return copy.deepcopy(self.project), self.selected_type, self.selected_id

    def _sync_history_buttons(self) -> None:
        self.btn_undo.setEnabled(bool(self.undo_stack))
        self.btn_redo.setEnabled(bool(self.redo_stack))

    def _finish_property_edit(self) -> None:
        self._edit_group = None

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
                            QEvent.Type.MouseButtonRelease, QEvent.Type.Wheel):
            self._finish_property_edit()
        return super().eventFilter(watched, event)

    def _record_property_edit(self) -> None:
        control = self.sender()
        typing = isinstance(control, (QLineEdit, QTextEdit))
        dragging = isinstance(control, QSlider) and control.isSliderDown()
        canvas = isinstance(control, (PreviewLabel, ColorWheelWidget, ToneCurveWidget))
        group = (control, self.selected_type, self.selected_id) if typing or dragging or canvas else None
        if group is None or self._edit_group != group:
            self._push_undo()
            self._edit_group = group

    def _push_undo(self) -> None:
        self._finish_property_edit()
        self.undo_stack.append(self._history_snapshot())
        if len(self.undo_stack) > 50:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._sync_history_buttons()

    def _restore_history(self, source, destination) -> None:
        if not source:
            return
        self._finish_property_edit()
        destination.append(self._history_snapshot())
        self.project, self.selected_type, self.selected_id = source.pop()
        self.current_time = min(self.current_time, self.project.total_duration())
        self._skim_time = None
        self._refresh_all()
        self.audio.sync_playback(self.project, self.current_time, self.is_playing, self.muted_preview)

    def _undo(self) -> None:
        self._restore_history(self.undo_stack, self.redo_stack)

    def _redo(self) -> None:
        self._restore_history(self.redo_stack, self.undo_stack)

    def _project_json(self) -> bytes:
        return json.dumps(asdict(self.project), ensure_ascii=False, indent=2).encode("utf-8")

    @staticmethod
    def _write_project_file(path: Path, payload: bytes) -> None:
        target = QSaveFile(str(path))
        if not target.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(target.errorString())
        if target.write(payload) != len(payload):
            target.cancelWriting()
            raise OSError(target.errorString())
        if not target.commit():
            raise OSError(target.errorString())

    def _autosave(self) -> bool:
        payload = self._project_json()
        if payload in (self._saved_project, self._autosaved_project):
            return True
        try:
            self._write_project_file(AUTOSAVE_PATH, payload)
        except OSError as exc:
            self.statusBar().showMessage(f"自動保存に失敗しました: {exc}", 5000)
            return False
        self._autosaved_project = payload
        return True

    def _apply_theme(self) -> None:
        a, ah = APPLE_ACCENTS[self.accent_name]
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_apple_qss(a, ah, dark=self.dark_mode))
        ic = "#E5E5EA" if self.dark_mode else "#1D1D1F"
        play_ic = "#141416" if self.dark_mode else "#FFFFFF"
        self.btn_toggle_left.setIcon(AppleIcons.get("sidebar_left", ic, 17))
        self.btn_toggle_right.setIcon(AppleIcons.get("sidebar_right", ic, 17))
        self.btn_undo.setIcon(AppleIcons.get("undo", ic, 16))
        self.btn_redo.setIcon(AppleIcons.get("redo", ic, 16))
        self.btn_cmd.setIcon(AppleIcons.get("search", ic, 15))
        self.btn_export.setIcon(AppleIcons.get("export", "#FFFFFF", 15))
        self.btn_home.setIcon(AppleIcons.get("skip_back", ic, 15))
        self.btn_pf.setIcon(AppleIcons.get("step_back", ic, 15))
        self.btn_nf.setIcon(AppleIcons.get("step_fwd", ic, 15))
        self.play_btn.setIcon(AppleIcons.get("pause" if self.is_playing else "play", play_ic, 16))
        self.btn_mute_prev.setIcon(AppleIcons.get("mute" if self.muted_preview else "volume", ic, 16))
        self.btn_snap.setIcon(AppleIcons.get("camera", ic, 15))
        self.btn_tl_split.setIcon(AppleIcons.get("scissors", ic, 15))
        self.btn_tl_mark.setIcon(AppleIcons.get("bookmark", ic, 15))
        self.btn_tl_del.setIcon(AppleIcons.get("trash", "#FF453A", 15))
        for idx, iname in enumerate(("library", "film", "pip", "text", "music")):
            b = self.rail_group.button(idx)
            if b:
                b.setIcon(AppleIcons.get(iname, "#FFFFFF" if b.isChecked() else ic, 18))
        self._refresh_timeline()

    def _toggle_dark_light(self) -> None:
        self.dark_mode = not self.dark_mode
        self._apply_theme()

    def _switch_accent(self, name: str) -> None:
        self.accent_name = name
        self._apply_theme()

    def _open_command_palette(self) -> None:
        cmds: List[Tuple[str, str, Callable]] = [
            ("動画を書き出し (MP4 / WebM / GIF / MP3)", "Export", self._open_export),
            ("BGMビート自動検出 (マーカー一括配置)", "Beat Sync", self._auto_detect_bgm_beats),
            ("ビートに合わせてクリップ一括自動カット", "Auto Cut", self._auto_cut_to_beats),
            ("3チャンネル・オーディオミキサーを開く", "Mixer", lambda: AudioMixerDialog(self).exec()),
            ("台本からテロップを一括生成", "Script → T1", self._open_script_telop_dialog),
            ("自動カラー補正 (Auto Balance)", "Auto Grade", self._auto_balance_color),
            ("✨ ワンクリック自動演出ウィザード", "Magic Edit", self._open_auto_edit_wizard),
            ("サムネイルスタジオ (1280×720 PNG生成)", "Thumbnail", self._open_thumbnail_studio),
            ("ストーリーボード表示 (カード並び替え)", "Storyboard", lambda: StoryboardDialog(self).exec()),
            ("シーン変化を自動検出してマーカー配置", "Scene Cut", self._detect_scene_cuts),
            ("YouTubeチャプター一覧をクリップボードへ出力", "Chapters", self._export_youtube_chapters),
            ("チャンネル透かし文字を設定", "Watermark", self._set_channel_watermark),
            ("効果音シンセスタジオ (WAV自動合成)", "SFX Synth", lambda: SfxSynthDialog(self).exec()),
            ("オフラインBGM自動作曲スタジオ (WAV生成)", "BGM Studio", lambda: BgmComposerDialog(self).exec()),
            ("写真からスライドショー動画を自動作成", "Slideshow", self._build_photo_slideshow),
            ("3D LUT (.cube) カラーファイルを読み込み", "3D LUT", self._load_cube_lut_dialog),
            ("選択クリップを逆再生ブーメラン複製", "Boomerang", self._duplicate_boomerang),
            ("動画プログレスバー切替 (Shorts/解説向け)", "Progress Bar", self._cycle_progress_bar),
            ("ワークスペース: カラーグレーディング特化", "Workspace", lambda: self.ws_combo.setCurrentIndex(1)),
            ("ワークスペース: タイムライン集中モード", "Workspace", lambda: self.ws_combo.setCurrentIndex(2)),
            ("プロジェクト統計・メディア診断を表示", "Analytics", lambda: ProjectStatsDialog(self).exec()),
            ("集中シネマプレビュー ON/OFF", "F11", lambda: self.btn_focus.setChecked(not self.btn_focus.isChecked())),
            ("2.39:1 シネマ黒帯 ON/OFF", "Letterbox", lambda: self.act_cinema.setChecked(not self.act_cinema.isChecked())),
            ("クリップの色補正・エフェクト属性をコピー", "Ctrl+Shift+C", self._copy_clip_attributes),
            ("クリップへ属性をペースト", "Ctrl+Shift+V", self._paste_clip_attributes),
            ("自動保存から前回のセッションを復元", "Recover", self._restore_autosave),
            ("BGM自動ダッキング ON/OFF", "Audio", self._toggle_bgm_ducking),
            ("ブレードツール (クリック即分割)", "B", lambda: self._set_tool_mode("blade")),
            ("選択ツールに戻す", "A", lambda: self._set_tool_mode("select")),
            ("Before/After ワイプ比較 ON/OFF", "W", lambda: self.btn_compare.setChecked(not self.btn_compare.isChecked())),
            ("ライブホバースキマー ON/OFF", "Shift+S", lambda: self.btn_skim_tl.setChecked(not self.btn_skim_tl.isChecked())),
            ("再生位置にオーバーレイキーフレーム追加", "◆ Keyframe", self._add_overlay_keyframe),
            ("ループ範囲: イン点 (I) / アウト点 (O)", "Loop In", self._set_loop_in),
            ("ループ範囲を解除", "Alt+X", self._clear_loop_range),
            ("再生位置でクリップを分割", "S", self._split_clip_at_playhead),
            ("フリーズフレームを挿入 (2秒)", "F", self._insert_freeze_frame),
            ("マーカーを追加", "M", self._add_marker),
            ("次のマーカーへジャンプ", "]", lambda: self._jump_marker(1)),
            ("外観切替: ダーク / ライトモード", "Appearance", self._toggle_dark_light),
            ("テンプレート: YouTube OP〜本編〜ED", "Template", lambda: self._apply_template("youtube")),
            ("テンプレート: 縦動画ショート (9:16)", "Template", lambda: self._apply_template("shorts")),
            ("テンプレート: シネマVlog", "Template", lambda: self._apply_template("cinema")),
            ("カラープリセット: シネマ", "Color", lambda: self._apply_filter_preset("シネマ")),
            ("カラープリセット: ティール&オレンジ", "Color", lambda: self._apply_filter_preset("ティール&オレンジ")),
            ("タイムライン全体表示", "Zoom Fit", self._fit_timeline_zoom),
            ("静止画をPNG保存", "Snapshot", self._save_snapshot),
            ("ショートカット一覧を表示", "?", self._show_help),
            ("プロジェクトを保存", "Save JSON", self._save_project),
        ]
        dlg = CommandPaletteDialog(cmds, self)
        geo = self.geometry()
        dlg.move(geo.center().x() - dlg.width() // 2, geo.top() + 90)
        dlg.exec()

    # -------------------------------------------------------------------------
    # Build Flagship Apple UI
    # -------------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget()
        rl = QVBoxLayout(root)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        self.setCentralWidget(root)

        # 1) Unified macOS Toolbar (52px)
        top = QFrame()
        top.setObjectName("TopBar")
        top.setFixedHeight(52)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 0, 14, 0)
        tl.setSpacing(6)

        self.btn_toggle_left = QPushButton()
        self.btn_toggle_left.setObjectName("GhostBtn")
        self.btn_toggle_left.setCheckable(True)
        self.btn_toggle_left.setChecked(True)
        self.btn_toggle_left.setToolTip("左ブラウザを表示/非表示")
        self.btn_toggle_left.toggled.connect(lambda c: self.left_drawer.setVisible(c))
        tl.addWidget(self.btn_toggle_left)

        brand = QLabel("CutCraft Pro")
        brand.setStyleSheet("font-size: 15px; font-weight: 700; letter-spacing: -0.2px;")
        tl.addWidget(brand)

        self.btn_undo = QPushButton()
        self.btn_undo.setObjectName("GhostBtn")
        self.btn_undo.setToolTip("元に戻す (Ctrl+Z)")
        self.btn_undo.clicked.connect(self._undo)
        self.btn_redo = QPushButton()
        self.btn_redo.setObjectName("GhostBtn")
        self.btn_redo.setToolTip("やり直す (Ctrl+Y)")
        self.btn_redo.clicked.connect(self._redo)
        tl.addWidget(self.btn_undo)
        tl.addWidget(self.btn_redo)

        tl.addStretch(1)

        # Center Apple Segmented Action Capsule
        seg = QFrame()
        seg.setObjectName("SegmentedBar")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(4, 3, 4, 3)
        sl.setSpacing(2)

        b_tpl = QPushButton("テンプレート ▾")
        b_tpl.setObjectName("SegBtn")
        tm = QMenu(self)
        tm.addAction("YouTube OP〜本編〜ED", lambda: self._apply_template("youtube"))
        tm.addAction("縦動画ショート (9:16)", lambda: self._apply_template("shorts"))
        tm.addAction("シネマVlog（黒帯＋フィルム粒子）", lambda: self._apply_template("cinema"))
        tm.addSeparator()
        tm.addAction("空のプロジェクト", lambda: self._apply_template("empty"))
        b_tpl.setMenu(tm)
        sl.addWidget(b_tpl)

        b_video = QPushButton("動画を追加")
        b_video.setObjectName("SegBtn")
        b_video.clicked.connect(self._import_videos_dialog)
        sl.addWidget(b_video)

        b_add = QPushButton("追加 ▾")
        b_add.setObjectName("SegBtn")
        add_menu = QMenu(b_add)
        add_menu.addAction("画像・PiP動画…", self._import_overlay_dialog)
        add_menu.addAction("字幕", self._add_text_overlay)
        add_menu.addAction("BGM…", self._import_bgm_dialog)
        add_menu.addAction("効果音…", self._import_sfx_dialog)
        b_add.setMenu(add_menu)
        sl.addWidget(b_add)
        tl.addWidget(seg)

        tl.addStretch(1)

        # Right macOS Controls
        self.btn_cmd = QPushButton()
        self.btn_cmd.setObjectName("GhostBtn")
        self.btn_cmd.setToolTip("コマンド検索 (Ctrl+K)")
        self.btn_cmd.clicked.connect(self._open_command_palette)
        tl.addWidget(self.btn_cmd)

        self.aspect_combo = QComboBox()
        self.aspect_combo.addItems(list(ASPECT_PRESETS.keys()))
        self.aspect_combo.currentTextChanged.connect(self._on_aspect_changed)
        tl.addWidget(self.aspect_combo)

        b_file = QPushButton("メニュー ▾")
        b_file.setObjectName("GhostBtn")
        fm = QMenu(self)
        for label, handler, shortcut in (
            ("プロジェクトを保存", self._save_project, QKeySequence.StandardKey.Save),
            ("名前を付けて保存…", self._save_project_as, QKeySequence.StandardKey.SaveAs),
            ("プロジェクトを開く…", self._load_project, QKeySequence.StandardKey.Open),
        ):
            action = fm.addAction(label, handler)
            action.setShortcut(QKeySequence(shortcut))
            self.addAction(action)
        fm.addAction("自動保存から復元…", self._restore_autosave)
        fm.addAction("素材を再リンク…", self._relink_current_project)
        fm.addSeparator()
        acc_m = fm.addMenu("アクセントカラー")
        for aname in APPLE_ACCENTS.keys():
            acc_m.addAction(aname, lambda checked=False, n=aname: self._switch_accent(n))
        fm.addAction("ダーク / ライト外観切替", self._toggle_dark_light)
        fm.addSeparator()
        fm.addAction("使い方ガイド", self._show_help)
        b_file.setMenu(fm)
        tl.addWidget(b_file)

        self.btn_toggle_right = QPushButton()
        self.btn_toggle_right.setObjectName("GhostBtn")
        self.btn_toggle_right.setCheckable(True)
        self.btn_toggle_right.setChecked(True)
        self.btn_toggle_right.setToolTip("右インスペクターを表示/非表示")
        self.btn_toggle_right.toggled.connect(lambda c: self.right_inspector.setVisible(c))
        tl.addWidget(self.btn_toggle_right)

        self.ws_combo = QComboBox()
        self.ws_combo.addItems(["編集モード", "カラー特化", "タイムライン集中"])
        self.ws_combo.setFixedWidth(122)
        self.ws_combo.setToolTip("用途に合わせてワークスペース配置を一瞬で切替")
        self.ws_combo.currentIndexChanged.connect(self._apply_workspace_layout)
        tl.addWidget(self.ws_combo)

        b_studio = QPushButton("スタジオ ▾")
        b_studio.setObjectName("GhostBtn")
        b_studio.setToolTip("自動演出・サムネイル・ストーリーボード・音声合成などのクリエイタースタジオ")
        sm = QMenu(self)
        sm.addAction("✨ ワンクリック自動演出ウィザード", self._open_auto_edit_wizard)
        sm.addAction("サムネイルスタジオ (1280×720)", self._open_thumbnail_studio)
        sm.addAction("ストーリーボード表示", lambda: StoryboardDialog(self).exec())
        sm.addSeparator()
        sm.addAction("効果音シンセスタジオ (WAV合成)", lambda: SfxSynthDialog(self).exec())
        sm.addAction("オフラインBGM自動作曲スタジオ", lambda: BgmComposerDialog(self).exec())
        sm.addAction("写真からスライドショー自動作成", self._build_photo_slideshow)
        sm.addSeparator()
        sm.addAction("YouTubeチャプター一覧をコピー", self._export_youtube_chapters)
        sm.addAction("チャンネル透かし文字を設定", self._set_channel_watermark)
        sm.addAction("プロジェクト統計・診断", lambda: ProjectStatsDialog(self).exec())
        b_studio.setMenu(sm)
        tl.addWidget(b_studio)

        self.btn_export = QPushButton(" 書き出し")
        self.btn_export.setObjectName("PrimaryBtn")
        self.btn_export.clicked.connect(self._open_export)
        tl.addWidget(self.btn_export)

        rl.addWidget(top)

        # 2) Workspace
        body = QWidget()
        bl = QHBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        self.icon_rail = self._build_icon_rail()
        bl.addWidget(self.icon_rail)

        self.v_split = QSplitter(Qt.Orientation.Vertical)
        self.v_split.setContentsMargins(8, 8, 8, 8)
        self.h_split = QSplitter(Qt.Orientation.Horizontal)
        v_split, h_split = self.v_split, self.h_split

        self.left_drawer = self._build_left_drawer()
        self.right_inspector = self._build_right_inspector()
        h_split.addWidget(self.left_drawer)
        h_split.addWidget(self._build_center_viewer())
        h_split.addWidget(self.right_inspector)
        h_split.setSizes([285, 795, 370])

        v_split.addWidget(h_split)
        self.timeline_panel = self._build_timeline_panel()
        v_split.addWidget(self.timeline_panel)
        v_split.setStretchFactor(0, 1)
        v_split.setStretchFactor(1, 0)
        v_split.setSizes([600, 340])

        bl.addWidget(v_split, 1)
        rl.addWidget(body, 1)

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage(f"オフライン動作  •  内蔵フリー素材 {len(self.builtin_assets)} 点  •  Ctrl+K でコマンド検索  •  トラック左の丸で表示/ミュート切替")

    def _build_icon_rail(self) -> QWidget:
        rail = QFrame()
        rail.setObjectName("IconRail")
        rail.setFixedWidth(64)
        rl = QVBoxLayout(rail)
        rl.setContentsMargins(0, 10, 0, 10)
        rl.setSpacing(4)
        self.rail_group = QButtonGroup(self)
        self.rail_group.setExclusive(True)
        for idx, text in enumerate(("素材", "映像", "PiP", "字幕", "音声")):
            b = QPushButton(text)
            b.setObjectName("RailBtn")
            b.setIconSize(QSize(18, 18))
            b.setCheckable(True)
            if idx == 0:
                b.setChecked(True)
            b.clicked.connect(lambda checked=False, i=idx: (self.left_stack.setCurrentIndex(i), self.left_drawer.setVisible(True), self.btn_toggle_left.setChecked(True), self._apply_theme()))
            self.rail_group.addButton(b, idx)
            rl.addWidget(b)
        rl.addStretch()
        return rail

    def _build_left_drawer(self) -> QWidget:
        card = QFrame()
        card.setObjectName("PanelCard")
        card.setMinimumWidth(265)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 12, 12, 12)
        self.left_stack = QStackedWidget()
        lay.addWidget(self.left_stack)

        # Page 0: Visual Free Assets Library
        p0 = QWidget()
        l0 = QVBoxLayout(p0)
        l0.setContentsMargins(0, 0, 0, 0)
        l0.setSpacing(9)
        hdr = QLabel("フリー素材ライブラリ")
        hdr.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        l0.addWidget(hdr)

        self.asset_search = QLineEdit()
        self.asset_search.setObjectName("SearchField")
        self.asset_search.setPlaceholderText("素材を検索")
        self.asset_search.textChanged.connect(self._populate_asset_list)
        l0.addWidget(self.asset_search)

        seg_f = QFrame()
        seg_f.setObjectName("AssetFilters")
        sf_l = QHBoxLayout(seg_f)
        sf_l.setContentsMargins(3, 3, 3, 3)
        sf_l.setSpacing(2)
        self.chip_group = QButtonGroup(self)
        self.chip_group.setExclusive(True)
        for idx, cname in enumerate(("すべて", "映像", "スタンプ", "BGM", "SE")):
            cb = QPushButton(cname)
            cb.setObjectName("SegBtn")
            cb.setCheckable(True)
            if idx == 0:
                cb.setChecked(True)
            cb.clicked.connect(lambda checked=False, c=cname: self._on_asset_chip(c))
            self.chip_group.addButton(cb, idx)
            sf_l.addWidget(cb)
        l0.addWidget(seg_f)

        self.asset_list = QListWidget()
        self.asset_list.setViewMode(QListView.ViewMode.IconMode)
        self.asset_list.setResizeMode(QListView.ResizeMode.Adjust)
        self.asset_list.setMovement(QListView.Movement.Static)
        self.asset_list.setIconSize(QSize(84, 47))
        self.asset_list.setGridSize(QSize(106, 84))
        self.asset_list.setWordWrap(True)
        self.asset_list.itemDoubleClicked.connect(lambda _: self._insert_selected_builtin_asset())
        l0.addWidget(self.asset_list, 1)

        ab = QHBoxLayout()
        ab.setSpacing(6)
        self.btn_asset_audition = QPushButton("試聴")
        self.btn_asset_audition.setToolTip("BGM・効果音を試聴")
        self.btn_asset_audition.clicked.connect(self._audition_selected_asset)
        self.btn_asset_add = QPushButton("タイムラインに追加")
        self.btn_asset_add.setObjectName("PrimaryBtn")
        self.btn_asset_add.clicked.connect(self._insert_selected_builtin_asset)
        ab.addWidget(self.btn_asset_audition, 1)
        ab.addWidget(self.btn_asset_add, 2)
        self.asset_list.currentItemChanged.connect(self._sync_asset_actions)
        l0.addLayout(ab)
        self.left_stack.addWidget(p0)

        # Page 1: Clips
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(0, 0, 0, 0)
        l1.setSpacing(8)
        r1 = QHBoxLayout()
        b_v = QPushButton("動画を追加")
        b_v.setObjectName("PrimaryBtn")
        b_v.clicked.connect(self._import_videos_dialog)
        b_d = QPushButton("デモ")
        b_d.clicked.connect(lambda: self._add_demo_clip())
        r1.addWidget(b_v, 2)
        r1.addWidget(b_d, 1)
        l1.addLayout(r1)
        self.clip_list = QListWidget()
        self.clip_list.currentRowChanged.connect(self._on_clip_list_selected)
        l1.addWidget(self.clip_list)
        self.left_stack.addWidget(p1)

        # Page 2: PiP
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        l2.setContentsMargins(0, 0, 0, 0)
        l2.setSpacing(8)
        b_o = QPushButton("画像 / ワイプ動画を追加")
        b_o.setObjectName("PrimaryBtn")
        b_o.clicked.connect(self._import_overlay_dialog)
        l2.addWidget(b_o)
        self.overlay_list = QListWidget()
        self.overlay_list.currentRowChanged.connect(self._on_overlay_list_selected)
        l2.addWidget(self.overlay_list)
        self.left_stack.addWidget(p2)

        # Page 3: Subtitles
        p3 = QWidget()
        l3 = QVBoxLayout(p3)
        l3.setContentsMargins(0, 0, 0, 0)
        l3.setSpacing(8)
        b_t = QPushButton("字幕を追加")
        b_t.setObjectName("PrimaryBtn")
        b_t.clicked.connect(self._add_text_overlay)
        l3.addWidget(b_t)
        sr = QHBoxLayout()
        b_si = QPushButton("SRT読込")
        b_si.clicked.connect(self._import_srt)
        b_so = QPushButton("SRT書出")
        b_so.clicked.connect(self._export_srt)
        sr.addWidget(b_si)
        sr.addWidget(b_so)
        l3.addLayout(sr)
        self.text_list = QListWidget()
        self.text_list.currentRowChanged.connect(self._on_text_list_selected)
        l3.addWidget(self.text_list)
        self.left_stack.addWidget(p3)

        # Page 4: Audio
        p4 = QWidget()
        l4 = QVBoxLayout(p4)
        l4.setContentsMargins(0, 0, 0, 0)
        l4.setSpacing(8)
        b_b = QPushButton("BGMを選択")
        b_b.setObjectName("PrimaryBtn")
        b_b.clicked.connect(self._import_bgm_dialog)
        l4.addWidget(b_b)
        self.bgm_info_lbl = QLabel("BGMは未設定です")
        self.bgm_info_lbl.setWordWrap(True)
        self.bgm_info_lbl.setStyleSheet("color: #8E8E93;")
        l4.addWidget(self.bgm_info_lbl)
        self.bgm_vol_sl, self.bgm_vol_lbl = self._make_labeled_slider(0, 100, 45, "%", self._on_bgm_changed)
        l4.addWidget(QLabel("BGM音量"))
        l4.addLayout(self._wrap_slider(self.bgm_vol_sl, self.bgm_vol_lbl))
        self.bgm_off_spin = QDoubleSpinBox()
        self.bgm_off_spin.setRange(0.0, 3600.0)
        self.bgm_off_spin.setSingleStep(0.5)
        self.bgm_off_spin.valueChanged.connect(self._on_bgm_changed)
        l4.addWidget(QLabel("開始オフセット (秒)"))
        l4.addWidget(self.bgm_off_spin)
        frow = QHBoxLayout()
        self.bgm_fi_spin = QDoubleSpinBox()
        self.bgm_fi_spin.setRange(0.0, 10.0)
        self.bgm_fi_spin.setValue(0.5)
        self.bgm_fi_spin.valueChanged.connect(self._on_bgm_changed)
        self.bgm_fo_spin = QDoubleSpinBox()
        self.bgm_fo_spin.setRange(0.0, 10.0)
        self.bgm_fo_spin.setValue(1.0)
        self.bgm_fo_spin.valueChanged.connect(self._on_bgm_changed)
        frow.addWidget(QLabel("IN"))
        frow.addWidget(self.bgm_fi_spin)
        frow.addWidget(QLabel("OUT"))
        frow.addWidget(self.bgm_fo_spin)
        l4.addLayout(frow)
        b_bd = QPushButton("BGMを削除")
        b_bd.setObjectName("DangerBtn")
        b_bd.clicked.connect(self._remove_bgm)
        l4.addWidget(b_bd)
        l4.addWidget(QLabel("配置済み効果音 (A2)"))
        self.sfx_list = QListWidget()
        self.sfx_list.currentRowChanged.connect(self._on_sfx_list_selected)
        l4.addWidget(self.sfx_list)
        self.left_stack.addWidget(p4)

        self._populate_asset_list()
        return card

    def _on_asset_chip(self, cat: str) -> None:
        self._active_asset_cat = cat
        self._populate_asset_list()

    def _populate_asset_list(self) -> None:
        q = self.asset_search.text().strip().lower()
        self.asset_list.clear()
        for item in self.builtin_assets:
            if self._active_asset_cat != "すべて" and item["category"] != self._active_asset_cat:
                continue
            if q and q not in item["name"].lower() and q not in item["category"].lower():
                continue
            if item["path"] not in self._asset_icons:
                self._asset_icons[item["path"]] = make_asset_card_icon(item)
            prefix, _, name = item["name"].partition(" ")
            label = name if name and prefix in {"clip", "frame", "stamp", "bgm", "se"} else item["name"]
            li = QListWidgetItem(self._asset_icons[item["path"]], label)
            li.setToolTip(f"{item['name']} ({item['category']})")
            li.setData(Qt.ItemDataRole.UserRole, item)
            self.asset_list.addItem(li)
        self._sync_asset_actions()

    def _sync_asset_actions(self) -> None:
        item = self.asset_list.currentItem()
        self.btn_asset_add.setEnabled(item is not None)
        self.btn_asset_audition.setEnabled(
            item is not None and item.data(Qt.ItemDataRole.UserRole)["sub"] in ("bgm", "sfx")
        )

    def _build_center_viewer(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("ViewerCard")
        vl = QVBoxLayout(panel)
        vl.setContentsMargins(14, 10, 14, 12)
        vl.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self.monitor_info_lbl = QLabel("1280 × 720  •  30p")
        self.monitor_info_lbl.setStyleSheet("color: #8E8E93; font-size: 11.5px; font-weight: 600;")
        self.perf_lbl = QLabel("")
        self.perf_lbl.setStyleSheet("color: #636366; font-family: Monospace; font-size: 10.5px;")
        top_row.addWidget(self.monitor_info_lbl)
        top_row.addSpacing(6)
        top_row.addWidget(self.perf_lbl)
        top_row.addStretch()

        self.btn_compare = QPushButton("ワイプ比較")
        self.btn_compare.setObjectName("GhostBtn")
        self.btn_compare.setCheckable(True)
        self.btn_compare.setToolTip("ドラッグ可能なBefore/Afterスプリット比較 (W)")
        self.btn_compare.toggled.connect(self._toggle_split_compare)
        top_row.addWidget(self.btn_compare)

        b_view = QPushButton("表示 ▾")
        b_view.setObjectName("GhostBtn")
        b_view.setToolTip("ガイド枠・映画黒帯・プレビュー画質・ビジュアライザー・2画面分割・プログレスバー")
        vm = QMenu(self)
        self.act_safe = vm.addAction("ガイド・3分割グリッド")
        self.act_safe.setCheckable(True)
        self.act_safe.toggled.connect(lambda c: (setattr(self, "show_safe_area", c), self._render_preview()))
        self.act_cinema = vm.addAction("2.39:1 シネマ黒帯")
        self.act_cinema.setCheckable(True)
        self.act_cinema.toggled.connect(self._toggle_cinema_bars)
        vm.addAction("オーディオミキサー…", lambda: AudioMixerDialog(self).exec())
        vm.addSeparator()
        qm = vm.addMenu("プレビュー画質")
        for qi, qlbl in enumerate(("軽量 1/2 (高速再生)", "標準画質", "フル高画質")):
            qm.addAction(qlbl, lambda checked=False, i=qi: self._on_preview_quality_changed(i))
        vism = vm.addMenu("音声ビジュアライザー")
        for vi, (_, vlbl) in enumerate(VISUALIZER_MODES):
            vism.addAction(vlbl, lambda checked=False, i=vi: self._on_visualizer_changed(i))
        spm = vm.addMenu("画面分割レイアウト")
        for si, (_, slbl) in enumerate(SPLIT_LAYOUTS):
            spm.addAction(slbl, lambda checked=False, i=si: self._on_split_layout_changed(i))
        pbm = vm.addMenu("動画プログレスバー")
        for pk, plbl in PROGRESS_BAR_STYLES:
            pbm.addAction(plbl, lambda checked=False, k=pk, lb=plbl: (setattr(self.project, "progress_bar", k), self._render_preview(), self._toast(lb)))
        b_view.setMenu(vm)
        top_row.addWidget(b_view)

        self.btn_focus = QPushButton("集中表示")
        self.btn_focus.setObjectName("GhostBtn")
        self.btn_focus.setCheckable(True)
        self.btn_focus.setToolTip("全画面シネマプレビュー切替 (F11)")
        self.btn_focus.toggled.connect(self._toggle_cinema_focus)
        top_row.addWidget(self.btn_focus)

        self.btn_snap = QPushButton(" 静止画")
        self.btn_snap.setObjectName("GhostBtn")
        self.btn_snap.clicked.connect(self._save_snapshot)
        top_row.addWidget(self.btn_snap)
        vl.addLayout(top_row)

        self.preview_label = PreviewLabel()
        self.preview_label.clicked_toggle_play.connect(self._toggle_play)
        self.preview_label.item_dragged.connect(self._on_preview_item_dragged)
        self.preview_label.item_scaled.connect(self._on_preview_item_scaled)
        self.preview_label.wheel_scale_delta.connect(self._on_preview_wheel_scale)
        self.preview_label.split_pos_changed.connect(lambda _: self._render_preview())
        self.toast = ToastOverlay(self.preview_label)
        vl.addWidget(self.preview_label, 1)

        deck = QHBoxLayout()
        deck.setSpacing(6)
        self.timecode_lbl = QLabel("00:00.0  /  00:00.0")
        self.timecode_lbl.setStyleSheet("font-family: Monospace; font-size: 13px; font-weight: 600; padding: 4px;")
        deck.addWidget(self.timecode_lbl)
        deck.addStretch()

        pill = QFrame()
        pill.setObjectName("TransportBar")
        pl = QHBoxLayout(pill)
        pl.setContentsMargins(8, 3, 8, 3)
        pl.setSpacing(4)
        self.btn_home = QPushButton()
        self.btn_home.setObjectName("GhostBtn")
        self.btn_home.setToolTip("先頭へ移動")
        self.btn_home.clicked.connect(lambda: self._seek(0.0))
        self.btn_pf = QPushButton()
        self.btn_pf.setObjectName("GhostBtn")
        self.btn_pf.setToolTip("1フレーム戻る")
        self.btn_pf.clicked.connect(lambda: self._seek(self.current_time - 1.0 / 30.0))
        self.play_btn = QPushButton()
        self.play_btn.setObjectName("PlayCircleBtn")
        self.play_btn.setToolTip("再生 / 一時停止 (Space)")
        self.play_btn.clicked.connect(self._toggle_play)
        self.btn_nf = QPushButton()
        self.btn_nf.setObjectName("GhostBtn")
        self.btn_nf.setToolTip("1フレーム進む")
        self.btn_nf.clicked.connect(lambda: self._seek(self.current_time + 1.0 / 30.0))
        self.play_speed_combo = QComboBox()
        self.play_speed_combo.addItems(["0.5x", "1.0x", "1.5x", "2.0x"])
        self.play_speed_combo.setCurrentIndex(1)
        self.play_speed_combo.currentTextChanged.connect(lambda s: setattr(self, "play_speed", float(s.replace("x", ""))))
        for w in (self.btn_home, self.btn_pf, self.play_btn, self.btn_nf, self.play_speed_combo):
            pl.addWidget(w)
        deck.addWidget(pill)

        deck.addStretch()
        self.vu_meter = StereoVUMeter()
        self.btn_mute_prev = QPushButton()
        self.btn_mute_prev.setObjectName("GhostBtn")
        self.btn_mute_prev.setCheckable(True)
        self.btn_mute_prev.setToolTip("プレビュー音声をミュート")
        self.btn_mute_prev.toggled.connect(self._on_preview_mute_toggled)
        deck.addWidget(self.vu_meter)
        deck.addWidget(self.btn_mute_prev)
        vl.addLayout(deck)
        return panel

    def _build_right_inspector(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("PanelCard")
        panel.setMinimumWidth(345)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(12, 12, 12, 12)
        pl.setSpacing(10)

        self.selection_heading = QLabel()
        self.selection_heading.setTextFormat(Qt.TextFormat.PlainText)
        self.selection_heading.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.selection_heading.setStyleSheet("font-size: 14px; font-weight: 650; padding: 3px 0;")
        pl.addWidget(self.selection_heading)
        seg = QFrame()
        self.clip_inspector_tabs = seg
        seg.setObjectName("SegmentedBar")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.ins_seg_group = QButtonGroup(self)
        self.ins_seg_group.setExclusive(True)
        for idx, label in enumerate(("映像", "カラー")):
            b = QPushButton(label)
            b.setObjectName("SegBtn")
            b.setCheckable(True)
            if idx == 0:
                b.setChecked(True)
            b.clicked.connect(lambda checked=False, i=idx: self.ins_stack.setCurrentIndex(i))
            self.ins_seg_group.addButton(b, idx)
            sl.addWidget(b)
        pl.addWidget(seg)

        self.ins_stack = QStackedWidget()
        pl.addWidget(self.ins_stack, 1)

        # --- Inspector 0: Video ---
        s1 = QScrollArea()
        s1.setObjectName("InspectorScroll")
        s1.setWidgetResizable(True)
        s1.setFrameShape(QFrame.Shape.NoFrame)
        w1 = QWidget()
        w1.setObjectName("InspectorContent")
        v1 = QVBoxLayout(w1)
        v1.setContentsMargins(0, 2, 4, 6)
        v1.setSpacing(10)

        c_tr, l_tr = make_inset_group("トリミングと速度")
        f_tr = QFormLayout()
        f_tr.setSpacing(8)
        self.ins_clip_name = QLineEdit()
        self.ins_clip_name.textEdited.connect(self._on_clip_prop_edited)
        f_tr.addRow("名前", self.ins_clip_name)
        b_qi = QPushButton("開始をここに")
        b_qi.clicked.connect(lambda: self._trim_inspector_clip(self._trim_clip_start_to_playhead))
        b_qo = QPushButton("終了をここに")
        b_qo.clicked.connect(lambda: self._trim_inspector_clip(self._trim_clip_end_to_playhead))
        f_tr.addRow("カット", self._pair(b_qi, b_qo))
        self.ins_trim_in = QDoubleSpinBox()
        self.ins_trim_in.setRange(0.0, 9999.0)
        self.ins_trim_in.setSingleStep(0.1)
        self.ins_trim_in.valueChanged.connect(self._on_clip_prop_edited)
        self.ins_trim_out = QDoubleSpinBox()
        self.ins_trim_out.setRange(0.1, 9999.0)
        self.ins_trim_out.setSingleStep(0.1)
        self.ins_trim_out.valueChanged.connect(self._on_clip_prop_edited)
        f_tr.addRow("In / Out", self._pair(self.ins_trim_in, self.ins_trim_out))
        self.ins_speed = QDoubleSpinBox()
        self.ins_speed.setRange(0.25, 4.0)
        self.ins_speed.setSingleStep(0.25)
        self.ins_speed.valueChanged.connect(self._on_clip_prop_edited)
        self.sw_reverse = AppleSwitch("逆再生")
        self.sw_reverse.toggled.connect(self._on_clip_prop_edited)
        f_tr.addRow("速度", self._pair(self.ins_speed, self.sw_reverse))
        self.ins_ramp_combo = QComboBox()
        for _, rlbl in SPEED_RAMP_PRESETS:
            self.ins_ramp_combo.addItem(rlbl)
        self.ins_ramp_combo.currentIndexChanged.connect(self._on_clip_prop_edited)
        f_tr.addRow("速度ランプ", self.ins_ramp_combo)
        self.ins_clip_vol, self.lbl_clip_vol = self._make_labeled_slider(0, 150, 100, "%", self._on_clip_prop_edited)
        f_tr.addRow("音量", self._wrap_slider(self.ins_clip_vol, self.lbl_clip_vol))
        self.sw_clip_mute = AppleSwitch("音声ミュート")
        self.sw_clip_mute.toggled.connect(self._on_clip_prop_edited)
        f_tr.addRow("", self.sw_clip_mute)
        l_tr.addLayout(f_tr)
        v1.addWidget(c_tr)

        c_fx, l_fx = make_inset_group("演出とトランジション")
        f_fx = QFormLayout()
        f_fx.setSpacing(8)
        self.ins_motion_combo = QComboBox()
        for _, m in MOTION_PRESETS:
            self.ins_motion_combo.addItem(m)
        self.ins_motion_combo.currentIndexChanged.connect(self._on_clip_prop_edited)
        f_fx.addRow("モーション", self.ins_motion_combo)
        self.ins_fx_combo = QComboBox()
        for _, m in FX_OVERLAYS:
            self.ins_fx_combo.addItem(m)
        self.ins_fx_combo.currentIndexChanged.connect(self._on_clip_prop_edited)
        f_fx.addRow("エフェクト", self.ins_fx_combo)
        self.ins_trans_combo = QComboBox()
        for _, m in TRANSITION_TYPES:
            self.ins_trans_combo.addItem(m)
        self.ins_trans_combo.currentIndexChanged.connect(self._on_clip_prop_edited)
        self.ins_trans_dur = QDoubleSpinBox()
        self.ins_trans_dur.setRange(0.2, 2.0)
        self.ins_trans_dur.setSingleStep(0.1)
        self.ins_trans_dur.setValue(0.5)
        self.ins_trans_dur.valueChanged.connect(self._on_clip_prop_edited)
        f_fx.addRow("切替", self.ins_trans_combo)
        f_fx.addRow("時間(秒)", self.ins_trans_dur)
        l_fx.addLayout(f_fx)
        v1.addWidget(c_fx)

        c_tf, l_tf = make_inset_group("変形")
        f_tf = QFormLayout()
        f_tf.setSpacing(8)
        self.ins_scale, self.lbl_scale = self._make_labeled_slider(100, 250, 100, "%", self._on_clip_prop_edited)
        self.ins_pan_x, self.lbl_pan_x = self._make_labeled_slider(-50, 50, 0, "%", self._on_clip_prop_edited)
        self.ins_pan_y, self.lbl_pan_y = self._make_labeled_slider(-50, 50, 0, "%", self._on_clip_prop_edited)
        f_tf.addRow("ズーム", self._wrap_slider(self.ins_scale, self.lbl_scale))
        f_tf.addRow("パン X", self._wrap_slider(self.ins_pan_x, self.lbl_pan_x))
        f_tf.addRow("パン Y", self._wrap_slider(self.ins_pan_y, self.lbl_pan_y))
        self.btn_rotate = QPushButton("90°回転 (0°)")
        self.btn_rotate.clicked.connect(self._rotate_selected_clip)
        self.btn_flip = QPushButton("左右反転")
        self.btn_flip.setCheckable(True)
        self.btn_flip.toggled.connect(self._on_clip_prop_edited)
        f_tf.addRow("回転・反転", self._pair(self.btn_rotate, self.btn_flip))
        l_tf.addLayout(f_tf)
        v1.addWidget(c_tf)

        c_ms, l_ms = make_inset_group("モザイク / プライバシーぼかし")
        f_ms = QFormLayout()
        f_ms.setSpacing(7)
        self.sw_mosaic = AppleSwitch("部分モザイクを有効化")
        self.sw_mosaic.toggled.connect(self._on_clip_prop_edited)
        f_ms.addRow("", self.sw_mosaic)
        self.ins_ms_mode = QComboBox()
        self.ins_ms_mode.addItems(["ピクセルモザイク", "なめらかぼかし"])
        self.ins_ms_mode.currentIndexChanged.connect(self._on_clip_prop_edited)
        f_ms.addRow("種類", self.ins_ms_mode)
        self.ins_ms_x, self.lbl_ms_x = self._make_labeled_slider(5, 95, 50, "%", self._on_clip_prop_edited)
        self.ins_ms_y, self.lbl_ms_y = self._make_labeled_slider(5, 95, 50, "%", self._on_clip_prop_edited)
        self.ins_ms_w, self.lbl_ms_w = self._make_labeled_slider(5, 80, 24, "%", self._on_clip_prop_edited)
        self.ins_ms_h, self.lbl_ms_h = self._make_labeled_slider(5, 80, 24, "%", self._on_clip_prop_edited)
        for ml, sl, vl in (("位置 X", self.ins_ms_x, self.lbl_ms_x), ("位置 Y", self.ins_ms_y, self.lbl_ms_y), ("幅", self.ins_ms_w, self.lbl_ms_w), ("高さ", self.ins_ms_h, self.lbl_ms_h)):
            f_ms.addRow(ml, self._wrap_slider(sl, vl))
        l_ms.addLayout(f_ms)
        v1.addWidget(c_ms)

        c_crp, l_crp = make_inset_group("クロップ (画面トリミング)")
        f_crp = QFormLayout()
        f_crp.setSpacing(6)
        self.ins_crp_l, self.lbl_crp_l = self._make_labeled_slider(0, 40, 0, "%", self._on_clip_prop_edited)
        self.ins_crp_r, self.lbl_crp_r = self._make_labeled_slider(0, 40, 0, "%", self._on_clip_prop_edited)
        self.ins_crp_t, self.lbl_crp_t = self._make_labeled_slider(0, 40, 0, "%", self._on_clip_prop_edited)
        self.ins_crp_b, self.lbl_crp_b = self._make_labeled_slider(0, 40, 0, "%", self._on_clip_prop_edited)
        for clbl, sl, vl in (("左", self.ins_crp_l, self.lbl_crp_l), ("右", self.ins_crp_r, self.lbl_crp_r), ("上", self.ins_crp_t, self.lbl_crp_t), ("下", self.ins_crp_b, self.lbl_crp_b)):
            f_crp.addRow(clbl, self._wrap_slider(sl, vl))
        l_crp.addLayout(f_crp)
        v1.addWidget(c_crp)
        v1.addStretch()
        s1.setWidget(w1)
        self.ins_stack.addWidget(s1)

        # --- Inspector 1: Color (Histogram + Interactive Color Wheel + Sliders) ---
        s2 = QScrollArea()
        s2.setObjectName("InspectorScroll")
        s2.setWidgetResizable(True)
        s2.setFrameShape(QFrame.Shape.NoFrame)
        w2 = QWidget()
        w2.setObjectName("InspectorContent")
        v2 = QVBoxLayout(w2)
        v2.setContentsMargins(0, 2, 4, 6)
        v2.setSpacing(10)

        c_sc, l_sc = make_inset_group("RGB スコープ & カラーホイール")
        self.histogram = HistogramWidget()
        l_sc.addWidget(self.histogram)
        wh_row = QHBoxLayout()
        wh_row.addStretch()
        self.color_wheel = ColorWheelWidget()
        self.color_wheel.balance_changed.connect(self._on_wheel_changed)
        wh_row.addWidget(self.color_wheel)
        wh_row.addStretch()
        l_sc.addLayout(wh_row)
        wh_tip = QLabel("ドラッグで色温度・色合いを調整（ダブルクリックでリセット）")
        wh_tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        wh_tip.setStyleSheet("color: #8E8E93; font-size: 10.5px;")
        l_sc.addWidget(wh_tip)
        v2.addWidget(c_sc)

        c_tc, l_tc = make_inset_group("トーンカーブ (S / M / H)")
        self.tone_curve = ToneCurveWidget()
        self.tone_curve.curve_changed.connect(self._on_tone_curve_changed)
        l_tc.addWidget(self.tone_curve)
        v2.addWidget(c_tc)

        c_pr, l_pr = make_inset_group("プリセット")
        pg = QGridLayout()
        pg.setSpacing(5)
        for idx, pname in enumerate(FILTER_PRESETS.keys()):
            b = QPushButton(pname)
            b.clicked.connect(lambda checked=False, name=pname: self._apply_filter_preset(name))
            pg.addWidget(b, idx // 2, idx % 2)
        l_pr.addLayout(pg)
        v2.addWidget(c_pr)

        c_gr, l_gr = make_inset_group("詳細調整")
        cf = QFormLayout()
        cf.setSpacing(7)
        self.sl_bright, self.lbl_bright = self._make_labeled_slider(-80, 80, 0, "", self._on_filter_edited)
        self.sl_contrast, self.lbl_contrast = self._make_labeled_slider(30, 200, 100, "%", self._on_filter_edited)
        self.sl_sat, self.lbl_sat = self._make_labeled_slider(0, 220, 100, "%", self._on_filter_edited)
        self.sl_temp, self.lbl_temp = self._make_labeled_slider(-50, 50, 0, "", self._on_filter_edited)
        self.sl_tint, self.lbl_tint = self._make_labeled_slider(-50, 50, 0, "", self._on_filter_edited)
        self.sl_sharp, self.lbl_sharp = self._make_labeled_slider(0, 100, 0, "%", self._on_filter_edited)
        self.sl_vig, self.lbl_vig = self._make_labeled_slider(0, 100, 0, "%", self._on_filter_edited)
        self.sl_blur, self.lbl_blur = self._make_labeled_slider(0, 12, 0, "px", self._on_filter_edited)
        self.sl_gray, self.lbl_gray = self._make_labeled_slider(0, 100, 0, "%", self._on_filter_edited)
        self.sl_sepia, self.lbl_sepia = self._make_labeled_slider(0, 100, 0, "%", self._on_filter_edited)
        self.sl_split_tone, self.lbl_split_tone = self._make_labeled_slider(-100, 100, 0, "%", self._on_filter_edited)
        self.sl_chroma_ab, self.lbl_chroma_ab = self._make_labeled_slider(0, 100, 0, "%", self._on_filter_edited)
        self.sl_halation, self.lbl_halation = self._make_labeled_slider(0, 100, 0, "%", self._on_filter_edited)
        for lbl, sl, vl in (("明るさ", self.sl_bright, self.lbl_bright), ("コントラスト", self.sl_contrast, self.lbl_contrast), ("彩度", self.sl_sat, self.lbl_sat), ("色温度", self.sl_temp, self.lbl_temp), ("色合い", self.sl_tint, self.lbl_tint), ("シャープ", self.sl_sharp, self.lbl_sharp), ("ビネット", self.sl_vig, self.lbl_vig), ("ぼかし", self.sl_blur, self.lbl_blur), ("白黒", self.sl_gray, self.lbl_gray), ("セピア", self.sl_sepia, self.lbl_sepia), ("映画トーン", self.sl_split_tone, self.lbl_split_tone), ("RGB色収差", self.sl_chroma_ab, self.lbl_chroma_ab), ("ハレーション", self.sl_halation, self.lbl_halation)):
            cf.addRow(lbl, self._wrap_slider(sl, vl))
        l_gr.addLayout(cf)
        self.lbl_lut_name = QLabel("3D LUT (.cube): 未適用")
        self.lbl_lut_name.setStyleSheet("color: #8E8E93; font-size: 11px;")
        l_gr.addWidget(self.lbl_lut_name)
        b_lut_load = QPushButton("3D LUT (.cube) 読込")
        b_lut_load.clicked.connect(self._load_cube_lut_dialog)
        b_lut_clr = QPushButton("LUT解除")
        b_lut_clr.clicked.connect(self._clear_cube_lut)
        l_gr.addLayout(self._pair(b_lut_load, b_lut_clr))
        b_auto_c = QPushButton("自動カラー補正 (Auto Balance)")
        b_auto_c.clicked.connect(self._auto_balance_color)
        l_gr.addWidget(b_auto_c)
        b_cr = QPushButton("リセット")
        b_cr.clicked.connect(lambda: self._apply_filter_preset("標準"))
        b_ca = QPushButton("全クリップへ適用")
        b_ca.clicked.connect(self._apply_grade_to_all)
        l_gr.addLayout(self._pair(b_cr, b_ca))
        v2.addWidget(c_gr)
        v2.addStretch()
        s2.setWidget(w2)
        self.ins_stack.addWidget(s2)

        # --- Inspector 2: Subtitles ---
        s3 = QScrollArea()
        s3.setObjectName("InspectorScroll")
        s3.setWidgetResizable(True)
        s3.setFrameShape(QFrame.Shape.NoFrame)
        w3 = QWidget()
        w3.setObjectName("InspectorContent")
        v3 = QVBoxLayout(w3)
        v3.setContentsMargins(0, 2, 4, 6)
        v3.setSpacing(10)

        c_tp, l_tp = make_inset_group("スタイル")
        tg = QGridLayout()
        tg.setSpacing(5)
        for idx, tname in enumerate(TELOP_PRESETS.keys()):
            b = QPushButton(tname)
            b.clicked.connect(lambda checked=False, name=tname: self._apply_telop_preset(name))
            tg.addWidget(b, idx // 2, idx % 2)
        l_tp.addLayout(tg)
        b_script = QPushButton("台本からテロップ一括生成...")
        b_script.clicked.connect(self._open_script_telop_dialog)
        l_tp.addWidget(b_script)
        v3.addWidget(c_tp)

        c_te, l_te = make_inset_group("テキストと配置")
        tf = QFormLayout()
        tf.setSpacing(7)
        self.ins_txt_edit = QTextEdit()
        self.ins_txt_edit.setMaximumHeight(68)
        self.ins_txt_edit.textChanged.connect(self._on_text_prop_edited)
        tf.addRow("内容", self.ins_txt_edit)
        self.ins_txt_anim = QComboBox()
        for _, al in TELOP_ANIMATIONS:
            self.ins_txt_anim.addItem(al)
        self.ins_txt_anim.currentIndexChanged.connect(self._on_text_prop_edited)
        tf.addRow("動き", self.ins_txt_anim)
        self.ins_txt_style = QComboBox()
        for _, slbl in TITLE_STYLES:
            self.ins_txt_style.addItem(slbl)
        self.ins_txt_style.currentIndexChanged.connect(self._on_text_prop_edited)
        tf.addRow("デザイン枠", self.ins_txt_style)
        self.ins_txt_start = QDoubleSpinBox()
        self.ins_txt_start.setDecimals(3)
        self.ins_txt_start.setRange(0.0, 359999.999)
        self.ins_txt_start.setSingleStep(0.1)
        self.ins_txt_start.setKeyboardTracking(False)
        self.ins_txt_start.valueChanged.connect(self._on_text_prop_edited)
        self.ins_txt_dur = QDoubleSpinBox()
        self.ins_txt_dur.setDecimals(3)
        self.ins_txt_dur.setRange(0.001, 359999.999)
        self.ins_txt_dur.setSingleStep(0.1)
        self.ins_txt_dur.setKeyboardTracking(False)
        self.ins_txt_dur.valueChanged.connect(self._on_text_prop_edited)
        tf.addRow("開始 / 長さ", self._pair(self.ins_txt_start, self.ins_txt_dur))
        self.ins_txt_size = QSpinBox()
        self.ins_txt_size.setRange(16, 120)
        self.ins_txt_size.valueChanged.connect(self._on_text_prop_edited)
        tf.addRow("サイズ", self.ins_txt_size)
        self.ins_txt_x, self.lbl_txt_x = self._make_labeled_slider(10, 90, 50, "%", self._on_text_prop_edited)
        self.ins_txt_y, self.lbl_txt_y = self._make_labeled_slider(8, 94, 84, "%", self._on_text_prop_edited)
        tf.addRow("位置 X", self._wrap_slider(self.ins_txt_x, self.lbl_txt_x))
        tf.addRow("位置 Y", self._wrap_slider(self.ins_txt_y, self.lbl_txt_y))
        self.btn_txt_color = QPushButton("文字色")
        self.btn_txt_color.clicked.connect(lambda: self._pick_text_color("color"))
        self.btn_bg_color = QPushButton("背景色")
        self.btn_bg_color.clicked.connect(lambda: self._pick_text_color("bg_color"))
        tf.addRow("配色", self._pair(self.btn_txt_color, self.btn_bg_color))
        self.ins_txt_bg_op, self.lbl_txt_bg_op = self._make_labeled_slider(0, 100, 58, "%", self._on_text_prop_edited)
        tf.addRow("背景濃度", self._wrap_slider(self.ins_txt_bg_op, self.lbl_txt_bg_op))
        self.sw_txt_bold = AppleSwitch("太字", True)
        self.sw_txt_bold.toggled.connect(self._on_text_prop_edited)
        self.sw_txt_outline = AppleSwitch("縁取り", True)
        self.sw_txt_outline.toggled.connect(self._on_text_prop_edited)
        tf.addRow("装飾", self._pair(self.sw_txt_bold, self.sw_txt_outline))
        l_te.addLayout(tf)
        v3.addWidget(c_te)
        v3.addStretch()
        s3.setWidget(w3)
        self.ins_stack.addWidget(s3)

        # --- Inspector 3: PiP ---
        s4 = QScrollArea()
        s4.setObjectName("InspectorScroll")
        s4.setWidgetResizable(True)
        s4.setFrameShape(QFrame.Shape.NoFrame)
        w4 = QWidget()
        w4.setObjectName("InspectorContent")
        v4 = QVBoxLayout(w4)
        v4.setContentsMargins(0, 2, 4, 6)
        v4.setSpacing(10)
        c_ov, l_ov = make_inset_group("PiP・スタンプ・クロマキー")
        f4 = QFormLayout()
        f4.setSpacing(7)
        self.ins_ov_name = QLabel("V2の素材を選択")
        self.ins_ov_name.setStyleSheet("color: #FF9F0A; font-weight: 600;")
        f4.addRow("対象", self.ins_ov_name)
        self.ins_ov_start = QDoubleSpinBox()
        self.ins_ov_start.setRange(0.0, 9999.0)
        self.ins_ov_start.setSingleStep(0.1)
        self.ins_ov_start.valueChanged.connect(self._on_overlay_prop_edited)
        self.ins_ov_dur = QDoubleSpinBox()
        self.ins_ov_dur.setRange(0.2, 600.0)
        self.ins_ov_dur.setSingleStep(0.1)
        self.ins_ov_dur.valueChanged.connect(self._on_overlay_prop_edited)
        f4.addRow("開始 / 長さ", self._pair(self.ins_ov_start, self.ins_ov_dur))
        self.ins_ov_x, self.lbl_ov_x = self._make_labeled_slider(5, 95, 78, "%", self._on_overlay_prop_edited)
        self.ins_ov_y, self.lbl_ov_y = self._make_labeled_slider(5, 95, 24, "%", self._on_overlay_prop_edited)
        self.ins_ov_scale, self.lbl_ov_scale = self._make_labeled_slider(10, 100, 28, "%", self._on_overlay_prop_edited)
        self.ins_ov_op, self.lbl_ov_op = self._make_labeled_slider(0, 100, 95, "%", self._on_overlay_prop_edited)
        self.ins_ov_rad, self.lbl_ov_rad = self._make_labeled_slider(0, 48, 8, "px", self._on_overlay_prop_edited)
        for lbl, sl, vl in (("位置 X", self.ins_ov_x, self.lbl_ov_x), ("位置 Y", self.ins_ov_y, self.lbl_ov_y), ("大きさ", self.ins_ov_scale, self.lbl_ov_scale), ("不透明度", self.ins_ov_op, self.lbl_ov_op), ("角丸", self.ins_ov_rad, self.lbl_ov_rad)):
            f4.addRow(lbl, self._wrap_slider(sl, vl))
        self.ins_ov_blend = QComboBox()
        for _, blbl in BLEND_MODES:
            self.ins_ov_blend.addItem(blbl)
        self.ins_ov_blend.currentIndexChanged.connect(self._on_overlay_prop_edited)
        f4.addRow("合成モード", self.ins_ov_blend)
        self.ins_ov_rot, self.lbl_ov_rot = self._make_labeled_slider(-180, 180, 0, "°", self._on_overlay_prop_edited)
        f4.addRow("回転角度", self._wrap_slider(self.ins_ov_rot, self.lbl_ov_rot))
        self.ins_ov_bw, self.lbl_ov_bw = self._make_labeled_slider(0, 12, 0, "px", self._on_overlay_prop_edited)
        f4.addRow("白枠線", self._wrap_slider(self.ins_ov_bw, self.lbl_ov_bw))
        self.sw_ov_shadow = AppleSwitch("ドロップシャドウ (立体影)", True)
        self.sw_ov_shadow.toggled.connect(self._on_overlay_prop_edited)
        f4.addRow("", self.sw_ov_shadow)
        self.sw_chroma = AppleSwitch("グリーンバック透過")
        self.sw_chroma.toggled.connect(self._on_overlay_prop_edited)
        f4.addRow("", self.sw_chroma)
        self.ins_chroma_tol, self.lbl_chroma_tol = self._make_labeled_slider(10, 90, 55, "", self._on_overlay_prop_edited)
        f4.addRow("しきい値", self._wrap_slider(self.ins_chroma_tol, self.lbl_chroma_tol))
        l_ov.addLayout(f4)
        v4.addWidget(c_ov)

        c_kf, l_kf = make_inset_group("キーフレームアニメーション")
        self.lbl_kf_info = QLabel("キーフレーム: 0個")
        self.lbl_kf_info.setStyleSheet("color: #8E8E93; font-size: 11px;")
        l_kf.addWidget(self.lbl_kf_info)
        b_kf_add = QPushButton("◆ 現在位置に追加/更新")
        b_kf_add.clicked.connect(self._add_overlay_keyframe)
        b_kf_del = QPushButton("全削除")
        b_kf_del.setObjectName("DangerBtn")
        b_kf_del.clicked.connect(self._clear_overlay_keyframes)
        l_kf.addLayout(self._pair(b_kf_add, b_kf_del))
        b_kf_prev = QPushButton("◀ 前の点")
        b_kf_prev.clicked.connect(lambda: self._jump_overlay_keyframe(-1))
        b_kf_next = QPushButton("次の点 ▶")
        b_kf_next.clicked.connect(lambda: self._jump_overlay_keyframe(1))
        l_kf.addLayout(self._pair(b_kf_prev, b_kf_next))
        v4.addWidget(c_kf)
        v4.addStretch()
        s4.setWidget(w4)
        self.ins_stack.addWidget(s4)

        audio_page = QWidget()
        audio_layout = QVBoxLayout(audio_page)
        audio_layout.setContentsMargins(0, 0, 0, 0)
        audio_card, audio_group = make_inset_group("タイミングと音量")
        audio_form = QFormLayout()
        self.sfx_start_spin = QDoubleSpinBox()
        self.sfx_start_spin.setDecimals(3)
        self.sfx_start_spin.setRange(0, 359999.999)
        self.sfx_start_spin.setSingleStep(0.1)
        self.sfx_start_spin.setSuffix(" 秒")
        self.sfx_start_spin.setKeyboardTracking(False)
        self.sfx_start_spin.valueChanged.connect(self._on_sfx_prop_edited)
        audio_form.addRow("開始", self.sfx_start_spin)
        self.sfx_duration_spin = QDoubleSpinBox()
        self.sfx_duration_spin.setDecimals(3)
        self.sfx_duration_spin.setRange(0.001, 359999.999)
        self.sfx_duration_spin.setSingleStep(0.1)
        self.sfx_duration_spin.setSuffix(" 秒")
        self.sfx_duration_spin.setKeyboardTracking(False)
        self.sfx_duration_spin.valueChanged.connect(self._on_sfx_prop_edited)
        audio_form.addRow("長さ", self.sfx_duration_spin)
        self.sfx_volume, sfx_volume_label = self._make_labeled_slider(0, 100, 85, "%", self._on_sfx_prop_edited)
        audio_form.addRow("音量", self._wrap_slider(self.sfx_volume, sfx_volume_label))
        audio_group.addLayout(audio_form)
        go_to_start = QPushButton("開始位置へ移動")
        go_to_start.clicked.connect(lambda: self._seek(self.sfx_start_spin.value()))
        align = QPushButton("再生位置に配置")
        align.clicked.connect(lambda: self.sfx_start_spin.setValue(self.current_time))
        audio_group.addLayout(self._pair(go_to_start, align))
        audio_layout.addWidget(audio_card)
        audio_layout.addStretch()
        self.ins_stack.addWidget(audio_page)

        empty = QLabel("タイムラインの素材を選ぶと、ここで編集できます。")
        empty.setWordWrap(True)
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ins_stack.addWidget(empty)
        return panel

    def _set_inspector_tab(self, idx: int) -> None:
        self.ins_stack.setCurrentIndex(idx)
        btn = self.ins_seg_group.button(idx)
        if btn:
            btn.setChecked(True)

    def _build_timeline_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("PanelCard")
        vl = QVBoxLayout(panel)
        vl.setContentsMargins(12, 8, 12, 10)
        vl.setSpacing(7)

        bar = QHBoxLayout()
        bar.setSpacing(4)
        self.btn_tool_select = QPushButton("選択 (A)")
        self.btn_tool_select.setCheckable(True)
        self.btn_tool_select.setChecked(True)
        self.btn_tool_select.clicked.connect(lambda: self._set_tool_mode("select"))
        self.btn_tool_blade = QPushButton("ブレード (B)")
        self.btn_tool_blade.setCheckable(True)
        self.btn_tool_blade.setToolTip("クリップをクリックした位置で即座に分割 (B)")
        self.btn_tool_blade.clicked.connect(lambda: self._set_tool_mode("blade"))
        bar.addWidget(self.btn_tool_select)
        bar.addWidget(self.btn_tool_blade)
        self.btn_tl_split = QPushButton(" 分割")
        self.btn_tl_split.setObjectName("GhostBtn")
        self.btn_tl_split.clicked.connect(self._split_clip_at_playhead)
        bar.addWidget(self.btn_tl_split)

        b_edit = QPushButton("編集 ▾")
        b_edit.setObjectName("GhostBtn")
        edit_menu = QMenu(b_edit)
        edit_menu.addAction("開始を再生位置に合わせる", self._trim_clip_start_to_playhead)
        edit_menu.addAction("終了を再生位置に合わせる", self._trim_clip_end_to_playhead)
        edit_menu.addAction("静止フレームを挿入", self._insert_freeze_frame)
        edit_menu.addAction("選択項目を複製", self._duplicate_selected)
        edit_menu.addSeparator()
        edit_menu.addAction("BGMのビートを検出", self._auto_detect_bgm_beats)
        edit_menu.addAction("ビート位置で分割", self._auto_cut_to_beats)
        b_edit.setMenu(edit_menu)
        bar.addWidget(b_edit)

        self.btn_tl_mark = QPushButton(" マーカー")
        self.btn_tl_mark.setObjectName("GhostBtn")
        self.btn_tl_mark.clicked.connect(self._add_marker)
        bar.addWidget(self.btn_tl_mark)

        self.btn_tl_del = QPushButton(" 削除")
        self.btn_tl_del.setObjectName("DangerBtn")
        self.btn_tl_del.clicked.connect(self._delete_selected)
        bar.addWidget(self.btn_tl_del)
        bar.addStretch()

        self.btn_loop_tl = QPushButton("ループ")
        self.btn_loop_tl.setCheckable(True)
        self.btn_loop_tl.setToolTip("I/Oキーで範囲指定し、区間をループ再生 (Ctrl+L)")
        self.btn_loop_tl.toggled.connect(self._toggle_loop_playback)
        bar.addWidget(self.btn_loop_tl)

        self.btn_skim_tl = QPushButton("スキマー")
        self.btn_skim_tl.setCheckable(True)
        self.btn_skim_tl.setChecked(True)
        self.btn_skim_tl.setToolTip("タイムライン上のホバー位置をリアルタイムプレビュー (Shift+S)")
        self.btn_skim_tl.toggled.connect(self._toggle_skimmer)
        bar.addWidget(self.btn_skim_tl)

        self.btn_snap_tl = QPushButton("スナップ")
        self.btn_snap_tl.setCheckable(True)
        self.btn_snap_tl.setChecked(True)
        self.btn_snap_tl.toggled.connect(lambda c: (setattr(self, "snap_enabled", c), self._refresh_timeline()))
        bar.addWidget(self.btn_snap_tl)

        b_height = QPushButton("トラック高さ ▾")
        b_height.setObjectName("GhostBtn")
        height_menu = QMenu(b_height)
        for label, height in (("小", 32), ("標準", 40), ("大", 54)):
            height_menu.addAction(label, lambda checked=False, h=height: self.timeline.set_lane_height(h))
        b_height.setMenu(height_menu)
        bar.addWidget(b_height)

        b_fit = QPushButton("全体表示")
        b_fit.setObjectName("GhostBtn")
        b_fit.setToolTip("プロジェクトの先頭から末尾までをタイムラインに表示")
        b_fit.clicked.connect(self._fit_timeline_zoom)
        bar.addWidget(b_fit)

        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        max_step = math.ceil(math.log2(TimelineWidget.MAX_ZOOM / TimelineWidget.DEFAULT_ZOOM) * TimelineWidget.ZOOM_STEPS_PER_DOUBLE)
        self.zoom_slider.setRange(-40, max_step)
        self.zoom_slider.setValue(0)
        self.zoom_slider.setPageStep(TimelineWidget.ZOOM_STEPS_PER_DOUBLE)
        self.zoom_slider.setFixedWidth(92)
        self.zoom_slider.setToolTip("再生位置を基準に拡大縮小。Ctrl+ホイールでポインター位置を基準に拡大縮小")
        self.zoom_slider.valueChanged.connect(self._on_timeline_zoom_slider)
        bar.addWidget(self.zoom_slider)
        vl.addLayout(bar)

        self.tl_scroll = QScrollArea()
        self.tl_scroll.setWidgetResizable(True)
        self.tl_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.timeline = TimelineWidget(self.cache, self.wave_cache)
        self.timeline.seek_requested.connect(self._seek)
        self.timeline.skim_changed.connect(self._on_timeline_skim)
        self.timeline.skim_ended.connect(self._on_timeline_skim_ended)
        self.timeline.blade_cut_requested.connect(self._on_blade_cut)
        self.timeline.item_selected.connect(self._on_timeline_selected)
        self.timeline.clip_trimmed.connect(self._on_timeline_clip_trimmed)
        self.timeline.clip_reordered.connect(self._on_timeline_clip_reordered)
        self.timeline.overlay_updated.connect(self._on_timeline_overlay_updated)
        self.timeline.text_updated.connect(self._on_timeline_text_updated)
        self.timeline.sfx_moved.connect(self._on_timeline_sfx_moved)
        self.timeline.track_toggled.connect(self._on_track_toggled)
        self.timeline.zoom_delta.connect(self._on_timeline_zoom_wheel)
        self.timeline.drag_started.connect(self._push_undo)
        self.timeline.context_action.connect(self._on_timeline_context_action)
        self.tl_scroll.setWidget(self.timeline)
        vl.addWidget(self.tl_scroll, 1)

        self.minimap = TimelineMinimap()
        self.minimap.seek_requested.connect(self._seek)
        vl.addWidget(self.minimap)
        return panel

    def _timeline_fit_zoom(self) -> float:
        available = max(1, self.tl_scroll.viewport().width() - self.timeline.HEADER_W - self.timeline.END_PADDING)
        return min(self.timeline.MAX_ZOOM, available / self.project.total_duration())

    def _fit_timeline_zoom(self) -> None:
        self._set_timeline_zoom(self._timeline_fit_zoom())
        self.tl_scroll.horizontalScrollBar().setValue(0)

    def _set_timeline_zoom(self, zoom: float) -> None:
        self.timeline.zoom = zoom
        self._refresh_timeline()

    def _sync_timeline_zoom_slider(self) -> None:
        default = self.timeline.DEFAULT_ZOOM
        steps_per_double = self.timeline.ZOOM_STEPS_PER_DOUBLE
        zoom = self.timeline.zoom
        minimum = min(zoom, self._timeline_fit_zoom(), default / 4.0)
        min_step = math.floor(math.log2(minimum / default) * steps_per_double)
        step = round(math.log2(zoom / default) * steps_per_double)
        if min_step != self.zoom_slider.minimum() or step != self.zoom_slider.value():
            with QSignalBlocker(self.zoom_slider):
                self.zoom_slider.setMinimum(min_step)
                self.zoom_slider.setValue(step)

    def _on_timeline_zoom_slider(self, step: int) -> None:
        scale = self.timeline.DEFAULT_ZOOM * 2 ** (step / self.timeline.ZOOM_STEPS_PER_DOUBLE)
        self._zoom_timeline(min(scale, self.timeline.MAX_ZOOM))

    def _on_timeline_zoom_wheel(self, steps: float, x: float) -> None:
        zoom = self.timeline.zoom
        minimum = self.timeline.DEFAULT_ZOOM * 2 ** (self.zoom_slider.minimum() / self.timeline.ZOOM_STEPS_PER_DOUBLE)
        scale = max(min(zoom, minimum), min(self.timeline.MAX_ZOOM, zoom * 2 ** (steps / 4.0)))
        self._zoom_timeline(scale, x)

    def _zoom_timeline(self, zoom: float, pointer_x: Optional[float] = None) -> None:
        if zoom == self.timeline.zoom:
            return
        scrollbar = self.tl_scroll.horizontalScrollBar()
        viewport_width = self.tl_scroll.viewport().width()
        if pointer_x is not None and pointer_x >= self.timeline.HEADER_W:
            anchor = self.timeline._x_to_sec(pointer_x)
            viewport_x = pointer_x - scrollbar.value()
        else:
            anchor = self.current_time
            viewport_x = self.timeline._sec_to_x(anchor) - scrollbar.value()
            if not 0 <= viewport_x < viewport_width:
                viewport_x = viewport_width / 2.0
        self._set_timeline_zoom(zoom)
        scrollbar.setValue(round(self.timeline._sec_to_x(anchor) - viewport_x))

    def _pair(self, w1: QWidget, w2: QWidget) -> QHBoxLayout:
        r = QHBoxLayout()
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(6)
        r.addWidget(w1, 1)
        r.addWidget(w2, 1)
        return r

    def _make_labeled_slider(self, lo: int, hi: int, val: int, suffix: str, slot) -> Tuple[QSlider, QLabel]:
        s = ResettableSlider(Qt.Orientation.Horizontal, default_val=val)
        s.setRange(lo, hi)
        s.setValue(val)
        lbl = QLabel(f"{val}{suffix}")
        lbl.setFixedWidth(40)
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl.setStyleSheet("font-family: Monospace; font-size: 11px; color: #8E8E93;")
        s.valueChanged.connect(lambda v: lbl.setText(f"{v}{suffix}"))
        s.valueChanged.connect(slot)
        s.sliderReleased.connect(self._finish_property_edit)
        return s, lbl

    def _wrap_slider(self, slider: QSlider, lbl: QLabel) -> QHBoxLayout:
        r = QHBoxLayout()
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(6)
        r.addWidget(slider, 1)
        r.addWidget(lbl)
        return r

    def _bind_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self._open_command_palette)
        QShortcut(QKeySequence("Space"), self, activated=self._toggle_play)
        QShortcut(QKeySequence("K"), self, activated=lambda: self._toggle_play() if self.is_playing else None)
        QShortcut(QKeySequence("L"), self, activated=lambda: self._shuttle(1))
        QShortcut(QKeySequence("J"), self, activated=lambda: self._shuttle(-1))
        QShortcut(QKeySequence("S"), self, activated=self._split_clip_at_playhead)
        QShortcut(QKeySequence("Shift+S"), self, activated=lambda: self.btn_skim_tl.setChecked(not self.btn_skim_tl.isChecked()))
        QShortcut(QKeySequence("W"), self, activated=lambda: self.btn_compare.setChecked(not self.btn_compare.isChecked()))
        QShortcut(QKeySequence("I"), self, activated=self._set_loop_in)
        QShortcut(QKeySequence("O"), self, activated=self._set_loop_out)
        QShortcut(QKeySequence("Alt+X"), self, activated=self._clear_loop_range)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=lambda: self.btn_loop_tl.setChecked(not self.btn_loop_tl.isChecked()))
        QShortcut(QKeySequence("F"), self, activated=self._insert_freeze_frame)
        QShortcut(QKeySequence("M"), self, activated=self._add_marker)
        QShortcut(QKeySequence("A"), self, activated=lambda: self._set_tool_mode("select"))
        QShortcut(QKeySequence("B"), self, activated=lambda: self._set_tool_mode("blade"))
        QShortcut(QKeySequence("["), self, activated=lambda: self._jump_marker(-1))
        QShortcut(QKeySequence("]"), self, activated=lambda: self._jump_marker(1))
        QShortcut(QKeySequence("?"), self, activated=self._show_help)
        QShortcut(QKeySequence("F11"), self, activated=lambda: self.btn_focus.setChecked(not self.btn_focus.isChecked()))
        QShortcut(QKeySequence("Ctrl+Shift+C"), self, activated=self._copy_clip_attributes)
        QShortcut(QKeySequence("Ctrl+Shift+V"), self, activated=self._paste_clip_attributes)
        QShortcut(QKeySequence("Alt+Left"), self, activated=lambda: self._nudge_selected(-0.1))
        QShortcut(QKeySequence("Alt+Right"), self, activated=lambda: self._nudge_selected(0.1))
        QShortcut(QKeySequence("Ctrl+D"), self, activated=self._duplicate_selected)
        QShortcut(QKeySequence("Delete"), self, activated=self._delete_selected)
        QShortcut(QKeySequence("Left"), self, activated=lambda: self._seek(self.current_time - 1.0))
        QShortcut(QKeySequence("Right"), self, activated=lambda: self._seek(self.current_time + 1.0))
        QShortcut(QKeySequence(","), self, activated=lambda: self._seek(self.current_time - 1.0 / 30.0))
        QShortcut(QKeySequence("."), self, activated=lambda: self._seek(self.current_time + 1.0 / 30.0))
        QShortcut(QKeySequence("Home"), self, activated=lambda: self._seek(0.0))
        QShortcut(QKeySequence.StandardKey.Undo, self, activated=self._undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, activated=self._redo)

    # -------------------------------------------------------------------------
    # Templates, Track Toggles & Editing Operations
    # -------------------------------------------------------------------------
    def _on_track_toggled(self, track_key: str) -> None:
        self._push_undo()
        cur = self.project.track_enabled.get(track_key, True)
        self.project.track_enabled[track_key] = not cur
        self.audio.sync_playback(self.project, self.current_time, self.is_playing, self.muted_preview)
        self._refresh_timeline()
        self._render_preview()

    def _on_wheel_changed(self, temp: int, tint: int) -> None:
        c = self._current_clip()
        if not c or (c.filters.temperature, c.filters.tint) == (temp, tint):
            return
        self._record_property_edit()
        self._updating_ui = True
        self.sl_temp.setValue(temp)
        self.sl_tint.setValue(tint)
        self.lbl_temp.setText(str(temp))
        self.lbl_tint.setText(str(tint))
        self._updating_ui = False
        c.filters.temperature, c.filters.tint = float(temp), float(tint)
        self._render_preview()

    def _apply_template(self, kind: str, *, confirm: bool = True) -> None:
        if confirm and not self._confirm_project_switch():
            return
        self._push_undo()
        if self.is_playing:
            self._toggle_play()
        self.audio.stop_all()
        self.project = ProjectState()
        self._project_path = None
        self._skim_time = None
        self.setWindowTitle("CutCraft Pro")
        v_cd, v_bk, v_sw, v_ed = (ASSETS_DIR / f"videos/{n}" for n in ("clip_countdown_3s.mp4", "clip_neon_bokeh_4s.mp4", "clip_synthwave_4s.mp4", "clip_ending_thanks_4s.mp4"))
        st_rec, st_sub, fr_cine, fr_neon = (ASSETS_DIR / f"stickers/{n}" for n in ("stamp_rec.png", "stamp_subscribe.png", "frame_cinema_bars.png", "frame_neon_border.png"))
        bgm_lofi, bgm_up, bgm_pno = (ASSETS_DIR / f"bgm/{n}" for n in ("bgm_lofi_chill.wav", "bgm_upbeat_vlog.wav", "bgm_piano_emotional.wav"))
        se_whoosh, se_pop = ASSETS_DIR / "sfx/se_whoosh_場面転換.wav", ASSETS_DIR / "sfx/se_pop_テロップ出現.wav"

        def add_v(p: Path, motion="none", fx="none", trans="dissolve"):
            if p.exists():
                d = probe_media_duration(str(p))
                self.project.clips.append(VideoClip(id=self._uid("clip"), name=p.stem.replace("_", " "), clip_type="video", file_path=str(p), source_duration=d, trim_start=0.0, trim_end=d, fade_in=0.0, fade_out=0.0, motion=motion, fx_overlay=fx, transition_in=trans))

        if kind == "youtube":
            self.project.aspect_key = "16:9 HD (1280×720)"
            add_v(v_cd, trans="none")
            add_v(v_bk, motion="zoom_in", trans="dissolve")
            add_v(v_ed, trans="fade_black")
            if st_rec.exists():
                self.project.overlays.append(OverlayItem(id=self._uid("ov"), name="REC スタンプ", file_path=str(st_rec), start=0.2, duration=6.8, pos_x=88, pos_y=12, scale=16, border_radius=0))
            if st_sub.exists():
                self.project.overlays.append(OverlayItem(id=self._uid("ov"), name="チャンネル登録", file_path=str(st_sub), start=7.2, duration=3.5, pos_x=50, pos_y=80, scale=28, border_radius=0))
            if bgm_up.exists():
                self.project.bgm = BgmTrack(name="Upbeat Vlog BGM", file_path=str(bgm_up), duration=probe_media_duration(str(bgm_up)))
            if se_whoosh.exists():
                self.project.sfx_list.append(SfxItem(id=self._uid("sfx"), name="Whoosh", file_path=str(se_whoosh), start=2.8, duration=probe_media_duration(str(se_whoosh))))
            if se_pop.exists():
                self.project.sfx_list.append(SfxItem(id=self._uid("sfx"), name="Pop", file_path=str(se_pop), start=3.2, duration=probe_media_duration(str(se_pop))))
            self.project.texts.append(TextOverlay(id=self._uid("txt"), text="CutCraft Pro", start=3.2, duration=3.6, font_size=52, anim="pop"))
            self.project.markers.append(TimelineMarker(id=self._uid("mk"), time=3.0, label="本編開始"))
            self.current_time = 3.6
        elif kind == "shorts":
            self.project.aspect_key = "9:16 縦動画 (720×1280)"
            add_v(v_sw, motion="zoom_in", fx="glow", trans="none")
            add_v(v_bk, motion="pan_right", trans="wipe_left")
            if fr_neon.exists():
                self.project.overlays.append(OverlayItem(id=self._uid("ov"), name="ネオン枠", file_path=str(fr_neon), start=0.0, duration=7.8, pos_x=50, pos_y=50, scale=100, border_radius=0))
            if bgm_lofi.exists():
                self.project.bgm = BgmTrack(name="Lo-Fi Chill BGM", file_path=str(bgm_lofi), duration=probe_media_duration(str(bgm_lofi)))
            self.project.texts.append(TextOverlay(id=self._uid("txt"), text="ショート動画テンプレート", start=0.4, duration=3.5, font_size=46, color="#FFE047", anim="slide_up", pos_y=78))
            self.current_time = 1.0
        elif kind == "cinema":
            self.project.aspect_key = "16:9 HD (1280×720)"
            add_v(v_bk, motion="zoom_in", fx="grain", trans="none")
            add_v(v_ed, motion="zoom_out", fx="grain", trans="fade_black")
            for c in self.project.clips:
                c.filters = ClipFilters(**{k: int(v) if k == "blur" else v for k, v in FILTER_PRESETS["シネマ"].items()})
            if fr_cine.exists():
                self.project.overlays.append(OverlayItem(id=self._uid("ov"), name="シネマ黒帯", file_path=str(fr_cine), start=0.0, duration=8.0, pos_x=50, pos_y=50, scale=100, border_radius=0))
            if bgm_pno.exists():
                self.project.bgm = BgmTrack(name="Emotional Piano BGM", file_path=str(bgm_pno), duration=probe_media_duration(str(bgm_pno)))
            self.project.texts.append(TextOverlay(id=self._uid("txt"), text="Cinematic Vlog Story", start=0.6, duration=3.2, font_size=42, bg_opacity=0.0, anim="fade", pos_y=86))
            self.current_time = 1.2
        else:
            self.current_time = 0.0

        if not self.project.clips and kind != "empty":
            self._add_demo_clip(0, record_undo=False)
        active_clip = self.project.find_clip_at(self.current_time)
        self.selected_type, self.selected_id = ("clip", active_clip[1].id) if active_clip else (None, None)
        self._refresh_all()
        self._saved_project = self._project_json()
        self._autosaved_project = self._saved_project

    def _audition_selected_asset(self) -> None:
        cur = self.asset_list.currentItem()
        if cur:
            meta = cur.data(Qt.ItemDataRole.UserRole)
            if meta and meta["sub"] in ("bgm", "sfx"):
                self.audio.audition(meta["path"])
                self.statusBar().showMessage(f"試聴中: {meta['name']}", 2500)

    def _insert_selected_builtin_asset(self) -> None:
        cur = self.asset_list.currentItem()
        if cur:
            meta = cur.data(Qt.ItemDataRole.UserRole)
            if meta:
                sub, path = meta["sub"], meta["path"]
                if sub == "videos":
                    self._add_video_file(path)
                elif sub == "stickers":
                    self._add_overlay_file(path, "image", full_frame=meta["file_name"].startswith("frame_"))
                elif sub == "bgm":
                    self._set_bgm_file(path)
                elif sub == "sfx":
                    self._add_sfx_file(path)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            path, ext = url.toLocalFile(), Path(url.toLocalFile()).suffix.lower()
            if ext in {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}:
                self._add_video_file(path)
            elif ext in {".mp3", ".wav", ".ogg", ".m4a", ".flac"}:
                self._set_bgm_file(path)
            elif ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
                self._add_overlay_file(path, "image")

    def _import_videos_dialog(self) -> None:
        for p in QFileDialog.getOpenFileNames(self, "動画を選択", str(Path.home()), "Video (*.mp4 *.mov *.webm *.mkv *.avi *.m4v);;All (*)")[0]:
            self._add_video_file(p)

    def _add_video_file(self, path: str) -> None:
        if os.path.exists(path):
            self._push_undo()
            d = probe_media_duration(path)
            c = VideoClip(id=self._uid("clip"), name=Path(path).name, clip_type="video", file_path=path, source_duration=d, trim_start=0.0, trim_end=d, fade_in=0.0, fade_out=0.0)
            self.project.clips.append(c)
            self.selected_type, self.selected_id = "clip", c.id
            self._refresh_all()

    def _add_demo_clip(self, style_idx: Optional[int] = None, record_undo: bool = True) -> None:
        if record_undo:
            self._push_undo()
        key, name, *_ = DEMO_STYLES[(style_idx if style_idx is not None else len(self.project.clips)) % len(DEMO_STYLES)]
        c = VideoClip(id=self._uid("clip"), name=name, clip_type="demo", demo_style=key)
        self.project.clips.append(c)
        self.selected_type, self.selected_id = "clip", c.id
        if record_undo:
            self._refresh_all()

    def _import_overlay_dialog(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "PiP/画像を選択", str(Path.home()), "Media (*.png *.jpg *.jpeg *.webp *.mp4 *.mov *.webm);;All (*)")
        if p:
            self._add_overlay_file(p, "video" if Path(p).suffix.lower() in {".mp4", ".mov", ".webm", ".mkv", ".avi"} else "image")

    def _add_overlay_file(self, path: str, media_type: str, full_frame: bool = False) -> None:
        self._push_undo()
        o = OverlayItem(id=self._uid("ov"), name=Path(path).stem.replace("_", " "), media_type=media_type, file_path=path,
                        start=round(self.current_time, 1), duration=round(min(10.0, probe_media_duration(path)) if media_type == "video" else 4.5, 1),
                        pos_x=50 if full_frame else 78, pos_y=50 if full_frame else 22, scale=100 if full_frame else 24,
                        opacity=1.0 if full_frame else 0.94, border_radius=0 if full_frame else 8)
        self.project.overlays.append(o)
        self.selected_type, self.selected_id = "overlay", o.id
        self._set_inspector_tab(3)
        self._refresh_all()

    def _import_bgm_dialog(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "BGMを選択", str(Path.home()), "Audio (*.mp3 *.wav *.ogg *.m4a *.flac);;All (*)")
        if p:
            self._set_bgm_file(p)

    def _set_bgm_file(self, path: str) -> None:
        self._push_undo()
        self.project.bgm = BgmTrack(name=Path(path).stem.replace("_", " "), file_path=path, duration=probe_media_duration(path))
        self._refresh_all()

    def _remove_bgm(self) -> None:
        if self.project.bgm:
            self._push_undo()
            self.audio.stop_all()
            self.project.bgm = None
            self._refresh_all()

    def _on_bgm_changed(self) -> None:
        if not self._updating_ui and self.project.bgm:
            self._record_property_edit()
            self.project.bgm.volume = self.bgm_vol_sl.value() / 100.0
            self.project.bgm.offset = self.bgm_off_spin.value()
            self.project.bgm.fade_in = self.bgm_fi_spin.value()
            self.project.bgm.fade_out = self.bgm_fo_spin.value()
            self.audio.sync_playback(self.project, self.current_time, self.is_playing, self.muted_preview)
            self._refresh_timeline()

    def _import_sfx_dialog(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "効果音を選択", str(Path.home()), "Audio (*.wav *.mp3 *.ogg *.m4a);;All (*)")
        if p:
            self._add_sfx_file(p)

    def _add_sfx_file(self, path: str) -> None:
        self._push_undo()
        s = SfxItem(id=self._uid("sfx"), name=Path(path).stem.replace("_", " "), file_path=path, start=round(self.current_time, 2), duration=round(max(0.3, min(8.0, probe_media_duration(path))), 2))
        self.project.sfx_list.append(s)
        self.selected_type, self.selected_id = "sfx", s.id
        self._refresh_all()

    def _add_text_overlay(self) -> None:
        self._push_undo()
        t = TextOverlay(id=self._uid("txt"), start=round(self.current_time, 1))
        self.project.texts.append(t)
        self.selected_type, self.selected_id = "text", t.id
        self._set_inspector_tab(2)
        self._refresh_all()

    def _import_srt(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "SRT読込", str(Path.home()), "SubRip (*.srt)")
        if p:
            try:
                entries = parse_srt_file(p)
            except (OSError, UnicodeError) as exc:
                QMessageBox.warning(self, "字幕の読み込みエラー", str(exc))
                return
            if entries:
                self._push_undo()
                for st, dur, txt in entries:
                    self.project.texts.append(TextOverlay(id=self._uid("txt"), text=txt, start=st, duration=dur))
                self._refresh_all()
                self._toast(f"字幕を {len(entries)} 件読み込みました")
            else:
                self._toast("読み込める字幕がありません")

    def _export_srt(self) -> None:
        if self.project.texts:
            p, _ = QFileDialog.getSaveFileName(self, "SRT書出", str(Path.home() / "subtitles.srt"), "SubRip (*.srt)")
            if p:
                write_srt_file(p, self.project.texts)

    def _add_marker(self) -> None:
        self._push_undo()
        self.project.markers.append(TimelineMarker(id=self._uid("mk"), time=round(self.current_time, 2), label=f"M{len(self.project.markers) + 1}"))
        self._refresh_timeline()

    def _split_at_source_time(self, idx: int, clip: VideoClip, source_time: float, right_name: str) -> VideoClip:
        right = copy.deepcopy(clip)
        right.id, right.name = self._uid("clip"), right_name
        if clip.reverse:
            clip.trim_start = right.trim_end = source_time
        else:
            clip.trim_end = right.trim_start = source_time
        clip.fade_out = right.fade_in = 0.0
        right.transition_in = "none"
        self.project.clips.insert(idx + 1, right)
        return right

    def _split_clip_at_playhead(self) -> bool:
        act = self.project.find_clip_at(self.current_time)
        if not act:
            return False
        idx, clip, start, end = act
        local_t = self.current_time - start
        min_duration = max(0.15, 0.1 / clip.speed)
        if min(local_t, end - self.current_time) < min_duration:
            return False
        source_delta = local_t * clip.speed
        source_time = clip.trim_end - source_delta if clip.reverse else clip.trim_start + source_delta
        self._push_undo()
        right = self._split_at_source_time(idx, clip, source_time, clip.name if "(2)" in clip.name else f"{clip.name} (2)")
        self.selected_type, self.selected_id = "clip", right.id
        self._refresh_all()
        return True

    def _insert_freeze_frame(self) -> None:
        act = self.project.find_clip_at(self.current_time)
        if act:
            idx, c, s, _ = act
            self._push_undo()
            fr = copy.deepcopy(c)
            fr.id, fr.name = self._uid("clip"), f"{c.name} (静止2s)"
            fr.clip_type = "demo" if c.clip_type == "demo" else "freeze"
            fr.freeze_time = c.source_time(self.current_time - s)
            fr.trim_start, fr.trim_end, fr.source_duration, fr.speed, fr.transition_in = 0.0, 2.0, 2.0, 1.0, "none"
            self.project.clips.insert(idx + 1, fr)
            self.selected_type, self.selected_id = "clip", fr.id
            self._refresh_all()

    def _trim_inspector_clip(self, trim: Callable[[], None]) -> None:
        active = self.project.find_clip_at(self.current_time)
        if active and active[1] is self._current_clip():
            trim()
        else:
            self._toast("選択中の映像クリップに再生位置を合わせてください")

    def _trim_clip_start_to_playhead(self) -> None:
        act = self.project.find_clip_at(self.current_time)
        if act and (self.current_time - act[2]) >= 0.05 and (act[3] - self.current_time) >= 0.2:
            self._push_undo()
            clip = act[1]
            delta = (self.current_time - act[2]) * clip.speed
            if clip.reverse:
                clip.trim_end = max(clip.trim_start + 0.1, clip.trim_end - delta)
            else:
                clip.trim_start = min(clip.trim_end - 0.1, clip.trim_start + delta)
            self.current_time = act[2]
            self._refresh_all()

    def _trim_clip_end_to_playhead(self) -> None:
        act = self.project.find_clip_at(self.current_time)
        if act and (self.current_time - act[2]) >= 0.2 and self.current_time < act[3]:
            self._push_undo()
            clip = act[1]
            delta = (self.current_time - act[2]) * clip.speed
            if clip.reverse:
                clip.trim_start = min(clip.trim_end - 0.1, clip.trim_end - delta)
            else:
                clip.trim_end = max(clip.trim_start + 0.1, clip.trim_start + delta)
            self._refresh_all()

    def _duplicate_selected(self) -> None:
        if self.selected_type == "clip" and self._current_clip():
            c = self._current_clip()
            assert c is not None
            self._push_undo()
            d = copy.deepcopy(c)
            d.id, d.name = self._uid("clip"), f"{c.name} (コピー)"
            self.project.clips.insert(self.project.clips.index(c) + 1, d)
            self.selected_id = d.id
            self._refresh_all()
        elif self.selected_type == "text" and self._current_text():
            t = self._current_text()
            assert t is not None
            self._push_undo()
            d = copy.deepcopy(t)
            d.id, d.start = self._uid("txt"), round(t.start + t.duration + 0.2, 1)
            self.project.texts.append(d)
            self.selected_id = d.id
            self._refresh_all()
        elif self.selected_type == "overlay" and self._current_overlay():
            o = self._current_overlay()
            assert o is not None
            self._push_undo()
            d = copy.deepcopy(o)
            d.id, d.start = self._uid("ov"), round(o.start + o.duration + 0.2, 1)
            self.project.overlays.append(d)
            self.selected_id = d.id
            self._refresh_all()
        elif self.selected_type == "sfx":
            s = next((x for x in self.project.sfx_list if x.id == self.selected_id), None)
            if s:
                self._push_undo()
                d = copy.deepcopy(s)
                d.id, d.start = self._uid("sfx"), round(s.start + s.duration + 0.2, 2)
                self.project.sfx_list.append(d)
                self.selected_id = d.id
                self._refresh_all()

    def _delete_selected(self) -> None:
        if not self.selected_id:
            return
        self._push_undo()
        if self.selected_type == "clip":
            self.project.clips = [c for c in self.project.clips if c.id != self.selected_id]
            self.selected_id = self.project.clips[0].id if self.project.clips else None
            self.selected_type = "clip" if self.selected_id else None
        elif self.selected_type == "text":
            self.project.texts = [t for t in self.project.texts if t.id != self.selected_id]
            self.selected_id = self.selected_type = None
        elif self.selected_type == "overlay":
            self.project.overlays = [o for o in self.project.overlays if o.id != self.selected_id]
            self.selected_id = self.selected_type = None
        elif self.selected_type == "sfx":
            self.project.sfx_list = [s for s in self.project.sfx_list if s.id != self.selected_id]
            self.selected_id = self.selected_type = None
        self.current_time = min(self.current_time, self.project.total_duration())
        self._refresh_all()

    def _apply_grade_to_all(self) -> None:
        c = self._current_clip()
        if c:
            self._push_undo()
            for x in self.project.clips:
                x.filters = copy.deepcopy(c.filters)

    def _on_preview_mute_toggled(self, ch: bool) -> None:
        self.muted_preview = ch
        ic = "#E5E5EA" if self.dark_mode else "#1D1D1F"
        self.btn_mute_prev.setIcon(AppleIcons.get("mute" if ch else "volume", ic, 16))
        self.audio.sync_playback(self.project, self.current_time, self.is_playing, self.muted_preview)

    def _shuttle(self, d: int) -> None:
        self.shuttle_dir = d
        if not self.is_playing:
            self._toggle_play()

    def _toggle_play(self) -> None:
        self.is_playing = not self.is_playing
        play_ic = "#141416" if self.dark_mode else "#FFFFFF"
        if self.is_playing:
            if self.shuttle_dir > 0 and self.current_time >= self.project.total_duration() - 0.05:
                self.current_time = 0.0
            self._last_tick = time.perf_counter()
            self.play_btn.setIcon(AppleIcons.get("pause", play_ic, 16))
            self.audio.sync_playback(self.project, self.current_time, True, self.muted_preview)
            self.play_timer.start()
        else:
            self.play_btn.setIcon(AppleIcons.get("play", play_ic, 16))
            self.play_timer.stop()
            self.audio.stop_all()
            self.vu_meter.set_levels(0.0, 0.0)
            self._render_preview()

    def _on_play_tick(self) -> None:
        now = time.perf_counter()
        self.current_time += min(0.1, now - self._last_tick) * self.play_speed * self.shuttle_dir
        self._last_tick = now
        total = self.project.total_duration()
        if self.loop_enabled and self.loop_in is not None and self.loop_out is not None and self.loop_out > self.loop_in + 0.1:
            if self.shuttle_dir > 0 and self.current_time >= self.loop_out:
                self.current_time = self.loop_in
            elif self.shuttle_dir < 0 and self.current_time <= self.loop_in:
                self.current_time = self.loop_out
        elif self.current_time >= total or (self.current_time <= 0.0 and self.shuttle_dir < 0):
            if self.loop_enabled and self.shuttle_dir > 0:
                self.current_time = 0.0
            else:
                self.current_time = max(0.0, min(total, self.current_time))
                self._toggle_play()
                return
        self.audio.sync_playback(self.project, self.current_time, True, self.muted_preview)
        if not self.muted_preview and (self.project.bgm or self.project.sfx_list):
            base = self.project.bgm.volume if self.project.bgm and not self.project.bgm.muted else 0.3
            self.vu_meter.set_levels(base * (0.55 + 0.45 * abs(math.sin(self.current_time * 9.3))), base * (0.55 + 0.45 * abs(math.cos(self.current_time * 8.1))))
        else:
            self.vu_meter.set_levels(0.0, 0.0)
        self._render_preview()
        self._refresh_timeline()

    def _seek(self, t: float) -> None:
        self._skim_time = None
        self.current_time = max(0.0, min(self.project.total_duration(), t))
        self.audio.sync_playback(self.project, self.current_time, self.is_playing, self.muted_preview)
        self._render_preview()
        self._refresh_timeline()

    def _on_aspect_changed(self, key: str) -> None:
        if key == self.project.aspect_key:
            return
        self._push_undo()
        self.project.aspect_key = key
        self._refresh_all()

    def _sync_project_format(self) -> None:
        with QSignalBlocker(self.act_cinema):
            self.act_cinema.setChecked(self.project.cinema_bars)
        with QSignalBlocker(self.aspect_combo):
            self.aspect_combo.setCurrentText(self.project.aspect_key)
        w, h = self.project.resolution
        self.monitor_info_lbl.setText(f"{w} × {h}  •  30p")

    def _save_snapshot(self) -> None:
        p, _ = QFileDialog.getSaveFileName(self, "静止画を保存", str(Path.home() / "frame.png"), "PNG (*.png)")
        if p:
            composite_frame_qimage(self.project, self.current_time, self.cache, preview_scale=1.0)[0].save(p, "PNG")
            self._toast("静止画を保存しました")

    def _on_timeline_clip_trimmed(self, cid: str, ni: float, no: float) -> None:
        c = next((x for x in self.project.clips if x.id == cid), None)
        if c:
            c.trim_start, c.trim_end = ni, no
            self._refresh_all()

    def _on_timeline_clip_reordered(self, cid: str, new_idx: int) -> None:
        old = next((i for i, c in enumerate(self.project.clips) if c.id == cid), -1)
        if old >= 0:
            c = self.project.clips.pop(old)
            self.project.clips.insert(max(0, min(len(self.project.clips), new_idx - 1 if new_idx > old else new_idx)), c)
            self._refresh_all()

    def _on_timeline_overlay_updated(self, oid: str, ns: float, nd: float) -> None:
        o = next((x for x in self.project.overlays if x.id == oid), None)
        if o:
            o.start, o.duration = ns, nd
            self._refresh_all()

    def _on_timeline_text_updated(self, tid: str, ns: float, nd: float) -> None:
        t = next((x for x in self.project.texts if x.id == tid), None)
        if t:
            t.start, t.duration = ns, nd
            self._refresh_all()

    def _on_timeline_sfx_moved(self, sid: str, ns: float) -> None:
        s = next((x for x in self.project.sfx_list if x.id == sid), None)
        if s:
            s.start = ns
            self._refresh_all()

    def _on_timeline_context_action(self, act: str) -> None:
        if act.startswith("label:"):
            c = self._current_clip()
            if c:
                self._push_undo()
                c.label_color = act.split(":", 1)[1]
                self._refresh_timeline()
                self._toast("クリップ色ラベルを変更しました")
            return
        fn = {"split": self._split_clip_at_playhead, "trim_in": self._trim_clip_start_to_playhead, "trim_out": self._trim_clip_end_to_playhead, "freeze": self._insert_freeze_frame, "duplicate": self._duplicate_selected, "delete": self._delete_selected}.get(act)
        if fn:
            fn()

    def _toast(self, msg: str) -> None:
        if hasattr(self, "toast"):
            self.toast.show_message(msg)

    def _toggle_split_compare(self, checked: bool) -> None:
        self.split_compare = checked
        self.preview_label.split_mode = checked
        self._render_preview()
        self._toast("◀▶ ワイプ比較 ON (中央バーをドラッグ)" if checked else "ワイプ比較 OFF")

    def _toggle_skimmer(self, checked: bool) -> None:
        self.skimmer_enabled = checked
        if not checked:
            self._skim_time = None
            self._render_preview()
        self._toast("ホバースキマー ON" if checked else "ホバースキマー OFF")

    def _toggle_loop_playback(self, checked: bool) -> None:
        self.loop_enabled = checked
        self._refresh_timeline()
        self._toast("ループ再生 ON" if checked else "ループ再生 OFF")

    def _set_loop_in(self) -> None:
        self.loop_in = round(self.current_time, 2)
        if self.loop_out is None or self.loop_out <= self.loop_in:
            self.loop_out = round(self.project.total_duration(), 2)
        self.btn_loop_tl.setChecked(True)
        self._refresh_timeline()
        self._toast(f"イン点 (I) を {self.loop_in:.1f}s に設定")

    def _set_loop_out(self) -> None:
        self.loop_out = round(self.current_time, 2)
        if self.loop_in is None or self.loop_in >= self.loop_out:
            self.loop_in = 0.0
        self.btn_loop_tl.setChecked(True)
        self._refresh_timeline()
        self._toast(f"アウト点 (O) を {self.loop_out:.1f}s に設定")

    def _clear_loop_range(self) -> None:
        self.loop_in = self.loop_out = None
        self.btn_loop_tl.setChecked(False)
        self._refresh_timeline()
        self._toast("ループ範囲を解除しました")

    def _on_timeline_skim(self, t: float) -> None:
        if not self.skimmer_enabled or self.is_playing:
            return
        now = time.perf_counter()
        if now - self._last_skim_render < 0.042:
            return
        self._last_skim_render = now
        self._skim_time = max(0.0, min(self.project.total_duration(), t))
        self._render_preview()

    def _on_timeline_skim_ended(self) -> None:
        if self._skim_time is not None:
            self._skim_time = None
            self._render_preview()

    def _on_preview_item_dragged(self, px: int, py: int) -> None:
        item = self._current_text() or self._current_overlay()
        if item and (item.pos_x, item.pos_y) != (px, py):
            self._record_property_edit()
            item.pos_x, item.pos_y = px, py
            self._sync_inspector()
            self._render_preview()

    def _on_preview_item_scaled(self, new_scale: int) -> None:
        overlay = self._current_overlay()
        if overlay and overlay.scale != new_scale:
            self._record_property_edit()
            overlay.scale = new_scale
            self._sync_inspector()
            self._render_preview()

    def _on_preview_wheel_scale(self, delta: int) -> None:
        text = self._current_text()
        if text:
            size = max(16, min(120, text.font_size + delta))
            if size != text.font_size:
                self._record_property_edit()
                text.font_size = size
                self._sync_inspector()
                self._render_preview()
        else:
            overlay = self._current_overlay()
            if overlay:
                self._on_preview_item_scaled(max(10, min(100, overlay.scale + delta)))

    def _auto_detect_bgm_beats(self) -> None:
        if not self.project.bgm:
            self._toast("先にBGMトラックを設定してください")
            return
        beats = detect_bgm_beats(self.project.bgm.file_path, self.project.total_duration())
        if not beats:
            self._toast("ビートを検出できませんでした (WAV形式対応)")
            return
        self._push_undo()
        existing = {round(m.time, 1) for m in self.project.markers}
        added = 0
        for idx, bt in enumerate(beats, 1):
            if round(bt, 1) not in existing:
                self.project.markers.append(TimelineMarker(self._uid("bm"), bt, f"♪{idx}"))
                existing.add(round(bt, 1))
                added += 1
        self._refresh_timeline()
        self._toast(f"♪ BGMから {added}個のビートマーカーを自動配置しました")

    def _toggle_bgm_ducking(self) -> None:
        if not self.project.bgm:
            self._toast("BGMが設定されていません")
            return
        self.project.bgm.auto_ducking = not self.project.bgm.auto_ducking
        self._toast("BGM自動ダッキング ON" if self.project.bgm.auto_ducking else "BGM自動ダッキング OFF")

    def _on_preview_quality_changed(self, idx: int) -> None:
        self.preview_scale = (0.42, 0.58, 1.0)[max(0, min(2, idx))]
        self._render_preview()
        self._toast(f"プレビュー画質: {('軽量 1/2', '標準画質', 'フル高画質')[max(0, min(2, idx))]}")

    def _auto_cut_to_beats(self) -> None:
        if not self.project.clips:
            return
        beats = sorted(m.time for m in self.project.markers if m.label.startswith("♪"))
        if not beats and self.project.bgm:
            beats = detect_bgm_beats(self.project.bgm.file_path, self.project.total_duration(), min_gap=0.75)
        if not beats:
            self._toast("先にBGMを設定するかビート検出を実行してください")
            return
        self._push_undo()
        cuts = 0
        for bt in beats[:24]:
            found = self.project.find_clip_at(bt)
            if not found:
                continue
            idx, c, s, e = found
            local = bt - s
            if local <= 0.35 or (e - bt) <= 0.35:
                continue
            source_delta = local * c.speed
            split_src = c.trim_end - source_delta if c.reverse else c.trim_start + source_delta
            if split_src <= c.trim_start + 0.2 or split_src >= c.trim_end - 0.2:
                continue
            self._split_at_source_time(idx, c, split_src, f"{c.name} (Beat)")
            cuts += 1
        self._refresh_all()
        self._toast(f"✂ ビートに合わせて {cuts}箇所を自動カットしました")

    @staticmethod
    def _from_dict(cls, d: dict):
        valid = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in valid})

    def _load_project_dict(self, raw: dict, source: Optional[Path] = None, *, recovery: bool = False) -> bool:
        clips = [self._from_dict(VideoClip, {**c, "filters": self._from_dict(ClipFilters, c.get("filters", {}))}) for c in raw.get("clips", [])]
        project = ProjectState(
            aspect_key=raw.get("aspect_key", "16:9 HD (1280×720)"),
            clips=clips,
            overlays=[self._from_dict(OverlayItem, o) for o in raw.get("overlays", [])],
            texts=[self._from_dict(TextOverlay, t) for t in raw.get("texts", [])],
            bgm=self._from_dict(BgmTrack, raw["bgm"]) if raw.get("bgm") else None,
            sfx_list=[self._from_dict(SfxItem, s) for s in raw.get("sfx_list", [])],
            markers=[self._from_dict(TimelineMarker, m) for m in raw.get("markers", [])],
            track_enabled=raw.get("track_enabled", {"T1": True, "V2": True, "V1": True, "A1": True, "A2": True}),
            cinema_bars=bool(raw.get("cinema_bars", False)),
            visualizer_mode=str(raw.get("visualizer_mode", "none")),
            watermark_text=str(raw.get("watermark_text", "")),
            split_layout=str(raw.get("split_layout", "single")),
            audio_eq=str(raw.get("audio_eq", "flat")),
            progress_bar=str(raw.get("progress_bar", "none")),
        )
        if source:
            self._resolve_project_media(project, source.parent)
        payload = json.dumps(asdict(project), ensure_ascii=False, indent=2).encode("utf-8")
        if source:
            missing = project_missing_media(project)
            if missing and not self._prompt_relink_media(missing):
                return False
        if self.is_playing:
            self._toggle_play()
        self.cache.close_all()
        self.project = project
        self._project_path = None if recovery else source
        if recovery:
            # A recovered copy has no save destination until explicitly saved.
            self._saved_project = b""
            self._autosaved_project = self._project_json()
        else:
            self._saved_project = payload
            self._autosaved_project = payload
        self._finish_property_edit()
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.current_time = 0.0
        self._skim_time = None
        self.setWindowTitle(f"{source.name} — CutCraft Pro" if source and not recovery else "CutCraft Pro")
        for items in (self.project.clips, self.project.overlays, self.project.texts, self.project.sfx_list, self.project.markers):
            for item in items:
                suffix = re.search(r"_(\d+)$", item.id)
                if suffix:
                    self._id_counter = max(self._id_counter, int(suffix[1]) + 1)
        with QSignalBlocker(self.act_cinema):
            self.act_cinema.setChecked(self.project.cinema_bars)
        self.selected_type, self.selected_id = ("clip", clips[0].id) if clips else (None, None)
        self._refresh_all()
        return True

    @staticmethod
    def _resolve_project_media(project: ProjectState, directory: Path) -> None:
        for item, attr in project_media_references(project):
            original = getattr(item, attr)
            if not original:
                continue
            path = Path(original)
            portable_path = PurePosixPath(original.replace("\\", "/"))
            if not path.is_absolute() and not portable_path.is_absolute() and not re.match(r"^[A-Za-z]:/", str(portable_path)):
                path = directory / Path(*portable_path.parts)
                setattr(item, attr, str(path))
            parts = portable_path.parts
            if not path.is_file() and parts[-4:-2] == ("cutcraft_desktop", "assets"):
                bundled = ASSETS_DIR.joinpath(*parts[-2:])
                if bundled.is_file():
                    setattr(item, attr, str(bundled))

    def _prompt_relink_media(self, missing: Dict[str, List[Tuple[object, str]]], *, undoable: bool = False) -> bool:
        dialog = RelinkMediaDialog(missing, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        replacements = {old: new for old, new in dialog.replacements.items() if Path(new).is_file()}
        if replacements and undoable:
            self._push_undo()
        for old, new in replacements.items():
            for item, attr in missing[old]:
                setattr(item, attr, new)
        return True

    def _relink_current_project(self) -> None:
        missing = project_missing_media(self.project)
        if not missing:
            self._toast("未接続の素材はありません")
        elif self._prompt_relink_media(missing, undoable=True):
            self._refresh_all()

    def _restore_autosave(self) -> None:
        if not AUTOSAVE_PATH.exists():
            self._toast("自動保存ファイルが見つかりません")
            return
        try:
            raw = json.loads(AUTOSAVE_PATH.read_text(encoding="utf-8"))
            if self._confirm_project_switch() and self._load_project_dict(raw, AUTOSAVE_PATH, recovery=True):
                self._toast("自動保存を復元しました。保存すると新しいプロジェクトファイルになります")
        except Exception as exc:
            QMessageBox.warning(self, "復元エラー", str(exc))

    def _auto_balance_color(self) -> None:
        c = self._current_clip()
        if not c:
            self._toast("クリップを選択してください")
            return
        found = self.project.find_clip_at(self.current_time)
        local_t = max(0.0, self.current_time - found[2]) if (found and found[1].id == c.id) else (c.duration * 0.5)
        raw = get_clip_bgr_at_local(c, local_t, 320, 180, self.cache, bypass_grade=True)
        if raw is None or raw.size == 0:
            return
        self._push_undo()
        b_m, g_m, r_m = float(raw[:, :, 0].mean()), float(raw[:, :, 1].mean()), float(raw[:, :, 2].mean())
        luma = 0.114 * raw[:, :, 0] + 0.587 * raw[:, :, 1] + 0.299 * raw[:, :, 2]
        p5, p95 = float(np.percentile(luma, 5)), float(np.percentile(luma, 95))
        span = max(35.0, p95 - p5)
        target_contrast = max(0.85, min(1.45, 215.0 / span))
        target_bright = max(-35.0, min(35.0, (124.0 - float(luma.mean())) * 0.55))
        target_temp = max(-30.0, min(30.0, (b_m - r_m) * 0.35))
        target_tint = max(-22.0, min(22.0, (g_m - (r_m + b_m) * 0.5) * 0.35))
        c.filters.contrast = round(target_contrast, 2)
        c.filters.brightness = round(target_bright, 1)
        c.filters.temperature = round(target_temp, 1)
        c.filters.tint = round(target_tint, 1)
        self._sync_inspector()
        self._render_preview()
        self._toast("自動カラー補正を適用しました")

    def _open_script_telop_dialog(self) -> None:
        total = max(1.0, self.project.total_duration())
        dlg = ScriptTelopDialog(total, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        lines = [ln.strip() for ln in dlg.edit.toPlainText().splitlines() if ln.strip()]
        if not lines:
            return
        self._push_undo()
        preset = TELOP_PRESETS.get(dlg.preset_combo.currentText(), {})
        even_mode = (dlg.mode_combo.currentIndex() == 0)
        per_dur = (total / len(lines)) if even_mode else dlg.sec_spin.value()
        cur_t = 0.0
        for ln in lines:
            dur = round(max(0.4, per_dur - 0.08), 2)
            txt = TextOverlay(id=self._uid("txt"), text=ln, start=round(cur_t, 2), duration=dur)
            for k, v in preset.items():
                if hasattr(txt, k):
                    setattr(txt, k, v)
            self.project.texts.append(txt)
            cur_t += per_dur
        self._refresh_all()
        self._toast(f"台本から {len(lines)}件のテロップを一括生成しました")

    def _toggle_cinema_bars(self, checked: bool) -> None:
        if self.project.cinema_bars == checked:
            return
        self._push_undo()
        self.project.cinema_bars = checked
        self._render_preview()
        self._toast("2.39:1 シネマ黒帯 ON" if checked else "シネマ黒帯 OFF")

    def _toggle_cinema_focus(self, checked: bool) -> None:
        self._cinema_focus = checked
        for w in (self.icon_rail, self.left_drawer, self.right_inspector, self.timeline_panel):
            w.setVisible(not checked)
        self.btn_toggle_left.setChecked(not checked)
        self.btn_toggle_right.setChecked(not checked)
        self._render_preview()
        self._toast("集中シネマプレビュー (F11で解除)" if checked else "通常ワークスペースに戻しました")

    def _copy_clip_attributes(self) -> None:
        c = self._current_clip()
        if not c:
            self._toast("コピー元のクリップを選択してください")
            return
        self._copied_attrs = {
            "filters": copy.deepcopy(c.filters),
            "motion": c.motion,
            "fx_overlay": c.fx_overlay,
            "speed_ramp": c.speed_ramp,
        }
        self._toast(f"「{c.name}」の色補正・エフェクト属性をコピーしました")

    def _paste_clip_attributes(self) -> None:
        c = self._current_clip()
        if not c or not self._copied_attrs:
            self._toast("先にクリップ属性をコピーしてください (Ctrl+Shift+C)")
            return
        self._push_undo()
        c.filters = copy.deepcopy(self._copied_attrs["filters"])
        c.motion = self._copied_attrs["motion"]
        c.fx_overlay = self._copied_attrs["fx_overlay"]
        c.speed_ramp = self._copied_attrs["speed_ramp"]
        self._sync_inspector()
        self._refresh_timeline()
        self._render_preview()
        self._toast(f"「{c.name}」に属性をペーストしました")

    def _open_auto_edit_wizard(self) -> None:
        dlg = AutoEditWizardDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        vibe = dlg.selected_vibe
        self._push_undo()
        for idx, c in enumerate(self.project.clips):
            c.transition_in = "dissolve" if idx > 0 else "none"
            if vibe == "cinema":
                c.filters = ClipFilters(contrast=1.14, saturation=0.92, split_tone=55.0, vignette=28.0, curve_shadows=-10.0, curve_highlights=8.0)
                c.speed_ramp = "hero_slow" if idx % 2 == 0 else "none"
                c.fx_overlay = "film_grain"
            elif vibe == "cyber":
                c.filters = ClipFilters(contrast=1.22, saturation=1.35, temperature=-18.0, tint=16.0, sharpness=25.0)
                c.speed_ramp = "pulse"
                c.fx_overlay = "vhs" if idx % 2 == 1 else "glow"
            elif vibe == "viral":
                c.filters = ClipFilters(contrast=1.18, saturation=1.24, brightness=6.0, sharpness=20.0)
                c.speed_ramp = "ramp_up" if idx == 0 else "none"
                c.fx_overlay = "none"
            else:
                c.filters = ClipFilters(contrast=1.10, saturation=1.15, brightness=4.0, sharpness=15.0)
                c.speed_ramp = "none"
                c.fx_overlay = "none"
        self.project.cinema_bars = (vibe == "cinema")
        self.act_cinema.setChecked(self.project.cinema_bars)
        if self.project.bgm:
            self.project.bgm.auto_ducking = True
        style_map = {"cinema": ("cinematic", "CINEMA STORY", 50, 50), "cyber": ("neon_badge", "FUTURE EDITION", 50, 50), "viral": ("apple_glass", "必見ハイライト！", 50, 82), "youtube": ("lower_third", "CutCraft Studio 解説", 32, 82)}
        ts, ttxt, tx, ty = style_map[vibe]
        self.project.texts.append(TextOverlay(id=self._uid("txt"), text=ttxt, start=0.3, duration=3.0, font_size=46, pos_x=tx, pos_y=ty, anim="slide_up", title_style=ts))
        self._refresh_all()
        self._toast(f"✨ 自動演出 ({vibe}) をプロジェクト全体へ適用しました")

    def _on_visualizer_changed(self, idx: int) -> None:
        self.project.visualizer_mode = VISUALIZER_MODES[max(0, min(len(VISUALIZER_MODES) - 1, idx))][0]
        self._render_preview()
        self._toast(f"音声ビジュアライザー: {VISUALIZER_MODES[max(0, min(len(VISUALIZER_MODES) - 1, idx))][1]}")

    def _on_split_layout_changed(self, idx: int) -> None:
        self.project.split_layout = SPLIT_LAYOUTS[max(0, min(len(SPLIT_LAYOUTS) - 1, idx))][0]
        self._render_preview()
        self._toast(f"画面レイアウト: {SPLIT_LAYOUTS[max(0, min(len(SPLIT_LAYOUTS) - 1, idx))][1]}")

    def _load_cube_lut_dialog(self) -> None:
        c = self._current_clip()
        if not c:
            self._toast("LUTを適用するクリップを選択してください")
            return
        p, _ = QFileDialog.getOpenFileName(self, "3D LUT (.cube) ファイルを選択", str(Path.home()), "3D LUT (*.cube)")
        if not p:
            return
        if load_cube_lut(p) is None:
            QMessageBox.warning(self, "LUT読込エラー", "有効な 3D LUT (.cube) ファイルではありません。")
            return
        self._push_undo()
        c.filters.lut_path = p
        self._sync_inspector()
        self._render_preview()
        self._toast(f"3D LUT「{Path(p).name}」を適用しました")

    def _clear_cube_lut(self) -> None:
        c = self._current_clip()
        if c and getattr(c.filters, "lut_path", ""):
            self._push_undo()
            c.filters.lut_path = ""
            self._sync_inspector()
            self._render_preview()
            self._toast("3D LUT を解除しました")

    def _build_photo_slideshow(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "スライドショーにする写真を選択 (複数選択可)", str(Path.home()), "画像 (*.png *.jpg *.jpeg *.webp)")
        if not paths:
            return
        self._push_undo()
        motions = ("zoom_in", "zoom_out", "pan_right", "pan_left")
        for idx, p in enumerate(paths):
            c = VideoClip(
                id=self._uid("clip"),
                name=Path(p).stem,
                clip_type="video",
                file_path=p,
                source_duration=3.5,
                trim_start=0.0,
                trim_end=3.5,
                motion=motions[idx % len(motions)],
                transition_in="dissolve" if idx > 0 else "none",
                fade_in=0.25 if idx == 0 else 0.0,
                fade_out=0.35 if idx == len(paths) - 1 else 0.0,
            )
            self.project.clips.append(c)
        self._refresh_all()
        self._toast(f"写真 {len(paths)}枚からKen Burns付きスライドショーを生成しました")

    def _apply_workspace_layout(self, idx: int) -> None:
        if self._cinema_focus:
            self.btn_focus.setChecked(False)
        if idx == 0:
            self.left_drawer.setVisible(True)
            self.right_inspector.setVisible(True)
            self.timeline_panel.setVisible(True)
            self.h_split.setSizes([285, 795, 370])
            self.v_split.setSizes([600, 340])
            self.timeline.set_lane_height(40)
            self._toast("ワークスペース: 標準編集モード")
        elif idx == 1:
            self.left_drawer.setVisible(False)
            self.right_inspector.setVisible(True)
            self.timeline_panel.setVisible(True)
            self.h_split.setSizes([0, 960, 440])
            self.v_split.setSizes([660, 220])
            active = self.project.find_clip_at(self.current_time)
            if self._current_clip() is None and active:
                self.selected_type, self.selected_id = "clip", active[1].id
            self._set_inspector_tab(1)
            self._refresh_all()
            self._toast("ワークスペース: カラーグレーディング特化")
        else:
            self.left_drawer.setVisible(False)
            self.right_inspector.setVisible(False)
            self.timeline_panel.setVisible(True)
            self.v_split.setSizes([420, 460])
            self.timeline.set_lane_height(54)
            self._toast("ワークスペース: タイムライン集中モード")
        self.btn_toggle_left.setChecked(self.left_drawer.isVisible())
        self.btn_toggle_right.setChecked(self.right_inspector.isVisible())
        self._render_preview()

    def _duplicate_boomerang(self) -> None:
        c = self._current_clip()
        if not c:
            self._toast("ブーメラン化するクリップを選択してください")
            return
        idx = next((i for i, x in enumerate(self.project.clips) if x.id == c.id), -1)
        if idx < 0:
            return
        self._push_undo()
        rev = copy.deepcopy(c)
        rev.id = self._uid("clip")
        rev.name = f"{c.name} (逆再生)"
        rev.reverse = not c.reverse
        rev.transition_in = "none"
        self.project.clips.insert(idx + 1, rev)
        self._refresh_all()
        self._toast(f"「{c.name}」の逆再生ブーメランを直後に生成しました")

    def _nudge_selected(self, delta: float) -> None:
        t = self._current_text()
        if t:
            t.start = round(max(0.0, t.start + delta), 2)
            self._sync_inspector()
            self._refresh_timeline()
            self._render_preview()
            return
        o = self._current_overlay()
        if o:
            o.start = round(max(0.0, o.start + delta), 2)
            self._sync_inspector()
            self._refresh_timeline()
            self._render_preview()
            return
        if self.selected_type == "sfx":
            s = next((x for x in self.project.sfx_list if x.id == self.selected_id), None)
            if s:
                s.start = round(max(0.0, s.start + delta), 2)
                self._refresh_timeline()

    def _cycle_progress_bar(self) -> None:
        keys = [k for k, _ in PROGRESS_BAR_STYLES]
        cur = getattr(self.project, "progress_bar", "none")
        nxt = (keys.index(cur) + 1) % len(keys) if cur in keys else 1
        self.project.progress_bar = keys[nxt]
        self._render_preview()
        self._toast(PROGRESS_BAR_STYLES[nxt][1])

    def _open_thumbnail_studio(self) -> None:
        qi, _ = composite_frame_qimage(self.project, self.current_time, self.cache, preview_scale=1.0)
        if ThumbnailStudioDialog(qi, self).exec() == QDialog.DialogCode.Accepted:
            self._toast("1280×720 サムネイルを保存しました")

    def _detect_scene_cuts(self) -> None:
        c = self._current_clip()
        if not c or c.clip_type != "video":
            self._toast("実動画クリップを選択してください")
            return
        found = next((s for cl, s, _ in self.project.clip_layout() if cl.id == c.id), 0.0)
        rel_cuts = detect_scene_changes(c)
        if not rel_cuts:
            self._toast("大きなシーン変化は検出されませんでした")
            return
        self._push_undo()
        for idx, rc in enumerate(rel_cuts, 1):
            self.project.markers.append(TimelineMarker(self._uid("sc"), round(found + rc, 2), f"🎬{idx}"))
        self._refresh_timeline()
        self._toast(f"🎬 {len(rel_cuts)}箇所のシーン変化にマーカーを配置しました")

    def _export_youtube_chapters(self) -> None:
        entries = [(0.0, "イントロ")]
        for _, s, _ in self.project.clip_layout()[1:]:
            entries.append((s, f"シーン {len(entries)}"))
        for m in self.project.markers:
            entries.append((m.time, m.label))
        entries.sort(key=lambda x: x[0])
        dedup, last_s = [], -1
        for sec, label in entries:
            s_int = int(sec)
            if s_int != last_s:
                dedup.append(f"{s_int // 60:02d}:{s_int % 60:02d} {label}")
                last_s = s_int
        text = "\n".join(dedup)
        QApplication.clipboard().setText(text)
        self._toast(f"YouTubeチャプター ({len(dedup)}行) をクリップボードにコピーしました")

    def _set_channel_watermark(self) -> None:
        from PySide6.QtWidgets import QInputDialog
        txt, ok = QInputDialog.getText(self, "チャンネル透かし", "右下に表示するチャンネル名 / 透かし文字（空で非表示）:", text=self.project.watermark_text)
        if ok:
            self.project.watermark_text = txt.strip()
            self._render_preview()
            self._toast("チャンネル透かしを更新しました" if txt.strip() else "チャンネル透かしを非表示にしました")

    def _set_tool_mode(self, mode: str) -> None:
        self.tool_mode = mode
        self.btn_tool_select.setChecked(mode == "select")
        self.btn_tool_blade.setChecked(mode == "blade")
        self._refresh_timeline()
        self._toast("ブレードツール (クリックで即分割)" if mode == "blade" else "選択ツール (A)")

    def _on_blade_cut(self, clip_id: str, cut_t: float) -> None:
        self.current_time = max(0.0, min(self.project.total_duration(), cut_t))
        self.selected_type, self.selected_id = "clip", clip_id
        act = self.project.find_clip_at(self.current_time)
        if act and act[1].id == clip_id and self._split_clip_at_playhead():
            self._toast(f"✂ {cut_t:.1f}s でクリップを分割しました")
        else:
            self._refresh_all()
            self._toast("クリップの端に近すぎるため分割できません")

    def _on_tone_curve_changed(self, sh: float, mid: float, hi: float) -> None:
        c = self._current_clip()
        if not c:
            return
        if (c.filters.curve_shadows, c.filters.curve_midtones, c.filters.curve_highlights) == (sh, mid, hi):
            return
        self._record_property_edit()
        c.filters.curve_shadows, c.filters.curve_midtones, c.filters.curve_highlights = sh, mid, hi
        self._render_preview()

    def _add_overlay_keyframe(self) -> None:
        o = self._current_overlay()
        if not o:
            return
        self._push_undo()
        lt = round(max(0.0, min(o.duration, self.current_time - o.start)), 2)
        o.keyframes = [k for k in o.keyframes if abs(k["t"] - lt) > 0.05]
        o.keyframes.append({"t": lt, "pos_x": float(o.pos_x), "pos_y": float(o.pos_y), "scale": float(o.scale), "opacity": float(o.opacity)})
        o.keyframes.sort(key=lambda k: k["t"])
        self._sync_inspector()
        self._refresh_timeline()
        self._render_preview()
        self._toast(f"◆ キーフレームを追加 ({lt:.1f}s)")

    def _clear_overlay_keyframes(self) -> None:
        o = self._current_overlay()
        if not o or not o.keyframes:
            return
        self._push_undo()
        o.keyframes.clear()
        self._sync_inspector()
        self._refresh_timeline()
        self._render_preview()
        self._toast("キーフレームを全削除しました")

    def _jump_overlay_keyframe(self, direction: int) -> None:
        o = self._current_overlay()
        if not o or not o.keyframes:
            return
        times = sorted(o.start + k["t"] for k in o.keyframes)
        if direction > 0:
            nxt = [t for t in times if t > self.current_time + 0.03]
            if nxt:
                self._seek(nxt[0])
        else:
            prv = [t for t in times if t < self.current_time - 0.03]
            if prv:
                self._seek(prv[-1])

    def _jump_marker(self, direction: int) -> None:
        if not self.project.markers:
            return
        times = sorted(m.time for m in self.project.markers)
        if direction > 0:
            nxt = [t for t in times if t > self.current_time + 0.03]
            if nxt:
                self._seek(nxt[0])
                self._toast(f"次のマーカーへ移動 ({nxt[0]:.1f}s)")
        else:
            prv = [t for t in times if t < self.current_time - 0.03]
            if prv:
                self._seek(prv[-1])
                self._toast(f"前のマーカーへ移動 ({prv[-1]:.1f}s)")

    def _current_clip(self) -> Optional[VideoClip]:
        return next((c for c in self.project.clips if c.id == self.selected_id), None) if self.selected_type == "clip" else None

    def _current_overlay(self) -> Optional[OverlayItem]:
        return next((o for o in self.project.overlays if o.id == self.selected_id), None) if self.selected_type == "overlay" else None

    def _current_text(self) -> Optional[TextOverlay]:
        return next((t for t in self.project.texts if t.id == self.selected_id), None) if self.selected_type == "text" else None

    def _on_clip_list_selected(self, row: int) -> None:
        if not self._updating_ui and 0 <= row < len(self.project.clips):
            self.selected_type, self.selected_id = "clip", self.project.clips[row].id
            self._set_inspector_tab(0)
            self._sync_inspector()
            self._refresh_timeline()
            self._render_preview()

    def _on_overlay_list_selected(self, row: int) -> None:
        if not self._updating_ui and 0 <= row < len(self.project.overlays):
            o = self.project.overlays[row]
            self.selected_type, self.selected_id = "overlay", o.id
            self._set_inspector_tab(3)
            self._seek(o.start + 0.1)
            self._sync_inspector()

    def _on_text_list_selected(self, row: int) -> None:
        if not self._updating_ui and 0 <= row < len(self.project.texts):
            t = self.project.texts[row]
            self.selected_type, self.selected_id = "text", t.id
            self._set_inspector_tab(2)
            self._seek(t.start + min(0.1, t.duration / 2))
            self._sync_inspector()

    def _current_sfx(self) -> Optional[SfxItem]:
        return next((s for s in self.project.sfx_list if s.id == self.selected_id), None) if self.selected_type == "sfx" else None

    def _on_sfx_prop_edited(self) -> None:
        sfx = self._current_sfx()
        if self._updating_ui or sfx is None:
            return
        if self.sender() is self.sfx_start_spin:
            self._record_property_edit()
            sfx.start = self.sfx_start_spin.value()
        elif self.sender() is self.sfx_duration_spin:
            duration = self.sfx_duration_spin.value()
            if duration > sfx.duration:
                limit = probe_media_duration(sfx.file_path) if Path(sfx.file_path).is_file() else sfx.duration
                duration = min(duration, max(sfx.duration, round(limit, 3)))
                with QSignalBlocker(self.sfx_duration_spin):
                    self.sfx_duration_spin.setValue(duration)
            if duration == sfx.duration:
                return
            self._record_property_edit()
            sfx.duration = duration
        else:
            self._record_property_edit()
            sfx.volume = self.sfx_volume.value() / 100
        self._refresh_lists()
        self._refresh_timeline()
        self.audio.sync_playback(self.project, self.current_time, self.is_playing, self.muted_preview)

    def _on_sfx_list_selected(self, row: int) -> None:
        if not self._updating_ui and 0 <= row < len(self.project.sfx_list):
            s = self.project.sfx_list[row]
            self.selected_type, self.selected_id = "sfx", s.id
            self._seek(s.start)
            self._sync_inspector()

    def _on_timeline_selected(self, it: str, iid: str) -> None:
        self.selected_type, self.selected_id = it, iid
        if it in ("clip", "text", "overlay"):
            self._set_inspector_tab({"clip": 0, "text": 2, "overlay": 3}[it])
        item = self._current_text() or self._current_overlay()
        if item and not item.start <= self.current_time < item.start + item.duration:
            self._seek(item.start + min(0.1, item.duration / 2))
        self._refresh_all()

    def _on_clip_prop_edited(self) -> None:
        if self._updating_ui or not self._current_clip():
            return
        c = self._current_clip()
        assert c is not None
        self._record_property_edit()
        c.name = self.ins_clip_name.text()
        self.selection_heading.setText(f"V1  映像  ·  {c.name}")
        self.selection_heading.setToolTip(self.selection_heading.text())
        if self.sender() is self.ins_trim_in:
            c.trim_start = min(self.ins_trim_in.value(), max(0.0, c.trim_end - 0.1))
            with QSignalBlocker(self.ins_trim_in):
                self.ins_trim_in.setValue(c.trim_start)
        elif self.sender() is self.ins_trim_out:
            c.trim_end = min(c.source_duration, max(self.ins_trim_out.value(), c.trim_start + 0.1))
            with QSignalBlocker(self.ins_trim_out):
                self.ins_trim_out.setValue(c.trim_end)
        c.speed, c.reverse = self.ins_speed.value(), self.sw_reverse.isChecked()
        c.speed_ramp = SPEED_RAMP_PRESETS[self.ins_ramp_combo.currentIndex()][0]
        c.mosaic_enabled = self.sw_mosaic.isChecked()
        c.mosaic_mode = "pixel" if self.ins_ms_mode.currentIndex() == 0 else "blur"
        c.mosaic_x, c.mosaic_y = self.ins_ms_x.value(), self.ins_ms_y.value()
        c.mosaic_w, c.mosaic_h = self.ins_ms_w.value(), self.ins_ms_h.value()
        c.crop_l, c.crop_r = self.ins_crp_l.value(), self.ins_crp_r.value()
        c.crop_t, c.crop_b = self.ins_crp_t.value(), self.ins_crp_b.value()
        c.motion = MOTION_PRESETS[self.ins_motion_combo.currentIndex()][0]
        c.fx_overlay = FX_OVERLAYS[self.ins_fx_combo.currentIndex()][0]
        c.transition_in = TRANSITION_TYPES[self.ins_trans_combo.currentIndex()][0]
        c.transition_dur = self.ins_trans_dur.value()
        c.volume, c.muted = self.ins_clip_vol.value() / 100.0, self.sw_clip_mute.isChecked()
        c.scale, c.pan_x, c.pan_y, c.flip_h = self.ins_scale.value() / 100.0, float(self.ins_pan_x.value()), float(self.ins_pan_y.value()), self.btn_flip.isChecked()
        self._refresh_lists()
        self._refresh_timeline()
        self._render_preview()

    def _rotate_selected_clip(self) -> None:
        c = self._current_clip()
        if c:
            self._push_undo()
            c.rotation = (c.rotation + 90) % 360
            self.btn_rotate.setText(f"90°回転 ({c.rotation}°)")
            self._render_preview()

    def _apply_filter_preset(self, name: str) -> None:
        c = self._current_clip()
        if c:
            self._push_undo()
            c.filters = ClipFilters(**{k: int(v) if k == "blur" else v for k, v in FILTER_PRESETS[name].items()})
            self._sync_inspector()
            self._render_preview()

    def _apply_telop_preset(self, name: str) -> None:
        t = self._current_text()
        if t:
            self._push_undo()
            p = TELOP_PRESETS[name]
            t.color, t.bg_color, t.bg_opacity, t.font_size = str(p["color"]), str(p["bg_color"]), float(p["bg_opacity"]), int(p["font_size"])
            t.bold, t.outline, t.pos_x, t.pos_y, t.anim = bool(p["bold"]), bool(p["outline"]), int(p["pos_x"]), int(p["pos_y"]), str(p["anim"])
            self._sync_inspector()
            self._render_preview()

    def _on_filter_edited(self) -> None:
        if not self._updating_ui and self._current_clip():
            c = self._current_clip()
            assert c is not None
            self._record_property_edit()
            c.filters = ClipFilters(
                brightness=float(self.sl_bright.value()), contrast=self.sl_contrast.value() / 100.0,
                saturation=self.sl_sat.value() / 100.0, temperature=float(self.sl_temp.value()),
                tint=float(self.sl_tint.value()), sharpness=float(self.sl_sharp.value()),
                vignette=float(self.sl_vig.value()), blur=int(self.sl_blur.value()),
                grayscale=float(self.sl_gray.value()), sepia=float(self.sl_sepia.value()),
                curve_shadows=c.filters.curve_shadows, curve_midtones=c.filters.curve_midtones, curve_highlights=c.filters.curve_highlights,
                split_tone=float(self.sl_split_tone.value()),
                chromatic=float(self.sl_chroma_ab.value()),
                halation=float(self.sl_halation.value()),
                lut_path=getattr(c.filters, "lut_path", ""),
                lut_intensity=getattr(c.filters, "lut_intensity", 1.0),
            )
            self.color_wheel.set_values(c.filters.temperature, c.filters.tint)
            self.tone_curve.set_values(c.filters.curve_shadows, c.filters.curve_midtones, c.filters.curve_highlights)
            self._render_preview()

    def _on_text_prop_edited(self) -> None:
        if not self._updating_ui and self._current_text():
            t = self._current_text()
            assert t is not None
            self._record_property_edit()
            t.text = self.ins_txt_edit.toPlainText()
            t.anim = TELOP_ANIMATIONS[self.ins_txt_anim.currentIndex()][0]
            t.title_style = TITLE_STYLES[self.ins_txt_style.currentIndex()][0]
            t.start, t.duration, t.font_size = self.ins_txt_start.value(), self.ins_txt_dur.value(), self.ins_txt_size.value()
            t.pos_x, t.pos_y, t.bg_opacity = self.ins_txt_x.value(), self.ins_txt_y.value(), self.ins_txt_bg_op.value() / 100.0
            t.bold, t.outline = self.sw_txt_bold.isChecked(), self.sw_txt_outline.isChecked()
            self._refresh_lists()
            self._refresh_timeline()
            self._render_preview()

    def _on_overlay_prop_edited(self) -> None:
        if not self._updating_ui and self._current_overlay():
            o = self._current_overlay()
            assert o is not None
            self._record_property_edit()
            o.start, o.duration = self.ins_ov_start.value(), self.ins_ov_dur.value()
            o.pos_x, o.pos_y, o.scale = self.ins_ov_x.value(), self.ins_ov_y.value(), self.ins_ov_scale.value()
            o.opacity, o.border_radius = self.ins_ov_op.value() / 100.0, self.ins_ov_rad.value()
            o.drop_shadow = self.sw_ov_shadow.isChecked()
            o.blend_mode = BLEND_MODES[self.ins_ov_blend.currentIndex()][0]
            o.rotation = self.ins_ov_rot.value()
            o.border_width = self.ins_ov_bw.value()
            o.chroma_key, o.chroma_tol = self.sw_chroma.isChecked(), self.ins_chroma_tol.value()
            self._refresh_lists()
            self._refresh_timeline()
            self._render_preview()

    def _pick_text_color(self, attr: str) -> None:
        t = self._current_text()
        if t:
            ch = QColorDialog.getColor(QColor(getattr(t, attr)), self, "色を選択")
            if ch.isValid():
                self._push_undo()
                setattr(t, attr, ch.name())
                self._sync_inspector()
                self._render_preview()

    def _refresh_all(self) -> None:
        self._sync_history_buttons()
        self._sync_project_format()
        self._refresh_lists()
        self._sync_inspector()
        self._refresh_timeline()
        self._render_preview()

    def _refresh_lists(self) -> None:
        self._updating_ui = True
        self.clip_list.clear()
        for i, c in enumerate(self.project.clips):
            self.clip_list.addItem(QListWidgetItem(f"{i + 1}. {c.name} ({c.duration:.1f}s)"))
            if self.selected_type == "clip" and self.selected_id == c.id:
                self.clip_list.setCurrentRow(i)
        self.overlay_list.clear()
        for i, o in enumerate(self.project.overlays):
            self.overlay_list.addItem(QListWidgetItem(f"{o.name} ({o.start:.1f}s〜)"))
            if self.selected_type == "overlay" and self.selected_id == o.id:
                self.overlay_list.setCurrentRow(i)
        self.text_list.clear()
        for i, t in enumerate(self.project.texts):
            self.text_list.addItem(QListWidgetItem(f"{t.text[:20]} ({t.start:.1f}s〜)"))
            if self.selected_type == "text" and self.selected_id == t.id:
                self.text_list.setCurrentRow(i)
        self.sfx_list.clear()
        for i, s in enumerate(self.project.sfx_list):
            self.sfx_list.addItem(QListWidgetItem(f"{s.name} @ {s.start:.1f}s"))
            if self.selected_type == "sfx" and self.selected_id == s.id:
                self.sfx_list.setCurrentRow(i)
        if self.project.bgm:
            self.bgm_info_lbl.setText(f"{self.project.bgm.name} ({self.project.bgm.duration:.1f}s)")
            self.bgm_vol_sl.setValue(int(self.project.bgm.volume * 100))
            self.bgm_off_spin.setValue(self.project.bgm.offset)
            self.bgm_fi_spin.setValue(self.project.bgm.fade_in)
            self.bgm_fo_spin.setValue(self.project.bgm.fade_out)
        else:
            self.bgm_info_lbl.setText("BGMは未設定です")
        self._updating_ui = False

    def _sync_inspector(self) -> None:
        self._updating_ui = True
        c = self._current_clip()
        t = self._current_text()
        o = self._current_overlay()
        sfx = self._current_sfx()
        self.clip_inspector_tabs.setVisible(c is not None)
        if c:
            title = f"V1  映像  ·  {c.name}"
            if self.ins_stack.currentIndex() not in (0, 1):
                self._set_inspector_tab(0)
        elif t:
            title = "T1  字幕"
            self._set_inspector_tab(2)
        elif o:
            title = f"V2  PiP  ·  {o.name}"
            self._set_inspector_tab(3)
        elif sfx:
            title = f"A2  効果音  ·  {sfx.name}"
            self._set_inspector_tab(4)
            self.sfx_start_spin.setMaximum(max(359999.999, sfx.start))
            self.sfx_start_spin.setValue(sfx.start)
            self.sfx_duration_spin.setMaximum(max(359999.999, sfx.duration))
            self.sfx_duration_spin.setValue(sfx.duration)
            self.sfx_volume.setValue(round(sfx.volume * 100))
        else:
            title = "インスペクター"
            self._set_inspector_tab(5)
        self.selection_heading.setText(title)
        self.selection_heading.setToolTip(title)
        if c:
            self.ins_clip_name.setText(c.name)
            self.ins_trim_in.setMaximum(max(0.0, c.source_duration - 0.1))
            self.ins_trim_in.setValue(c.trim_start)
            self.ins_trim_out.setMaximum(c.source_duration)
            self.ins_trim_out.setValue(c.trim_end)
            self.ins_speed.setValue(c.speed)
            self.sw_reverse.setChecked(c.reverse)
            ridx = next((i for i, (k, _) in enumerate(SPEED_RAMP_PRESETS) if k == c.speed_ramp), 0)
            self.ins_ramp_combo.setCurrentIndex(ridx)
            self.sw_mosaic.setChecked(getattr(c, "mosaic_enabled", False))
            self.ins_ms_mode.setCurrentIndex(0 if getattr(c, "mosaic_mode", "pixel") == "pixel" else 1)
            self.ins_ms_x.setValue(getattr(c, "mosaic_x", 50))
            self.ins_ms_y.setValue(getattr(c, "mosaic_y", 50))
            self.ins_ms_w.setValue(getattr(c, "mosaic_w", 24))
            self.ins_ms_h.setValue(getattr(c, "mosaic_h", 24))
            self.ins_crp_l.setValue(getattr(c, "crop_l", 0))
            self.ins_crp_r.setValue(getattr(c, "crop_r", 0))
            self.ins_crp_t.setValue(getattr(c, "crop_t", 0))
            self.ins_crp_b.setValue(getattr(c, "crop_b", 0))
            self.ins_motion_combo.setCurrentIndex(next((i for i, (k, _) in enumerate(MOTION_PRESETS) if k == c.motion), 0))
            self.ins_fx_combo.setCurrentIndex(next((i for i, (k, _) in enumerate(FX_OVERLAYS) if k == c.fx_overlay), 0))
            self.ins_trans_combo.setCurrentIndex(next((i for i, (k, _) in enumerate(TRANSITION_TYPES) if k == c.transition_in), 0))
            self.ins_trans_dur.setValue(c.transition_dur)
            self.ins_clip_vol.setValue(int(c.volume * 100))
            self.sw_clip_mute.setChecked(c.muted)
            self.ins_scale.setValue(int(c.scale * 100))
            self.ins_pan_x.setValue(int(c.pan_x))
            self.ins_pan_y.setValue(int(c.pan_y))
            self.btn_rotate.setText(f"90°回転 ({c.rotation}°)")
            self.btn_flip.setChecked(c.flip_h)
            self.sl_bright.setValue(int(c.filters.brightness))
            self.sl_contrast.setValue(int(c.filters.contrast * 100))
            self.sl_sat.setValue(int(c.filters.saturation * 100))
            self.sl_temp.setValue(int(c.filters.temperature))
            self.sl_tint.setValue(int(c.filters.tint))
            self.sl_sharp.setValue(int(c.filters.sharpness))
            self.sl_vig.setValue(int(c.filters.vignette))
            self.sl_blur.setValue(int(c.filters.blur))
            self.sl_gray.setValue(int(c.filters.grayscale))
            self.sl_sepia.setValue(int(c.filters.sepia))
            self.sl_split_tone.setValue(int(c.filters.split_tone))
            self.sl_chroma_ab.setValue(int(getattr(c.filters, "chromatic", 0.0)))
            self.sl_halation.setValue(int(getattr(c.filters, "halation", 0.0)))
            lp = getattr(c.filters, "lut_path", "")
            self.lbl_lut_name.setText(f"3D LUT: {Path(lp).name}" if lp else "3D LUT (.cube): 未適用")
            self.color_wheel.set_values(c.filters.temperature, c.filters.tint)
            self.tone_curve.set_values(c.filters.curve_shadows, c.filters.curve_midtones, c.filters.curve_highlights)
        self.preview_label.can_drag_item = (t is not None) or (o is not None)
        if t:
            if self.ins_txt_edit.toPlainText() != t.text:
                self.ins_txt_edit.setPlainText(t.text)
            self.ins_txt_anim.setCurrentIndex(next((i for i, (k, _) in enumerate(TELOP_ANIMATIONS) if k == t.anim), 0))
            self.ins_txt_style.setCurrentIndex(next((i for i, (k, _) in enumerate(TITLE_STYLES) if k == getattr(t, 'title_style', 'classic')), 0))
            self.ins_txt_start.setMaximum(max(359999.999, t.start))
            self.ins_txt_start.setValue(t.start)
            self.ins_txt_dur.setMaximum(max(359999.999, t.duration))
            self.ins_txt_dur.setValue(t.duration)
            self.ins_txt_size.setValue(t.font_size)
            self.ins_txt_x.setValue(t.pos_x)
            self.ins_txt_y.setValue(t.pos_y)
            self.ins_txt_bg_op.setValue(int(t.bg_opacity * 100))
            self.sw_txt_bold.setChecked(t.bold)
            self.sw_txt_outline.setChecked(t.outline)
            self.btn_txt_color.setStyleSheet(f"border-left: 8px solid {t.color};")
            self.btn_bg_color.setStyleSheet(f"border-left: 8px solid {t.bg_color};")
        if o:
            self.ins_ov_name.setText(o.name)
            self.ins_ov_start.setValue(o.start)
            self.ins_ov_dur.setValue(o.duration)
            self.ins_ov_x.setValue(o.pos_x)
            self.ins_ov_y.setValue(o.pos_y)
            self.ins_ov_scale.setValue(o.scale)
            self.ins_ov_op.setValue(int(o.opacity * 100))
            self.ins_ov_rad.setValue(o.border_radius)
            self.sw_ov_shadow.setChecked(getattr(o, "drop_shadow", True))
            self.ins_ov_blend.setCurrentIndex(next((i for i, (k, _) in enumerate(BLEND_MODES) if k == getattr(o, "blend_mode", "normal")), 0))
            self.ins_ov_rot.setValue(getattr(o, "rotation", 0))
            self.ins_ov_bw.setValue(getattr(o, "border_width", 0))
            self.sw_chroma.setChecked(o.chroma_key)
            self.ins_chroma_tol.setValue(o.chroma_tol)
            self.lbl_kf_info.setText(f"キーフレーム: {len(o.keyframes)}個")
        self._updating_ui = False

    def _refresh_timeline(self) -> None:
        self._sync_timeline_zoom_slider()
        self.timeline.bind(
            self.project,
            self.current_time,
            self.timeline.zoom,
            self.snap_enabled,
            self.selected_type,
            self.selected_id,
            dark=self.dark_mode,
            loop_in=self.loop_in,
            loop_out=self.loop_out,
            loop_enabled=self.loop_enabled,
            tool_mode=self.tool_mode,
        )
        if hasattr(self, "minimap"):
            self.minimap.bind(self.project, self.current_time, dark=self.dark_mode)
        if self.is_playing and hasattr(self, "tl_scroll"):
            px = int(self.timeline._sec_to_x(self.current_time))
            self.tl_scroll.ensureVisible(px, 0, 120, 0)
        fmt = lambda s: f"{int(s // 60):02d}:{int(s % 60):02d}.{int((s % 1) * 10)}"
        self.timecode_lbl.setText(f"{fmt(self.current_time)}  /  {fmt(self.project.total_duration())}")

    def _render_preview(self) -> None:
        t0 = time.perf_counter()
        t_eval = self._skim_time if (self._skim_time is not None and not self.is_playing) else self.current_time
        hl_txt = self.selected_id if self.selected_type == "text" else None
        qimg, rgb = composite_frame_qimage(
            self.project,
            t_eval,
            self.cache,
            preview_scale=self.preview_scale,
            show_safe_area=self.show_safe_area,
            highlight_text_id=hl_txt,
            bypass_grade=self.bypass_grade,
        )
        if self.split_compare:
            orig_img, _ = composite_frame_qimage(
                self.project,
                t_eval,
                self.cache,
                preview_scale=self.preview_scale,
                show_safe_area=self.show_safe_area,
                highlight_text_id=hl_txt,
                bypass_grade=True,
            )
            split_x = int(qimg.width() * self.preview_label.split_ratio)
            merged = qimg.copy()
            mp = QPainter(merged)
            mp.drawImage(0, 0, orig_img, 0, 0, split_x, orig_img.height())
            mp.end()
            qimg = merged
        self.preview_label.setPixmap(
            QPixmap.fromImage(qimg).scaled(
                self.preview_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        if self.histogram.isVisible():
            self.histogram.update_from_rgb(rgb)
        o = self._current_overlay()
        if o and o.start <= t_eval <= o.start + o.duration:
            ov_px, ov_py, ov_sc, _ = eval_overlay_keyframes(o, max(0.0, t_eval - o.start))
            w_norm = max(0.08, ov_sc / 100.0)
            h_norm = min(0.95, w_norm * (qimg.width() / max(1.0, float(qimg.height()))) * 0.72)
            self.preview_label.overlay_box_norm = (ov_px / 100.0, ov_py / 100.0, w_norm, h_norm)
            self.preview_label.overlay_scale_val = int(round(ov_sc))
        else:
            self.preview_label.overlay_box_norm = None
        self.preview_label.update()
        if hasattr(self, "perf_lbl"):
            self.perf_lbl.setText(f"{(time.perf_counter() - t0) * 1000:.0f}ms")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not hasattr(self, "_resize_timer"):
            self._resize_timer = QTimer(self)
            self._resize_timer.setSingleShot(True)
            self._resize_timer.setInterval(60)
            self._resize_timer.timeout.connect(self._render_preview)
            self._resize_timer.timeout.connect(self._sync_timeline_zoom_slider)
        self._resize_timer.start()

    def _save_project(self) -> bool:
        if self._project_path is None:
            return self._save_project_as()
        return self._save_to(self._project_path)

    def _save_project_as(self) -> bool:
        default = self._project_path or Path.home() / "project.cutcraft.json"
        name, _ = QFileDialog.getSaveFileName(self, "プロジェクトを保存", str(default), "CutCraft (*.json)")
        if not name:
            return False
        if not name.lower().endswith(".json"):
            name += ".cutcraft.json"
            if Path(name).exists() and QMessageBox.question(
                self, "上書き確認", f"既存のプロジェクトを上書きしますか？\n{name}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return False
        return self._save_to(Path(name))

    def _save_to(self, path: Path) -> bool:
        payload = self._project_json()
        try:
            self._write_project_file(path, payload)
        except OSError as exc:
            QMessageBox.warning(self, "保存エラー", str(exc))
            return False
        self._project_path = path
        self._saved_project = payload
        self.setWindowTitle(f"{path.name} — CutCraft Pro")
        self.statusBar().showMessage(f"保存しました: {path.name}", 4000)
        return True

    def _confirm_project_switch(self) -> bool:
        if self._project_json() == self._saved_project:
            return True
        choice = QMessageBox.question(
            self, "未保存の変更", "現在のプロジェクトの変更を保存しますか？",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if choice == QMessageBox.StandardButton.Save:
            return self._save_project()
        return choice == QMessageBox.StandardButton.Discard

    def _load_project(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "プロジェクトを開く", str(Path.home()), "CutCraft (*.json)")
        if not p or not self._confirm_project_switch():
            return
        try:
            if self._load_project_dict(json.loads(Path(p).read_text(encoding="utf-8")), Path(p)):
                self._toast("プロジェクトを読み込みました")
        except Exception as exc:
            QMessageBox.warning(self, "読込エラー", str(exc))

    def _open_export(self) -> None:
        if self.is_playing:
            self._toggle_play()
        project = self.project
        if not (project.clips or project.overlays or project.texts or project.bgm or project.sfx_list):
            self._toast("書き出す素材を追加してください")
            return
        missing = project_missing_media(project)
        if missing:
            QMessageBox.warning(self, "素材が見つかりません", f"未接続の素材が{len(missing)}件あります。メニューの「素材を再リンク」から場所を指定してください。")
            return
        ExportDialog(project, self).exec()

    def _show_help(self) -> None:
        ShortcutGuideDialog(self).exec()

    def closeEvent(self, event) -> None:
        if not self._autosave() and QMessageBox.question(
            self, "自動保存エラー", "自動保存に失敗しました。編集に戻って手動で保存できます。このまま閉じますか？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            event.ignore()
            return
        self.play_timer.stop()
        self.autosave_timer.stop()
        self.audio.stop_all()
        self.cache.close_all()
        super().closeEvent(event)


def main() -> None:
    import traceback
    try:
        _fh = open(Path(__file__).resolve().parent / "cutcraft_crash_native.log", "w", encoding="utf-8")
        faulthandler.enable(_fh)
    except Exception:
        pass

    def _excepthook(etype, value, tb_obj):
        msg = "".join(traceback.format_exception(etype, value, tb_obj))
        sys.stderr.write(msg + "\n")
        try:
            (Path(__file__).resolve().parent / "cutcraft_error.log").write_text(msg, encoding="utf-8")
        except Exception:
            pass

    sys.excepthook = _excepthook
    try:
        os.chdir(str(APP_DIR))
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    try:
        win = CutCraftProWindow()
        win.show()
        sys.exit(app.exec())
    except Exception:
        tb = traceback.format_exc()
        try:
            (Path(__file__).resolve().parent / "cutcraft_error.log").write_text(tb, encoding="utf-8")
        except Exception:
            pass
        QMessageBox.critical(None, "CutCraft Pro 起動エラー", f"起動中にエラーが発生しました:\n\n{tb[-1200:]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
