"""Typed text reaches every kind of box, and editable drop-down lists never change what is typed (keyinput.py).
The Windows part (Unicode keys) is checked on Windows by tools/typing_check.py in the build."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import (QApplication, QCompleter, QLineEdit, QPlainTextEdit, QTableWidget,  # noqa: E402
                               QTableWidgetItem, QVBoxLayout, QWidget)

TEXT = "ශ්‍රී ලංකා ජාතික ජල සම්පාදන – ප්‍රාදේශීය කාර්යාලය"


@pytest.fixture(scope="module")
def app():
    yield QApplication.instance() or QApplication([])


def test_utf16_units_to_text():
    from wspstaff import keyinput
    assert keyinput.text_of([0x0DC1, 0x0DCA, 0x200D, 0x0DBB, 0x0DD3]) == "ශ්‍රී"
    assert keyinput.text_of([0xD83D, 0xDE00]) == "\U0001F600"
    assert keyinput.text_of([0x0D9A, 0xD83D]) == "ක"                      # a lone half is dropped


def test_typed_text_reaches_every_box(app):
    from wspstaff import dialogs, keyinput, letter_dialog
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
            assert keyinput.type_text(c)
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


def test_no_filter_outside_windows(app):
    import sys

    from wspstaff import keyinput
    if sys.platform != "win32":
        assert keyinput.install(app) is None
