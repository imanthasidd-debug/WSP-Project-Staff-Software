"""The amber / light-blue marking of boxes to fill in (wspstaff/fill.py)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit, QTabWidget, QWidget  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from wspstaff import theme
    theme.apply("light")
    yield a


@pytest.fixture
def dlg(app):
    from wspstaff.dialogs import AppDialog, FormGrid
    d = AppDialog(None, "Test", key=None)
    g = FormGrid()
    d.name = g.add("Name *", QLineEdit())
    d.ref = g.add("Reference", QLineEdit(), required=True, star=False)
    d.note = g.add("Note", QLineEdit())
    d.body.addLayout(g)
    d.guide.scan()
    d.guide.refresh()
    yield d
    d.deleteLater()


def names(entries):
    return [e.name for e in entries]


def test_required_boxes_are_listed_and_coloured(dlg):
    assert names(dlg.guide.missing()) == ["Name", "Reference"]
    assert dlg.name.property("fill") == "need"
    assert dlg.ref.property("fill") == "need"
    assert not dlg.note.property("fill")
    dlg.name.setText("A.B. Perera")
    dlg.guide.refresh()
    assert names(dlg.guide.missing()) == ["Reference"]
    assert dlg.name.property("fill") == ""


def test_labels_show_a_star_only_when_asked(dlg):
    from PySide6.QtWidgets import QLabel
    texts = {lb.buddy(): lb.text() for lb in dlg.findChildren(QLabel) if lb.buddy() is not None}
    assert texts[dlg.name] == "Name *"
    assert texts[dlg.ref] == "Reference"
    lb = next(lb for lb in dlg.findChildren(QLabel) if lb.buddy() is dlg.name)
    assert lb.property("fill") == "need"


def test_read_only_and_spaces(dlg):
    dlg.ref.setReadOnly(True)
    dlg.name.setText("   ")
    dlg.guide.refresh()
    assert names(dlg.guide.missing()) == ["Name"]          # spaces are still empty; read-only is never asked for


def test_rule_and_first(dlg):
    dlg.guide.track(dlg.ref, "Reference (or the note)", rule=lambda: bool(dlg.ref.text() or dlg.note.text()))
    dlg.note.setText("see file")
    dlg.guide.refresh()
    assert names(dlg.guide.missing()) == ["Name"]
    dlg.note.clear()
    dlg.guide.first = dlg.name
    dlg.guide.refresh()
    assert names(dlg.guide.missing()) == ["Name"]          # only the first box until it is filled in
    dlg.name.setText("A.B. Perera")
    dlg.guide.refresh()
    assert names(dlg.guide.missing()) == ["Reference (or the note)"]


def test_check_boxes(dlg):
    dlg.note.setText("written by the program")
    dlg.guide.set_check(dlg.note, True)
    dlg.guide.refresh()
    assert names(dlg.guide.to_check()) == ["Note"]
    assert dlg.note.property("fill") == "check"
    dlg.guide.set_check(dlg.note, False)
    dlg.guide.refresh()
    assert dlg.guide.to_check() == []
    assert dlg.note.property("fill") == ""


def test_bar_text(dlg):
    bar = dlg.fill_bar
    assert not bar.isHidden()
    assert "2 to fill in" in bar.text.text() and "need:0" in bar.text.text()
    dlg.name.setText("x")
    dlg.ref.setText("y")
    dlg.guide.refresh()
    assert "Everything needed is filled in" in bar.text.text()


def test_require_says_what_is_missing(dlg, monkeypatch):
    import wspstaff.dialogs as dialogs
    said = []
    monkeypatch.setattr(dialogs, "info", lambda parent, title, text, **kw: said.append(text))
    assert dlg.guide.require() is False
    assert "Name" in said[0] and "Reference" in said[0]
    dlg.name.setText("x")
    dlg.ref.setText("y")
    assert dlg.guide.require() is True
    assert len(said) == 1


def test_boxes_on_other_tabs_count_and_jump_there(app):
    from wspstaff.dialogs import AppDialog, FormGrid
    d = AppDialog(None, "Tabs")
    tabs = QTabWidget()
    pages = []
    for title in ("One", "Two"):
        page = QWidget()
        g = FormGrid()
        page.setLayout(g)
        pages.append(g.add(f"{title} box *", QLineEdit()))
        tabs.addTab(page, title)
    d.body.addWidget(tabs)
    d.show()
    d.guide.scan()
    d.guide.refresh()
    assert names(d.guide.missing()) == ["One box", "Two box"]
    d.guide.jump(pages[1])
    assert tabs.currentIndex() == 1
    d.close()
    d.deleteLater()


def test_bar_hidden_when_nothing_is_required(app):
    from wspstaff.dialogs import AppDialog, FormGrid
    d = AppDialog(None, "Plain")
    g = FormGrid()
    g.add("Note", QLineEdit())
    d.body.addLayout(g)
    d.guide.scan()
    d.guide.refresh()
    assert d.fill_bar.isHidden()
    d.deleteLater()
