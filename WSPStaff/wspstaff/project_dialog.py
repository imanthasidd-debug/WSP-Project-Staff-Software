"""Project (cost centre) window, plus the small record windows for Cabinet decisions, approved
cadre (MSD / DMS) and circulars, which the Approvals & Circulars page uses too."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget

from . import logic, theme
from .dialogs import (AppDialog, DocumentsPanel, FormGrid, ProjectChecklist, ask, combo, combo_value, error, info,
                      set_combo)
from .widgets import DataTable, DateField, icon_button

PROJECT_STATUS = ["Ongoing", "Completed", "Suspended", "Proposed"]
CATEGORIES = ["PMU", "O&M", "Head office", "Other"]
TAB_KEYS = ["details", "cabinet", "cadre", "staff", "documents"]


def _project_items(main, general=None):
    items = [(p["id"], f"{p.get('cost_centre') or ''} – {p['name']}".strip(" –")) for p in main.visible_projects()]
    return ([(0, general)] if general else []) + items


class ProjectDialog(AppDialog):
    def __init__(self, main, pid=None, tab=None):
        super().__init__(main, "New project / cost centre" if pid is None else "Project", "", icon="project",
                         key="project", size=(1040, 720))
        self.main, self.db, self.pid = main, main.db, pid
        self.p = (self.db.get_project(pid) or {}) if pid else {}
        self.can_edit = main.can("edit_projects")
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.body.addWidget(self.tabs, 1)

        # details
        w = QWidget()
        g = FormGrid(2)
        self.f = f = {}
        f["cost_centre"] = g.add("Cost centre", QLineEdit())
        f["short_name"] = g.add("Short name", QLineEdit())
        f["name"] = g.add("Project / cost centre name *", QLineEdit(), span=2)
        f["name_si"] = g.add("Name in Sinhala", QLineEdit(), span=2,
                             tip="Used in the Sinhala letters, e.g. අම්පාර දිස්ත්‍රික්කයේ ආවරණය නොවූ ප්‍රදේශ සඳහා වන "
                                 "ඒකාබද්ධ ජල සම්පාදන ව්‍යාපෘතිය - අදියර III")
        f["short_name_si"] = g.add("Short name in Sinhala", QLineEdit(), span=2,
                                   tip="Used where the letters name the Project Director, e.g. අම්පාර අදියර III ව්‍යාපෘතිය")
        self._si_auto = set()
        f["name"].textEdited.connect(lambda _t: self._auto_si())
        for k in ("name_si", "short_name_si"):
            f[k].textEdited.connect(lambda _t, k=k: (self._si_auto.discard(k), self._mark_si(k)))
        f["category"] = g.add("PMU / O&M", combo(CATEGORIES, editable=True))
        f["funding"] = g.add("Funding", combo(logic.FUNDING, editable=True))
        f["director"] = g.add("Project Director / head", combo(self.db.distinct("director", "projects"), editable=True),
                              span=2, tip="Choose from the list (heads of the other projects) or type")
        f["start_date"] = g.add("Project start", DateField())
        f["closing_date"] = g.add("Project closing date", DateField(),
                                  tip="Follows the latest Cabinet decision that gives a project period. You can also "
                                      "enter it here.")
        self.src_lbl = QLabel()
        self.src_lbl.setObjectName("Muted")
        g.add("", self.src_lbl, span=2)
        f["status"] = g.add("Status", combo(PROJECT_STATUS, blank=False))
        f["notes"] = g.add("Notes", QPlainTextEdit(), span=2)
        f["notes"].setFixedHeight(80)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 12, 4, 4)
        lay.addLayout(g)
        lay.addStretch(1)
        self.tabs.addTab(w, "Details")

        # cabinet decisions
        self.cab_table, cab_w = self._list_tab(
            [("ref_no", "Decision No.", "text"), ("decision_date", "Date", "date"), ("subject", "Subject", "text"),
             ("approved_until", "Project period until", "date"), ("approved_cost", "Approved cost", "text"),
             ("_docs", "Docs", "int")], "proj_cab", self._edit_cabinet, self._del_cabinet,
            "Cabinet decisions on this project's period and cost. The latest one sets the project closing date.",
            can_add=main.can("edit_library"))
        self.tabs.addTab(cab_w, "Cabinet decisions")
        # cadre
        self.cadre_table, cadre_w = self._list_tab(
            [("designation", "Designation", "text"), ("approved", "Approved", "int"), ("_filled", "Filled", "int"),
             ("_vacant", "Vacant", "int"), ("approval_ref", "MSD / DMS approval", "text"),
             ("approval_date", "Approved on", "date"), ("valid_until", "Valid until", "date")], "proj_cadre",
            self._edit_cadre, self._del_cadre, "Posts approved by the Department of Management Services for this "
            "project. 'Filled' counts active staff with the same designation.", can_add=self.can_edit)
        self.tabs.addTab(cadre_w, "Approved cadre")
        # staff
        sw = QWidget()
        sl = QVBoxLayout(sw)
        sl.setContentsMargins(0, 10, 0, 0)
        self.staff_table = DataTable([("emp_no", "Emp. No.", "text"), ("name", "Name", "text"),
                                      ("designation", "Designation", "text"), ("contract_end", "Contract until", "date"),
                                      ("_days_left", "Days left", "days"), ("_state", "Contract", "chip"),
                                      ("_ext", "Extension", "chip"), ("status", "Status", "chip")], table_id="proj_staff",
                                     widths={"name": 200, "designation": 200})
        self.staff_table.activated.connect(lambda r: self.main.open_employee(
            r["id"], nav_ids=[x["id"] for x in self.staff_table.visible_rows()]))
        sl.addWidget(self.staff_table, 1)
        self.tabs.addTab(sw, "Staff")
        self.docs = DocumentsPanel(main, "project", pid, can_edit=self.can_edit)
        self.tabs.addTab(self.docs, "Documents")

        self.b_del = self.add_button("Delete project", "delete", kind="danger", slot=self._delete, left=True)
        self.b_close = self.add_button("Close", slot=self.reject)
        self.b_save = self.add_button("Save", "save", kind="primary", slot=self._save, default=True)
        self._load()
        if tab in TAB_KEYS:
            self.tabs.setCurrentIndex(TAB_KEYS.index(tab))

    def _list_tab(self, cols, tid, edit, delete, hint, can_add=True):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 10, 0, 0)
        bar = QHBoxLayout()
        lb = QLabel(hint)
        lb.setObjectName("Muted")
        lb.setWordWrap(True)
        bar.addWidget(lb, 1)
        table = DataTable(cols, table_id=tid, multi=False, widths={"subject": 320, "designation": 220,
                                                                  "approval_ref": 200})
        b_add = icon_button("Add…", "add", primary=True)
        b_add.clicked.connect(lambda: edit(None))
        b_edit = icon_button("Open…", "open")
        b_edit.clicked.connect(lambda: table.selected_rows() and edit(table.selected_rows()[0]))
        b_del = icon_button("Delete", "delete", danger=True)
        b_del.clicked.connect(lambda: table.selected_rows() and delete(table.selected_rows()[0]))
        b_add.setVisible(can_add)
        b_del.setVisible(self.main.can("delete") or (tid == "proj_cadre" and self.can_edit))
        for b in (b_add, b_edit, b_del):
            bar.addWidget(b)
        lay.addLayout(bar)
        table.activated.connect(edit)
        lay.addWidget(table, 1)
        return table, w

    def _load(self):
        p = self.p
        for k, w in self.f.items():
            v = p.get(k)
            if isinstance(w, DateField):
                w.set_value(v)
            elif isinstance(w, QPlainTextEdit):
                w.setPlainText(v or "")
            elif hasattr(w, "setCurrentIndex"):
                set_combo(w, v if v else ("Ongoing" if k == "status" else None))
            else:
                w.setText(v or "")
            if isinstance(w, DateField):
                w.set_read_only(not self.can_edit)
            elif isinstance(w, (QLineEdit, QPlainTextEdit)):
                w.setReadOnly(not self.can_edit)
            else:
                w.setEnabled(self.can_edit)
        src = p.get("closing_source")
        self.src_lbl.setText(f"Closing date from: {src}" if src else "")
        if src and src.startswith("Staff list import"):
            self.src_lbl.setText(f"<span style='color:{theme.WARNING}'>⚠ {src}</span>")
        self.set_title(p.get("name") or "New project / cost centre",
                       " · ".join(x for x in (f"Cost centre {p['cost_centre']}" if p.get("cost_centre") else "",
                                             p.get("category") or "", p.get("funding") or "") if x))
        new = not self.pid
        for i in range(1, self.tabs.count()):
            self.tabs.setTabEnabled(i, not new)
        self.b_del.setVisible(not new and self.main.can("delete"))
        self.b_save.setVisible(self.can_edit)
        self._si_auto.clear()
        if self.can_edit:
            self._auto_si()
        self._original = self._collect()
        self._refresh_lists()

    def _auto_si(self):
        """Empty Sinhala names: show the program's version (written from the English name), marked for checking."""
        from . import sinhala
        name_si = sinhala.project_si(self.f["name"].text())
        for k, val in (("name_si", name_si), ("short_name_si", None)):
            w = self.f[k]
            if w.text().strip() and k not in self._si_auto:
                continue
            if k == "short_name_si":
                val = sinhala.short_si(self.f["name_si"].text().strip() or name_si)
            w.setText(val or "")
            w.setCursorPosition(0)
            (self._si_auto.add if val else self._si_auto.discard)(k)
            self._mark_si(k)

    def _mark_si(self, k):
        auto = k in self._si_auto
        self.guide.set_check(self.f[k], auto)          # light blue: written by the program – check it
        self.f[k].setToolTip("Written in Sinhala by the program from the English name – check it, then save"
                             if auto else "")

    def _refresh_lists(self):
        if not self.pid:
            return
        m = self.main
        self.cab_table.set_rows([c for c in m.cabinet if c.get("project_id") == self.pid])
        self.cadre_table.set_rows([c for c in m.cadre if c.get("project_id") == self.pid])
        self.staff_table.set_rows([e for e in m.employees_all if e.get("project_id") == self.pid])

    def _collect(self):
        d = {}
        for k, w in self.f.items():
            if isinstance(w, DateField):
                d[k] = w.value()
            elif isinstance(w, QPlainTextEdit):
                d[k] = w.toPlainText().strip() or None
            elif hasattr(w, "setCurrentIndex"):
                d[k] = combo_value(w)
            else:
                d[k] = w.text().strip() or None
        return d

    def _save(self) -> bool:
        d = self._collect()
        if not self.guide.require():
            return False
        if d.get("closing_date") != self._original.get("closing_date"):
            d["closing_source"] = f"Entered by {self.db.user}"
        try:
            self.pid = self.db.save_project({**d, "id": self.pid})
        except Exception as e:  # noqa: BLE001
            self.db.conn.rollback()
            error(self, "Not saved", e)
            return False
        self.main.reload()
        self.p = self.db.get_project(self.pid) or {}
        self.docs.set_owner(self.pid)
        self._load()
        self.main.toast("Project saved")
        return True

    def reject(self):
        if self.can_edit and self._collect() != self._original:
            if ask(self, "Unsaved changes", "Save the changes to this project?", yes="Save"):
                if not self._save():
                    return
            elif not ask(self, "Discard changes", "Close without saving?", yes="Discard", danger=True):
                return
        super().reject()

    def _delete(self):
        if not ask(self, "Delete project", f"Delete <b>{self.p.get('name')}</b> with its Cabinet decisions and cadre?",
                   yes="Delete", danger=True):
            return
        try:
            self.db.delete_project(self.pid)
        except Exception as e:  # noqa: BLE001
            info(self, "Not deleted", str(e), kind="warning")
            return
        self.main.reload()
        self._original = self._collect()
        super().reject()

    def _after(self):
        self.main.reload()
        self.p = self.db.get_project(self.pid) or self.p
        cur = self.tabs.currentIndex()
        self._load()
        self.tabs.setCurrentIndex(cur)

    def _edit_cabinet(self, row):
        if CabinetDialog(self.main, row, project_id=self.pid).exec():
            self._after()

    def _del_cabinet(self, row):
        if ask(self, "Delete", f"Delete Cabinet decision <b>{row.get('ref_no') or ''}</b>?", yes="Delete", danger=True):
            self.db.delete_cabinet(row["id"])
            self._after()

    def _edit_cadre(self, row):
        if CadreDialog(self.main, row, project_id=self.pid).exec():
            self._after()

    def _del_cadre(self, row):
        if ask(self, "Delete", f"Delete the cadre line <b>{row.get('designation')}</b>?", yes="Delete", danger=True):
            self.db.delete_cadre(row["id"])
            self._after()


# ======================================================================================
class _RecordDialog(AppDialog):
    """Shared save / documents frame for Cabinet decisions and circulars."""
    owner_type = ""

    def _docs_area(self, rid):
        self.docs = DocumentsPanel(self.main, self.owner_type, rid, can_edit=self.can_edit,
                                   default_type="Cabinet decision" if self.owner_type == "cabinet" else "Circular")
        self.docs.setMinimumHeight(170)
        return self.docs


class CabinetDialog(_RecordDialog):
    owner_type = "cabinet"

    def __init__(self, main, row=None, project_id=None):
        super().__init__(main, "Cabinet decision", "Decision of the Cabinet of Ministers on a project's period, cost or "
                         "staff.", icon="certificate", key="cabinet", size=(820, 680))
        self.main, self.db, self.row = main, main.db, dict(row or {})
        self.can_edit = main.can("edit_library")
        r = self.row
        g = FormGrid(2)
        self.project = g.add("Project", combo(_project_items(main, "All projects / general"), blank=False,
                                              current=r.get("project_id") or project_id or 0), span=2)
        self.ref = g.add("Decision No. *", QLineEdit(r.get("ref_no") or ""),
                         tip="The decision number – or at least the decision date")
        self.ref.setPlaceholderText("e.g. 24/1234/601/045")
        self.date = g.add("Decision date", DateField())
        self.date.set_value(r.get("decision_date"))
        self.subject = g.add("Subject", QLineEdit(r.get("subject") or ""), span=2)
        self.until = g.add("Project period until", DateField(),
                           tip="The project completion date this decision approves. The latest one becomes the "
                               "project closing date used for extensions.")
        self.until.set_value(r.get("approved_until"))
        self.cost = g.add("Approved cost", QLineEdit(r.get("approved_cost") or ""))
        self.notes = g.add("Notes", QPlainTextEdit(r.get("notes") or ""), span=2)
        self.notes.setFixedHeight(70)
        self.body.addLayout(g)
        self.body.addWidget(QLabel("<b>Documents</b> – the Cabinet paper and the decision"))
        self.body.addWidget(self._docs_area(r.get("id")), 1)
        for w in (self.ref, self.subject, self.cost):
            w.setReadOnly(not self.can_edit)
        self.notes.setReadOnly(not self.can_edit)
        self.project.setEnabled(self.can_edit)
        for w in (self.date, self.until):
            w.set_read_only(not self.can_edit)
        self.add_button("Close" if not self.can_edit else "Cancel", slot=self.reject)
        if self.can_edit:
            self.add_button("Save", "save", kind="primary", slot=self._save, default=True)
        self.guide.track(self.ref, "Decision No. (or the decision date)", rule=lambda: bool(
            self.ref.text().strip() or self.date.value()))
        self.guide.track(self.date, "Decision date", required=False)

    def _save(self):
        if not self.guide.require():
            return
        d = {"id": self.row.get("id"), "project_id": self.project.currentData() or None, "ref_no": self.ref.text(),
             "decision_date": self.date.value(), "subject": self.subject.text(), "approved_until": self.until.value(),
             "approved_cost": self.cost.text(), "notes": self.notes.toPlainText()}
        try:
            rid = self.db.save_cabinet(d)
        except Exception as e:  # noqa: BLE001
            self.db.conn.rollback()
            error(self, "Not saved", e)
            return
        if not self.row.get("id"):
            self.row["id"] = rid
            self.docs.set_owner(rid)
            self.main.toast("Cabinet decision saved – you can attach the documents now")
            return
        self.accept()

    def reject(self):
        if self.row.get("id") and self.can_edit and not self.result():
            self.accept()          # saved earlier in this window: let the caller refresh
            return
        super().reject()


class CadreDialog(AppDialog):
    def __init__(self, main, row=None, project_id=None):
        super().__init__(main, "Approved cadre", "Posts approved by the Department of Management Services (MSD / DMS).",
                         icon="people", size=(640, 440), resizable=False)
        self.main, self.db, self.row = main, main.db, row or {}
        r = self.row
        g = FormGrid(1)
        self.project = g.add("Project", combo(_project_items(main), blank=False,
                                              current=r.get("project_id") or project_id))
        self.desig = g.add("Designation *", combo(self.db.distinct("designation"), editable=True,
                                                  current=r.get("designation")))
        self.approved = g.add("Approved posts", QSpinBox())
        self.approved.setRange(0, 999)
        self.approved.setValue(int(r.get("approved") or 1))
        self.ref = g.add("MSD / DMS approval ref.", QLineEdit(r.get("approval_ref") or ""))
        self.adate = g.add("Approved on", DateField())
        self.adate.set_value(r.get("approval_date"))
        self.valid = g.add("Valid until", DateField())
        self.valid.set_value(r.get("valid_until"))
        self.notes = g.add("Notes", QLineEdit(r.get("notes") or ""))
        self.body.addLayout(g)
        self.body.addStretch(1)
        self.add_button("Cancel", slot=self.reject)
        if main.can("edit_projects"):
            self.add_button("Save", "save", kind="primary", slot=self._save, default=True)

    def _save(self):
        if not self.guide.require():
            return
        try:
            self.db.save_cadre({"id": self.row.get("id"), "project_id": self.project.currentData(),
                                "designation": combo_value(self.desig), "approved": self.approved.value(),
                                "approval_ref": self.ref.text(), "approval_date": self.adate.value(),
                                "valid_until": self.valid.value(), "notes": self.notes.text()})
        except Exception as e:  # noqa: BLE001
            self.db.conn.rollback()
            error(self, "Not saved", e)
            return
        self.accept()


class CircularDialog(_RecordDialog):
    owner_type = "circular"

    def __init__(self, main, row=None):
        super().__init__(main, "Circular", "MSD / DMS, Public Administration, Treasury or NWSDB circular.",
                         icon="library", key="circular", size=(900, 760))
        self.main, self.db, self.row = main, main.db, dict(row or {})
        self.can_edit = main.can("edit_library")
        r = self.row
        top = QHBoxLayout()
        g = FormGrid(1)
        self.number = g.add("Circular No. *", QLineEdit(r.get("number") or ""),
                            tip="The circular number – or at least its subject")
        self.number.setPlaceholderText("e.g. MSD 02/2024")
        self.issuer = g.add("Issued by", combo(logic.ISSUERS, editable=True, current=r.get("issued_by")))
        self.idate = g.add("Date", DateField())
        self.idate.set_value(r.get("issue_date"))
        self.subject = g.add("Subject", QLineEdit(r.get("subject") or ""))
        self.category = g.add("Category", combo(logic.CIRCULAR_CATEGORIES, editable=True, current=r.get("category")))
        self.status = g.add("Status", combo(logic.CIRCULAR_STATUS, blank=False, current=r.get("status") or "In force"))
        self.superseded = g.add("Superseded by", QLineEdit(r.get("superseded_by") or ""))
        self.summary = g.add("Summary", QPlainTextEdit(r.get("summary") or ""))
        self.summary.setPlaceholderText("Key points – e.g. maximum extension period, age limit, approvals needed…")
        self.summary.setFixedHeight(110)
        top.addLayout(g, 3)
        from .db import scope_ids
        right = QVBoxLayout()
        right.addWidget(QLabel("<b>Applies to</b>"))
        self.applies = ProjectChecklist(main.visible_projects(), scope_ids(r.get("project_ids")),
                                        all_label="All project staff")
        right.addWidget(self.applies, 1)
        top.addLayout(right, 2)
        self.body.addLayout(top)
        self.body.addWidget(QLabel("<b>Documents</b> – the circular (PDF) and annexes"))
        self.body.addWidget(self._docs_area(r.get("id")), 1)
        for w in (self.number, self.subject, self.superseded):
            w.setReadOnly(not self.can_edit)
        self.summary.setReadOnly(not self.can_edit)
        for w in (self.issuer, self.category, self.status, self.applies):
            w.setEnabled(self.can_edit)
        self.idate.set_read_only(not self.can_edit)
        self.add_button("Close" if not self.can_edit else "Cancel", slot=self.reject)
        if self.can_edit:
            self.add_button("Save", "save", kind="primary", slot=self._save, default=True)
        self.guide.track(self.number, "Circular No. (or the subject)", rule=lambda: bool(
            self.number.text().strip() or self.subject.text().strip()))
        self.guide.track(self.subject, "Subject", required=False)

    def _save(self):
        if not self.guide.require():
            return
        d = {"id": self.row.get("id"), "number": self.number.text(), "issued_by": combo_value(self.issuer),
             "issue_date": self.idate.value(), "subject": self.subject.text(), "category": combo_value(self.category),
             "status": self.status.currentData(), "superseded_by": self.superseded.text(),
             "project_ids": self.applies.selected(), "summary": self.summary.toPlainText()}
        try:
            rid = self.db.save_circular(d)
        except Exception as e:  # noqa: BLE001
            self.db.conn.rollback()
            error(self, "Not saved", e)
            return
        if not self.row.get("id"):
            self.row["id"] = rid
            self.docs.set_owner(rid)
            self.main.toast("Circular saved – you can attach the PDF now")
            return
        self.accept()

    def reject(self):
        if self.row.get("id") and self.can_edit and not self.result():
            self.accept()
            return
        super().reject()
