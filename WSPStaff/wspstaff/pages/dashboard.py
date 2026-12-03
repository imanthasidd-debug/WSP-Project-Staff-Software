"""Dashboard: contract expiries, extension workload, age limit and data quality at a glance.
Every tile, bar and column opens the matching list."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from .. import logic, theme
from ..widgets import Banner, BarChart, Card, ColumnChart, KpiCard, icon_button, scroll_page

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


class DashboardPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        outer, _sa, _body, lay = scroll_page()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(outer)

        self.banner = Banner("info")
        bl = self.banner.layout()
        self.b_queue = icon_button("Open my queue", "forward")
        self.b_queue.clicked.connect(lambda: main.drill_extensions("mine"))
        bl.addWidget(self.b_queue, 0, Qt.AlignVCenter)
        lay.addWidget(self.banner)

        grid = QGridLayout()
        grid.setSpacing(14)
        self.k = {}
        specs = [
            ("active", "Active staff", "people", theme.PRIMARY, "All active project staff"),
            ("due30", "Contracts end ≤ 30 days", "clock", theme.ORANGE, "Contracts ending within 30 days"),
            ("due90", "Contracts end in 31–90 days", "calendar", theme.WARNING, "Contracts ending in 31–90 days"),
            ("expired", "Expired – not extended", "warning", theme.DANGER, "Contract end date has passed"),
            ("queue", "Awaiting my action", "bell", theme.PURPLE, "Extension requests waiting for you"),
            ("age", "Age limit within 12 months", "person", theme.INDIGO, "Reach the age limit within a year"),
            ("beyond", "Past project closing date", "flag", theme.PINK, "Contract runs past the project closing date"),
            ("issues", "Records to correct", "health", theme.TEAL, "Missing or inconsistent data"),
        ]
        for i, (key, title, icon, col, tip) in enumerate(specs):
            c = KpiCard(title, icon, col)
            c.setToolTip(tip + " – click to list them")
            c.clicked.connect(lambda k=key: self._kpi(k))
            self.k[key] = c
            grid.addWidget(c, i // 4, i % 4)
        lay.addLayout(grid)

        row = QHBoxLayout()
        row.setSpacing(14)
        c1 = Card("Contracts ending – next 12 months", "Active staff whose present contract ends in each month. "
                  "The red column is contracts already expired.")
        self.months = ColumnChart()
        self.months.setMinimumHeight(230)
        self.months.clicked.connect(self._month)
        c1.lay.addWidget(self.months)
        row.addWidget(c1, 3)
        c2 = Card("Extension requests", "Requests by stage (all time). Click a bar to open them.")
        self.ext_chart = BarChart(max_bars=9)
        self.ext_chart.clicked.connect(lambda s: self.main.drill_extensions(("status", s)))
        c2.lay.addWidget(self.ext_chart)
        c2.lay.addStretch(1)
        row.addWidget(c2, 2)
        lay.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(14)
        c3 = Card("Staff by designation", "Active staff")
        self.desig = BarChart(theme.PRIMARY, max_bars=10)
        self.desig.clicked.connect(lambda d: self.main.drill_staff(d, lambda e, d=d: e.get("designation") == d
                                                                   and e.get("status") == "Active"))
        c3.lay.addWidget(self.desig)
        c3.lay.addStretch(1)
        row2.addWidget(c3, 1)
        c4 = Card("Staff by project / cost centre", "Top 10 by active staff")
        self.proj = BarChart(theme.TEAL, max_bars=10)
        self.proj.clicked.connect(self._proj)
        c4.lay.addWidget(self.proj)
        c4.lay.addStretch(1)
        row2.addWidget(c4, 1)
        lay.addLayout(row2)

        row3 = QHBoxLayout()
        row3.setSpacing(14)
        c5 = Card("Projects closing within 12 months", "Project closing date from the Cabinet decision (or the staff list)")
        self.closing = QListWidget()
        self.closing.setMinimumHeight(170)
        self.closing.itemDoubleClicked.connect(lambda it: self.main.open_project(it.data(Qt.UserRole)))
        c5.lay.addWidget(self.closing)
        row3.addWidget(c5, 1)
        c6 = Card("Recent activity", "Latest changes by all users")
        self.activity = QListWidget()
        self.activity.setMinimumHeight(170)
        c6.lay.addWidget(self.activity)
        row3.addWidget(c6, 1)
        lay.addLayout(row3)
        lay.addStretch(1)
        self._month_keys = {}

    # ------------------------------------------------------------------ data
    def _preds(self):
        return {
            "active": ("Active staff", lambda e: e.get("status") == "Active"),
            "due30": ("Contracts ending within 30 days", lambda e: e["_state"] == "Expires ≤ 30 days"),
            "due90": ("Contracts ending in 31–90 days", lambda e: e["_state"] == "Expiring soon"),
            "expired": ("Expired contracts (not extended)", lambda e: e["_state"] == "Expired"),
            "age": ("Reaching the age limit within 12 months", lambda e: e["_age_soon"]),
            "beyond": ("Contract past the project closing date", lambda e: e["_beyond_project"] and e.get("status") == "Active"),
            "issues": ("Records with data to correct", lambda e: bool(e["_issues"]) and e.get("status") == "Active"),
        }

    def refresh(self):
        m = self.main
        emps = m.employees
        active = [e for e in emps if e.get("status") == "Active"]
        preds = self._preds()
        n = {k: sum(1 for e in emps if p(e)) for k, (_t, p) in preds.items()}
        pmu = sum(1 for e in active if e.get("pmu_om") == "PMU")
        self.k["active"].set(n["active"], f"PMU {pmu} · O&M {len(active) - pmu}")
        nxt = sorted(logic.to_date(e["contract_end"]) for e in emps if e["_state"] == "Expires ≤ 30 days")
        self.k["due30"].set(n["due30"], f"next: {logic.fmt_date(nxt[0])}" if nxt else "none")
        self.k["due90"].set(n["due90"], "plan the extensions now" if n["due90"] else "none")
        self.k["expired"].set(n["expired"], "need action" if n["expired"] else "none")
        q = [x for x in m.ext_view if x["_mine"]]
        self.k["queue"].set(len(q), f"of {sum(1 for x in m.ext_view if x['status'] in logic.EXT_OPEN)} open requests")
        self.k["age"].set(n["age"], f"limit {m.rules['age_limit']} years")
        self.k["beyond"].set(n["beyond"], "check Cabinet approval" if n["beyond"] else "none")
        self.k["issues"].set(n["issues"], f"{sum(len(e['_issues']) for e in active)} items")

        name = (m.user.get("full_name") or m.user["username"]).split()[0]
        hour = datetime.now().hour
        greet = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
        parts = []
        if q:
            parts.append(f"<b>{len(q)}</b> extension request{'s' if len(q) != 1 else ''} wait for your action")
        if n["due30"]:
            parts.append(f"<b>{n['due30']}</b> contract{'s' if n['due30'] != 1 else ''} end within 30 days")
        if n["expired"]:
            parts.append(f"<b>{n['expired']}</b> contract{'s have' if n['expired'] != 1 else ' has'} expired")
        self.banner.set_text(f"<b>{greet}, {name}.</b> " + ("; ".join(parts) + "." if parts else "Nothing needs your attention today."))
        self.b_queue.setVisible(bool(q))

        # months chart
        today = date.today()
        items, self._month_keys = [], {}
        exp = sum(1 for e in active if e["_state"] == "Expired")
        if exp:
            items.append(("expired", "Expired", exp, theme.DANGER))
        cnt = Counter()
        for e in active:
            d = logic.to_date(e.get("contract_end"))
            if d and d >= today:
                cnt[(d.year, d.month)] += 1
        y, mo = today.year, today.month
        for i in range(12):
            key = (y, mo)
            col = theme.ORANGE if i == 0 else theme.WARNING if i < 3 else theme.PRIMARY
            items.append((key, f"{MONTHS[mo - 1]} {str(y)[2:]}", cnt.get(key, 0), col))
            mo += 1
            if mo > 12:
                mo, y = 1, y + 1
        self.months.set_data(items)

        allx = Counter(x["status"] for x in m.ext_view)
        self.ext_chart.set_data([(s, allx.get(s, 0), logic.STATUS_COLORS.get(s)) for s in logic.EXT_STATUSES
                                 if allx.get(s)])
        self.desig.set_data(Counter(e.get("designation") or "(not set)" for e in active).most_common(10))
        pc = Counter(e.get("project_id") for e in active)
        self._proj_names = {}
        rows = []
        for pid, c in pc.most_common(10):
            p = m.projects.get(pid) or {}
            nm = p.get("short_name") or p.get("name") or "(no project)"
            self._proj_names[nm] = pid
            rows.append((nm, c))
        self.proj.set_data(rows)

        self.closing.clear()
        soon = []
        for p in m.visible_projects():
            d = logic.to_date(p.get("closing_date"))
            if d and (d - today).days <= 365:
                soon.append((d, p))
        for d, p in sorted(soon, key=lambda t: t[0]):
            staff = pc.get(p["id"], 0)
            days = (d - today).days
            when = f"closed {-days} days ago" if days < 0 else f"in {days} days"
            it = QListWidgetItem(f"{logic.fmt_date(d)}  ·  {p['name']}  ·  {staff} staff  ({when})")
            it.setData(Qt.UserRole, p["id"])
            it.setToolTip(p.get("closing_source") or "")
            if days < 90:
                it.setForeground(QColor(theme.DANGER if days < 0 else theme.ORANGE))
            self.closing.addItem(it)
        if not soon:
            self.closing.addItem("No project closes within the next 12 months.")
        self.activity.clear()
        for a in m.db.recent_activity(14):
            it = QListWidgetItem(f"{a['ts'][:16].replace('T', ' ')}  ·  {a['user']}  ·  {a['action']}"
                                 + (f": {a['details'].splitlines()[0][:70]}" if a.get("details") else ""))
            it.setToolTip(a.get("details") or "")
            self.activity.addItem(it)

    def _kpi(self, key):
        if key == "queue":
            self.main.drill_extensions("mine")
            return
        title, pred = self._preds()[key]
        self.main.drill_staff(title, pred)

    def _month(self, key):
        if key == "expired":
            self._kpi("expired")
            return
        y, mo = key
        self.main.drill_staff(f"Contracts ending in {MONTHS[mo - 1]} {y}",
                              lambda e: e.get("status") == "Active" and (d := logic.to_date(e.get("contract_end")))
                              and d.year == y and d.month == mo)

    def _proj(self, name):
        pid = self._proj_names.get(name)
        self.main.drill_staff(name, lambda e: e.get("project_id") == pid and e.get("status") == "Active")

