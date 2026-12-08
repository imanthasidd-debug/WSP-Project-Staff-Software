"""Reusable UI building blocks: logo, cards, KPI tiles, smart tables with status chips,
simple bar / column charts, date fields."""
from __future__ import annotations

import os
from datetime import date

from PySide6.QtCore import (QAbstractTableModel, QDate, QEvent, QModelIndex, QPointF, QPropertyAnimation,
                            QRectF, QSettings, QSize, QSortFilterProxyModel, Qt, QTimer, Signal)
from PySide6.QtGui import (QColor, QFont, QIcon, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCalendarWidget, QCheckBox, QDateEdit, QFrame,
                               QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMenu, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate,
                               QTableView, QToolButton, QToolTip, QVBoxLayout, QWidget, QWidgetAction)

from . import logic, theme

# Per-PC settings (registry HKCU\Software\NWSDB\WSPStaff). WSPSTAFF_SETTINGS lets tests use a throw-away key.
SETTINGS = ("NWSDB", os.environ.get("WSPSTAFF_SETTINGS") or "WSPStaff")


def ufont(size: float, weight=None) -> QFont:
    f = QFont("Segoe UI")
    f.setPointSizeF(size)
    if weight is not None:
        f.setWeight(weight)
    return f


# ---------------------------------------------------------------------------
# icons / logo
# ---------------------------------------------------------------------------
_icon_cache: dict = {}


def glyph_icon(name: str, color: str | None = None, size: int = 32) -> QIcon:
    color = color or theme.TEXT
    key = (name, color, size, theme.ICON_FONT)
    if key in _icon_cache:
        return _icon_cache[key]
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    f = QFont(theme.ICON_FONT)
    f.setPixelSize(int(size * 0.70))
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(pm.rect(), Qt.AlignCenter, theme.ICONS.get(name, name))
    p.end()
    ic = QIcon(pm)
    _icon_cache[key] = ic
    return ic


def glyph_label(name: str, color: str, px: int = 18) -> QLabel:
    lb = QLabel(theme.ICONS.get(name, name))
    lb.setStyleSheet(f"color: {color}; background: transparent; font-family: '{theme.ICON_FONT}'; font-size: {px}px;")
    return lb


def glyph_html(name: str, color: str, px: int = 14) -> str:
    return (f"<span style=\"font-family:'{theme.ICON_FONT}'; font-size:{px}px; color:{color}\">"
            f"{theme.ICONS.get(name, name)}</span>")


def app_logo_pixmap(size=256) -> QPixmap:
    """Logo: a staff member with a water drop, on the NWSDB navy-to-teal tile."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size
    r = QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, QColor("#0B1F3A"))
    g.setColorAt(1, QColor("#0E7490"))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(r, s * 0.22, s * 0.22)
    # person: head + shoulders
    white = QColor("#E0F7FC")
    p.setBrush(white)
    p.drawEllipse(QPointF(s * 0.43, s * 0.36), s * 0.125, s * 0.125)
    body = QPainterPath()
    body.moveTo(s * 0.18, s * 0.80)
    body.cubicTo(s * 0.18, s * 0.58, s * 0.30, s * 0.52, s * 0.43, s * 0.52)
    body.cubicTo(s * 0.56, s * 0.52, s * 0.68, s * 0.58, s * 0.68, s * 0.80)
    body.closeSubpath()
    p.drawPath(body)
    # water drop badge
    cx, top, bottom, rad = s * 0.71, s * 0.42, s * 0.84, s * 0.15
    path = QPainterPath()
    path.moveTo(cx, top)
    path.cubicTo(cx + s * 0.03, top + s * 0.08, cx + rad, bottom - rad * 1.25, cx + rad, bottom - rad)
    path.arcTo(QRectF(cx - rad, bottom - 2 * rad, 2 * rad, 2 * rad), 0, -180)
    path.cubicTo(cx - rad, bottom - rad * 1.25, cx - s * 0.03, top + s * 0.08, cx, top)
    dg = QLinearGradient(QPointF(cx, top), QPointF(cx, bottom))
    dg.setColorAt(0, QColor("#67E8F9"))
    dg.setColorAt(1, QColor("#06B6D4"))
    p.setPen(QPen(QColor("#0B3B55"), s * 0.025))
    p.setBrush(dg)
    p.drawPath(path)
    pen = QPen(QColor("white"), s * 0.035, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    ck = QPainterPath()
    ck.moveTo(cx - s * 0.065, bottom - rad * 0.95)
    ck.lineTo(cx - s * 0.015, bottom - rad * 0.55)
    ck.lineTo(cx + s * 0.07, bottom - rad * 1.35)
    p.drawPath(ck)
    p.end()
    return pm


def splash_pixmap(w=560, h=320) -> QPixmap:
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#0B1F3A"))
    g.setColorAt(1, QColor("#0E5A73"))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, w, h), 18, 18)
    for i, a in enumerate((26, 18, 12)):
        wave = QPainterPath()
        y0 = h * (0.70 + i * 0.08)
        wave.moveTo(0, y0)
        for x in range(0, w + 40, 40):
            wave.quadTo(x + 20, y0 - 14 + i * 4, x + 40, y0)
        wave.lineTo(w, h)
        wave.lineTo(0, h)
        wave.closeSubpath()
        p.setBrush(QColor(6, 182, 212, a))
        p.drawPath(wave)
    p.drawPixmap(40, 64, app_logo_pixmap(120))
    p.setPen(QColor("white"))
    p.setFont(ufont(18, QFont.Bold))
    p.drawText(QRectF(184, 50, w - 200, 76), Qt.AlignLeft | Qt.AlignBottom | Qt.TextWordWrap, theme.APP_NAME)
    p.setPen(QColor("#7DD3FC"))
    p.setFont(ufont(10.5, QFont.DemiBold))
    p.drawText(QRectF(186, 130, w - 200, 24), Qt.AlignLeft, theme.APP_TAGLINE)
    p.setPen(QColor("#A5C8DD"))
    p.setFont(ufont(9))
    p.drawText(QRectF(186, 156, w - 200, 22), Qt.AlignLeft, theme.ORG_NAME)
    p.drawText(QRectF(24, h - 34, w - 48, 20), Qt.AlignRight, f"Version {theme.VERSION}")
    p.end()
    return pm


def shadow(w: QWidget, blur=18, dy=3):
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setColor(QColor(5, 20, 45, theme.SHADOW_ALPHA))
    eff.setOffset(0, dy)
    w.setGraphicsEffect(eff)


# ---------------------------------------------------------------------------
# cards, buttons, banners, toast
# ---------------------------------------------------------------------------
class Card(QFrame):
    clicked = Signal()

    def __init__(self, title: str | None = None, hint: str | None = None, parent=None, clickable=False):
        super().__init__(parent)
        self.setObjectName("Card")
        self._clickable = clickable
        if clickable:
            self.setProperty("clickable", "true")
            self.setCursor(Qt.PointingHandCursor)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.lay.setSpacing(8)
        self.head = QHBoxLayout()
        self.title_lbl = None
        if title:
            self.title_lbl = QLabel(title)
            self.title_lbl.setObjectName("CardTitle")
            self.head.addWidget(self.title_lbl)
            self.head.addStretch(1)
            self.lay.addLayout(self.head)
            if hint:
                h = QLabel(hint)
                h.setObjectName("CardHint")
                h.setWordWrap(True)
                self.lay.addWidget(h)
        shadow(self)

    def mouseReleaseEvent(self, e):
        if self._clickable and e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class KpiCard(QFrame):
    clicked = Signal()

    def __init__(self, title: str, icon: str, color: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setProperty("clickable", "true")
        self.setCursor(Qt.PointingHandCursor)
        self.color = color
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 14, 14)
        lay.setSpacing(12)
        badge = QLabel(theme.ICONS.get(icon, icon))
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(44, 44)
        badge.setStyleSheet(f"background: {theme.rgba(color, 0.15)}; color: {color}; border-radius: 22px;"
                            f"font-family: '{theme.ICON_FONT}'; font-size: 19px;")
        lay.addWidget(badge, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.t = QLabel(title.upper())
        self.t.setObjectName("KpiTitle")
        self.v = QLabel("–")
        self.v.setObjectName("KpiValue")
        self.v.setStyleSheet(f"color: {color};")
        self.s = QLabel("")
        self.s.setObjectName("KpiSub")
        col.addWidget(self.t)
        col.addWidget(self.v)
        col.addWidget(self.s)
        lay.addLayout(col, 1)
        self.setMinimumHeight(96)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip("Click to list them")
        shadow(self)

    def set(self, value, sub="", title=None):
        self.v.setText(str(value))
        self.s.setText(sub)
        if title:
            self.t.setText(title.upper())

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(QRectF(0, 12, 4, self.height() - 24), 2, 2)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


def icon_button(text: str, icon: str, primary=False, danger=False, tooltip=None, kind=None) -> QPushButton:
    kind = kind or ("primary" if primary else "danger" if danger else "default")
    b = QPushButton(text)
    color = {"primary": "white", "danger": theme.DANGER, "dangersolid": "white"}.get(kind, theme.LINK)
    b.setIcon(glyph_icon(icon, color, 32))
    b.setObjectName({"primary": "Primary", "danger": "Danger", "dangersolid": "DangerSolid",
                     "ghost": "Ghost", "header": "HeaderBtn"}.get(kind, ""))
    if kind == "header":
        b.setIcon(glyph_icon(icon, "white", 32))
    b.setCursor(Qt.PointingHandCursor)
    if tooltip:
        b.setToolTip(tooltip)
    return b


def tool_button(icon: str, tooltip: str, color=None, size=18) -> QToolButton:
    tb = QToolButton()
    tb.setIcon(glyph_icon(icon, color or theme.LINK, 32))
    tb.setIconSize(QSize(size, size))
    tb.setToolTip(tooltip)
    tb.setCursor(Qt.PointingHandCursor)
    return tb


class Banner(QFrame):
    """Inline warning / info message box used inside pages and dialogs."""

    def __init__(self, kind="warn", parent=None):
        super().__init__(parent)
        self.setObjectName("BannerWarn" if kind == "warn" else "BannerInfo")
        color = theme.WARNING if kind == "warn" else theme.LINK
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(10)
        lay.addWidget(glyph_label("warning" if kind == "warn" else "info", color, 18), 0, Qt.AlignTop)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        self.text.setStyleSheet(f"color: {theme.TEXT_2};")
        lay.addWidget(self.text, 1)
        self.hide()

    def set_items(self, title, items, max_items=5):
        if not items:
            self.hide()
            return
        more = f"<br><i>+ {len(items) - max_items} more…</i>" if len(items) > max_items else ""
        self.text.setText(f"<b>{title}</b><br>" + "<br>".join(f"• {i}" for i in items[:max_items]) + more)
        self.show()

    def set_text(self, html):
        self.text.setText(html)
        self.setVisible(bool(html))


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet(f"QFrame {{ background: {theme.SIDEBAR}; border: 1px solid {theme.rgba(theme.ACCENT, 0.6)};"
                           f" border-radius: 10px; }} QLabel {{ color: white; background: transparent; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 18, 10)
        lay.setSpacing(10)
        self.icon = glyph_label("check", theme.ACCENT, 16)
        self.lbl = QLabel()
        lay.addWidget(self.icon)
        lay.addWidget(self.lbl)
        self.eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.eff)
        self.anim = QPropertyAnimation(self.eff, b"opacity", self)
        self.anim.setDuration(260)
        self.anim.finished.connect(self._anim_done)
        self.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._fade_out)

    def show_msg(self, text, ms=3600, kind="ok"):
        icon, col = {"ok": ("check", theme.ACCENT), "warn": ("warning", theme.AMBER),
                     "info": ("info", theme.ACCENT), "sync": ("sync", theme.ACCENT)}.get(kind, ("check", theme.ACCENT))
        self.icon.setText(theme.ICONS[icon])
        self.icon.setStyleSheet(f"color: {col}; font-family: '{theme.ICON_FONT}'; font-size: 16px;")
        self.lbl.setText(text)
        self.adjustSize()
        self.reposition()
        self.raise_()
        self.show()
        self.anim.stop()
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()
        self.timer.start(ms)

    def reposition(self):
        p = self.parentWidget()
        self.move(p.width() - self.width() - 28, p.height() - self.height() - 28)

    def _fade_out(self):
        self.anim.stop()
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _anim_done(self):
        if self.eff.opacity() < 0.05:
            self.hide()


# ---------------------------------------------------------------------------
# table model / proxy / delegates
# ---------------------------------------------------------------------------

def set_kpi_tip(card, tip):
    card.setToolTip(tip)


# ---------------------------------------------------------------------------
# table model / proxy / delegates
# ---------------------------------------------------------------------------
NUMERIC = ("money", "int", "days", "num")


class DictTableModel(QAbstractTableModel):
    """columns: (key, header, kind); kind in text, date, money, int, num, days, chip, flags, nic."""

    def __init__(self, columns, rows=None, parent=None):
        super().__init__(parent)
        self.columns = columns
        self.rows = rows or []
        self.mask_nic = False

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.columns[section][1]
        return None

    def row(self, r):
        return self.rows[r]

    def flags(self, index):
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable

    def display(self, rec, key, kind):
        v = rec.get(key)
        if kind == "date":
            return logic.fmt_date(v)
        if kind == "money":
            return logic.fmt_money(v) if v not in (None, "") else ""
        if kind in ("int", "days"):
            return "" if v in (None, "") else (f"{int(v):,}" if isinstance(v, (int, float)) else str(v))
        if kind == "num":
            return "" if v in (None, "") else (f"{v:,.1f}" if isinstance(v, float) else str(v))
        if kind == "nic":
            return logic.mask_nic(v) if (self.mask_nic and v) else (v or "")
        if kind == "flags":
            return ""
        if v is None:
            return ""
        return str(v).replace("\n", " ")

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        rec = self.rows[index.row()]
        key, _, kind = self.columns[index.column()]
        v = rec.get(key)
        if role == Qt.DisplayRole:
            return self.display(rec, key, kind)
        if role == Qt.ToolTipRole:
            if kind == "flags":
                tips = []
                if rec.get("_docs"):
                    tips.append(f"{rec['_docs']} document(s)")
                if rec.get("_issues"):
                    tips.append("Data to correct:\n• " + "\n• ".join(rec["_issues"]))
                if rec.get("_past_limit"):
                    tips.append("Contract runs past the age limit")
                if rec.get("_beyond_project"):
                    tips.append("Contract runs past the project closing date")
                return "\n".join(tips) or None
            if kind == "text" and v and len(str(v)) > 28:
                return str(v)
            if kind == "chip":
                return v
        if role == Qt.TextAlignmentRole:
            if kind in NUMERIC:
                return int(Qt.AlignRight | Qt.AlignVCenter)
            if kind in ("date", "chip"):
                return int(Qt.AlignCenter)
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        if role == Qt.ForegroundRole:
            if kind == "days" and isinstance(v, (int, float)) and rec.get("_state") != "Not active":
                if v < 0:
                    return QColor(theme.DANGER)
                if v <= 30:
                    return QColor(theme.ORANGE)
                if v <= 90:
                    return QColor(theme.WARNING)
            if rec.get("_muted"):
                return QColor(theme.FAINT)
        if role == Qt.FontRole and (rec.get("_bold") or (kind == "days" and isinstance(v, (int, float)) and v < 0)):
            f = QFont()
            f.setBold(True)
            return f
        if role == Qt.UserRole:  # sort key
            if kind == "date":
                d = logic.to_date(v)
                return d.isoformat() if d else ""
            if kind in NUMERIC:
                n = logic.to_num(v)
                return n if n is not None else -1e18
            if kind == "flags":
                return (rec.get("_docs") or 0) + 100 * len(rec.get("_issues") or [])
            if kind == "chip":
                order = list(logic.STATUS_COLORS)
                return order.index(v) if v in order else 999
            return str(v or "").lower()
        if role == Qt.UserRole + 1:
            return rec
        return None


class FilterProxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = ""
        self.filters: dict = {}
        self.predicate = None
        self.setSortRole(Qt.UserRole)

    def set_text(self, t):
        self.text = (t or "").strip().lower()
        self.invalidateFilter()

    def set_filter(self, key, value, refresh=True):
        if value in (None, "", "All"):
            self.filters.pop(key, None)
        else:
            self.filters[key] = value
        if refresh:
            self.invalidateFilter()

    def set_predicate(self, fn):
        self.predicate = fn
        self.invalidateFilter()

    def filterAcceptsRow(self, src_row, src_parent):
        rec = self.sourceModel().row(src_row)
        for k, val in self.filters.items():
            if str(rec.get(k)) != str(val):
                return False
        if self.predicate and not self.predicate(rec):
            return False
        if self.text:
            hay = rec.get("_search")
            if hay is None:
                hay = " ".join(str(v) for k, v in rec.items() if not k.startswith("_") and v).lower()
            return all(tok in hay for tok in self.text.split())
        return True

    def lessThan(self, a, b):
        va, vb = a.data(Qt.UserRole), b.data(Qt.UserRole)
        try:
            return va < vb
        except TypeError:
            return str(va) < str(vb)


def paint_chip(painter, rect: QRectF, text: str, color: QColor, font: QFont):
    f = QFont(font)
    f.setPointSizeF(8.5)
    f.setBold(True)
    painter.setFont(f)
    fm = painter.fontMetrics()
    maxw = rect.width() - 12
    t = fm.elidedText(text, Qt.ElideRight, int(maxw - 22))
    w = min(fm.horizontalAdvance(t) + 24, maxw)
    h = fm.height() + 8
    r = QRectF(rect.center().x() - w / 2, rect.center().y() - h / 2, w, h)
    bg = QColor(color)
    bg.setAlpha(34 if theme.MODE == "light" else 60)
    painter.setPen(Qt.NoPen)
    painter.setBrush(bg)
    painter.drawRoundedRect(r, h / 2, h / 2)
    painter.setBrush(color)
    painter.drawEllipse(QPointF(r.left() + 9, r.center().y()), 3, 3)
    painter.setPen(color.darker(115) if theme.MODE == "light" else color.lighter(135))
    painter.drawText(r.adjusted(16, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, t)


class ChipDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        status = index.data(Qt.DisplayRole)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor(theme.SEL))
        if status:
            paint_chip(painter, QRectF(option.rect), status, QColor(logic.STATUS_COLORS.get(status, theme.MUTED)),
                       option.font)
        painter.restore()


class FlagsDelegate(QStyledItemDelegate):
    """Small icons: paper-clip for documents, warning for data to correct, flag for limit problems."""

    def paint(self, painter, option, index):
        rec = index.data(Qt.UserRole + 1)
        painter.save()
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor(theme.SEL))
        f = QFont(theme.ICON_FONT)
        f.setPixelSize(13)
        painter.setFont(f)
        x = option.rect.left() + 6
        y, h = option.rect.top(), option.rect.height()
        for show, icon, col in ((rec.get("_docs"), "attach", theme.LINK),
                                (rec.get("_issues"), "warning", theme.WARNING),
                                (rec.get("_past_limit") or rec.get("_beyond_project"), "flag", theme.DANGER)):
            if show:
                painter.setPen(QColor(col))
                painter.drawText(QRectF(x, y, 18, h), Qt.AlignCenter, theme.ICONS[icon])
                x += 18
        painter.restore()


# ---------------------------------------------------------------------------
# DataTable: table + empty state + column chooser + copy + saved layout
# ---------------------------------------------------------------------------
class DataTable(QWidget):
    activated = Signal(dict)
    selection_changed = Signal()

    WIDTHS = {"date": 104, "money": 120, "int": 70, "num": 70, "chip": 150, "days": 80, "text": 140,
              "flags": 62, "nic": 120}

    def __init__(self, columns, table_id=None, hidden=(), widths=None, empty_title="Nothing to show",
                 empty_text="No records match the current filters.", stretch_key=None, multi=True, parent=None):
        super().__init__(parent)
        self.columns = columns
        self.table_id = table_id
        self.default_hidden = set(hidden)
        self.widths = widths or {}
        self.stretch_key = stretch_key
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.model = DictTableModel(columns)
        self.proxy = FilterProxy()
        self.proxy.setSourceModel(self.model)
        tv = QTableView()
        self.table = tv
        tv.setModel(self.proxy)
        tv.setSortingEnabled(True)
        tv.sortByColumn(-1, Qt.AscendingOrder)
        tv.setAlternatingRowColors(True)
        tv.setSelectionBehavior(QAbstractItemView.SelectRows)
        tv.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
        tv.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tv.verticalHeader().setVisible(False)
        tv.verticalHeader().setDefaultSectionSize(34)
        tv.setShowGrid(False)
        tv.setWordWrap(False)
        tv.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        tv.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        hh = tv.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hh.setSectionsMovable(True)
        hh.setContextMenuPolicy(Qt.CustomContextMenu)
        hh.customContextMenuRequested.connect(lambda pos: self.column_menu(hh.mapToGlobal(pos)))
        self._delegates = [ChipDelegate(tv), FlagsDelegate(tv)]
        for i, (key, _, kind) in enumerate(columns):
            if kind == "chip":
                tv.setItemDelegateForColumn(i, self._delegates[0])
            elif kind == "flags":
                tv.setItemDelegateForColumn(i, self._delegates[1])
        lay.addWidget(tv, 1)
        self.count_lbl = QLabel()
        self.count_lbl.setObjectName("Muted")
        lay.addWidget(self.count_lbl)

        self.empty = QLabel(tv.viewport())
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setTextFormat(Qt.RichText)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.set_empty_text(empty_title, empty_text)
        tv.viewport().installEventFilter(self)

        for sig in (self.proxy.modelReset, self.proxy.layoutChanged, self.proxy.rowsInserted, self.proxy.rowsRemoved):
            sig.connect(self._after_change)
        tv.doubleClicked.connect(self._double)
        tv.selectionModel().selectionChanged.connect(lambda *_: (self._update_count(), self.selection_changed.emit()))
        sc = QShortcut(QKeySequence.Copy, tv)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self.copy_selection)
        sc2 = QShortcut(QKeySequence(Qt.Key_Return), tv)
        sc2.setContext(Qt.WidgetShortcut)
        sc2.activated.connect(lambda: self._double(tv.currentIndex()))

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.save_state)
        self._apply_defaults()
        self.restore_state()
        hh.sectionResized.connect(lambda *_: self._save_timer.start(800))
        hh.sectionMoved.connect(lambda *_: self._save_timer.start(800))

    def _sig(self):
        return "|".join(c[0] for c in self.columns)

    def _apply_defaults(self):
        hh = self.table.horizontalHeader()
        for i, (key, _, kind) in enumerate(self.columns):
            self.table.setColumnWidth(i, self.widths.get(key, self.WIDTHS.get(kind, 120)))
            self.table.setColumnHidden(i, key in self.default_hidden)
            if key == self.stretch_key:
                hh.setSectionResizeMode(i, QHeaderView.Stretch)

    def restore_state(self):
        if not self.table_id:
            return
        s = QSettings(*SETTINGS)
        if s.value(f"tables/{self.table_id}/sig") == self._sig():
            st = s.value(f"tables/{self.table_id}/state")
            if st is not None:
                self.table.horizontalHeader().restoreState(st)

    def save_state(self):
        if not self.table_id:
            return
        s = QSettings(*SETTINGS)
        s.setValue(f"tables/{self.table_id}/sig", self._sig())
        s.setValue(f"tables/{self.table_id}/state", self.table.horizontalHeader().saveState())

    def reset_layout(self):
        hh = self.table.horizontalHeader()
        for i in range(len(self.columns)):
            vi = hh.visualIndex(i)
            if vi != i:
                hh.moveSection(vi, i)
        self._apply_defaults()
        self.save_state()

    def set_rows(self, rows):
        self.model.set_rows(rows)

    def set_empty_text(self, title, text, icon="search"):
        self.empty.setText(
            f"<div style='text-align:center'>{glyph_html(icon, theme.FAINT, 34)}<br>"
            f"<span style='font-size:12pt; font-weight:600; color:{theme.TEXT_2}'>{title}</span><br>"
            f"<span style='color:{theme.MUTED}'>{text}</span></div>")

    def visible_rows(self):
        p = self.proxy
        return [p.index(i, 0).data(Qt.UserRole + 1) for i in range(p.rowCount())]

    def selected_rows(self):
        idx = self.table.selectionModel().selectedRows()
        rows = sorted({i.row() for i in idx})
        return [self.proxy.index(r, 0).data(Qt.UserRole + 1) for r in rows]

    def visible_columns(self):
        hh = self.table.horizontalHeader()
        out = []
        for v in range(hh.count()):
            li = hh.logicalIndex(v)
            if not self.table.isColumnHidden(li):
                out.append(self.columns[li])
        return out

    def _double(self, idx):
        if not idx.isValid():
            return
        rec = self.proxy.data(idx, Qt.UserRole + 1)
        if rec is not None:
            self.activated.emit(rec)

    def _after_change(self, *a):
        n = self.proxy.rowCount()
        self.empty.setVisible(n == 0)
        self._place_empty()
        self._update_count()

    def _update_count(self):
        n = self.proxy.rowCount()
        sel = len(self.table.selectionModel().selectedRows()) if self.table.selectionModel() else 0
        txt = f"{n:,} record{'s' if n != 1 else ''}"
        if self.model.rowCount() != n:
            txt += f" (of {self.model.rowCount():,})"
        if sel > 1:
            txt += f" · {sel} selected"
        self.count_lbl.setText(txt)

    def _place_empty(self):
        vp = self.table.viewport()
        self.empty.setGeometry(0, 0, vp.width(), vp.height())

    def eventFilter(self, obj, ev):
        if obj is self.table.viewport() and ev.type() == QEvent.Resize:
            self._place_empty()
        return super().eventFilter(obj, ev)

    def column_menu(self, global_pos):
        m = QMenu(self)
        m.addSection("Show columns")
        for i, (key, label, kind) in enumerate(self.columns):
            a = m.addAction(label.replace("\n", " "))
            a.setCheckable(True)
            a.setChecked(not self.table.isColumnHidden(i))
            a.toggled.connect(lambda on, i=i: self._toggle_col(i, on))
        m.addSeparator()
        m.addAction(glyph_icon("refresh", theme.LINK), "Reset to default layout", self.reset_layout)
        m.exec(global_pos)

    def _toggle_col(self, i, on):
        self.table.setColumnHidden(i, not on)
        if on and self.table.columnWidth(i) < 30:
            self.table.setColumnWidth(i, self.WIDTHS.get(self.columns[i][2], 120))
        self.save_state()

    def copy_selection(self):
        rows = self.selected_rows() or self.visible_rows()
        cols = [c for c in self.visible_columns() if c[2] != "flags"]
        lines = ["\t".join(c[1].replace("\n", " ") for c in cols)]
        for r in rows:
            lines.append("\t".join(self.model.display(r, k, kind).replace("\t", " ") for k, _, kind in cols))
        QApplication.clipboard().setText("\n".join(lines))
        return len(rows)


# ---------------------------------------------------------------------------
# simple charts (QPainter – no extra libraries)
# ---------------------------------------------------------------------------
class BarChart(QWidget):
    """Horizontal bars with labels and values. Click a bar → clicked(label)."""
    clicked = Signal(str)

    def __init__(self, color=None, max_bars=10, parent=None):
        super().__init__(parent)
        self.items: list[tuple[str, float, str | None]] = []
        self.color = color or theme.PRIMARY
        self.max_bars = max_bars
        self._hits = []
        self.setMouseTracking(True)
        self.setMinimumHeight(120)

    def set_data(self, items):
        """items: [(label, value)] or [(label, value, color)] – shown in the given order."""
        self.items = [(t[0], t[1], t[2] if len(t) > 2 else None) for t in items][: self.max_bars]
        self.setMinimumHeight(max(120, 30 * len(self.items) + 12))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hits = []
        if not self.items:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "No data")
            return
        w, rh = self.width(), 30
        fm = p.fontMetrics()
        label_w = min(int(w * 0.42), max(fm.horizontalAdvance(t[0]) for t in self.items) + 12)
        vmax = max((t[1] for t in self.items), default=1) or 1
        val_w = fm.horizontalAdvance(f"{int(vmax):,}") + 14
        for i, (lbl, val, col) in enumerate(self.items):
            y = 6 + i * rh
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(QRectF(0, y, label_w - 8, rh - 6), Qt.AlignRight | Qt.AlignVCenter,
                       fm.elidedText(lbl, Qt.ElideRight, label_w - 10))
            track = QRectF(label_w, y + 5, w - label_w - val_w, rh - 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.TRACK))
            p.drawRoundedRect(track, 4, 4)
            bw = max(4.0, track.width() * (val / vmax)) if val else 0
            p.setBrush(QColor(col or self.color))
            p.drawRoundedRect(QRectF(track.left(), track.top(), bw, track.height()), 4, 4)
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(track.left() + bw + 6, y, val_w + 40, rh - 6), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{int(val):,}")
            self._hits.append((QRectF(0, y, w, rh), lbl, val))

    def _hit(self, pos):
        for r, lbl, val in self._hits:
            if r.contains(QPointF(pos)):
                return lbl, val
        return None

    def mouseMoveEvent(self, e):
        h = self._hit(e.position())
        self.setCursor(Qt.PointingHandCursor if h else Qt.ArrowCursor)
        if h:
            QToolTip.showText(e.globalPosition().toPoint(), f"{h[0]}: {int(h[1]):,} – click to list them", self)

    def mouseReleaseEvent(self, e):
        h = self._hit(e.position())
        if h and e.button() == Qt.LeftButton:
            self.clicked.emit(h[0])


class ColumnChart(QWidget):
    """Vertical columns (e.g. contracts ending per month). Click a column → clicked(key)."""
    clicked = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []          # (key, label, value, color)
        self._hits = []
        self.setMouseTracking(True)
        self.setMinimumHeight(200)

    def set_data(self, items):
        self.items = items
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hits = []
        if not self.items:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "No data")
            return
        w, h = self.width(), self.height()
        top, bottom = 22, h - 26
        n = len(self.items)
        slot = w / n
        vmax = max((t[2] for t in self.items), default=1) or 1
        fm = p.fontMetrics()
        p.setPen(QPen(QColor(theme.AXIS), 1))
        p.drawLine(QPointF(0, bottom), QPointF(w, bottom))
        for i, (key, lbl, val, col) in enumerate(self.items):
            x = i * slot
            bw = min(slot * 0.62, 46)
            bh = (bottom - top) * (val / vmax) if val else 0
            r = QRectF(x + (slot - bw) / 2, bottom - bh, bw, bh)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col or theme.PRIMARY))
            if bh:
                p.drawRoundedRect(r, 4, 4)
            p.setPen(QColor(theme.TEXT))
            if val:
                p.drawText(QRectF(x, bottom - bh - 20, slot, 18), Qt.AlignCenter, f"{int(val)}")
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(x, bottom + 4, slot, 20), Qt.AlignCenter, fm.elidedText(lbl, Qt.ElideRight, int(slot)))
            self._hits.append((QRectF(x, top, slot, bottom - top + 24), key, lbl, val))

    def _hit(self, pos):
        for r, key, lbl, val in self._hits:
            if r.contains(QPointF(pos)):
                return key, lbl, val
        return None

    def mouseMoveEvent(self, e):
        h = self._hit(e.position())
        self.setCursor(Qt.PointingHandCursor if h and h[2] else Qt.ArrowCursor)
        if h:
            QToolTip.showText(e.globalPosition().toPoint(), f"{h[1]}: {int(h[2])} – click to list them", self)

    def mouseReleaseEvent(self, e):
        h = self._hit(e.position())
        if h and h[2] and e.button() == Qt.LeftButton:
            self.clicked.emit(h[0])


# ---------------------------------------------------------------------------
# date field with blank / today support
# ---------------------------------------------------------------------------
BLANK_DATE = QDate(1900, 1, 1)


class _BlankableDateEdit(QDateEdit):
    def mousePressEvent(self, e):
        if self.date() == BLANK_DATE and self.isEnabled() and not self.isReadOnly():
            self.setDate(QDate.currentDate())
        super().mousePressEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.currentSection() == QDateEdit.NoSection:
            self.setDate(BLANK_DATE)
            return
        super().keyPressEvent(e)


class DateField(QWidget):
    changed = Signal()

    def __init__(self, allow_na=False, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.de = _BlankableDateEdit()
        self.de.setCalendarPopup(True)
        self.de.setDisplayFormat("dd MMM yyyy")
        self.de.setMinimumDate(BLANK_DATE)
        self.de.setMaximumDate(QDate(2200, 12, 31))
        self.de.setSpecialValueText(" ")
        self.de.setDate(BLANK_DATE)
        self.de.setMinimumWidth(130)
        self.de.dateChanged.connect(lambda *_: self.changed.emit())
        lay.addWidget(self.de, 1)
        self.tb = tool_button("calendar", "Set to today")
        self.tb.clicked.connect(lambda: self.de.setDate(QDate.currentDate()))
        lay.addWidget(self.tb)
        self.cl = tool_button("close", "Clear date", theme.MUTED, 14)
        self.cl.clicked.connect(self.clear)
        lay.addWidget(self.cl)
        self.na = None
        if allow_na:
            self.na = QCheckBox("N/A")
            self.na.setToolTip("Not applicable")
            self.na.toggled.connect(self._na_toggled)
            lay.addWidget(self.na)

    def set_read_only(self, ro):
        self.de.setReadOnly(ro)
        self.de.setCalendarPopup(not ro)
        self.tb.setVisible(not ro)
        self.cl.setVisible(not ro)
        if self.na:
            self.na.setEnabled(not ro)

    def _na_toggled(self, on):
        self.de.setEnabled(not on)
        if on:
            self.de.setDate(BLANK_DATE)
        self.changed.emit()

    def clear(self):
        if self.na:
            self.na.setChecked(False)
        self.de.setDate(BLANK_DATE)

    def set_value(self, v):
        if self.na:
            self.na.blockSignals(True)
            self.na.setChecked(False)
            self.na.blockSignals(False)
            self.de.setEnabled(True)
        if isinstance(v, str) and v.strip().lower() == "n/a":
            if self.na:
                self.na.setChecked(True)
            self.de.setDate(BLANK_DATE)
            return
        d = logic.to_date(v)
        self.de.setDate(QDate(d.year, d.month, d.day) if d else BLANK_DATE)

    def value(self):
        if self.na and self.na.isChecked():
            return "n/a"
        q = self.de.date()
        if q == BLANK_DATE:
            return None
        return date(q.year(), q.month(), q.day()).isoformat()


class DateLine(QLineEdit):
    """A text box for a date written in a letter: the calendar button at the right picks the date, so nothing
    needs typing (any wording can still be typed). `picked` is emitted when a date is chosen."""
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("Pick from the calendar →")
        act = self.addAction(glyph_icon("calendar", theme.LINK, 32), QLineEdit.TrailingPosition)
        act.setToolTip("Pick the date from a calendar")
        act.triggered.connect(self.pop_calendar)

    def pop_calendar(self):
        menu = QMenu(self)
        cal = QCalendarWidget()
        cal.setGridVisible(False)
        cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        d = logic.to_date(self.text())
        if d:
            cal.setSelectedDate(QDate(d.year, d.month, d.day))
        wa = QWidgetAction(menu)
        wa.setDefaultWidget(cal)
        menu.addAction(wa)

        def chosen(q):
            txt = logic.fmt_date(date(q.year(), q.month(), q.day()))
            self.setText(txt)
            self.setCursorPosition(0)
            menu.close()
            self.picked.emit(txt)
        cal.clicked.connect(chosen)
        cal.activated.connect(chosen)
        menu.exec(self.mapToGlobal(self.rect().bottomLeft()))


def scroll_page(margins=(24, 8, 24, 24), spacing=16):
    """Returns (outer_widget, scroll_area, body_widget, body_layout) for scrollable pages."""
    from PySide6.QtWidgets import QScrollArea
    outer = QWidget()
    ol = QVBoxLayout(outer)
    ol.setContentsMargins(0, 0, 0, 0)
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    body = QWidget()
    body.setObjectName("ContentArea")
    sa.setWidget(body)
    ol.addWidget(sa)
    lay = QVBoxLayout(body)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return outer, sa, body, lay
