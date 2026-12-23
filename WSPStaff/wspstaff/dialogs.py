"""Common pop-up windows: the AppDialog frame, message boxes, sign-in, passwords, users,
project picker and the documents panel used by staff, project, Cabinet and circular records."""
from __future__ import annotations

import os

from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QPainter
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QTableWidget, QTextEdit,
                               QVBoxLayout, QWidget)
from shiboken6 import isValid

from . import keyinput, logic, theme
from .fill import LABEL_KEY, REQUIRED_KEY, FillBar, FillGuide, label_for
from .widgets import SETTINGS, Banner, DataTable, app_logo_pixmap, glyph_icon, icon_button, paint_backdrop


# ---------------------------------------------------------------------------
# AppDialog – the common frame for every pop-up
# ---------------------------------------------------------------------------
class AppDialog(QDialog):
    def __init__(self, parent=None, title="", subtitle="", icon="doc", key=None, size=(760, 520),
                 scroll=True, resizable=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(glyph_icon(icon, theme.PRIMARY))
        flags = Qt.Dialog | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
        if resizable:
            flags |= Qt.WindowMaximizeButtonHint
        self.setWindowFlags(flags)
        self.key = key
        self._size = size
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # header band
        self.header = QFrame()
        self.header.setObjectName("DialogHeader")
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(22, 16, 22, 16)
        hl.setSpacing(14)
        badge = QLabel(theme.ICONS.get(icon, icon))
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(46, 46)
        badge.setStyleSheet(f"background: rgba(255,255,255,0.12); color: #67E8F9; border-radius: 23px;"
                            f"font-family: '{theme.ICON_FONT}'; font-size: 20px;")
        self.badge = badge
        hl.addWidget(badge)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("DialogTitle")
        self.sub_lbl = QLabel(subtitle)
        self.sub_lbl.setObjectName("DialogSub")
        self.sub_lbl.setWordWrap(True)
        self.sub_lbl.setVisible(bool(subtitle))
        col.addWidget(self.title_lbl)
        col.addWidget(self.sub_lbl)
        hl.addLayout(col, 1)
        self.header_right = QHBoxLayout()
        self.header_right.setSpacing(8)
        hl.addLayout(self.header_right)
        root.addWidget(self.header)

        # body
        body_host = QWidget()
        body_host.setObjectName("DialogBody")
        self._body_host = body_host
        self._watch_unsaved = False             # see watch_unsaved()
        self._snapshot = None
        self.body = QVBoxLayout(body_host)
        self.body.setContentsMargins(22, 18, 22, 18)
        self.body.setSpacing(12)
        # The body scrolls, so the window never has to be taller than the screen: the header and the buttons
        # stay in view on a small or scaled-up screen (e.g. a 1366 × 768 laptop at 125 %).
        if scroll:
            sa = QScrollArea()
            sa.setObjectName("DialogScroll")
            sa.setWidgetResizable(True)
            sa.setFrameShape(QFrame.NoFrame)
            sa.setWidget(body_host)
            self.body_scroll = sa
            root.addWidget(sa, 1)
        else:
            self.body_scroll = None
            root.addWidget(body_host, 1)

        # what is still to fill in (shown only in windows with required boxes)
        self.fill_bar = FillBar()
        root.addWidget(self.fill_bar)
        self.guide = FillGuide(self, self.fill_bar)
        self._guide_scanned = False

        # footer
        foot = QFrame()
        foot.setObjectName("DialogFooter")
        self.footer = QHBoxLayout(foot)
        self.footer.setContentsMargins(18, 12, 18, 12)
        self.footer.setSpacing(8)
        self.footer_left = QHBoxLayout()
        self.footer_left.setSpacing(8)
        self.footer.addLayout(self.footer_left)
        self.footer.addStretch(1)
        root.addWidget(foot)
        self._restore_geometry()

    def set_title(self, title, subtitle=None):
        self.title_lbl.setText(title)
        self.setWindowTitle(title)
        if subtitle is not None:
            self.sub_lbl.setText(subtitle)
            self.sub_lbl.setVisible(bool(subtitle))

    def add_button(self, text, icon=None, kind="default", slot=None, left=False, default=False):
        b = icon_button(text, icon or "", kind=kind) if icon else QPushButton(text)
        if not icon:
            b.setObjectName({"primary": "Primary", "danger": "Danger", "dangersolid": "DangerSolid"}.get(kind, ""))
            b.setCursor(Qt.PointingHandCursor)
        b.setMinimumWidth(96)
        if text in ("Save", "Save draft"):
            b.setShortcut("Ctrl+S")
            b.setToolTip(f"{text} (Ctrl+S)")
        if slot:
            b.clicked.connect(slot)
        (self.footer_left if left else self.footer).addWidget(b)
        if default:
            b.setDefault(True)
            b.setAutoDefault(True)
        else:
            b.setAutoDefault(False)
        return b

    # geometry: remembered per dialog, clamped to the screen, centred on the parent
    def paintEvent(self, e):
        p = QPainter(self)
        paint_backdrop(p, self.rect())           # the glass panels of the window sit on this
        p.end()

    def _screen_rect(self):
        par = self.parentWidget()
        scr = (par.window().screen() if par is not None else None) or self.screen() or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def showEvent(self, e):
        super().showEvent(e)
        if not self._guide_scanned:                     # the required boxes of the window's forms
            self._guide_scanned = True
            self.guide.scan()
            self.guide.refresh()
        if self._watch_unsaved and self._snapshot is None:
            self._snapshot = self._values()             # what the boxes held when the window opened
        from .runtime import style_window_frame
        style_window_frame(self, theme.MODE == "dark", theme.SIDEBAR)    # title bar joins the navy header
        self.fit_to_screen()
        # the title bar's height is only known once Windows has drawn the frame: check again straight after
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self.fit_to_screen)

    def fit_to_screen(self):
        """Keep the whole window, title bar and buttons included, inside the screen's work area."""
        if self.isMaximized() or self.isFullScreen():
            return
        scr = self._screen_rect()
        fg, g = self.frameGeometry(), self.geometry()
        extra_w, extra_h = max(fg.width() - g.width(), 0), max(fg.height() - g.height(), 0)
        if not extra_h:
            extra_h, extra_w = 32, 2                       # typical title bar and border before Windows draws them
        max_w, max_h = scr.width() - extra_w, scr.height() - extra_h
        if self.minimumWidth() > max_w or self.minimumHeight() > max_h:
            self.setMinimumSize(min(self.minimumWidth(), max_w), min(self.minimumHeight(), max_h))
        w, h = min(self.width(), max_w), min(self.height(), max_h)
        if (w, h) != (self.width(), self.height()):
            self.resize(w, h)
        fg = self.frameGeometry()
        x = max(scr.left(), min(fg.left(), scr.right() + 1 - fg.width()))
        y = max(scr.top(), min(fg.top(), scr.bottom() + 1 - fg.height()))
        if (x, y) != (fg.left(), fg.top()):
            self.move(x, y)

    def _restore_geometry(self):
        scr = self._screen_rect()
        w, h = self._size
        if self.key:
            s = QSettings(*SETTINGS)
            v = s.value(f"dialogs/{self.key}/size")
            if v is not None:
                try:
                    w, h = int(v.width()), int(v.height())
                except Exception:
                    pass
        w = min(w, int(scr.width() * 0.94))
        h = min(h, int(scr.height() * 0.92))
        self.resize(w, h)
        par = self.parentWidget()
        if par is not None:
            c = par.window().frameGeometry().center()
        else:
            c = scr.center()
        x = max(scr.left(), min(c.x() - w // 2, scr.right() - w))
        y = max(scr.top(), min(c.y() - h // 2, scr.bottom() - h))
        self.move(x, y)

    # unsaved changes: a window that keeps data asks before it is closed with changes not saved
    def watch_unsaved(self):
        """Ask before the window is closed (Cancel, Esc or ×) while its boxes differ from when it opened.
        Saving closes it with accept(), which does not ask."""
        self._watch_unsaved = True

    def _values(self) -> dict:
        out = {}
        for w in self._body_host.findChildren(QWidget):
            if not isValid(w) or w.property("NotSaved"):       # e.g. a search box
                continue
            if isinstance(w, QComboBox):
                v = w.currentText()
            elif isinstance(w, QLineEdit):
                if isinstance(w.parentWidget(), (QComboBox, QAbstractSpinBox)):
                    continue
                v = w.text()
            elif isinstance(w, QPlainTextEdit):
                v = w.toPlainText()
            elif isinstance(w, QTextEdit):
                if w.isReadOnly():
                    continue
                v = w.toPlainText()
            elif isinstance(w, QAbstractSpinBox):
                v = w.text()
            elif isinstance(w, QAbstractButton):
                if not w.isCheckable():
                    continue
                v = w.isChecked()
            elif isinstance(w, QTableWidget):
                v = tuple(w.item(r, c).text() if w.item(r, c) else "" for r in range(w.rowCount())
                          for c in range(w.columnCount()))
            elif isinstance(w, QListWidget):
                v = tuple((w.item(i).text(), int(w.item(i).checkState().value)) for i in range(w.count()))
            else:
                continue
            out[id(w)] = v
        return out

    def unsaved(self) -> bool:
        return bool(self._watch_unsaved and self._snapshot is not None and self._values() != self._snapshot)

    def mark_saved(self):
        self._snapshot = self._values()

    def may_close(self) -> bool:
        """Nothing is lost by closing, or the officer agrees to lose it."""
        return not self.unsaved() or ask(
            self, "Unsaved changes", "Close this window without saving? What you typed in it will be lost.",
            yes="Close without saving", no="Keep editing", danger=True)

    def reject(self):
        if self.may_close():
            super().reject()

    def done(self, r):
        if self.key and not self.isMaximized():
            QSettings(*SETTINGS).setValue(f"dialogs/{self.key}/size", self.size())
        super().done(r)


# ---------------------------------------------------------------------------
# message boxes
# ---------------------------------------------------------------------------
KINDS = {
    "question": ("info", theme.ACCENT), "info": ("info", theme.ACCENT), "success": ("check", "#4ADE80"),
    "warning": ("warning", "#FBBF24"), "danger": ("delete", "#F87171"), "error": ("warning", "#F87171"),
}


class MessageDialog(AppDialog):
    def __init__(self, parent, title, text, kind="info", buttons=(("OK", "accept", "primary"),), details=None,
                 subtitle=""):
        icon, col = KINDS.get(kind, KINDS["info"])
        super().__init__(parent, title, subtitle, icon=icon, size=(520, 260), resizable=False)
        self.badge.setStyleSheet(f"background: rgba(255,255,255,0.12); color: {col}; border-radius: 23px;"
                                 f"font-family: '{theme.ICON_FONT}'; font-size: 20px;")
        self.result_key = None
        lbl = QLabel(text)
        lbl.setObjectName("MsgText")
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.RichText)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        lbl.setOpenExternalLinks(True)
        self.body.addWidget(lbl)
        if details:
            tog = QPushButton("Show details")
            tog.setObjectName("Link")
            box = QPlainTextEdit(details)
            box.setReadOnly(True)
            box.setMaximumHeight(160)
            box.hide()
            tog.clicked.connect(lambda: (box.setVisible(not box.isVisible()),
                                         tog.setText("Hide details" if box.isVisible() else "Show details"),
                                         self.adjustSize()))
            self.body.addWidget(tog, 0, Qt.AlignLeft)
            self.body.addWidget(box)
        self.body.addStretch(1)
        for i, (label, key, role) in enumerate(buttons):
            self.add_button(label, kind=role, slot=lambda _=False, k=key: self._pick(k),
                            default=(role in ("primary", "dangersolid")))
        self.setMinimumWidth(460)
        self.adjustSize()
        self.resize(max(self.width(), 500), self.height())
        self._restore_center()

    def _restore_center(self):
        par = self.parentWidget()
        scr = self._screen_rect()
        if self.height() > scr.height() - 40:
            self.resize(self.width(), scr.height() - 40)
        c = par.window().frameGeometry().center() if par else scr.center()
        self.move(c.x() - self.width() // 2, c.y() - self.height() // 2)

    def _pick(self, key):
        self.result_key = key
        self.accept() if key != "cancel" else self.reject()


def ask(parent, title, text, yes="Yes", no="Cancel", kind="question", danger=False) -> bool:
    d = MessageDialog(parent, title, text, kind="danger" if danger else kind,
                      buttons=((no, "cancel", "default"), (yes, "yes", "dangersolid" if danger else "primary")))
    d.exec()
    return d.result_key == "yes"


def info(parent, title, text, kind="info", details=None):
    d = MessageDialog(parent, title, text, kind=kind, buttons=(("OK", "ok", "primary"),), details=details)
    d.exec()


def choice(parent, title, text, options, kind="question") -> str | None:
    """options: list of (key, label, role). Returns key or None when cancelled."""
    d = MessageDialog(parent, title, text, kind=kind, buttons=tuple((l, k, r) for k, l, r in options))
    d.exec()
    return d.result_key if d.result_key != "cancel" else None


def save_first(parent, text) -> str | None:
    """Closing with changes not saved: "save", "discard", or None to go on editing."""
    return choice(parent, "Unsaved changes", text, [("cancel", "Keep editing", "default"),
                                                    ("discard", "Don't save", "danger"), ("save", "Save", "primary")])


def amount_ok(parent, box: QLineEdit, name="Salary") -> bool:
    """False (with a message) when something other than an amount was typed: it would be left out without a word."""
    t = box.text().strip()
    if not t or logic.to_num(t) is not None:
        return True
    info(parent, name, f"“{t}” is not an amount. Type figures only, for example 60,000.00.", kind="warning")
    box.setFocus()
    box.selectAll()
    return False


def error(parent, title, exc_or_text):
    info(parent, title, str(exc_or_text).replace("\n", "<br>"), kind="error")


def open_file(parent, path):
    if path and os.path.exists(path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    else:
        info(parent, "File not found", f"The file could not be found:<br><code>{path}</code><br><br>"
             "If the database is on a shared folder, check that the folder can be reached.", kind="warning")


# ---------------------------------------------------------------------------
# form helper
# ---------------------------------------------------------------------------
class FormGrid(QGridLayout):
    """Two-column label/field grid used by the record dialogs."""

    def __init__(self, cols=2):
        super().__init__()
        self.cols = cols
        self.setHorizontalSpacing(12)
        self.setVerticalSpacing(8)
        self._n = 0
        for c in range(cols):
            self.setColumnStretch(c * 2 + 1, 1)

    def add(self, label, widget, span=1, tip=None, required=False, star=True):
        """A labelled box. A required box (required=True, or a label ending in " *") is amber while it is empty
        and listed in the window's "to fill in" strip (fill.py). star=False leaves the * off the label."""
        if span > 1 and self._n % self.cols:
            self._n += self.cols - self._n % self.cols
        r, c = divmod(self._n, self.cols)
        required = bool(label) and (required or label.endswith(" *"))
        text, name = label_for(label, required, star)
        lb = QLabel(text)
        lb.setObjectName("FilterLabel")
        if name and widget is not None:
            lb.setBuddy(widget)
            lb.setProperty(LABEL_KEY, name)
            lb.setProperty(REQUIRED_KEY, required)
        if tip:
            lb.setToolTip(tip)
            widget.setToolTip(tip)
        self.addWidget(lb, r, c * 2, Qt.AlignRight | Qt.AlignVCenter)
        self.addWidget(widget, r, c * 2 + 1, 1, span * 2 - 1)
        self._n += span
        return widget

    def section(self, text):
        if self._n % self.cols:
            self._n += self.cols - self._n % self.cols
        r = self._n // self.cols
        lb = QLabel(text)
        lb.setObjectName("CardTitle")
        lb.setContentsMargins(0, 8, 0, 0)
        self.addWidget(lb, r, 0, 1, self.cols * 2)
        self._n += self.cols
        return lb


# designations of the officers who use the program (any other can be typed)
OFFICER_DESIGNATIONS = [
    "Additional General Manager (Water Supply Projects)", "Deputy General Manager", "Assistant General Manager",
    "Project Director", "Deputy Project Director", "Chief Engineer", "Engineer", "Chief Accountant", "Accountant",
    "Human Resources Officer", "Management Assistant", "Development Officer", "Clerk", "Data Entry Operator",
]


def combo(items, editable=False, current=None, blank=True) -> QComboBox:
    cb = QComboBox()
    cb.setEditable(editable)
    keyinput.safe_completion(cb)       # earlier answers listed under the box; typed text is never changed
    # long project names must not widen the form; the drop-down list still shows them in full
    cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    cb.setMinimumContentsLength(14)
    cb.view().setMinimumWidth(320)
    if blank:
        cb.addItem("", None)
    for it in items:
        if isinstance(it, tuple):
            cb.addItem(str(it[1]), it[0])
        else:
            cb.addItem(str(it), it)
    set_combo(cb, current)
    return cb


def set_combo(cb: QComboBox, value):
    if value in (None, ""):
        cb.setCurrentIndex(0 if cb.count() else -1)
        if cb.isEditable():
            cb.setEditText("")
        return
    i = cb.findData(value)
    if i < 0:
        i = cb.findText(str(value))
    if i >= 0:
        cb.setCurrentIndex(i)
    elif cb.isEditable():
        cb.setEditText(str(value))


def combo_value(cb: QComboBox):
    if cb.isEditable():
        t = cb.currentText().strip()
        i = cb.findText(t)
        if i >= 0 and cb.itemData(i) is not None:
            return cb.itemData(i)
        return t or None
    return cb.currentData()


# ---------------------------------------------------------------------------
# sign-in and passwords
# ---------------------------------------------------------------------------
class LoginDialog(AppDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent, "Sign in", f"{theme.APP_NAME} · {theme.ORG_SHORT}", icon="lock",
                         size=(520, 420), resizable=False)
        self.db = db
        self.user = None
        logo = QLabel()
        logo.setPixmap(app_logo_pixmap(72))
        logo.setAlignment(Qt.AlignCenter)
        self.body.addWidget(logo)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.username = QLineEdit(QSettings(*SETTINGS).value("last_user", "") or "")
        self.username.setPlaceholderText("user name")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("password")
        form.addRow("User name", self.username)
        form.addRow("Password", self.password)
        self.body.addLayout(form)
        self.err = QLabel()
        self.err.setWordWrap(True)
        self.err.setStyleSheet(f"color: {theme.DANGER}; font-weight: 600;")
        self.body.addWidget(self.err)
        hint = QLabel(f"Database: {db.path}")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        self.body.addWidget(hint)
        self.body.addStretch(1)
        self.add_button("Exit", slot=self.reject)
        self.add_button("Sign in", "lock", kind="primary", slot=self._login, default=True)
        (self.password if self.username.text() else self.username).setFocus()

    def _login(self):
        u, why = self.db.verify_user(self.username.text(), self.password.text())
        if not u:
            self.err.setText(why)
            self.password.selectAll()
            self.password.setFocus()
            return
        QSettings(*SETTINGS).setValue("last_user", u["username"])
        self.user = u
        self.accept()


class FirstAdminDialog(AppDialog):
    """First start on a new database: create the System Administrator account."""

    def __init__(self, db, parent=None):
        super().__init__(parent, "Set up the System Administrator", "First start – create the administrator account",
                         icon="shield", size=(600, 520), resizable=False)
        self.db = db
        self.user = None
        b = Banner("info")
        b.set_text("This account manages users and authority levels. Create separate accounts for each officer "
                   "afterwards (Data & Settings → Users &amp; access).")
        self.body.addWidget(b)
        g = FormGrid(1)
        self.username = g.add("User name *", QLineEdit("admin"))
        self.full_name = g.add("Full name *", QLineEdit())
        self.designation = g.add("Designation", combo(OFFICER_DESIGNATIONS, editable=True))
        self.pw1 = g.add("Password *", QLineEdit())
        self.pw2 = g.add("Confirm password *", QLineEdit())
        for w in (self.pw1, self.pw2):
            w.setEchoMode(QLineEdit.Password)
        self.pw1.setPlaceholderText("at least 8 characters, letters and numbers")
        self.body.addLayout(g)
        self.err = QLabel()
        self.err.setWordWrap(True)
        self.err.setStyleSheet(f"color: {theme.DANGER}; font-weight: 600;")
        self.body.addWidget(self.err)
        self.body.addStretch(1)
        self.add_button("Exit", slot=self.reject)
        self.add_button("Create and sign in", "accept", kind="primary", slot=self._create, default=True)
        self.full_name.setFocus()

    def _create(self):
        if not self.guide.require():
            return
        if self.pw1.text() != self.pw2.text():
            self.err.setText("The two passwords are not the same.")
            return
        try:
            self.db.save_user({"username": self.username.text(), "full_name": self.full_name.text().strip(),
                               "designation": self.designation.currentText().strip(), "level": 5},
                              self.pw1.text(), first_admin=True)
        except ValueError as e:
            self.err.setText(str(e))
            return
        self.user, _ = self.db.verify_user(self.username.text(), self.pw1.text())
        QSettings(*SETTINGS).setValue("last_user", self.username.text().strip())
        self.accept()


class ChangePasswordDialog(AppDialog):
    def __init__(self, db, user, parent=None, forced=False):
        super().__init__(parent, "Change password", user.get("full_name") or user["username"], icon="key",
                         size=(520, 360), resizable=False)
        self.db, self.user_rec = db, user
        if forced:
            b = Banner("warn")
            b.set_text("Your password was set by the administrator. Choose your own password to continue.")
            self.body.addWidget(b)
        g = FormGrid(1)
        self.old = g.add("Present password *", QLineEdit())
        self.new1 = g.add("New password *", QLineEdit())
        self.new2 = g.add("Confirm new password *", QLineEdit())
        for w in (self.old, self.new1, self.new2):
            w.setEchoMode(QLineEdit.Password)
        self.body.addLayout(g)
        self.err = QLabel()
        self.err.setWordWrap(True)
        self.err.setStyleSheet(f"color: {theme.DANGER}; font-weight: 600;")
        self.body.addWidget(self.err)
        self.body.addStretch(1)
        self.add_button("Cancel" if not forced else "Exit", slot=self.reject)
        self.add_button("Change password", "key", kind="primary", slot=self._save, default=True)

    def _save(self):
        if not self.guide.require():
            return
        if self.new1.text() != self.new2.text():
            self.err.setText("The two new passwords are not the same.")
            return
        try:
            self.db.change_password(self.user_rec["id"], self.old.text(), self.new1.text())
        except ValueError as e:
            self.err.setText(str(e))
            return
        self.accept()


# ---------------------------------------------------------------------------
# users
# ---------------------------------------------------------------------------
class ProjectChecklist(QWidget):
    """Tick the projects (cost centres) a user or circular is limited to; none ticked = all."""

    def __init__(self, projects, selected=(), all_label="All projects", parent=None, other=()):
        """`other`: ids of projects this officer does not see – kept as they are when the list is saved."""
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search projects…")
        self.search.setProperty("NotSaved", True)
        self.search.textChanged.connect(self._filter)
        lay.addWidget(self.search)
        self.lst = QListWidget()
        self.lst.setMinimumHeight(150)
        sel = {int(x) for x in selected}
        for p in projects:
            it = QListWidgetItem(f"{p.get('cost_centre') or ''}  {p['name']}".strip())
            it.setData(Qt.UserRole, p["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if p["id"] in sel else Qt.Unchecked)
            self.lst.addItem(it)
        lay.addWidget(self.lst)
        self._kept = sorted(sel & {int(x) for x in other} - {p["id"] for p in projects})
        self.note = QLabel(f"Nothing ticked = {all_label.lower()}." if not self._kept else
                           f"Also {len(self._kept)} project(s) outside your authority, which stay as they are.")
        self.note.setWordWrap(True)
        self.note.setObjectName("Muted")
        lay.addWidget(self.note)

    def _filter(self, t):
        t = t.lower()
        for i in range(self.lst.count()):
            it = self.lst.item(i)
            it.setHidden(bool(t) and t not in it.text().lower())

    def selected(self) -> list[int]:
        return [self.lst.item(i).data(Qt.UserRole) for i in range(self.lst.count())
                if self.lst.item(i).checkState() == Qt.Checked] + self._kept


class UserEditDialog(AppDialog):
    def __init__(self, main, user=None):
        super().__init__(main, "Edit user" if user else "New user", "Authority level and the projects the officer handles",
                         icon="person", size=(760, 640), key="user_edit")
        self.main, self.db, self.u = main, main.db, user or {}
        g = FormGrid(1)
        self.username = g.add("User name *", QLineEdit(self.u.get("username") or ""))
        self.full_name = g.add("Full name *", QLineEdit(self.u.get("full_name") or ""))
        self.designation = g.add("Designation", combo(
            OFFICER_DESIGNATIONS + [u["designation"] for u in self.db.list_users()
                                    if u.get("designation") and u["designation"] not in OFFICER_DESIGNATIONS],
            editable=True, current=self.u.get("designation")))
        self.level = g.add("Authority level", combo([(k, f"Level {k} – {v}") for k, v in logic.ROLES.items()],
                                                    current=self.u.get("level") or 1, blank=False))
        self.level_help = QLabel()
        self.level_help.setWordWrap(True)
        self.level_help.setObjectName("Muted")
        g.add("", self.level_help)
        self.level.currentIndexChanged.connect(self._help)
        self.active = g.add("", QCheckBox("Account is active (can sign in)"))
        self.active.setChecked(bool(self.u.get("active", 1)))
        if not user:
            self.pw = g.add("Temporary password *", QLineEdit())
            self.pw.setPlaceholderText("the officer must change it at first sign-in")
        self.body.addLayout(g)
        from .db import scope_ids
        self.scope = ProjectChecklist(main.projects_all, scope_ids(self.u.get("scope")), "all projects")
        box = QLabel("Limit to these projects / cost centres (Data Entry, Recommending and Approving officers):")
        box.setWordWrap(True)
        self.body.addWidget(box)
        self.body.addWidget(self.scope, 1)
        self._help()
        self.watch_unsaved()                    # ask before closing with changes not saved
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Save", "save", kind="primary", slot=self._save, default=True)

    def _help(self):
        lv = self.level.currentData() or 1
        self.level_help.setText(logic.ROLE_HELP.get(lv, ""))
        self.scope.setEnabled(lv < 5)

    def _save(self):
        if not self.guide.require():
            return
        data = {"id": self.u.get("id"), "username": self.username.text(), "full_name": self.full_name.text().strip(),
                "designation": self.designation.currentText().strip(), "level": self.level.currentData(),
                "active": self.active.isChecked(), "scope": self.scope.selected() if (self.level.currentData() or 1) < 5 else []}
        try:
            self.db.save_user(data, None if self.u else self.pw.text())
        except Exception as e:  # noqa: BLE001
            error(self, "Cannot save the user", e)
            return
        self.accept()


class ResetPasswordDialog(AppDialog):
    def __init__(self, main, user):
        super().__init__(main, "Reset password", user["username"], icon="key", size=(480, 260), resizable=False)
        self.db, self.u = main.db, user
        g = FormGrid(1)
        self.pw = g.add("New temporary password *", QLineEdit())
        self.body.addLayout(g)
        n = QLabel("The officer will be asked to choose a new password at the next sign-in.")
        n.setObjectName("Muted")
        n.setWordWrap(True)
        self.body.addWidget(n)
        self.body.addStretch(1)
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Reset", "key", kind="primary", slot=self._save, default=True)

    def _save(self):
        if not self.guide.require():
            return
        try:
            self.db.reset_password(self.u["id"], self.pw.text())
        except Exception as e:  # noqa: BLE001
            error(self, "Cannot reset the password", e)
            return
        self.accept()


# ---------------------------------------------------------------------------
# documents panel (embedded in record dialogs)
# ---------------------------------------------------------------------------
class DocTypeDialog(AppDialog):
    def __init__(self, parent, files, default_type=None, title=None):
        super().__init__(parent, "Add documents", f"{len(files)} file(s)", icon="attach", size=(560, 300),
                         resizable=False)
        g = FormGrid(1)
        self.dtype = g.add("Document type", combo(logic.DOC_TYPES, editable=True, current=default_type))
        self.title = g.add("Title / reference", QLineEdit(title or (os.path.splitext(os.path.basename(files[0]))[0]
                                                                  if len(files) == 1 else "")))
        if len(files) > 1:
            self.title.setPlaceholderText("(each file keeps its own name)")
        self.body.addLayout(g)
        self.body.addStretch(1)
        self.watch_unsaved()                    # ask before closing with changes not saved
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Add", "attach", kind="primary", slot=self.accept, default=True)


class DocumentsPanel(QWidget):
    """Lists the documents of one record; add (button or drag & drop), open, re-label, remove."""

    def __init__(self, main, owner_type, owner_id, can_edit=True, default_type=None, parent=None):
        super().__init__(parent)
        self.main, self.db = main, main.db
        self.owner_type, self.owner_id = owner_type, owner_id
        self.can_edit = can_edit and logic.can(self.db.level, "documents")
        self.default_type = default_type
        self.setAcceptDrops(self.can_edit)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.b_add = icon_button("Add files…", "attach", primary=True)
        self.b_add.clicked.connect(self._browse)
        self.b_open = icon_button("Open", "open")
        self.b_open.clicked.connect(self._open)
        self.b_edit = icon_button("Type / title…", "edit")
        self.b_edit.clicked.connect(self._edit)
        self.b_del = icon_button("Remove", "delete", danger=True)
        self.b_del.clicked.connect(self._delete)
        self.b_folder = icon_button("Open folder", "folder")
        self.b_folder.clicked.connect(self._folder)
        for b in (self.b_add, self.b_open, self.b_edit, self.b_del):
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(self.b_folder)
        lay.addLayout(bar)
        self.hint = QLabel("Drag PDF, Word or scanned files here, or use Add files. Files are kept in the "
                           "'WSP Staff Documents' folder next to the database.")
        self.hint.setObjectName("Muted")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.table = DataTable([("doc_type", "Type", "text"), ("title", "Title / reference", "text"),
                                ("filename", "File", "text"), ("_size", "Size", "text"),
                                ("added_at", "Added", "date"), ("added_by", "By", "text")],
                               table_id=None, widths={"title": 220, "filename": 220, "_size": 80},
                               empty_title="No documents yet", empty_text="Drag files here or click Add files.",
                               multi=False)
        self.table.activated.connect(lambda r: open_file(self, r["path"]))
        self.table.selection_changed.connect(self._buttons)
        lay.addWidget(self.table, 1)
        self.refresh()

    def set_owner(self, owner_id):
        self.owner_id = owner_id
        self.refresh()

    def refresh(self):
        rows = self.db.list_documents(self.owner_type, self.owner_id) if self.owner_id else []
        for r in rows:
            n = r.get("size") or 0
            r["_size"] = f"{n / 1048576:.1f} MB" if n > 1048576 else f"{max(1, n // 1024)} KB"
        self.table.set_rows(rows)
        if not self.owner_id:
            self.table.set_empty_text("Save the record first", "Documents can be added after the record is saved.")
        self._buttons()

    def _buttons(self):
        sel = bool(self.table.selected_rows())
        self.b_add.setEnabled(self.can_edit and bool(self.owner_id))
        self.b_open.setEnabled(sel)
        self.b_edit.setEnabled(sel and self.can_edit)
        self.b_del.setEnabled(sel and self.can_edit)
        self.b_folder.setEnabled(bool(self.owner_id))

    def add_files(self, files):
        if not files or not self.owner_id or not self.can_edit:
            return
        d = DocTypeDialog(self, files, self.default_type)
        if not d.exec():
            return
        dtype, title = combo_value(d.dtype), d.title.text().strip()
        failed = []
        for f in files:
            try:
                self.db.add_document(self.owner_type, self.owner_id, f, dtype, title if len(files) == 1 else None)
            except Exception as e:  # noqa: BLE001
                failed.append(f"{os.path.basename(f)}: {e}")
        self.refresh()
        if failed:
            info(self, "Some files were not added", "<br>".join(failed), kind="warning")
        elif hasattr(self.main, "toast"):
            self.main.toast(f"{len(files)} document(s) added")

    def _browse(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add documents", "",
                                                "Documents (*.pdf *.doc *.docx *.xls *.xlsx *.jpg *.jpeg *.png *.tif *.tiff);;All files (*)")
        self.add_files(files)

    def _open(self):
        rows = self.table.selected_rows()
        if rows:
            open_file(self, rows[0]["path"])

    def _edit(self):
        rows = self.table.selected_rows()
        if not rows:
            return
        r = rows[0]
        d = DocTypeDialog(self, [r["filename"]], r.get("doc_type"), r.get("title"))
        d.set_title("Document type and title", r["filename"])
        if d.exec():
            try:
                self.db.update_document(r["id"], combo_value(d.dtype), d.title.text().strip())
            except Exception as e:  # noqa: BLE001
                error(self, "Not saved", e)
            self.refresh()

    def _delete(self):
        rows = self.table.selected_rows()
        if rows and ask(self, "Remove document", f"Remove <b>{rows[0]['filename']}</b> from this record?<br><br>"
                        "The file is moved to the '_removed' folder, not erased.", yes="Remove", danger=True):
            try:
                self.db.delete_document(rows[0]["id"])
            except Exception as e:  # noqa: BLE001
                error(self, "Not removed", e)
            self.refresh()

    def _folder(self):
        folder = os.path.join(self.db.documents_dir, self.owner_type, str(self.owner_id))
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and self.can_edit and self.owner_id:
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile() and os.path.isfile(u.toLocalFile())]
        self.add_files(files)


class TextPromptDialog(AppDialog):
    """Remarks / reason box used by workflow actions."""

    def __init__(self, parent, title, prompt, required=False, ok="OK", kind="primary", icon="edit", extra=None):
        super().__init__(parent, title, "", icon=icon, size=(560, 360), resizable=False)
        lb = QLabel(prompt)
        lb.setWordWrap(True)
        lb.setTextFormat(Qt.RichText)
        self.body.addWidget(lb)
        self.extra = extra
        if extra is not None:
            self.body.addLayout(extra)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Remarks" + (" (required)" if required else " (optional)"))
        self.body.addWidget(self.text, 1)
        self.required = required
        if required:
            self.guide.track(self.text, "Remarks")
        self.add_button("Cancel", slot=self.reject)
        self.ok = self.add_button(ok, "accept", kind=kind, slot=self._ok, default=True)

    def _ok(self):
        missing = [e for e in self.guide.missing() if e.widget is not self.text]
        if missing and not self.guide.require(missing):
            return
        if self.required and not self.text.toPlainText().strip():
            self.text.setFocus()
            self.text.setPlaceholderText("Please write the reason here – it is required")
            self.guide.refresh()
            return
        self.accept()

    def value(self):
        return self.text.toPlainText().strip()
