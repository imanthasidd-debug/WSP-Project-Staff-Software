"""Typed text reaches every kind of box, and editable drop-down lists never change what is typed (keyinput.py).
The Windows part (Unicode keys) is checked on Windows by tools/typing_check.py in the build."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QKeyEvent  # noqa: E402
from PySide6.QtWidgets import (QApplication, QCompleter, QLineEdit, QPlainTextEdit, QTableWidget,  # noqa: E402
                               QTableWidgetItem, QVBoxLayout, QWidget)

TEXT = "ශ්‍රී ලංකා ජාතික ජල සම්පාදන – ප්‍රාදේශීය කාර්යාලය"


@pytest.fixture(scope="module")
def app():
    yield QApplication.instance() or QApplication([])


def type_text(text: str) -> bool:
    """A letter that comes on its own (no key), passed on as Qt passes on the letter Windows makes from a Unicode
    key once keyinput.UnicodeKeys has blanked the key out: key code 0 with the text, to the focused window."""
    win = QGuiApplication.focusWindow()
    if win is None:
        return False
    for kind in (QEvent.KeyPress, QEvent.KeyRelease):
        QCoreApplication.sendEvent(win, QKeyEvent(kind, 0, Qt.NoModifier, text))
    return True


def test_typed_text_reaches_every_box(app):
    from wspstaff import dialogs, letter_dialog
    top = QWidget()
    lay = QVBoxLayout(top)
    le, pt = QLineEdit(), QPlainTextEdit()
    choice = letter_dialog._choice_box()
    choice.addItems([TEXT + " – ප්‍රධාන", "ශ්‍රී"])
    choice.setEditText("")
    plain = dialogs.combo(["ශ්‍රී ලංකා", "Engineer (Civil)"], editable=True)
    table = QTableWidget(1, 1)
    table.setItem(0, 0, QTableWidgetItem(""))
    for w in (le, pt, choice, plain, table):
        lay.addWidget(w)
    top.show()
    top.activateWindow()
    app.processEvents()

    def type_in(w):
        w.setFocus()
        app.processEvents()
        for c in TEXT:
            assert type_text(c)
            app.processEvents()
        for cb in (choice, plain):
            cb.completer().popup().hide()

    type_in(le)
    assert le.text() == TEXT
    type_in(pt)
    assert pt.toPlainText() == TEXT
    for cb in (choice, plain):
        assert cb.completer().completionMode() == QCompleter.PopupCompletion      # nothing filled in while typing
        type_in(cb)
        assert cb.currentText() == TEXT
    table.setCurrentCell(0, 0)
    type_in(table)
    assert app.focusWidget().text() == TEXT                                   # the cell's editor
    top.close()


def test_letter_of_two_halves_reaches_the_box(app):
    """An emoji typed as two Unicode keys is joined by the hook and given to the box with the cursor as one."""
    from wspstaff import keyinput
    top = QWidget()
    lay = QVBoxLayout(top)
    le = QLineEdit()
    lay.addWidget(le)
    top.show()
    top.activateWindow()
    le.setFocus()
    app.processEvents()
    assert type_text("ජල ")
    assert keyinput.commit("\U0001F600")
    assert type_text(" ශ්‍රී")
    assert le.text() == "ජල \U0001F600 ශ්‍රී"
    top.close()


def test_no_hook_outside_windows(app):
    import sys

    from wspstaff import keyinput
    if sys.platform != "win32":
        assert keyinput.install(app) is None
