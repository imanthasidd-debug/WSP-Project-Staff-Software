"""Reports: ready-made Excel outputs for management, the approving officers and audit."""
from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtWidgets import QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel

from .. import exporter, logic
from ..dialogs import error, info
from ..widgets import Card, DateField, icon_button, scroll_page
from . import Page
from .staff import COLUMNS as STAFF_COLS

LIST_COLS = [c for c in STAFF_COLS if c[0] not in ("_flags", "_ext")]


class ReportsPage(Page):
    def __init__(self, main):
        super().__init__(main, margins=(0, 0, 0, 0))
        outer, _sa, _body, lay = scroll_page()
        self.lay.addWidget(outer, 1)
        grid = QGridLayout()
        grid.setSpacing(16)
        lay.addLayout(grid)
        lay.addStretch(1)
        self.cards = {}
        n = 0

        def card(key, title, hint, slot, controls=(), perm=None):
            nonlocal n
            c = Card(title, hint)
            row = QHBoxLayout()
            for w in controls:
                row.addWidget(w)
            row.addStretch(1)
            b = icon_button("Create Excel", "export", primary=True)
            b.clicked.connect(slot)
            row.addWidget(b)
            c.lay.addStretch(1)
            c.lay.addLayout(row)
            grid.addWidget(c, n // 2, n % 2)
            self.cards[key] = (c, perm)
            n += 1

        card("staff", "Staff list", "All active staff of the project chosen at the top, with contract dates, age and "
             "service.", self._staff)
        self.d_from, self.d_to = DateField(), DateField()
        self.d_from.set_value(date.today())
        self.d_to.set_value(date.today() + timedelta(days=90))
        card("ending", "Contracts ending in a period", "Staff whose contracts end between the two dates – the list "
             "to start extensions from.", self._ending, (QLabel("From"), self.d_from, QLabel("to"), self.d_to))
        self.x_status = QComboBox()
        for s in ("Submitted", "Recommended", "Approved", "Letter issued", "All in progress"):
            self.x_status.addItem(s, s)
        self.x_batch = QComboBox()
        card("schedule", "Extension schedule for approval", "Schedule of extension requests with present and new "
             "periods, ages, Cabinet decisions and signature blocks.", self._schedule,
             (QLabel("Status"), self.x_status, QLabel("Batch"), self.x_batch))
        card("summary", "Project staff summary", "Active staff by project, PMU / O&M and designation (two sheets).",
             self._summary)
        card("cadre", "Approved cadre and filled posts", "MSD / DMS approved cadre against active staff, with vacancies "
             "and excess positions.", self._cadre)
        card("limits", "Age limit and project closing", "Active staff whose contracts run past the age limit or the "
             "project closing date, and those reaching the age limit within 12 months.", self._limits)
        card("issues", "Data to correct", "Missing or inconsistent NIC, date of birth, contract end, Employee No. and "
             "duplicates – one line per item to fix.", self._issues)
        card("letters", "Letters register", "Every letter issued from the program, with numbers and dates.",
             self._letters)
        self.a_days = QComboBox()
        for d, t in ((30, "Last 30 days"), (90, "Last 90 days"), (365, "Last 12 months"), (0, "Everything")):
            self.a_days.addItem(t, d)
        card("audit", "Audit log", "Who added, changed, approved, viewed, exported or deleted what, and when.",
             self._audit, (self.a_days,), perm="audit")

    def refresh(self):
        m = self.main
        fill = sorted({x["batch_ref"] for x in m.ext_view if x.get("batch_ref")}, reverse=True)
        cur = self.x_batch.currentData()
        self.x_batch.clear()
        self.x_batch.addItem("All batches", None)
        for b in fill:
            self.x_batch.addItem(b, b)
        self.x_batch.setCurrentIndex(max(0, self.x_batch.findData(cur)))
        for c, perm in self.cards.values():
            c.setVisible(not perm or m.can(perm))

    # ------------------------------------------------------------------
    def _path(self, title):
        path, _ = QFileDialog.getSaveFileName(self, title, exporter.default_name(title), "Excel workbook (*.xlsx)")
        return path

    def _run(self, title, fn, count=None):
        path = self._path(title)
        if not path:
            return
        try:
            fn(path)
        except Exception as e:  # noqa: BLE001
            error(self, "Report failed", e)
            return
        self.main.db.audit("Exported", "report", None, f"{title}" + (f" ({count} rows)" if count is not None else "")
                           + f" → {path}")
        self.main.toast(f"{title} saved", open_path=path)

    @property
    def _mask(self):
        return not self.main.can("view_personal")

    @property
    def _user(self):
        return self.main.user.get("full_name") or self.main.user_name()

    @property
    def _sub(self):
        return self.main.f_proj.currentText()

    def _staff(self):
        rows = sorted([e for e in self.main.employees if e.get("status") == "Active"],
                      key=lambda e: (e.get("_project") or "", e.get("designation") or "", e.get("name") or ""))
        self._run("Staff list", lambda p: exporter.export_table(p, "Project staff – active", LIST_COLS, rows,
                                                                 mask_nic=self._mask, subtitle=self._sub, user=self._user),
                  len(rows))

    def _ending(self):
        a, b = logic.to_date(self.d_from.value()), logic.to_date(self.d_to.value())
        if not a or not b:
            info(self, "Period", "Enter both dates.", kind="warning")
            return
        rows = sorted([dict(e) for e in self.main.employees if e.get("status") == "Active" and e.get("contract_end")
                       and a <= logic.to_date(e["contract_end"]) <= b], key=lambda e: e["contract_end"])
        title = f"Contracts ending {logic.fmt_date(a)} to {logic.fmt_date(b)}"
        cols = [c for c in LIST_COLS if c[0] not in ("dob", "_service")] + [("_ext_status", "Extension request", "text")]
        for r in rows:
            r["_ext_status"] = r.get("_ext") or ""
        self._run(title, lambda p: exporter.export_table(p, title, cols, rows, mask_nic=self._mask, subtitle=self._sub,
                                                          user=self._user), len(rows))

    def _schedule(self):
        st, batch = self.x_status.currentData(), self.x_batch.currentData()
        rows = [x for x in self.main.ext_view if (x["status"] in logic.EXT_OPEN if st == "All in progress"
                                                  else x["status"] == st) and (not batch or x.get("batch_ref") == batch)]
        if not rows:
            info(self, "Extension schedule", "No requests match.", kind="warning")
            return
        rows.sort(key=lambda x: (x.get("_project") or "", x.get("_name") or ""))
        m = self.main
        title = "Schedule of contract extensions" + (f" – {batch}" if batch else "") + f" ({st.lower()})"
        self._run(title, lambda p: exporter.extension_schedule(
            p, rows, m.emp_by_id, m.projects, {c["id"]: c for c in m.db.list_cabinet()}, title=title,
            subtitle=self._sub, user=self._user, mask_nic=self._mask, rules=m.rules), len(rows))

    def _summary(self):
        self._run("Project staff summary", lambda p: exporter.project_summary(p, self.main.employees, self.main.projects,
                                                                               user=self._user, subtitle=self._sub))

    def _cadre(self):
        m = self.main
        p = m.f_proj.currentData()
        rows = [c for c in m.cadre if (not p or c.get("project_id") == p) and m.in_scope(c.get("project_id"))]
        self._run("Approved cadre", lambda path: exporter.cadre_report(path, rows, m.projects, user=self._user), len(rows))

    def _limits(self):
        rows = [dict(e) for e in self.main.employees if e.get("status") == "Active"
                and (e["_past_limit"] or e["_beyond_project"] or e["_age_soon"])]
        for e in rows:
            why = []
            if e["_past_limit"]:
                why.append("contract past the age limit")
            if e["_beyond_project"]:
                why.append("contract past the project closing date")
            if e["_age_soon"]:
                why.append(f"reaches the age limit on {logic.fmt_date(e['_limit'])}")
            e["_why"] = "; ".join(why)
        cols = [c for c in LIST_COLS if c[0] in ("emp_no", "name", "designation", "_project_short", "dob", "_age",
                                                 "contract_end", "_limit", "_project_close")] + [("_why", "Note", "text")]
        rows.sort(key=lambda e: e.get("_limit_iso") or "9999")
        self._run("Age limit and project closing", lambda p: exporter.export_table(
            p, "Staff at the age limit or past the project closing date", cols, rows, mask_nic=self._mask,
            subtitle=self._sub, user=self._user), len(rows))

    def _issues(self):
        rows = [e for e in self.main.employees if e.get("status") == "Active" and e.get("_issues")]
        self._run("Data to correct", lambda p: exporter.issues_report(p, rows, user=self._user, mask_nic=self._mask),
                  len(rows))

    def _letters(self):
        page = self.main.pages.get("letters")
        if page:
            page.refresh()
            rows = page.table.model.rows
        else:
            rows = []
        cols = [("letter_no", "Letter No.", "text"), ("letter_date", "Date", "date"), ("letter_type", "Type", "text"),
                ("_emp_no", "Emp. No.", "text"), ("_name", "Staff member", "text"), ("_designation", "Designation", "text"),
                ("_project", "Project", "text"), ("subject", "Subject", "text"), ("created_by", "Issued by", "text")]
        self._run("Letters register", lambda p: exporter.export_table(p, "Letters register", cols, rows, user=self._user,
                                                                       subtitle=self._sub, sheet="Letters"), len(rows))

    def _audit(self):
        days = self.a_days.currentData()
        rows = self.main.db.list_audit(limit=200000)
        if days:
            since = (date.today() - timedelta(days=days)).isoformat()
            rows = [r for r in rows if (r.get("ts") or "") >= since]
        for r in rows:
            r["ts"] = (r.get("ts") or "").replace("T", " ")
        self._run("Audit log", lambda p: exporter.audit_report(p, rows, user=self._user), len(rows))
