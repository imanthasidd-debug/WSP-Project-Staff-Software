"""Type the Sinhala names and designations of every active staff member who has none, in one list.

The program does not translate. Designations are listed once each (the Sinhala typed applies to everyone in the row,
and one already typed for other staff with the designation is shown, light blue, to check); names are listed per
staff member and left empty for the officer to type. With "show all", each different Sinhala saved for a designation
is a row of its own, so correcting one does not change the others.

"Fill from a list…" reads a prepared Excel list (Emp. No., Name and Name in Sinhala; optionally Designation and
Designation in Sinhala): it fills only empty boxes, light blue, for the officer to check and correct before saving.
A Sinhala name already in the program is never replaced from a list."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
import html
import os

from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHeaderView, QLabel, QTableWidget, QTableWidgetItem,
                               QTabWidget)

from . import importer, logic, theme
from .dialogs import AppDialog, ask, error, info

LIST_TIP = "From the list – check it; double-click to correct"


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


def _edit(text, copied=False):
    it = QTableWidgetItem(text or "")
    if copied and text:
        it.setBackground(QColor(theme.BANNER_INFO_BG))
        it.setToolTip("Typed earlier for other staff with this designation – double-click to change")
    elif not text:
        it.setBackground(QColor(theme.FILL_NEED_BG))
        it.setToolTip("Double-click to type it in Sinhala")
    return it


class SinhalaFillDialog(AppDialog):
    """`show_all`: every active staff member, to check and correct Sinhala already saved (else only those missing)."""

    def __init__(self, main, show_all=False):
        super().__init__(main, "Sinhala names and designations", "Type the Sinhala names and designations used in "
                         "the Sinhala letters, then save. Rows left empty are not changed.", icon="edit",
                         key="sinhala_fill", size=(980, 680))
        self.main, self.db, self.show_all = main, main.db, show_all
        active = [e for e in self.db.list_employees() if (e.get("status") or "Active") == "Active"
                  and main.in_scope(e.get("project_id"))]
        emps = active if show_all else [e for e in active if not e.get("name_si") or not e.get("designation_si")]
        self.rows = emps
        note = QLabel("Double-click a box to type in it or correct it. <b>Amber</b> boxes are empty. <b>Light blue</b> "
                      "boxes were filled from a list (<b>Fill from a list…</b>), or typed earlier for other staff with "
                      "the same designation – check them. The program does not translate: each name is as typed.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        self.body.addWidget(note)
        self.all_box = QCheckBox("Show every active staff member, to check or correct Sinhala already saved")
        self.all_box.setChecked(show_all)
        self.all_box.toggled.connect(self._show_all)
        self.body.addWidget(self.all_box)
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        self.body.addWidget(tabs, 1)

        # designations: one row for each designation and the Sinhala saved for it (none, when only those missing
        # are listed); what is typed in a row applies to the staff in that row
        self.des_groups = {}
        for e in emps:
            d, si = (e.get("designation") or "").strip(), (e.get("designation_si") or "").strip()
            if d and (show_all or not si):
                self.des_groups.setdefault((d, si), []).append(e)
        self.des_keys = sorted(self.des_groups, key=lambda k: (k[0].lower(), k[1]))
        self.t_des = _table(["Designation", "Staff", "Designation in Sinhala"], [300, 60, 0])
        for d, si in self.des_keys:
            known = si or self.db.sinhala_designation(d) or ""
            r = self.t_des.rowCount()
            self.t_des.insertRow(r)
            self.t_des.setItem(r, 0, _ro(d))
            self.t_des.setItem(r, 1, _ro(str(len(self.des_groups[(d, si)]))))
            self.t_des.setItem(r, 2, _edit(known, copied=bool(known) and not si))
        tabs.addTab(self.t_des, f"Designations ({len(self.des_keys)})")

        # names, per staff member
        self.name_rows = emps if show_all else [e for e in emps if not e.get("name_si")]
        self.t_name = _table(["Emp. No.", "Name", "Designation", "Name in Sinhala"], [90, 220, 220, 0])
        for e in self.name_rows:
            r = self.t_name.rowCount()
            self.t_name.insertRow(r)
            self.t_name.setItem(r, 0, _ro(e.get("emp_no")))
            self.t_name.setItem(r, 1, _ro(e.get("name")))
            self.t_name.setItem(r, 2, _ro(e.get("designation")))
            self.t_name.setItem(r, 3, _edit(e.get("name_si") or ""))
        tabs.addTab(self.t_name, f"Names ({len(self.name_rows)})")
        if not self.des_keys:
            tabs.setCurrentIndex(1)
        self._changed = False

        for t, col in ((self.t_des, 2), (self.t_name, 3)):
            t.itemChanged.connect(lambda it, col=col: self._typed(it, col))
        self.tabs = tabs
        self.watch_unsaved()                    # ask before closing with changes not saved
        self.add_button("Fill from a list…", "import", slot=self._fill_from_list, left=True)
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Save all", "save", kind="primary", slot=self._save, default=True)

    def _show_all(self, on):
        """Opens the list again with (or without) the staff who already have their Sinhala details."""
        if self._changed and not ask(self, "Sinhala details", "What you typed in this list is not saved yet and "
                                     "will be lost. Open the other list anyway?", yes="Open without saving",
                                     danger=True):
            self.all_box.blockSignals(True)
            self.all_box.setChecked(not on)
            self.all_box.blockSignals(False)
            return
        self.mark_saved()                       # already asked: close without asking again
        self.reject()
        SinhalaFillDialog(self.main, show_all=on).exec()

    # ------------------------------------------------------------------ prepared list
    def _fill_from_list(self, path=None):
        """Fills the empty boxes from a prepared Excel list, light blue to check. Nothing is saved until Save all."""
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "List of Sinhala names", os.path.expanduser("~"),
                                                  "Excel (*.xlsx *.xlsm)")
        if not path:
            return None
        try:
            lst = importer.sinhala_list(path)
        except Exception as e:  # noqa: BLE001
            error(self, "List not read", e)
            return None
        res = self.fill(lst)
        lines = [f"<b>{res['filled']}</b> name(s) and <b>{res['des_filled']}</b> designation(s) filled in, "
                 "light blue. Check each one and correct any by double-clicking it, then press <b>Save all</b>."]
        if res["same"]:
            lines.append(f"{res['same']} were already the same.")
        if res["kept"]:
            lines.append(f"{res['kept']} staff member(s) already have a different Sinhala name in the program – it "
                         "was kept (correct it in the box if the list is right).")
        if res["have"]:
            lines.append(f"{res['have']} staff member(s) in the list already have a Sinhala name and are not shown "
                         "here (tick <b>Show every active staff member</b> to see them).")
        if res["not_found"]:
            shown = ", ".join(html.escape(x) for x in res["not_found"][:8])
            more = f" and {len(res['not_found']) - 8} more" if len(res["not_found"]) > 8 else ""
            lines.append(f"{len(res['not_found'])} line(s) of the list match no active staff member here: {shown}{more}.")
        if res["skipped"]:
            lines.append(f"{len(res['skipped'])} cell(s) were not in Sinhala letters and were left out.")
        info(self, "Filled from the list", "<br><br>".join(lines), kind="success" if res["filled"] else "info")
        if res["filled"]:
            self.tabs.setCurrentWidget(self.t_name)
        elif res["des_filled"]:
            self.tabs.setCurrentWidget(self.t_des)
        return res

    def fill(self, lst: dict) -> dict:
        res = {"filled": 0, "des_filled": 0, "same": 0, "kept": 0, "have": 0, "not_found": [],
               "skipped": lst.get("skipped") or []}
        by_no, by_name = {}, {}
        for x in lst["names"]:
            if x.get("emp_no"):
                by_no.setdefault(x["emp_no"], x)
            elif x.get("name"):
                by_name.setdefault(x["name"].upper(), x)
        used = set()
        self.t_name.blockSignals(True)
        try:
            for r, e in enumerate(self.name_rows):
                x = by_no.get(logic.clean_emp_no(e.get("emp_no")) or "") or by_name.get((e.get("name") or "").upper())
                if not x:
                    continue
                used.add(id(x))
                it = self.t_name.item(r, 3)
                cur = it.text().strip()
                if not cur:
                    it.setText(x["name_si"])
                    it.setBackground(QColor(theme.BANNER_INFO_BG))
                    it.setToolTip(LIST_TIP)
                    res["filled"] += 1
                elif cur == x["name_si"]:
                    res["same"] += 1
                else:
                    res["kept"] += 1
        finally:
            self.t_name.blockSignals(False)
        self.t_des.blockSignals(True)
        try:
            for r, (d, _si) in enumerate(self.des_keys):
                v = lst["designations"].get(d.lower())
                it = self.t_des.item(r, 2)
                if v and not it.text().strip():
                    it.setText(v)
                    it.setBackground(QColor(theme.BANNER_INFO_BG))
                    it.setToolTip(LIST_TIP)
                    res["des_filled"] += 1
        finally:
            self.t_des.blockSignals(False)
        # the lines of the list not used here: staff who already have a Sinhala name, or numbers not found
        known = {logic.clean_emp_no(e.get("emp_no")): e for e in self.db.list_employees() if e.get("emp_no")}
        for x in lst["names"]:
            if id(x) in used:
                continue
            e = known.get(x.get("emp_no") or "")
            if e and e.get("name_si") and not self.show_all:
                res["have"] += 1
            else:
                res["not_found"].append(x.get("emp_no") or x.get("name") or f"row {x.get('row')}")
        if res["filled"] or res["des_filled"]:
            self._changed = True
        return res

    def _typed(self, it, col):
        """A box typed in is no longer amber (or light blue)."""
        if it.column() == col:
            self._changed = True
            t = it.tableWidget()
            t.blockSignals(True)
            it.setBackground(QColor(0, 0, 0, 0) if it.text().strip() else QColor(theme.FILL_NEED_BG))
            it.setToolTip("" if it.text().strip() else "Double-click to type it in Sinhala")
            t.blockSignals(False)

    def _save(self):
        des = {}                    # staff id -> Sinhala designation typed in their row
        for r, key in enumerate(self.des_keys):
            v = (self.t_des.item(r, 2).text() or "").strip()
            if v and v != key[1]:
                des.update({e["id"]: v for e in self.des_groups[key]})
        names = {}
        for r, e in enumerate(self.name_rows):
            v = (self.t_name.item(r, 3).text() or "").strip()
            if v and v != (e.get("name_si") or ""):
                names[e["id"]] = v
        n = 0
        try:
            for e in self.rows:
                upd = {}
                if e["id"] in names:
                    upd["name_si"] = names[e["id"]]
                if e["id"] in des:
                    upd["designation_si"] = des[e["id"]]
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


def open_list(main):
    """Data & work page action: the staff members who have no Sinhala name or designation, to type them in."""
    d = SinhalaFillDialog(main)
    if d.rows:
        d.exec()
    else:
        from .dialogs import ask
        if ask(main, "Sinhala details", "Every active staff member already has a Sinhala name and designation. "
               "Show them all, to check or correct?", yes="Show all"):
            SinhalaFillDialog(main, show_all=True).exec()
