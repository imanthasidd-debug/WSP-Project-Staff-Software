"""Fill the Sinhala names and designations of every active staff member who has none, after a check.

Designations are listed once each (the Sinhala given applies to everyone with that designation); names are listed
per staff member. Everything is written by the program and can be corrected in the lists before saving."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QTabWidget

from . import sinhala, theme
from .dialogs import AppDialog, error


def _table(headers, widths):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setWordWrap(False)
    hh = t.horizontalHeader()
    for i, w in enumerate(widths):
        if w:
            t.setColumnWidth(i, w)
        else:
            hh.setSectionResizeMode(i, QHeaderView.Stretch)
    return t


def _ro(text):
    it = QTableWidgetItem(text or "")
    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
    return it


def _edit(text, auto):
    it = QTableWidgetItem(text or "")
    if auto and text:
        it.setBackground(QColor(theme.BANNER_INFO_BG))
        it.setToolTip("Written by the program – double-click to correct")
    return it


class SinhalaFillDialog(AppDialog):
    def __init__(self, main):
        super().__init__(main, "Fill Sinhala details", "Sinhala names and designations for the letters, written from "
                         "the English records. Check them, correct any in the lists, then save.", icon="sync",
                         key="sinhala_fill", size=(980, 680))
        self.main, self.db = main, main.db
        emps = [e for e in self.db.list_employees() if (e.get("status") or "Active") == "Active"
                and main.in_scope(e.get("project_id")) and (not e.get("name_si") or not e.get("designation_si"))]
        self.rows = emps
        note = QLabel("Light blue entries were written by the program. Common names, designations and places come "
                      "from the program's lists; others are spelt by sound, so read them before saving. Double-click "
                      "an entry to correct it.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        self.body.addWidget(note)
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        self.body.addWidget(tabs, 1)

        # designations, once each
        need = sorted({(e.get("designation") or "").strip() for e in emps if not e.get("designation_si")
                       and (e.get("designation") or "").strip()}, key=str.lower)
        self.t_des = _table(["Designation", "Staff", "Designation in Sinhala"], [300, 60, 0])
        for d in need:
            n = sum(1 for e in emps if (e.get("designation") or "").strip() == d and not e.get("designation_si"))
            known = self.db.sinhala_designation(d)
            val = known or sinhala.designation_si(d)
            r = self.t_des.rowCount()
            self.t_des.insertRow(r)
            self.t_des.setItem(r, 0, _ro(d))
            self.t_des.setItem(r, 1, _ro(str(n)))
            self.t_des.setItem(r, 2, _edit(val, not known))
        tabs.addTab(self.t_des, f"Designations ({len(need)})")

        # names, per staff member
        self.name_rows = [e for e in emps if not e.get("name_si")]
        self.t_name = _table(["Emp. No.", "Name", "Designation", "Name in Sinhala"], [90, 220, 220, 0])
        for e in self.name_rows:
            r = self.t_name.rowCount()
            self.t_name.insertRow(r)
            self.t_name.setItem(r, 0, _ro(e.get("emp_no")))
            self.t_name.setItem(r, 1, _ro(e.get("name")))
            self.t_name.setItem(r, 2, _ro(e.get("designation")))
            self.t_name.setItem(r, 3, _edit(sinhala.name_si(e.get("name")), True))
        tabs.addTab(self.t_name, f"Names ({len(self.name_rows)})")
        if not need:
            tabs.setCurrentIndex(1)

        self.add_button("Cancel", slot=self.reject)
        self.add_button("Save all", "save", kind="primary", slot=self._save, default=True)

    def _save(self):
        des = {}
        for r in range(self.t_des.rowCount()):
            v = (self.t_des.item(r, 2).text() or "").strip()
            if v:
                des[self.t_des.item(r, 0).text()] = v
        names = {}
        for r, e in enumerate(self.name_rows):
            v = (self.t_name.item(r, 3).text() or "").strip()
            if v:
                names[e["id"]] = v
        n = 0
        try:
            for e in self.rows:
                upd = {}
                if e["id"] in names:
                    upd["name_si"] = names[e["id"]]
                d = (e.get("designation") or "").strip()
                if not e.get("designation_si") and d in des:
                    upd["designation_si"] = des[d]
                if upd:
                    upd["id"] = e["id"]
                    self.db.save_employee(upd, action="Sinhala details filled", commit=False)
                    n += 1
            self.db.conn.commit()
        except Exception as ex:  # noqa: BLE001
            self.db.conn.rollback()
            error(self, "Not saved", ex)
            return
        self.main.toast(f"Sinhala details saved for {n} staff member{'s' if n != 1 else ''}")
        self.accept()
        self.main.reload()
