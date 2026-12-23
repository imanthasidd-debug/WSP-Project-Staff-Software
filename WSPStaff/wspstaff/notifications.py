"""Notification centre.

Two sources:
* events written by the database layer when something happens (request submitted → recommending
  officers; recommended → approving officers; approved / returned / rejected → the officer who prepared
  it; new appointment; new Cabinet decision or circular; Excel import);
* conditions found by `check_conditions` (run at start-up and every 30 minutes on every PC):
  contracts ending within 30 and 7 days, expired contracts, the age limit within 90 days, projects
  closing within 90 days, requests waiting more than 7 days at one stage.

Each condition is alerted once (the key is remembered in the shared database, so two PCs never
raise the same alert twice). When many staff meet a condition at once they are grouped into one
notification. Who sees a notification depends on the authority level and project scope; read marks
are kept per user. New notifications also pop up as Windows notifications when the program is in the
background."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

from PySide6.QtCore import QObject, QPoint, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QSystemTrayIcon, QToolButton, QVBoxLayout, QWidget)

from . import logic, theme
from .runtime import LOG
from .widgets import SETTINGS, app_logo_pixmap, glyph_icon

STYLE = {  # kind -> (icon, colour)
    "queue": ("bell", theme.PURPLE), "approved": ("approve", theme.SUCCESS), "returned": ("return", theme.WARNING),
    "contract": ("clock", theme.ORANGE), "expired": ("warning", theme.DANGER), "age": ("person", theme.INDIGO),
    "project": ("project", theme.PINK), "stale": ("clock", theme.WARNING), "staff": ("addperson", theme.TEAL),
    "library": ("certificate", theme.INFO), "letter": ("mail", theme.TEAL),
}
GROUP_OVER = 3          # more new staff than this for one condition → one grouped notification


def check_conditions(db, employees, projects: dict, extensions, rules, today: date | None = None) -> int:
    """Raises condition alerts that were not raised before. `employees` are enriched rows (all, not
    scope-filtered). Returns the number of notifications added."""
    with db.change():                  # an alert is remembered as raised only together with its notification
        return _raise_alerts(db, employees, projects, extensions, rules, today)


def _raise_alerts(db, employees, projects, extensions, rules, today) -> int:
    today = today or date.today()
    found = defaultdict(list)          # (kind, title-template, min_level, project) -> [(key, emp)]
    open_ext = {x["employee_id"] for x in extensions if x["status"] in logic.EXT_OPEN}
    for e in employees:
        if e.get("status") != "Active":
            continue
        end = logic.to_date(e.get("contract_end"))
        pid = e.get("project_id")
        if end:
            left = (end - today).days
            if left < 0:
                found[("expired", pid)].append((f"expired:{e['id']}:{end}", e))
            elif left <= 7:
                found[("due7", pid)].append((f"due7:{e['id']}:{end}", e))
            elif left <= int(rules.get("urgent_days", 30)):
                found[("due30", pid)].append((f"due30:{e['id']}:{end}", e))
        lim = e.get("_limit")
        if lim and 0 <= (lim - today).days <= 90:
            found[("age", pid)].append((f"age:{e['id']}:{lim}", e))
    added = 0
    for (cond, pid), items in found.items():
        new = db.new_alert_keys([k for k, _e in items])
        fresh = [e for k, e in items if k in new]
        if not fresh:
            continue
        pname = (projects.get(pid) or {}).get("short_name") or (projects.get(pid) or {}).get("name") or ""
        kind = {"expired": "expired", "due7": "contract", "due30": "contract", "age": "age"}[cond]
        if len(fresh) > GROUP_OVER:
            what = {"expired": "contracts have expired", "due7": "contracts end within 7 days",
                    "due30": "contracts end within 30 days", "age": "staff reach the age limit within 90 days"}[cond]
            names = ", ".join(e.get("name") or "" for e in fresh[:6]) + (" …" if len(fresh) > 6 else "")
            db.notify(kind, f"{len(fresh)} {what}" + (f" – {pname}" if pname else ""), names, min_level=2,
                      project_id=pid, link_type="staff_ids", link_ids=[e["id"] for e in fresh], commit=False)
            added += 1
            continue
        for e in fresh:
            end = logic.fmt_date(e.get("contract_end"))
            ext = " · extension request in progress" if e["id"] in open_ext else " · no extension request yet"
            title, body = {
                "expired": (f"Contract expired: {e.get('name')}", f"Ended {end}{ext}"),
                "due7": (f"Contract ends within 7 days: {e.get('name')}", f"Ends {end}{ext}"),
                "due30": (f"Contract ends within 30 days: {e.get('name')}", f"Ends {end}{ext}"),
                "age": (f"Age limit soon: {e.get('name')}",
                        f"Reaches {rules.get('age_limit', 60)} on {logic.fmt_date(e['_limit'])}; contract until {end}"),
            }[cond]
            db.notify(kind, title, f"{e.get('designation') or ''} · {pname} · {body}", min_level=2, project_id=pid,
                      link_type="employee", link_id=e["id"], commit=False)
            added += 1
    # projects closing within 90 days
    staff_by_p = defaultdict(int)
    for e in employees:
        if e.get("status") == "Active":
            staff_by_p[e.get("project_id")] += 1
    keys = {}
    for p in projects.values():
        d = logic.to_date(p.get("closing_date"))
        if d and 0 <= (d - today).days <= 90 and staff_by_p.get(p["id"]):
            keys[f"projclose:{p['id']}:{d}"] = p
    for k in db.new_alert_keys(list(keys)):
        p = keys[k]
        db.notify("project", f"Project closes {logic.fmt_date(p['closing_date'])}: {p.get('short_name') or p['name']}",
                  f"{staff_by_p[p['id']]} active staff. A Cabinet decision extending the project is needed before "
                  "contracts can be extended beyond this date.", min_level=2, project_id=p["id"], link_type="project",
                  link_id=p["id"], commit=False)
        added += 1
    # requests waiting at one stage for more than 7 days
    keys = {}
    emp_by = {e["id"]: e for e in employees}
    for x in extensions:
        if x["status"] in ("Submitted", "Recommended") and x.get("updated_at"):
            waited = (today - logic.to_date(x["updated_at"])).days
            if waited > 7:
                keys[f"stale:{x['id']}:{x['status']}:{x['updated_at'][:10]}"] = (x, waited)
    for k in db.new_alert_keys(list(keys)):
        x, waited = keys[k]
        e = emp_by.get(x["employee_id"]) or {}
        db.notify("stale", f"Waiting {waited} days: {e.get('name')}",
                  f"{x['ref_no']} is '{x['status']}' and waits for the "
                  f"{'Recommending' if x['status'] == 'Submitted' else 'Approving'} officer.",
                  min_level=3 if x["status"] == "Submitted" else 4, project_id=e.get("project_id"),
                  link_type="extension", link_id=x["id"], commit=False)
        added += 1
    return added


def _ago(ts: str) -> str:
    try:
        t = datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return ""
    s = (datetime.now() - t).total_seconds()
    if s < 60:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)} min ago"
    if t.date() == date.today():
        return t.strftime("%H:%M")
    if (date.today() - t.date()).days == 1:
        return "yesterday"
    return t.strftime("%d %b")


class Notifier(QObject):
    """Loads the signed-in user's notifications, runs the condition checks and shows pop-ups."""
    changed = Signal()

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.items: list[dict] = []
        self.s = QSettings(*SETTINGS)
        self.key = f"notify/{main.db.path}/{main.user_name()}".replace("\\", "/")
        self.last_id = int(self.s.value(self.key + "/last_id", 0) or 0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_conditions)
        self.timer.start(30 * 60 * 1000)

    @property
    def popups(self) -> bool:
        return self.s.value("notify/popups", True, type=bool)

    def set_popups(self, on):
        self.s.setValue("notify/popups", bool(on))

    def check_conditions(self):
        m = self.main
        try:
            n = check_conditions(m.db, list(m.emp_by_id.values()), m.projects, m.db.list_extensions(), m.rules)
            if n:
                LOG.info("%s new condition alert(s)", n)
        except Exception:
            LOG.exception("Notification check failed")
        self.load()

    def load(self, popup=True):
        m = self.main
        try:
            self.items = m.db.notifications_for(m.user_name(), m.level, m.scope)
        except Exception:
            LOG.exception("Loading notifications failed")
            self.items = []
        new = [n for n in self.items if n["id"] > self.last_id and not n.get("read_at")
               and (n.get("created_by") or "").lower() != m.user_name().lower()]
        if self.items:
            mx = max(n["id"] for n in self.items)
            if mx > self.last_id:
                first_run = self.last_id == 0
                self.last_id = mx
                self.s.setValue(self.key + "/last_id", mx)
                if popup and new and not first_run:
                    self._popup(new)
        self.changed.emit()

    def unread(self) -> int:
        return sum(1 for n in self.items if not n.get("read_at"))

    def mark_read(self, ids):
        ids = [i for i in ids if i]
        if ids:
            self.main.db.mark_read(ids, self.main.user_name())
            for n in self.items:
                if n["id"] in ids:
                    n["read_at"] = "now"
            self.changed.emit()

    def mark_all_read(self):
        self.mark_read([n["id"] for n in self.items if not n.get("read_at")])

    def _popup(self, new):
        if len(new) == 1:
            title, body = new[0]["title"], new[0].get("body") or ""
        else:
            title = f"{len(new)} new notifications"
            body = "\n".join(n["title"] for n in new[:4]) + ("\n…" if len(new) > 4 else "")
        self.main.notify_popup(title, body, windows=self.popups)


class BellButton(QToolButton):
    """Header bell with an unread-count badge."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIcon(glyph_icon("bell", theme.LINK, 32))
        self.setIconSize(self.iconSize() * 1.2)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Notifications")
        self.badge = QLabel(self)
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.setStyleSheet(f"background: {theme.DANGER}; color: white; border-radius: 8px; font-size: 7.5pt;"
                                 "font-weight: 700; padding: 0 4px;")
        self.badge.hide()

    def set_count(self, n: int):
        self.badge.setText("99+" if n > 99 else str(n))
        self.badge.setVisible(n > 0)
        self.badge.adjustSize()
        self.badge.setFixedHeight(16)
        self.badge.setMinimumWidth(16)
        self.badge.move(self.width() - self.badge.width() + 2, 0)
        self.setToolTip(f"Notifications – {n} unread" if n else "Notifications")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.badge.move(self.width() - self.badge.width() + 2, 0)


class _Item(QFrame):
    def __init__(self, panel, note: dict):
        super().__init__()
        self.panel, self.note = panel, note
        self.setObjectName("NoteItem")
        self.setCursor(Qt.PointingHandCursor)
        read = bool(note.get("read_at"))
        bg = theme.rgba(theme.ACCENT, 0.07) if not read else "transparent"
        self.setStyleSheet(f"#NoteItem {{ background: {bg}; border-radius: 8px; }}"
                           f"#NoteItem:hover {{ background: {theme.HOVER}; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 10, 8)
        h.setSpacing(10)
        icon, col = STYLE.get(note.get("kind"), ("info", theme.ACCENT))
        ic = QLabel(theme.ICONS.get(icon, ""))
        ic.setFixedSize(30, 30)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet(f"background: {theme.rgba(col, 0.15)}; color: {col}; border-radius: 15px;"
                         f"font-family: '{theme.ICON_FONT}'; font-size: 14px;")
        h.addWidget(ic, 0, Qt.AlignTop)
        cl = QVBoxLayout()
        cl.setSpacing(1)
        top = QHBoxLayout()
        t = QLabel(note.get("title") or "")
        t.setWordWrap(True)
        t.setStyleSheet(f"color: {theme.TITLE}; font-weight: {700 if not read else 500}; background: transparent;")
        top.addWidget(t, 1)
        when = QLabel(_ago(note.get("ts")))
        when.setStyleSheet(f"color: {theme.FAINT}; font-size: 8pt; background: transparent;")
        top.addWidget(when, 0, Qt.AlignTop)
        if not read:
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {theme.ACCENT}; font-size: 8pt; background: transparent;")
            top.addWidget(dot, 0, Qt.AlignTop)
        cl.addLayout(top)
        if note.get("body"):
            txt = QLabel(note["body"])
            txt.setWordWrap(True)
            txt.setStyleSheet(f"color: {theme.TEXT_2}; font-size: 9pt; background: transparent;")
            cl.addWidget(txt)
        h.addLayout(cl, 1)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.panel.open_note(self.note)
        super().mouseReleaseEvent(e)


class NotificationPanel(QFrame):
    """Drop-down panel under the bell: today at a glance + the notifications list."""

    def __init__(self, main, notifier: Notifier):
        super().__init__(main, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.main, self.n = main, notifier
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(480)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("NotifyBox")
        box.setStyleSheet(f"#NotifyBox {{ background: {theme.CARD}; border: 1px solid {theme.BORDER}; border-radius: 12px; }}")
        outer.addWidget(box)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.setSpacing(8)
        head = QHBoxLayout()
        t = QLabel("Notifications")
        t.setStyleSheet(f"font-size: 12pt; font-weight: 700; color: {theme.TITLE}; background: transparent;")
        head.addWidget(t)
        self.count_lbl = QLabel()
        self.count_lbl.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        head.addWidget(self.count_lbl)
        head.addStretch(1)
        self.b_read = QPushButton("Mark all as read")
        self.b_read.setObjectName("Link")
        self.b_read.setCursor(Qt.PointingHandCursor)
        self.b_read.clicked.connect(lambda: (self.n.mark_all_read(), self.populate()))
        head.addWidget(self.b_read)
        lay.addLayout(head)
        sub = QLabel("TODAY AT A GLANCE")
        sub.setStyleSheet(f"color: {theme.FAINT}; font-size: 7.5pt; font-weight: 700; letter-spacing: 1px; background: transparent;")
        lay.addWidget(sub)
        self.chips = QGridLayout()
        self.chips.setSpacing(6)
        lay.addLayout(self.chips)
        sub2 = QLabel("NOTIFICATIONS")
        sub2.setStyleSheet(sub.styleSheet())
        lay.addWidget(sub2)
        self.sa = QScrollArea()
        self.sa.setWidgetResizable(True)
        self.sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sa.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.list_w = QWidget()
        self.list_w.setStyleSheet("background: transparent;")
        self.list_l = QVBoxLayout(self.list_w)
        self.list_l.setContentsMargins(0, 0, 4, 0)
        self.list_l.setSpacing(4)
        self.sa.setWidget(self.list_w)
        lay.addWidget(self.sa, 1)
        foot = QHBoxLayout()
        self.cb_pop = QCheckBox("Windows pop-ups")
        self.cb_pop.setChecked(self.n.popups)
        self.cb_pop.toggled.connect(self.n.set_popups)
        self.cb_pop.setStyleSheet("background: transparent;")
        foot.addWidget(self.cb_pop)
        foot.addStretch(1)
        self.foot = QLabel()
        self.foot.setObjectName("CardHint")
        self.foot.setStyleSheet("background: transparent;")
        foot.addWidget(self.foot)
        lay.addLayout(foot)

    def _glance(self):
        m = self.main
        emps = m.employees_all
        return [
            ("My queue", len(m.my_queue()), "queue", theme.PURPLE),
            ("End ≤ 30 days", sum(1 for e in emps if e["_state"] == "Expires ≤ 30 days"), "due30", theme.ORANGE),
            ("Expired", sum(1 for e in emps if e["_state"] == "Expired"), "expired", theme.DANGER),
            ("Age limit ≤ 12 months", sum(1 for e in emps if e["_age_soon"]), "age", theme.INDIGO),
        ]

    def populate(self):
        while self.chips.count():
            w = self.chips.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, (lbl, c, key, col) in enumerate(self._glance()):
            b = QPushButton(f"{c}  {lbl}")
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ background: {theme.rgba(col, 0.12 if c else 0.05)}; color: {col if c else theme.FAINT};"
                            f" border: none; border-radius: 8px; padding: 6px 8px; font-weight: 600; text-align: left; }}"
                            f"QPushButton:hover {{ background: {theme.rgba(col, 0.22)}; }}")
            b.clicked.connect(lambda _=False, k=key: self._glance_open(k))
            self.chips.addWidget(b, i // 2, i % 2)
        while self.list_l.count():
            it = self.list_l.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        notes = self.n.items
        unread = self.n.unread()
        self.count_lbl.setText(f"· {unread} unread" if unread else "")
        self.b_read.setVisible(unread > 0)
        if not notes:
            e = QLabel("You're all caught up.\nRequests waiting for you, approvals, contracts ending, the age limit, "
                       "projects closing and new circulars appear here.")
            e.setAlignment(Qt.AlignCenter)
            e.setWordWrap(True)
            e.setStyleSheet(f"color: {theme.MUTED}; padding: 24px; background: transparent;")
            self.list_l.addWidget(e)
        for note in notes[:80]:
            self.list_l.addWidget(_Item(self, note))
        self.list_l.addStretch(1)
        self.foot.setText(f"checked {datetime.now():%H:%M}")
        self.setFixedHeight(min(640, 260 + max(1, min(len(notes), 6)) * 76))

    def show_under(self, anchor):
        self.populate()
        p = anchor.mapToGlobal(QPoint(anchor.width() - self.width(), anchor.height() + 6))
        scr = (anchor.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        p.setX(max(scr.left() + 8, min(p.x(), scr.right() - self.width() - 8)))
        p.setY(min(p.y(), scr.bottom() - self.height() - 8))
        self.move(p)
        self.show()

    def open_note(self, note):
        self.n.mark_read([note["id"]])
        self.hide()
        m, lt, lid = self.main, note.get("link_type"), note.get("link_id")
        if lt == "employee" and lid:
            m.open_employee(lid)
        elif lt == "extension" and lid:
            m.open_extension(lid)
        elif lt == "project" and lid:
            m.open_project(lid)
        elif lt in ("cabinet", "circular") and lid:
            m.go("library")
            m.pages["library"].open_record(lt, lid)
        elif lt == "staff_ids":
            ids = {int(x) for x in (note.get("link_ids") or "").split(",") if x.strip().isdigit()}
            m.drill_staff(note["title"], lambda e, ids=ids: e["id"] in ids)
        m.reload_later()

    def _glance_open(self, key):
        self.hide()
        if key == "queue":
            self.main.drill_extensions("mine")
            return
        title, pred = self.main.pages["dashboard"]._preds()[key]
        self.main.drill_staff(title, pred)


def make_tray(main) -> QSystemTrayIcon:
    tray = QSystemTrayIcon(QIcon(app_logo_pixmap(64)), main)
    tray.setToolTip(theme.APP_NAME)
    from PySide6.QtWidgets import QMenu
    menu = QMenu()
    menu.addAction(f"Open {theme.APP_SHORT}", main.raise_window)
    menu.addAction("Notifications", lambda: (main.raise_window(), QTimer.singleShot(150, main.open_notifications)))
    menu.addSeparator()
    menu.addAction("Exit", main.close)
    tray.setContextMenu(menu)
    tray._menu = menu
    tray.activated.connect(lambda r: main.raise_window() if r == QSystemTrayIcon.Trigger else None)
    tray.messageClicked.connect(lambda: (main.raise_window(), QTimer.singleShot(150, main.open_notifications)))
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray.show()
    return tray
