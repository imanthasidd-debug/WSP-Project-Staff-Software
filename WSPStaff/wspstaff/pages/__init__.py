"""Shared helpers for the pages."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout, QWidget

from .. import theme
from ..widgets import FlowBar, glyph_icon


def fill_combo(cb: QComboBox, items, all_label, keep=True):
    """items: list of values or (data, text) tuples. First entry is 'all'."""
    cur = cb.currentData() if keep else None
    cb.blockSignals(True)
    cb.clear()
    cb.addItem(all_label, None)
    for it in items:
        if isinstance(it, tuple):
            cb.addItem(str(it[1]), it[0])
        else:
            cb.addItem(str(it), it)
    i = cb.findData(cur)
    cb.setCurrentIndex(max(i, 0))
    cb.blockSignals(False)


def search_box(placeholder="Search…") -> QLineEdit:
    s = QLineEdit()
    s.setObjectName("SearchBox")
    s.setPlaceholderText(placeholder)
    s.setClearButtonEnabled(True)
    s.addAction(glyph_icon("search", theme.MUTED, 32), QLineEdit.LeadingPosition)
    s.setMinimumWidth(260)
    return s


class DrillChip(QFrame):
    """'Showing: Contracts ending ≤ 30 days  ×' – set from My work and alert clicks."""
    cleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DrillChip")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 2, 4, 2)
        lay.setSpacing(4)
        self.lbl = QLabel()
        self.lbl.setStyleSheet("background: transparent; font-weight: 600;")
        lay.addWidget(self.lbl)
        x = QToolButton()
        x.setIcon(glyph_icon("close", theme.LINK, 28))
        x.setToolTip("Show everything again")
        x.clicked.connect(self.clear)
        lay.addWidget(x)
        self.hide()

    def set(self, text):
        self.lbl.setText(f"Showing: {text}")
        self.show()

    def clear(self):
        self.hide()
        self.cleared.emit()


class Page(QWidget):
    """Base page: margins, a toolbar row and a body."""

    def __init__(self, main, margins=(24, 6, 24, 18)):
        super().__init__()
        self.main = main
        self.setObjectName("ContentArea")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(*margins)
        self.lay.setSpacing(10)

    def toolbar(self):
        bar = FlowBar()                  # wraps onto a second line on a narrow screen
        self.lay.addLayout(bar)
        return bar

    def refresh(self):
        pass


def label(text, obj="Muted", wrap=True) -> QLabel:
    lb = QLabel(text)
    lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    lb.setTextFormat(Qt.RichText)
    return lb
