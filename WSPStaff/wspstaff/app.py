"""Main window and application controller."""
from __future__ import annotations

import os
import sys
import threading
import time
from collections import Counter
from datetime import date, datetime

from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMenu, QPushButton, QScrollArea, QSplashScreen, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

from . import backup, keyinput, logic, runtime, theme, updater
from .db import Database
from .dialogs import ChangePasswordDialog, FirstAdminDialog, LoginDialog, ask, choice, info
from .runtime import LOG
from .widgets import (SETTINGS, Backdrop, Toast, app_logo_pixmap, glyph_icon, icon_button, install_wheel_guard,
                      splash_pixmap)

PAGES = [  # key, label, icon, subtitle, section
    ("dashboard", "My work", "check", "What needs doing now – open it and finish it", "WORK"),
    ("staff", "Staff Register", "people", "Every project staff member – search, filter, open and extend", "STAFF"),
    ("extensions", "Contract Extensions", "contract", "Prepare, recommend, approve and issue contract extensions", "STAFF"),
    ("projects", "Projects & Cadre", "project", "Cost centres, project periods, Cabinet decisions and approved cadre", "STAFF"),
    ("library", "Approvals & Circulars", "library", "Cabinet decisions, circulars, and the searchable text of key circulars", "STAFF"),
    ("letters", "Letters", "mail", "Appointment, extension, service, release and gratuity letters – register and formats", "STAFF"),
    ("reports", "Reports", "report", "Excel schedules and Word letters for management and audit", "DATA"),
    ("settings", "Data & Settings", "settings", "Import, database, backups, rules, letters, users and audit log", "DATA"),
]
SIDEBAR_W, SIDEBAR_MIN = 240, 70
DB_FILE = "WSP Staff.db"


def default_db_path() -> str:
    return os.path.join(runtime.data_dir(), DB_FILE)


# what the automatic backups did in this run of the program (kept when the window is rebuilt)
BACKUP_STATE: dict = {"error": None, "copy_error": None, "copy_mono": None, "at": None}
COPY_FOLDER_KEY = "backup_copy_folder"
COPY_LAST_KEY = "backup_copy_last"


def copy_folder() -> str:
    return QSettings(*SETTINGS).value(COPY_FOLDER_KEY, "") or ""


class MainWindow(QMainWindow):
    def __init__(self, ctrl, db: Database, user: dict):
        super().__init__()
        self.ctrl, self.db, self.user = ctrl, db, user
        self.level = int(user.get("level") or 1)
        self.scope = set(user.get("scope_ids") or ()) if self.level < 5 else set()
        self.settings = QSettings(*SETTINGS)
        self.rebuilding = False
        self.setWindowTitle(f"{theme.APP_NAME} · {theme.ORG_SHORT}")
        self.setWindowIcon(QIcon(app_logo_pixmap(256)))
        # small enough for a 1366 × 768 laptop at 125 % display scaling (about 1090 × 580 usable)
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(980, scr.width()), min(560, scr.height() - 40))
        self.projects_all, self.projects, self.employees_all, self.employees = [], {}, [], []
        self.extensions, self.cabinet, self.cadre, self.circulars = [], [], [], []
        self.rules = dict(logic.DEFAULT_RULES)
        self.dirty = set()

        central = Backdrop()                    # soft coloured background under the glass panels
        self.setCentralWidget(central)
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._sidebar())
        content = QWidget()
        content.setObjectName("ContentArea")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self._header())
        self.stack = QStackedWidget()
        cl.addWidget(self.stack, 1)
        h.addWidget(content, 1)

        from .pages.extensions import ExtensionsPage
        from .pages.letters import LettersPage
        from .pages.library import LibraryPage
        from .pages.projects import ProjectsPage
        from .pages.reports import ReportsPage
        from .pages.settings import SettingsPage
        from .pages.staff import StaffPage
        from .pages.work import WorkPage
        classes = {"dashboard": WorkPage, "staff": StaffPage, "extensions": ExtensionsPage,
                   "projects": ProjectsPage, "library": LibraryPage, "letters": LettersPage, "reports": ReportsPage,
                   "settings": SettingsPage}
        self.pages = {}
        for key, *_ in PAGES:
            self.pages[key] = classes[key](self)
            self.stack.addWidget(self.pages[key])
        self.toast_w = Toast(self)

        QShortcut(QKeySequence("F5"), self, activated=self.reload)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._focus_search)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self._primary_action)
        for i, (key, *_r) in enumerate(PAGES):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda k=key: self.go(k))

        self._data_version = self.db.data_version()
        self.db_probe = runtime.PathProbe(lambda: self.db.path)
        self._last_tick = time.time()
        self._resume_tries = 0
        self.sync_timer = QTimer(self)
        self.sync_timer.timeout.connect(self._check_external)
        self.sync_timer.start(4000)
        # automatic backups (backup.py): at start-up, every few hours while open, and when closing
        self._bak_thread = None
        self._bak_result = []
        self._bak_quiet = True
        self._bak_poll = QTimer(self)
        self._bak_poll.setInterval(1000)
        self._bak_poll.timeout.connect(self._backup_poll)
        self.bak_timer = QTimer(self)
        self.bak_timer.timeout.connect(self.auto_backup)
        self.bak_timer.start(15 * 60 * 1000)

        from .notifications import Notifier, make_tray
        self.notify_panel = None
        self.tray = make_tray(self)
        self.notifier = Notifier(self)
        self.notifier.changed.connect(self._update_bell)
        self.reload()
        self.notifier.load(popup=False)
        self.go(self.settings.value("last_page", "dashboard"))
        if self.settings.value("sidebar_collapsed", False, type=bool):
            self.toggle_sidebar(animate=False)

    # ------------------------------------------------------------------ chrome
    def _sidebar(self):
        sb = QFrame()
        sb.setObjectName("Sidebar")
        sb.setFixedWidth(SIDEBAR_W)
        self.sidebar = sb
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(12, 10, 12, 8)
        lay.setSpacing(3)
        brand = QHBoxLayout()
        brand.setSpacing(8)
        self.brand_logo = logo = QLabel()
        logo.setPixmap(app_logo_pixmap(38))
        brand.addWidget(logo)
        bt = QVBoxLayout()
        bt.setSpacing(0)
        self.brand_t = QLabel(theme.APP_SHORT)
        self.brand_t.setObjectName("BrandTitle")
        self.brand_t.setToolTip(theme.APP_NAME)
        self.brand_s = QLabel(theme.APP_SHORT_SUB)
        self.brand_s.setObjectName("BrandSub")
        bt.addWidget(self.brand_t)
        bt.addWidget(self.brand_s)
        brand.addLayout(bt, 1)
        self.side_toggle = QToolButton()
        self.side_toggle.setObjectName("SideToggle")
        self.side_toggle.setIcon(glyph_icon("menu", "#9FB6CF", 32))
        self.side_toggle.setToolTip("Collapse / expand the menu")
        self.side_toggle.setCursor(Qt.PointingHandCursor)
        self.side_toggle.clicked.connect(lambda: self.toggle_sidebar())
        brand.addWidget(self.side_toggle, 0, Qt.AlignTop)
        lay.addLayout(brand)
        lay.addSpacing(4)
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        self.nav_btns, self.sec_lbls = {}, []
        # the menu and the small figures scroll if the screen is too short for them
        mid = QScrollArea()
        mid.setObjectName("SideScroll")
        mid.setWidgetResizable(True)
        mid.setFrameShape(QFrame.NoFrame)
        mid.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        mid_w = QWidget()
        mid_w.setObjectName("SideInner")
        outer_lay, lay = lay, QVBoxLayout(mid_w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        mid.setWidget(mid_w)
        outer_lay.addWidget(mid, 1)
        section = None
        for key, label, icon, _sub, sec in PAGES:
            if sec != section:
                section = sec
                s = QLabel(sec)
                s.setStyleSheet("color: #5F7A98; font-size: 7.5pt; font-weight: 700; letter-spacing: 1px; padding: 4px 0 1px 10px;")
                self.sec_lbls.append(s)
                lay.addWidget(s)
            b = QPushButton(f"  {label}".replace("&", "&&"))
            b.setObjectName("NavButton")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(glyph_icon(icon, "#9FB6CF", 32))
            b.setFixedHeight(33)
            b.setToolTip(label)
            b.clicked.connect(lambda _=False, k=key: self.go(k))
            b._label = label
            self.nav.addButton(b)
            self.nav_btns[key] = b
            lay.addWidget(b)
        lay.addStretch(1)
        lay.addWidget(self._side_stats())
        lay = outer_lay
        lay.addSpacing(6)
        self.user_chip = QPushButton()
        self.user_chip.setObjectName("UserChip")
        self.user_chip.setCursor(Qt.PointingHandCursor)
        self.user_chip.setStyleSheet("QPushButton#UserChip { text-align: left; border: none; color: #CFE3F5; "
                                     "background: rgba(255,255,255,0.06); border-radius: 8px; padding: 7px 9px; }"
                                     "QPushButton#UserChip:hover { background: rgba(255,255,255,0.12); }")
        self.user_chip.clicked.connect(self._user_menu)
        lay.addWidget(self.user_chip)
        self.db_lbl = QLabel()
        self.db_lbl.setObjectName("SidebarFooter")
        self.db_lbl.setWordWrap(True)
        lay.addWidget(self.db_lbl)
        return sb

    # small figures in the side bar: each opens the list behind it
    STATS = (("active", "Active staff", "#7DD3FC"),
             ("expired", "Contract expired", "#FCA5A5"),
             ("end30", "Ending in 30 days", "#FDBA74"),
             ("end90", "Ending in 90 days", "#FDE68A"),
             ("queue", "Waiting for you", "#C4B5FD"),
             ("letters", "Letters to issue", "#5EEAD4"))

    def _side_stats(self):
        box = QFrame()
        box.setObjectName("SideStats")
        v = QVBoxLayout(box)
        v.setContentsMargins(4, 6, 4, 2)
        v.setSpacing(0)
        t = QLabel("AT A GLANCE")
        t.setStyleSheet("color: #5F7A98; font-size: 7.5pt; font-weight: 700; letter-spacing: 1px; padding: 0 0 2px 6px;")
        v.addWidget(t)
        self.stat_rows = {}
        for key, label, col in self.STATS:
            b = QPushButton()
            b.setObjectName("SideStat")
            b.setCursor(Qt.PointingHandCursor)
            h = QHBoxLayout(b)
            h.setContentsMargins(6, 0, 6, 0)
            h.setSpacing(8)
            num = QLabel("–")
            num.setFixedWidth(34)
            num.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            num._col = col
            num.setStyleSheet(f"color: {col}; font-weight: 700; font-size: 9.5pt; background: transparent;")
            txt = QLabel(label)
            txt.setStyleSheet("color: #B8CBE0; font-size: 8.5pt; background: transparent;")
            for w in (num, txt):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
                h.addWidget(w)
            h.addStretch(1)
            b.setFixedHeight(21)
            b.clicked.connect(lambda _=False, k=key: self._open_stat(k))
            v.addWidget(b)
            self.stat_rows[key] = (b, num)
        self.side_stats = box
        return box

    def _stat_rules(self):
        act = lambda e: (e.get("status") or "Active") == "Active"
        days = lambda e: e.get("_days_left") if isinstance(e.get("_days_left"), (int, float)) else None
        return {
            "active": ("Active staff", act),
            "expired": ("Contract expired – still active", lambda e: act(e) and days(e) is not None and days(e) < 0),
            "end30": ("Contracts ending in 30 days", lambda e: act(e) and days(e) is not None and 0 <= days(e) <= 30),
            "end90": ("Contracts ending in 90 days", lambda e: act(e) and days(e) is not None and 0 <= days(e) <= 90),
            "age": ("Contract runs past the age limit", lambda e: act(e) and bool(e.get("_past_limit"))),
            "records": ("Records to complete", lambda e: act(e) and bool(e.get("_issues"))),
        }

    def _update_stats(self):
        if not hasattr(self, "stat_rows"):
            return
        rules = self._stat_rules()
        n = {k: sum(1 for e in self.employees if pred(e)) for k, (_t, pred) in rules.items()}
        n["queue"] = len(self.my_queue())
        from .pages.work import dismissed, letters_due
        gone = dismissed(self.db)
        n["letters"] = sum(1 for r in letters_due(self, date.today()) if r["_key"] not in gone)
        tips = {"queue": "Extension requests waiting for your action",
                "letters": "Letters and forms to issue (extensions, end of service, release, gratuity, appointment)"}
        for key, (b, num) in self.stat_rows.items():
            num.setText(f"{n.get(key, 0):,}")
            quiet = not n.get(key) and key != "active"
            num.setStyleSheet(f"color: {'#5F7A98' if quiet else num._col}; font-weight: 700; font-size: 9.5pt; "
                              "background: transparent;")
            b.setEnabled(not quiet)
            b.setToolTip((tips.get(key) or rules[key][0]) + " – click to open the list")

    def _open_stat(self, key):
        if key == "queue":
            self.drill_extensions("mine")
        elif key == "letters":
            self.go("dashboard")
            page = self.pages.get("dashboard")
            if page is not None and hasattr(page, "s_letters"):
                page.sa.ensureWidgetVisible(page.s_letters, 0, 0)
        elif key == "active":
            self.go("staff")
            self.pages["staff"].show_active()
        else:
            title, pred = self._stat_rules()[key]
            self.drill_staff(title, pred)

    def _header(self):
        w = QWidget()
        w.setObjectName("ContentArea")
        hl = QHBoxLayout(w)
        hl.setContentsMargins(24, 16, 24, 8)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.page_title = QLabel()
        self.page_title.setObjectName("PageTitle")
        self.page_sub = QLabel()
        self.page_sub.setObjectName("PageSubtitle")
        self.page_sub.setWordWrap(True)                # wraps rather than widening the window
        self.page_sub.setMinimumWidth(120)
        col.addWidget(self.page_title)
        col.addWidget(self.page_sub)
        hl.addLayout(col, 1)
        fb = QFrame()
        fb.setObjectName("FilterBar")
        fl = QHBoxLayout(fb)
        fl.setContentsMargins(8, 4, 6, 4)
        fl.setSpacing(6)
        lbl = QLabel()
        lbl.setPixmap(glyph_icon("filter", theme.MUTED, 32).pixmap(16, 16))
        lbl.setToolTip("Project / cost centre shown on every page")
        fl.addWidget(lbl)
        self.f_proj = QComboBox()
        self.f_proj.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.f_proj.setMinimumContentsLength(14)
        self.f_proj.setMinimumWidth(170)
        self.f_proj.setMaximumWidth(380)
        self.f_proj.view().setMinimumWidth(360)
        self.f_proj.setToolTip("Show one project / cost centre on every page")
        fl.addWidget(self.f_proj)
        clr = QToolButton()
        clr.setIcon(glyph_icon("close", theme.MUTED, 28))
        clr.setToolTip("Show all projects")
        clr.clicked.connect(lambda: self.f_proj.setCurrentIndex(0))
        fl.addWidget(clr)
        hl.addWidget(fb)
        self.f_proj.currentIndexChanged.connect(self.apply_filter)
        from .notifications import BellButton
        self.bell = BellButton()
        self.bell.clicked.connect(self.open_notifications)
        hl.addWidget(self.bell)
        self.theme_btn = QToolButton()
        self.theme_btn.setIcon(glyph_icon("moon" if theme.MODE == "light" else "sun", theme.LINK, 32))
        self.theme_btn.setToolTip("Switch to dark mode" if theme.MODE == "light" else "Switch to light mode")
        self.theme_btn.clicked.connect(lambda: self.set_theme("dark" if theme.MODE == "light" else "light"))
        hl.addWidget(self.theme_btn)
        r = QToolButton()
        r.setIcon(glyph_icon("refresh", theme.LINK, 32))
        r.setToolTip("Reload data (F5)")
        r.clicked.connect(self.reload)
        hl.addWidget(r)
        self.b_primary = icon_button("Add", "add", primary=True)
        self.b_primary.clicked.connect(self._primary_action)
        hl.addWidget(self.b_primary)
        return w

    def toggle_sidebar(self, animate=True):
        collapsed = self.sidebar.width() < SIDEBAR_W - 10
        target = SIDEBAR_W if collapsed else SIDEBAR_MIN
        for b in self.nav_btns.values():
            b.setText("" if not collapsed else f"  {b._label}".replace("&", "&&"))
        if collapsed:
            self._update_badges()
        for w in (self.brand_t, self.brand_s, self.brand_logo, self.side_stats, *self.sec_lbls):
            w.setVisible(collapsed)
        self.db_lbl.setVisible(collapsed and bool(self.scope))
        self.user_chip.setVisible(collapsed)
        self.settings.setValue("sidebar_collapsed", not collapsed)
        if not animate:
            self.sidebar.setFixedWidth(target)
            return
        grp = QParallelAnimationGroup(self)
        for prop in (b"minimumWidth", b"maximumWidth"):
            a = QPropertyAnimation(self.sidebar, prop, self)
            a.setDuration(220)
            a.setStartValue(self.sidebar.width())
            a.setEndValue(target)
            a.setEasingCurve(QEasingCurve.OutCubic)
            grp.addAnimation(a)
        grp.start()
        self._side_anim = grp

    def _user_menu(self):
        m = QMenu(self)
        m.addSection(f"{self.user.get('full_name') or self.user['username']} · Level {self.level}")
        m.addAction(glyph_icon("key", theme.LINK), "Change my password…", self.change_password)
        m.addAction(glyph_icon("moon" if theme.MODE == "light" else "sun", theme.LINK),
                    "Dark mode" if theme.MODE == "light" else "Light mode",
                    lambda: self.set_theme("dark" if theme.MODE == "light" else "light"))
        m.addSeparator()
        m.addAction(glyph_icon("signout", theme.DANGER), "Sign out", self.sign_out)
        m.exec(self.user_chip.mapToGlobal(self.user_chip.rect().topRight()))

    # ------------------------------------------------------------------ notifications
    def _update_bell(self):
        n = self.notifier.unread()
        self.bell.set_count(n)
        self.tray.setToolTip(theme.APP_NAME + (f" – {n} unread notification{'s' if n != 1 else ''}" if n else ""))
        if self.notify_panel is not None and self.notify_panel.isVisible():
            self.notify_panel.populate()

    def open_notifications(self):
        from .notifications import NotificationPanel
        if self.notify_panel is None:
            self.notify_panel = NotificationPanel(self, self.notifier)
        if self.notify_panel.isVisible():
            self.notify_panel.hide()
            return
        self.notify_panel.show_under(self.bell)

    def notify_popup(self, title, body, windows=True):
        """Windows notification when the program is in the background, a toast when it is in front."""
        from PySide6.QtWidgets import QSystemTrayIcon
        if windows and QSystemTrayIcon.isSystemTrayAvailable() and self.tray.isVisible() and not self.isActiveWindow():
            self.tray.showMessage(title, body, QIcon(app_logo_pixmap(64)), 12000)
        else:
            self.toast(f"{title} – see the bell", kind="info", ms=6000)

    def raise_window(self):
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------------ permissions
    def can(self, action) -> bool:
        return logic.can(self.level, action)

    def in_scope(self, project_id) -> bool:
        return not self.scope or project_id in self.scope

    def user_name(self):
        return self.user.get("username")

    # ------------------------------------------------------------------ data
    def reload(self, external=False):
        today = date.today()
        self.rules = self.db.rules()
        self.projects_all = self.db.list_projects()
        self.projects = {p["id"]: p for p in self.projects_all}
        emps = self.db.list_employees()
        dup_nic, dup_no = logic.duplicates([e for e in emps if (e.get("status") or "Active") == "Active"])
        docs = self.db.doc_counts("employee")
        exts = self.db.list_extensions()
        latest_ext = {}
        for x in sorted(exts, key=lambda x: x["id"]):
            latest_ext[x["employee_id"]] = x
        paid, see_pay = self.db.contract_salaries(today), self.can("view_personal")
        enriched = []
        for e in emps:
            r = logic.enrich(e, today, self.rules, self.projects, dup_nic, dup_no)
            r["_docs"] = docs.get(e["id"], 0)
            x = latest_ext.get(e["id"])
            r["_ext"] = x["status"] if x else ""
            r["_ext_id"] = x["id"] if x else None
            r["_muted"] = r["_state"] == "Not active"
            pay = paid.get(e["id"])
            if pay and pay > (e.get("current_salary") or e.get("salary") or 0) + 0.005 and not r["_muted"]:
                # letters and the gratuity form use the present salary of the record
                r["_issues"] = [*(r.get("_issues") or []), "Present salary is not updated"
                                + (f" (extended contract: Rs. {logic.fmt_money(pay)})" if see_pay else "")]
            enriched.append(r)
        self.employees_all = [e for e in enriched if self.in_scope(e.get("project_id"))]
        self.emp_by_id = {e["id"]: e for e in enriched}
        self.cabinet = [c for c in self.db.list_cabinet() if not c.get("project_id") or self.in_scope(c["project_id"])]
        cab_docs = self.db.doc_counts("cabinet")
        for c in self.cabinet:
            p = self.projects.get(c.get("project_id")) or {}
            c["_project"] = p.get("name") or "All projects / general"
            c["_docs"] = cab_docs.get(c["id"], 0)
            c["_search"] = " ".join(str(c.get(k) or "") for k in ("ref_no", "subject", "notes", "approved_cost")).lower() \
                + " " + c["_project"].lower()
        filled = Counter((e.get("project_id"), (e.get("designation") or "").lower()) for e in enriched
                         if e.get("status") == "Active")
        self.cadre = self.db.list_cadre()
        for c in self.cadre:
            c["_filled"] = filled.get((c.get("project_id"), (c.get("designation") or "").lower()), 0)
            c["_vacant"] = (c.get("approved") or 0) - c["_filled"]
        circ_docs = self.db.doc_counts("circular")
        self.circulars = self.db.list_circulars()
        from .db import scope_ids
        for c in self.circulars:
            ids = scope_ids(c.get("project_ids"))
            c["_ids"] = ids
            c["_applies"] = "All project staff" if not ids else ", ".join(
                (self.projects.get(i) or {}).get("short_name") or (self.projects.get(i) or {}).get("name") or str(i)
                for i in sorted(ids))
            c["_docs"] = circ_docs.get(c["id"], 0)
            c["_search"] = " ".join(str(c.get(k) or "") for k in ("number", "subject", "issued_by", "category",
                                                                    "summary", "status")).lower()
        users = {u["username"].lower(): u for u in self.db.list_users()}
        self.extensions = []
        for x in exts:
            e = self.emp_by_id.get(x["employee_id"])
            if not e or not self.in_scope(e.get("project_id")):
                continue
            x = dict(x)
            x["_emp_no"], x["_name"], x["_designation"] = e.get("emp_no"), e.get("name"), e.get("designation")
            x["_project"], x["project_id"] = e.get("_project_short"), e.get("project_id")
            x["_actions"] = logic.allowed_actions(x, self.level, self.user_name(), self.rules)
            x["_mine"] = any(a in x["_actions"] and not logic.sod_conflict(x, a, self.user_name(), self.rules)
                             for a in ("recommend", "approve", "letter")) or \
                (x["status"] in ("Draft", "Returned") and "submit" in x["_actions"]
                 and (x.get("created_by") or "").lower() == self.user_name().lower())
            x["_waiting"] = {"Draft": "Data entry (submit)", "Returned": "Data entry (correct & resubmit)",
                             "Submitted": "Recommending officer", "Recommended": "Approving officer",
                             "Approved": "Data entry (issue letter)"}.get(x["status"], "")
            last = x.get("updated_at") or x.get("created_at")
            x["_age_days"] = (today - logic.to_date(last)).days if last else None
            x["_end"] = x.get("approved_end") or x.get("end_date")
            x["_created_name"] = (users.get((x.get("created_by") or "").lower()) or {}).get("full_name") or x.get("created_by")
            x["_search"] = " ".join(str(v) for v in (x.get("ref_no"), x.get("batch_ref"), x["_emp_no"], x["_name"],
                                                     x["_designation"], x["_project"], x["status"]) if v).lower()
            self.extensions.append(x)
        self._fill_filters()
        self._filter()
        self.dirty = set(self.pages)
        self._refresh_current()
        self._update_status()
        self._data_version = self.db.data_version()
        if hasattr(self, "notifier"):
            self.notifier.load()

    def reload_later(self):
        QTimer.singleShot(0, self.reload)

    def visible_projects(self):
        return [p for p in self.projects_all if self.in_scope(p["id"])]

    def _fill_filters(self):
        cur = self.f_proj.currentData()
        self.f_proj.blockSignals(True)
        self.f_proj.clear()
        self.f_proj.addItem("All projects" if not self.scope else "All my projects", None)
        counts = Counter(e.get("project_id") for e in self.employees_all if e.get("status") == "Active")
        for p in self.visible_projects():
            self.f_proj.addItem(f"{p['name']}  ({counts.get(p['id'], 0)})", p["id"])
        i = self.f_proj.findData(cur)
        self.f_proj.setCurrentIndex(max(i, 0))
        self.f_proj.blockSignals(False)

    def global_project(self):
        return self.f_proj.currentData()

    def _filter(self):
        p = self.global_project()
        self.employees = [e for e in self.employees_all if not p or e.get("project_id") == p]
        self.ext_view = [x for x in self.extensions if not p or x.get("project_id") == p]

    def apply_filter(self):
        self._filter()
        self.dirty = set(self.pages)
        self._refresh_current()
        self._update_status()                  # the figures in the side bar count what the lists show
        if self.global_project():
            self.toast(f"Showing {self.f_proj.currentText()}", kind="info", ms=1800)

    def _refresh_current(self):
        key = PAGES[self.stack.currentIndex()][0]
        self._refresh_page(key)

    def _refresh_page(self, key):
        if key in self.dirty:
            self.pages[key].refresh()
            self.dirty.discard(key)

    def my_queue(self):
        return [x for x in self.ext_view if x["_mine"]]

    def _update_badges(self):
        n = len(self.my_queue())
        b = self.nav_btns["extensions"]
        b._label = "Contract Extensions" + (f"  ({n})" if n else "")
        if self.sidebar.width() >= SIDEBAR_W - 10:
            b.setText(f"  {b._label}")
        b.setToolTip(f"{n} request(s) waiting for your action" if n else "Contract Extensions")

    def _update_status(self):
        u = self.user
        self.user_chip.setText(f"{u.get('full_name') or u['username']} · Level {self.level}")
        self.user_chip.setToolTip(f"Level {self.level} – {logic.ROLES.get(self.level)}\n"
                                  f"Change password, theme or sign out\nVersion {theme.VERSION}")
        self.db_lbl.setText("● Limited view: your projects only" if self.scope else "")
        self.db_lbl.setToolTip(self.db.path)
        self.db_lbl.setVisible(bool(self.scope) and self.sidebar.width() >= SIDEBAR_W - 10)
        self._update_badges()
        self._update_stats()
        self._update_primary()

    def _update_primary(self):
        key = PAGES[self.stack.currentIndex()][0] if self.stack.count() else "dashboard"
        spec = {"staff": ("New appointment", "addperson", "edit_staff"),
                "letters": ("New letter", "mail", "ext_letter"),
                "extensions": ("New extensions", "add", "ext_create"),
                "projects": ("Add project", "add", "edit_projects"),
                "library": ("Add", "add", "edit_library"),
                "dashboard": ("Extend contracts", "contract", "ext_create")}.get(key)
        if key == "library" and "library" in getattr(self, "pages", {}):
            tab = self.pages["library"].tabs.currentIndex()
            spec = (("Add Cabinet decision", "Add circular")[tab], "add", "edit_library") if tab < 2 else None
        if spec and self.can(spec[2]):
            self.b_primary.setText(spec[0])
            self.b_primary.setIcon(glyph_icon(spec[1], "white", 32))
            self.b_primary.setToolTip(f"{spec[0]} (Ctrl+N)")
            self.b_primary.show()
        else:
            self.b_primary.hide()

    def _primary_action(self):
        key = PAGES[self.stack.currentIndex()][0]
        if not self.b_primary.isVisible():
            return
        if key == "staff":
            self.open_employee(None)
        elif key == "extensions":
            self.pages["extensions"].new_request()
        elif key == "projects":
            self.open_project(None)
        elif key == "library":
            self.pages["library"].add_current()
        elif key == "letters":
            self.open_letter()
        elif key == "dashboard":
            self.bulk_extend([])

    def _check_external(self):
        now = time.time()
        gap, self._last_tick = now - self._last_tick, now
        if gap > 30:                      # Windows slept / hibernated
            LOG.info("Resumed after %.0f s asleep", gap)
            self._resume_tries = 0
            QTimer.singleShot(2500, self._reconnect_db)
            return
        if not self.db_probe.poll():
            return
        dv = self.db.data_version()
        if dv != self._data_version and dv != -1 and not QApplication.activeModalWidget():
            external = self._data_version is not None
            self._data_version = dv
            self.reload(external=True)
            if external:
                self.toast("Updated with changes made on another PC", kind="sync")

    def _reconnect_db(self):
        if self.rebuilding or not self.isVisible():
            return
        self._resume_tries += 1
        if runtime.reachable(self.db.path, 2.0) and self.db.reconnect():
            LOG.info("Database reconnected after resume")
            self._data_version = None
            return
        if self._resume_tries < 12:
            QTimer.singleShot(5000, self._reconnect_db)

    # ------------------------------------------------------------------ navigation
    def go(self, key):
        keys = [p[0] for p in PAGES]
        if key not in keys:
            key = "dashboard"
        i = keys.index(key)
        self.stack.setCurrentIndex(i)
        self.nav_btns[key].setChecked(True)
        for k, b in self.nav_btns.items():
            b.setIcon(glyph_icon(PAGES[keys.index(k)][2], "white" if k == key else "#9FB6CF", 32))
        self.page_title.setText(PAGES[i][1])
        self.page_sub.setText(PAGES[i][3])
        self.settings.setValue("last_page", key)
        self._refresh_page(key)
        self._update_primary()

    def drill_staff(self, title, predicate):
        self.go("staff")
        self.pages["staff"].set_drill(title, predicate)

    def drill_extensions(self, view):
        self.go("extensions")
        self.pages["extensions"].show_view(view)

    def _focus_search(self):
        page = self.pages[PAGES[self.stack.currentIndex()][0]]
        s = page.current_search() if hasattr(page, "current_search") else getattr(page, "search", None)
        if s is None:
            self.go("staff")
            s = self.pages["staff"].search
        s.setFocus()
        s.selectAll()

    # ------------------------------------------------------------------ actions
    def open_employee(self, emp_id, tab=None, nav_ids=None):
        if emp_id is None and not self.can("edit_staff"):
            return
        from .employee_dialog import EmployeeDialog
        EmployeeDialog(self, emp_id, tab=tab, nav_ids=nav_ids).exec()

    def open_extension(self, ext_id=None, employee_id=None):
        from .extension_dialog import ExtensionDialog
        if ext_id is None:
            if not self.can("ext_create"):
                return
            open_x = self.db.open_extension_for(employee_id)
            if open_x:
                info(self, "Request in progress",
                     f"{(self.emp_by_id.get(employee_id) or {}).get('name')} already has request "
                     f"<b>{open_x['ref_no']}</b> ({open_x['status']}). It will be opened instead.")
                ext_id = open_x["id"]
        ExtensionDialog(self, ext_id, employee_id).exec()

    def open_letter(self, employee_id=None, letter_type=None, extension_id=None):
        """Letter window. Returns the issued letter (dict) or None."""
        if not self.can("ext_letter"):
            info(self, "Not allowed", "Your authority level cannot issue letters.", kind="warning")
            return None
        from .letter_dialog import LetterDialog
        d = LetterDialog(self, employee_id=employee_id, letter_type=letter_type, extension_id=extension_id)
        d.exec()
        if d.issued:
            self.reload()
        return d.issued

    def bulk_extend(self, employee_ids):
        if not self.can("ext_create"):
            info(self, "Not allowed", "Your authority level cannot prepare extensions.", kind="warning")
            return
        from .extension_dialog import BulkExtensionDialog
        BulkExtensionDialog(self, employee_ids).exec()

    def open_project(self, pid, tab=None):
        if pid is None and not self.can("edit_projects"):
            return
        from .project_dialog import ProjectDialog
        ProjectDialog(self, pid, tab=tab).exec()

    def import_excel(self, path=None):
        if not self.can("import"):
            return
        from .import_dialog import ImportDialog
        ImportDialog(self, path).exec()

    def change_password(self, forced=False):
        return ChangePasswordDialog(self.db, self.user, self, forced=forced).exec()

    def check_updates(self, quiet=True):
        u = updater.find_update(self.db.get_meta("update_folder"))
        if not u:
            if not quiet:
                info(self, "Up to date", f"You have the latest version ({theme.VERSION}).", kind="success")
            return
        v, path = u
        if ask(self, "Update available", f"{theme.APP_NAME} <b>{v}</b> is available (you have {theme.VERSION}).<br>"
               "Install it now? The program will close and start again after the update.", yes="Install update"):
            if not self.leave_ok():
                return
            updater.launch_installer(path)
            self.close()

    def set_theme(self, mode):
        if mode == theme.MODE:
            return
        if not self.leave_ok("Go on without saving"):
            return
        self.settings.setValue("theme", mode)
        self.ctrl.rebuild(mode)

    def sign_out(self):
        if not self.leave_ok("Sign out without saving"):
            return
        self.ctrl.sign_out()

    def unsaved(self) -> list[str]:
        """Places in the main window (not in a dialog) with typed changes not saved yet."""
        out = []
        for p in self.pages.values():
            f = getattr(p, "unsaved", None)
            if callable(f):
                try:
                    out += f()
                except Exception:
                    LOG.exception("Checking for unsaved changes failed")
        return out

    def leave_ok(self, yes="Close without saving") -> bool:
        """Ask before typed changes on a page would be lost. True when it is fine to go on."""
        names = self.unsaved()
        if not names or getattr(self, "_discard_ok", False):
            return True
        if self.isMinimized() or not self.isVisible():
            self.showNormal()
        if "settings" in self.pages:
            self.go("settings")
        self._discard_ok = ask(
            self, "Changes not saved",
            "These changes in <b>Data &amp; Settings</b> are not saved yet:<br>&nbsp;• "
            + "<br>&nbsp;• ".join(names)
            + "<br><br>Press <b>Keep editing</b> and then the <b>Save</b> button in that card to keep them.",
            yes=yes, no="Keep editing", danger=True)
        return self._discard_ok

    def open_database(self, path):
        try:
            new = Database(path)
        except Exception as e:  # noqa: BLE001
            info(self, "Database", "Could not open the database.", kind="error", details=str(e))
            return
        if not self.leave_ok("Go on without saving"):
            new.close()
            return
        if not new.users_exist():
            if not ask(self, "New database", f"<b>{os.path.basename(path)}</b> has no users yet. You will create its "
                       "System Administrator account now.", yes="Continue"):
                new.close()
                return
        self.settings.setValue("db_path", path)
        self.ctrl.switch_database(new)

    def toast(self, text, open_path=None, kind="ok", ms=3600):
        self.toast_w.show_msg(text + ("   (opening…)" if open_path else ""), ms=ms, kind=kind)
        if open_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(open_path))

    def startup_checks(self):
        QTimer.singleShot(8000, self.auto_backup)
        if not self.db.counts()["employees"] and self.can("import"):
            QTimer.singleShot(300, self._welcome)
            return
        self.notifier.check_conditions()
        q = self.my_queue()
        n = self.notifier.unread()
        if q or n:
            self.toast(" · ".join(x for x in (f"{len(q)} request(s) wait for your action" if q else "",
                                             f"{n} unread notification(s)" if n else "") if x), kind="info", ms=6000)
        QTimer.singleShot(1500, lambda: self.check_updates(quiet=True))

    def _welcome(self):
        r = choice(self, f"Welcome to {theme.APP_NAME}",
                   "The database has no staff yet. Import the staff list Excel file (for example "
                   "<b>EmployeeDetails.xlsx</b>) now?<br><br>"
                   f"<span style='color:{theme.MUTED}'>You can also add staff one by one.</span>",
                   [("cancel", "Later", "default"), ("import", "Import Excel…", "primary")])
        if r == "import":
            self.import_excel()

    # ------------------------------------------------------------------ events
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast_w.isVisible():
            self.toast_w.reposition()

    def showEvent(self, e):
        super().showEvent(e)
        self._discard_ok = False          # shown again (e.g. switching database was cancelled): ask again next time
        runtime.style_window_frame(self, theme.MODE == "dark", theme.SIDEBAR)

    def closeEvent(self, e):
        final = not self.rebuilding
        if final and not self.leave_ok():
            e.ignore()
            return
        if final:
            LOG.info("Closing")
            runtime.exit_guard(15)
        try:
            for p in self.pages.values():
                for dt in p.findChildren(QWidget):
                    if hasattr(dt, "save_state") and hasattr(dt, "table_id"):
                        dt.save_state()
        except Exception:
            LOG.exception("Saving table layout failed")
        self.sync_timer.stop()
        self.bak_timer.stop()
        self.notifier.timer.stop()
        try:
            self.tray.hide()
        except Exception:
            pass
        if final:
            try:
                self.db.audit("Signed out", "user", self.user.get("id"), "")
            except Exception:
                pass
            self._backup_on_close(8)
            self.db.close()
        e.accept()
        if final:
            QTimer.singleShot(0, QApplication.quit)

    # ------------------------------------------------------------------ backups
    def auto_backup(self, force=False, copy=False, quiet=True) -> bool:
        """Starts a backup round on a worker thread: a new checked backup when the newest is older than a few hours
        (or `force`), and the second copy when one is set on this PC. False when a round is already running."""
        if self._bak_thread is not None and self._bak_thread.is_alive():
            if not quiet:
                self.toast("A backup is being made – one moment", kind="info")
            return False
        path, folder = self.db.path, copy_folder()
        last = BACKUP_STATE.get("copy_mono")
        copy_due = bool(folder) and (copy or force or last is None
                                     or time.monotonic() - last >= backup.EVERY_HOURS * 3600)
        self._bak_result, self._bak_quiet = [], quiet

        def work(out=self._bak_result):
            if not runtime.reachable(path, 3.0):
                out.append({"made": None, "copied": None, "copy_error": None, "at": None,
                            "error": "The database folder cannot be reached (network or shared folder)."})
                return
            out.append(backup.run(path, folder if copy_due else None, force=force))
        self._bak_thread = threading.Thread(target=work, daemon=True, name="backup")
        self._bak_thread.start()
        self._bak_poll.start()
        if not quiet:
            self.toast("Making a backup…", kind="sync")
        return True

    def _backup_poll(self):
        if self._bak_thread is not None and self._bak_thread.is_alive():
            return
        self._bak_poll.stop()
        if self._bak_result:
            self._backup_done(self._bak_result[0], self._bak_quiet)

    def _backup_done(self, res, quiet=True):
        # a warning is shown once (or when the officer asked), not again at every automatic try
        new_error = res.get("error") and res.get("error") != BACKUP_STATE.get("error")
        new_copy_error = res.get("copy_error") and res.get("copy_error") != BACKUP_STATE.get("copy_error")
        BACKUP_STATE["at"] = res.get("at")
        BACKUP_STATE["error"] = res.get("error")
        if res.get("made"):
            LOG.info("Backup made and checked: %s", res["made"])
            if not quiet:
                try:
                    self.db.audit("Backup made", "database", None, res["made"])
                except Exception:
                    LOG.exception("Audit of the backup failed")
        if res.get("copied") is not None:
            BACKUP_STATE["copy_mono"] = time.monotonic()
            BACKUP_STATE["copy_error"] = None
            self.settings.setValue(COPY_LAST_KEY, datetime.now().isoformat(timespec="seconds"))
            LOG.info("Second copy updated: %s", res["copied"])
        elif res.get("copy_error"):
            BACKUP_STATE["copy_error"] = res["copy_error"]
            # e.g. the USB drive is not connected: try again in an hour rather than at every check
            BACKUP_STATE["copy_mono"] = time.monotonic() - (backup.EVERY_HOURS - 1) * 3600
            LOG.warning("Second copy failed: %s", res["copy_error"])
        if res.get("error"):
            LOG.warning("Automatic backup failed: %s", res["error"])
            if new_error or not quiet:
                self.toast("The backup could not be made – see Data & Settings → Backups", kind="warn", ms=9000)
        elif res.get("copy_error"):
            if new_copy_error or not quiet:
                self.toast("The second copy could not be made – see Data & Settings → Backups", kind="warn",
                           ms=9000)
        elif not quiet:
            msg = "Backup made and checked" if res.get("made") else "The newest backup is recent – no new one needed"
            if res.get("copied") is not None:
                msg += f" · second copy updated ({res['copied']['files']} new or changed file(s))"
            self.toast(msg, kind="ok", ms=6000)
        page = self.pages.get("settings")
        if page is not None and hasattr(page, "show_backups"):
            page.show_backups()

    def _backup_on_close(self, seconds):
        """Today's backup with everything done today (and into the second copy, without the documents, which are
        copied while the program is open). Waits at most `seconds`."""
        t0 = time.monotonic()
        if self._bak_thread is not None and self._bak_thread.is_alive():
            self._bak_thread.join(seconds)
            if self._bak_thread.is_alive():
                LOG.warning("A backup was still running when the program closed")
                return
        path, folder = self.db.path, copy_folder()
        if not runtime.reachable(path, 2.0):
            LOG.warning("Database folder not reachable – backup on closing skipped")
            return
        out = []
        t = threading.Thread(target=lambda: out.append(backup.run(path, folder or None, force=True, files=False)),
                             daemon=True)
        t.start()
        t.join(max(1.0, seconds - (time.monotonic() - t0)))
        if t.is_alive():
            LOG.warning("The backup on closing did not finish within %ss – skipped", seconds)
        elif out and (out[0].get("error") or out[0].get("copy_error")):
            LOG.warning("Backup on closing: %s %s", out[0].get("error") or "", out[0].get("copy_error") or "")


class Controller:
    def __init__(self, app):
        self.app = app
        self.win = None
        self.db = None
        self.user = None

    def apply_theme(self, mode):
        theme.apply(mode)
        self.app.setStyleSheet(theme.QSS)
        theme.apply_palette(self.app)

    def start(self):
        s = QSettings(*SETTINGS)
        self.apply_theme(s.value("theme", "light"))
        splash = QSplashScreen(splash_pixmap())
        splash.show()
        splash.showMessage("  Opening database…", Qt.AlignBottom | Qt.AlignLeft, Qt.white)
        self.app.processEvents()
        self.db = self.open_db(os.environ.get("WSPSTAFF_DB") or s.value("db_path", "") or default_db_path(), splash)
        splash.close()
        if self.db is None or not self.sign_in():
            return False
        self.win = MainWindow(self, self.db, self.user)
        geo = s.value("geometry")
        if geo is not None:
            self.win.restoreGeometry(geo)
        else:
            self.win.resize(1480, 920)
        self.win.show()
        QTimer.singleShot(800, self.win.startup_checks)
        self.app.aboutToQuit.connect(lambda: QSettings(*SETTINGS).setValue("geometry", self.win.saveGeometry())
                                     if self.win else None)
        return True

    @staticmethod
    def open_db(path, splash=None) -> Database | None:
        """Opens the database, asking what to do while it cannot be opened. It never goes on with other data by
        itself: what is entered in the database of this PC would not be in the shared one. None = exit."""
        own = default_db_path()
        while True:
            shared = os.path.abspath(path) != os.path.abspath(own)
            try:
                if shared and not runtime.reachable(os.path.dirname(path) or path, 4.0):
                    raise OSError("the folder cannot be reached")
                return Database(path)
            except Exception as e:  # noqa: BLE001
                LOG.exception("Opening %s failed", path)
                why = str(e)
            if splash is not None:
                splash.close()
            text = f"The database<br><code>{path}</code><br>could not be opened: {why}.<br><br>"
            options = [("cancel", "Exit", "default")]
            if shared:
                text += ("Check the network or the shared folder (can you open it in Windows Explorer?), then press "
                         "<b>Try again</b>.<br><br>You can also open the separate database on this PC. What is entered "
                         "there is <b>not</b> added to the shared one.")
                options.append(("own", "Use this PC's database", "default"))
            else:
                text += (f"The automatic backups are in<br><code>{backup.backups_dir(path)}</code><br>Ask the System "
                         "Administrator to put back the newest one.")
            r = choice(None, "The database could not be opened", text, options + [("retry", "Try again", "primary")],
                       kind="warning")
            if r is None:
                return None
            if r == "own":
                path = own

    def sign_in(self) -> bool:
        if not self.db.users_exist():
            d = FirstAdminDialog(self.db)
        else:
            d = LoginDialog(self.db)
        if not d.exec() or not d.user:
            return False
        self.user = d.user
        if self.user.get("must_change"):
            if not ChangePasswordDialog(self.db, self.user, None, forced=True).exec():
                return False
            self.user["must_change"] = 0
        return True

    def rebuild(self, mode=None):
        old = self.win
        geo = old.saveGeometry()
        page = old.settings.value("last_page", "dashboard")
        proj = old.f_proj.currentData()
        if mode:
            self.apply_theme(mode)
        old.rebuilding = True
        self.win = MainWindow(self, self.db, self.user)
        self.win.restoreGeometry(geo)
        i = self.win.f_proj.findData(proj)
        if i > 0:
            self.win.f_proj.setCurrentIndex(i)
        self.win.go(page)
        self.win.show()
        old.close()
        old.deleteLater()

    def sign_out(self):
        try:
            self.db.audit("Signed out", "user", self.user.get("id"), "")
        except Exception:
            pass
        self.win.hide()
        self.user = None
        self.db.set_session("system", 1)
        if not self.sign_in():
            self.win.close()
            return
        self.rebuild()

    def switch_database(self, new_db):
        old_db = self.db
        self.win.hide()
        self.db = new_db
        self.user = None
        if not self.sign_in():
            new_db.close()
            self.db = old_db
            QSettings(*SETTINGS).setValue("db_path", old_db.path)
            self.win.show()
            return
        old_db.close()
        self.rebuild()
        self.win.toast(f"Using database {os.path.basename(new_db.path)}")
        QTimer.singleShot(800, self.win.startup_checks)      # its alerts, backup and first import, as at the start


def _register_app_id():
    """Friendly name + icon for Windows notifications of this AppUserModelID."""
    try:
        import winreg
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        ico = os.path.join(base, "assets", "WSPStaff.ico")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{theme.APP_ID}") as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, theme.APP_NAME)
            if os.path.exists(ico):
                winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, ico)
    except Exception:
        pass


def run():
    runtime.setup_logging(theme.VERSION)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(theme.APP_ID)
        except Exception:
            pass
        _register_app_id()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("WSPStaff")
    app.setOrganizationName("NWSDB")
    app.setStyle("Fusion")
    ui_font = QFont()
    ui_font.setFamilies(theme.UI_FONTS)
    ui_font.setPointSize(10)
    app.setFont(ui_font)
    app.setWindowIcon(QIcon(app_logo_pixmap(256)))
    app.setQuitOnLastWindowClosed(True)
    theme.detect_icon_font()
    install_wheel_guard(app)
    keyinput.install(app)                   # typed Sinhala comes out as in Word (see keyinput.py)
    ctrl = Controller(app)
    if not ctrl.start():
        return 0
    hang = runtime.HangWatch(45)
    beat = QTimer(app)
    beat.timeout.connect(hang.tick)
    beat.start(2000)
    hang.start()
    code = app.exec()
    LOG.info("Exited normally")
    runtime.exit_guard(10)
    return code
