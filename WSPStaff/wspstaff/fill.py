"""Shows which boxes in a window still have to be filled in, the same way in every window.

* A required box that is empty is amber, and so is its label.
* A box the program filled in for the officer to check (a value typed earlier for other staff or in an earlier
  letter, amounts worked out for a letter) is light blue until the officer changes it.
* A strip above the buttons says what is still to fill in and what to check; each name in it is a link that
  scrolls to the box (switching tab if needed) and puts the cursor in it.

FormGrid.add(..., required=True) – or a label ending in " *" – marks a box as required; AppDialog finds those
boxes when it is first shown. Windows that build boxes later call guide.scan(holder) for the new boxes."""
from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QRadioButton, QScrollArea, QStackedWidget, QTabWidget, QWidget)
from shiboken6 import isValid

from . import theme

NEED, CHECK = "need", "check"
LABEL_KEY, REQUIRED_KEY = "fill_label", "fill_required"


def input_of(w: QWidget) -> QWidget:
    """The box itself: a DateField's date box, otherwise the widget."""
    return getattr(w, "de", None) or w


def is_empty(w: QWidget) -> bool:
    if hasattr(w, "fill_empty"):
        return w.fill_empty()
    if hasattr(w, "de") and hasattr(w, "value"):           # DateField ("n/a" counts as filled in)
        return w.value() is None
    if isinstance(w, QPlainTextEdit):
        return not w.toPlainText().strip()
    if isinstance(w, QComboBox):
        if w.isEditable():
            return not w.currentText().strip()
        return w.currentData() is None and not w.currentText().strip()
    if isinstance(w, QLineEdit):
        return not w.text().strip()
    return False


def is_locked(w: QWidget) -> bool:
    """Read-only or switched off: the officer cannot fill it in here, so it is never marked."""
    t = input_of(w)
    if not t.isEnabled():
        return True
    return isinstance(t, (QLineEdit, QPlainTextEdit, QAbstractSpinBox)) and t.isReadOnly()


def is_shown(w: QWidget, top: QWidget) -> bool:
    """In the window and not hidden – a box on another tab still counts (the strip switches to its tab)."""
    p = w
    while p is not None and p is not top:
        parent = p.parentWidget()
        if p.isHidden() and not isinstance(parent, QStackedWidget):
            return False
        p = parent
    return True


def _repolish(w: QWidget):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def set_state(w: QWidget, state: str):
    """Colours a box: NEED (amber), CHECK (light blue) or "" (as usual)."""
    t = input_of(w)
    if (t.property("fill") or "") == state:
        return
    t.setProperty("fill", state)
    _repolish(t)
    if isinstance(t, QComboBox) and t.lineEdit() is not None:
        t.lineEdit().setProperty("fill", state)
        _repolish(t.lineEdit())


def set_label_state(lb: QLabel | None, state: str):
    if lb is None or not isValid(lb) or (lb.property("fill") or "") == state:
        return
    lb.setProperty("fill", state)
    _repolish(lb)


def label_for(label: str, required: bool, star: bool = True) -> tuple[str, str]:
    """(text shown, plain name) for a FormGrid label."""
    name = label[:-2].rstrip() if label.endswith(" *") else label
    shown = f"{name} *" if required and star else (label if not required else name)
    return shown, name


class _Entry:
    __slots__ = ("widget", "name", "label", "rule", "required")

    def __init__(self, widget, name, label, rule, required):
        self.widget, self.name, self.label, self.rule, self.required = widget, name, label, rule, required


class FillBar(QFrame):
    """The strip above a window's buttons: what is still to fill in, and what to check."""
    jump = Signal(int, str)                                 # index, "need" / "check"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FillBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 7, 22, 7)
        self.text = QLabel()
        self.text.setObjectName("FillText")
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        self.text.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
        self.text.linkActivated.connect(self._link)
        lay.addWidget(self.text, 1)
        self.hide()

    def _link(self, href: str):
        kind, _, i = href.partition(":")
        self.jump.emit(int(i), kind)

    @staticmethod
    def _links(entries, kind, color, limit=6) -> str:
        names = [f"<a href='{kind}:{i}' style='color:{color}; text-decoration:none;'>{e.name}</a>"
                 for i, e in enumerate(entries[:limit])]
        more = f" and {len(entries) - limit} more" if len(entries) > limit else ""
        return ", ".join(names) + more

    def show_lists(self, need, check, need_word="fill in", note=""):
        need_c, check_c, ok_c = theme.FILL_NEED_TEXT, theme.LINK, theme.SUCCESS
        parts = []
        if need:
            parts.append(f"<span style='color:{theme.FILL_NEED_LINE}; font-size:13pt;'>■</span> "
                         f"<b style='color:{need_c}'>{len(need)} to {need_word}:</b> "
                         + self._links(need, NEED, need_c)
                         + (f" <span style='color:{theme.MUTED}'>– {note}</span>" if note else ""))
        else:
            parts.append(f"<span style='color:{ok_c}; font-size:12pt;'>✓</span> "
                         f"<b style='color:{ok_c}'>Everything needed is filled in.</b>")
        if check:
            parts.append(f"<span style='color:{theme.BANNER_INFO_BORDER}; font-size:13pt;'>■</span> "
                         f"<b>{len(check)} filled in by the program – check:</b> "
                         + self._links(check, CHECK, check_c))
        self.text.setText("&nbsp;&nbsp;&nbsp;&nbsp;".join(parts))


class FillGuide(QObject):
    """Keeps a window's boxes coloured and its FillBar up to date."""
    changed = Signal()

    def __init__(self, top: QWidget, bar: FillBar | None = None):
        super().__init__(top)
        self.top, self.bar = top, bar
        self.entries: list[_Entry] = []
        self.checks: dict[int, QWidget] = {}                 # boxes the program filled in, to check
        self.need_word = "fill in"
        self.first: QWidget | None = None                   # while this box is empty, only it is marked
        self.first_note = ""                                 # …with this note in the strip
        self._need, self._check = [], []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.refresh)
        if bar is not None:
            bar.jump.connect(self._jump_link)

    # ------------------------------------------------------------------ what to watch
    def _find(self, w):
        return next((e for e in self.entries if e.widget is w), None)

    def track(self, widget, name, label=None, required=True, rule=None):
        """Watch a box. `rule()` may say whether it counts as filled in (e.g. "the number or the date")."""
        e = self._find(widget)
        if e is None:
            self.entries.append(_Entry(widget, name, label, rule, required))
            self._watch(widget)
        else:
            e.name, e.label, e.required = name, label or e.label, required
            e.rule = rule or e.rule
        self.later()

    def rule(self, widget, fn):
        """Counts `widget` as filled in when fn() is true (and refreshes when anything changes)."""
        e = self._find(widget)
        if e is not None:
            e.rule = fn
        self.later()

    def scan(self, root: QWidget | None = None):
        """Finds the FormGrid boxes under `root` (the whole window by default)."""
        root = root or self.top
        for lb in root.findChildren(QLabel):
            name, w = lb.property(LABEL_KEY), lb.buddy()
            if not name or w is None:
                continue
            e = self._find(w)
            if e is not None:
                e.label = e.label or lb                     # tracked by the window itself: colour its label too
            elif lb.property(REQUIRED_KEY):
                self.entries.append(_Entry(w, name, lb, None, True))
        for w in root.findChildren(QWidget):
            self._watch(w)
        self.later()

    def drop_under(self, root: QWidget):
        """Forgets the boxes of a part of the window that is about to be removed."""
        self.entries = [e for e in self.entries if isValid(e.widget) and e.widget is not root
                        and not root.isAncestorOf(e.widget)]
        self.checks = {k: w for k, w in self.checks.items() if isValid(w) and w is not root
                       and not root.isAncestorOf(w)}

    def _watch(self, w):
        if w.property("_fill_watched"):
            return
        sig = None
        if hasattr(w, "de") and hasattr(w, "changed"):
            sig = (w.changed,)
        elif isinstance(w, QComboBox):
            sig = (w.currentIndexChanged, w.editTextChanged)
        elif isinstance(w, (QLineEdit, QPlainTextEdit)):
            if isinstance(w.parentWidget(), QComboBox):
                return
            sig = (w.textChanged,)
        elif isinstance(w, (QCheckBox, QRadioButton)):
            sig = (w.toggled,)
        if not sig:
            return
        w.setProperty("_fill_watched", True)
        for s in sig:
            s.connect(self.later)

    # ------------------------------------------------------------------ program-written boxes
    def set_check(self, widget, on: bool):
        """Light blue: the program filled this box in – the officer should check it."""
        if on:
            self.checks[id(widget)] = widget
            self._watch(widget)
        elif self.checks.pop(id(widget), None) is not None and self._find(widget) is None and isValid(widget):
            set_state(widget, "")                           # not watched as required: clear the blue here
        self.later()

    # ------------------------------------------------------------------ state
    def later(self, *_):
        self._timer.start()

    def _empty(self, e: _Entry) -> bool:
        if e.rule is not None:
            return not e.rule()
        return is_empty(e.widget)

    def _where(self, w):
        """Order on the screen: tab, then top to bottom, then left to right."""
        tab = 0
        p = w
        while p is not None and p is not self.top:
            parent = p.parentWidget()
            if isinstance(parent, QStackedWidget):
                tab = parent.indexOf(p)
            p = parent
        try:
            pt = w.mapTo(self.top, QPoint(0, 0))
        except RuntimeError:
            pt = QPoint(0, 0)
        return tab, pt.y() // 8, pt.x()

    def missing(self) -> list[_Entry]:
        out = [e for e in self.entries if isValid(e.widget) and e.required and is_shown(e.widget, self.top)
               and not is_locked(e.widget) and self._empty(e)]
        first = [e for e in out if self.first is not None and e.widget is self.first]
        if first:                       # e.g. no staff member yet: the rest is filled in from the record
            return first
        return sorted(out, key=lambda e: self._where(e.widget))

    def _name_of(self, w) -> str:
        e = self._find(w)
        if e:
            return e.name
        for lb in self.top.findChildren(QLabel):
            if lb.buddy() is w and lb.property(LABEL_KEY):
                return lb.property(LABEL_KEY)
        return "a box"

    def to_check(self) -> list[_Entry]:
        out = []
        for w in self.checks.values():
            if isValid(w) and is_shown(w, self.top) and not is_locked(w) and not is_empty(w):
                out.append(_Entry(w, self._name_of(w), None, None, False))
        return sorted(out, key=lambda e: self._where(e.widget))

    def refresh(self):
        self.entries = [e for e in self.entries if isValid(e.widget)]
        self.checks = {k: w for k, w in self.checks.items() if isValid(w)}
        need = self.missing()
        need_ids = {id(e.widget) for e in need}
        check = self.to_check()
        check_ids = {id(e.widget) for e in check}
        for e in self.entries:
            st = NEED if id(e.widget) in need_ids else CHECK if id(e.widget) in check_ids else ""
            set_state(e.widget, st)
            set_label_state(e.label, NEED if st == NEED else "")
        for w in self.checks.values():
            if self._find(w) is None:
                set_state(w, CHECK if id(w) in check_ids else "")
        self._need, self._check = need, check
        if self.bar is not None:
            live = [e for e in self.entries if e.required and is_shown(e.widget, self.top) and not is_locked(e.widget)]
            if live or check:
                gated = bool(need) and need[0].widget is self.first
                self.bar.show_lists(need, check, self.need_word, self.first_note if gated else "")
                self.bar.show()
            else:
                self.bar.hide()
        self.changed.emit()

    # ------------------------------------------------------------------ going to a box
    def _jump_link(self, i, kind):
        items = self._need if kind == NEED else self._check
        if 0 <= i < len(items):
            self.jump(items[i].widget)

    def jump(self, w: QWidget):
        """Shows the box (its tab, scrolled into view) and puts the cursor in it."""
        if not isValid(w):
            return
        p = w
        while p is not None and p is not self.top:
            parent = p.parentWidget()
            if isinstance(parent, QStackedWidget):
                tabs = parent.parentWidget()
                if isinstance(tabs, QTabWidget):
                    tabs.setCurrentWidget(p)
                else:
                    parent.setCurrentWidget(p)
            p = parent
        p = w.parentWidget()
        while p is not None:
            if isinstance(p, QScrollArea) and p.widget() is not None and p.widget().isAncestorOf(w):
                p.ensureWidgetVisible(w, 40, 60)
            p = p.parentWidget()
        t = input_of(w)
        t.setFocus(Qt.OtherFocusReason)
        if isinstance(t, QLineEdit):
            t.selectAll()

    def require(self, entries=None, title="Fill in the amber boxes") -> bool:
        """True when nothing required is empty; otherwise says what is missing and goes to the first box."""
        self.refresh()
        miss = self.missing() if entries is None else entries
        if not miss:
            return True
        from .dialogs import info
        info(self.top, title, "Please fill in " + ("this box" if len(miss) == 1 else "these boxes") +
             " (marked in amber):<br><b>• " + "<br>• ".join(e.name for e in miss[:12]) + "</b>"
             + ("<br>…" if len(miss) > 12 else ""), kind="warning")
        self.jump(miss[0].widget)
        return False


def guide_for(top: QWidget) -> FillGuide:
    """The window's guide (made on first use for windows that are not an AppDialog)."""
    g = getattr(top, "guide", None)
    if g is None:
        g = top.guide = FillGuide(top)
    return g
