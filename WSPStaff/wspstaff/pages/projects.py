"""Projects & Cadre: cost centres with their closing dates, Cabinet decisions, staff numbers and the
cadre approved by the Department of Management Services."""
from __future__ import annotations

from collections import Counter
from datetime import date

from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from .. import logic
from ..dialogs import error
from ..widgets import DataTable, icon_button
from . import Page, fill_combo, search_box

P_COLS = [("cost_centre", "Cost centre", "text"), ("name", "Project / cost centre", "text"),
          ("short_name", "Short name", "text"), ("category", "PMU / O&M", "text"), ("funding", "Funding", "text"),
          ("_staff", "Active staff", "int"), ("_due90", "Contracts ≤ 90 days", "int"),
          ("closing_date", "Closing date", "date"), ("_days_close", "Days to close", "days"),
          ("_closing_src", "Closing date from", "text"), ("_cab", "Cabinet decisions", "int"),
          ("_cadre", "Cadre approved", "int"), ("_vacant", "Vacant posts", "int"), ("director", "Project Director", "text"),
          ("status", "Status", "text")]
P_HIDDEN = ("short_name", "funding", "director", "status", "_closing_src")
C_COLS = [("_project", "Project", "text"), ("designation", "Designation", "text"), ("approved", "Approved", "int"),
          ("_filled", "Filled", "int"), ("_vacant", "Vacant", "int"), ("approval_ref", "MSD / DMS approval", "text"),
          ("approval_date", "Approved on", "date"), ("valid_until", "Valid until", "date"), ("notes", "Notes", "text")]

SHOW = [("all", "All projects"), ("ongoing", "Ongoing"), ("close12", "Closing within 12 months"),
        ("closed", "Closing date passed"), ("noclose", "No closing date"), ("confirm", "Closing date to confirm"),
        ("nocab", "No Cabinet decision recorded"), ("nocadre", "No cadre recorded")]


class ProjectsPage(Page):
    def __init__(self, main):
        super().__init__(main)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.lay.addWidget(self.tabs, 1)

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 10, 0, 0)
        bar = self._bar(lay)
        self.search = search_box("Search cost centre, project, director…")
        self.search.textChanged.connect(lambda t: self.table.proxy.set_text(t))
        bar.addWidget(self.search, 2)
        self.f_show = QComboBox()
        for k, t in SHOW:
            self.f_show.addItem(t, k)
        self.f_show.currentIndexChanged.connect(self._apply)
        bar.addWidget(self.f_show)
        self.f_cat = QComboBox()
        fill_combo(self.f_cat, ["PMU", "O&M"], "PMU & O&M")
        self.f_cat.currentIndexChanged.connect(self._apply)
        bar.addWidget(self.f_cat)
        bar.addStretch(1)
        self.b_open = icon_button("Open", "open")
        self.b_open.clicked.connect(self._open_sel)
        self.b_sum = icon_button("Project summary", "export", tooltip="Excel: staff by project and designation")
        self.b_sum.clicked.connect(self._summary)
        self.b_add = icon_button("Add project", "add", primary=True)
        self.b_add.clicked.connect(lambda: self.main.open_project(None))
        for b in (self.b_open, self.b_sum, self.b_add):
            bar.addWidget(b)
        self.table = DataTable(P_COLS, table_id="projects", hidden=P_HIDDEN,
                               widths={"name": 300, "cost_centre": 90, "_closing_src": 260},
                               empty_title="No projects", empty_text="Projects are created when the staff list is "
                                                                     "imported, or use Add project.")
        self.table.activated.connect(lambda r: self.main.open_project(r["id"]))
        self.table.selection_changed.connect(lambda: self.b_open.setEnabled(bool(self.table.selected_rows())))
        lay.addWidget(self.table, 1)
        self.tabs.addTab(w, "Projects")

        w2 = QWidget()
        l2 = QVBoxLayout(w2)
        l2.setContentsMargins(0, 10, 0, 0)
        bar2 = self._bar(l2)
        self.c_search = search_box("Search designation, project, approval…")
        self.c_search.textChanged.connect(lambda t: self.cadre.proxy.set_text(t))
        bar2.addWidget(self.c_search, 2)
        self.f_vac = QComboBox()
        for k, t in (("all", "All cadre lines"), ("over", "Filled above the approved cadre"), ("vac", "With vacancies")):
            self.f_vac.addItem(t, k)
        self.f_vac.currentIndexChanged.connect(self._apply_cadre)
        bar2.addWidget(self.f_vac)
        bar2.addStretch(1)
        self.b_cad_rep = icon_button("Cadre report", "export")
        self.b_cad_rep.clicked.connect(self._cadre_report)
        self.b_cad_add = icon_button("Add cadre line", "add", primary=True)
        self.b_cad_add.clicked.connect(lambda: self._edit_cadre(None))
        bar2.addWidget(self.b_cad_rep)
        bar2.addWidget(self.b_cad_add)
        self.cadre = DataTable(C_COLS, table_id="cadre", widths={"_project": 260, "designation": 220,
                                                                 "approval_ref": 200},
                               empty_title="No approved cadre recorded",
                               empty_text="Enter the posts approved by the Department of Management Services for each "
                                          "project. Extension checks compare staff numbers with them.")
        self.cadre.activated.connect(self._edit_cadre)
        l2.addWidget(self.cadre, 1)
        self.tabs.addTab(w2, "Approved cadre (MSD / DMS)")

    def _bar(self, lay):
        bar = QHBoxLayout()
        bar.setSpacing(8)
        lay.addLayout(bar)
        return bar

    def refresh(self):
        m = self.main
        today = date.today()
        active = [e for e in m.employees_all if e.get("status") == "Active"]
        staff = Counter(e.get("project_id") for e in active)
        due = Counter(e.get("project_id") for e in active if e.get("_days_left") is not None and e["_days_left"] <= 90)
        cab = Counter(c.get("project_id") for c in m.cabinet)
        cad, vac = Counter(), Counter()
        for c in m.cadre:
            cad[c.get("project_id")] += c.get("approved") or 0
            vac[c.get("project_id")] += max(0, c.get("_vacant") or 0)
        rows = []
        for p in m.visible_projects():
            r = dict(p)
            r["_staff"], r["_due90"] = staff.get(p["id"], 0), due.get(p["id"], 0) or None
            cd = logic.to_date(p.get("closing_date"))
            r["_days_close"] = (cd - today).days if cd else None
            r["_closing_src"] = p.get("closing_source") or ""
            r["_cab"], r["_cadre"], r["_vacant"] = cab.get(p["id"], 0), cad.get(p["id"]) or None, vac.get(p["id"]) or None
            r["_search"] = " ".join(str(p.get(k) or "") for k in ("cost_centre", "name", "short_name", "director",
                                                                   "funding")).lower()
            r["_muted"] = p.get("status") == "Completed"
            rows.append(r)
        self.table.set_rows(rows)
        names = {p["id"]: p["name"] for p in m.projects_all}
        crow = []
        for c in m.cadre:
            if c.get("project_id") and not m.in_scope(c["project_id"]):
                continue
            r = dict(c)
            r["_project"] = names.get(c.get("project_id"), "")
            r["_bold"] = (c.get("_vacant") or 0) < 0
            crow.append(r)
        self.cadre.set_rows(crow)
        self.b_add.setVisible(m.can("edit_projects"))
        self.b_cad_add.setVisible(m.can("edit_projects"))
        self.b_open.setEnabled(bool(self.table.selected_rows()))
        self._apply()
        self._apply_cadre()

    def _apply(self, *_):
        show, cat = self.f_show.currentData(), self.f_cat.currentData()
        preds = {
            "all": lambda r: True, "ongoing": lambda r: (r.get("status") or "Ongoing") == "Ongoing",
            "close12": lambda r: r["_days_close"] is not None and 0 <= r["_days_close"] <= 365,
            "closed": lambda r: r["_days_close"] is not None and r["_days_close"] < 0,
            "noclose": lambda r: r["_days_close"] is None,
            "confirm": lambda r: r["_closing_src"].startswith("Staff list import"),
            "nocab": lambda r: not r["_cab"], "nocadre": lambda r: not r["_cadre"],
        }
        pr = preds[show or "all"]
        self.table.proxy.set_predicate(lambda r: pr(r) and (not cat or r.get("category") == cat))

    def _apply_cadre(self, *_):
        v = self.f_vac.currentData()
        self.cadre.proxy.set_predicate(lambda r: v == "all" or (v == "over" and (r.get("_vacant") or 0) < 0)
                                       or (v == "vac" and (r.get("_vacant") or 0) > 0))

    def _open_sel(self):
        s = self.table.selected_rows()
        if s:
            self.main.open_project(s[0]["id"])

    def _edit_cadre(self, row):
        from ..project_dialog import CadreDialog
        if not self.main.can("edit_projects") and row is None:
            return
        if CadreDialog(self.main, row, project_id=self.main.f_proj.currentData()).exec():
            self.main.reload()

    def _summary(self):
        from .. import exporter
        path, _ = QFileDialog.getSaveFileName(self, "Project summary", exporter.default_name("Project staff summary"),
                                              "Excel workbook (*.xlsx)")
        if not path:
            return
        try:
            exporter.project_summary(path, self.main.employees, self.main.projects,
                                     user=self.main.user.get("full_name"), subtitle=self.main.f_proj.currentText())
        except Exception as e:  # noqa: BLE001
            error(self, "Export failed", e)
            return
        self.main.toast("Project summary saved", open_path=path)

    def _cadre_report(self):
        from .. import exporter
        path, _ = QFileDialog.getSaveFileName(self, "Cadre report", exporter.default_name("Approved cadre"),
                                              "Excel workbook (*.xlsx)")
        if not path:
            return
        try:
            exporter.cadre_report(path, self.cadre.visible_rows(), self.main.projects,
                                  user=self.main.user.get("full_name"))
        except Exception as e:  # noqa: BLE001
            error(self, "Export failed", e)
            return
        self.main.toast("Cadre report saved", open_path=path)
