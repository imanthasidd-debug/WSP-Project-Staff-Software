"""Staff Register: every staff member with contract state, filters, bulk extension and export."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFileDialog, QMenu

from .. import logic, theme
from ..widgets import DataTable, glyph_icon, icon_button
from . import DrillChip, Page, fill_combo, search_box

COLUMNS = [
    ("emp_no", "Emp. No.", "text"), ("name", "Name", "text"), ("designation", "Designation", "text"),
    ("_project_short", "Project / cost centre", "text"), ("work_place", "Work place", "text"),
    ("pmu_om", "PMU / O&M", "text"), ("nic", "NIC", "nic"), ("dob", "Date of birth", "date"),
    ("_age", "Age", "int"), ("duty_report_date", "Duty reported", "date"), ("_service", "Service (yrs)", "num"),
    ("contract_end", "Contract until", "date"), ("_days_left", "Days left", "days"), ("_state", "Contract", "chip"),
    ("_ext", "Extension", "chip"), ("status", "Status", "chip"), ("_project_close", "Project closes", "date"),
    ("_limit", "Age-limit date", "date"), ("personal_file_no", "Personal file", "text"),
    ("appointment_basis", "Basis", "text"), ("_cc", "Cost centre", "text"), ("_flags", "", "flags"),
]
HIDDEN = ("dob", "_service", "status", "_limit", "personal_file_no", "appointment_basis", "_cc", "work_place")

SHOW = [
    ("active", "Active staff"), ("all", "All records (incl. left)"), ("left", "Left / not active"),
    ("due30", "Contract ends ≤ 30 days"), ("due90", "Contract ends in 31–90 days"), ("expired", "Contract expired"),
    ("noend", "No contract end date"), ("ext", "Extension in progress"), ("age", "Age limit within 12 months"),
    ("pastlimit", "Contract past the age limit"), ("beyond", "Past project closing date"), ("issues", "Data to correct"),
]


def _show_pred(key):
    act = lambda e: e.get("status") == "Active"  # noqa: E731
    return {
        "active": act, "all": lambda e: True, "left": lambda e: not act(e),
        "due30": lambda e: e["_state"] == "Expires ≤ 30 days", "due90": lambda e: e["_state"] == "Expiring soon",
        "expired": lambda e: e["_state"] == "Expired", "noend": lambda e: e["_state"] == "No end date",
        "ext": lambda e: e.get("_ext") in logic.EXT_OPEN, "age": lambda e: e["_age_soon"],
        "pastlimit": lambda e: act(e) and e["_past_limit"], "beyond": lambda e: act(e) and e["_beyond_project"],
        "issues": lambda e: act(e) and bool(e["_issues"]),
    }[key]


class StaffPage(Page):
    def __init__(self, main):
        super().__init__(main)
        bar = self.toolbar()
        self.search = search_box("Search name, Emp. No., NIC, file No., designation, work place…")
        self.search.textChanged.connect(lambda t: self.table.proxy.set_text(t))
        bar.addWidget(self.search, 2)
        self.f_show = QComboBox()
        for k, t in SHOW:
            self.f_show.addItem(t, k)
        self.f_show.currentIndexChanged.connect(self._apply)
        bar.addWidget(self.f_show)
        self.f_desig = QComboBox()
        self.f_desig.setMinimumWidth(190)
        self.f_desig.currentIndexChanged.connect(self._apply)
        bar.addWidget(self.f_desig)
        self.f_pmu = QComboBox()
        fill_combo(self.f_pmu, logic.PMU_OM, "PMU & O&M")
        self.f_pmu.currentIndexChanged.connect(self._apply)
        bar.addWidget(self.f_pmu)
        bar.addStretch(1)

        bar2 = self.toolbar()
        self.drill = DrillChip()
        self.drill.cleared.connect(self._clear_drill)
        bar2.addWidget(self.drill)
        bar2.addStretch(1)
        self.b_open = icon_button("Open", "person")
        self.b_open.clicked.connect(self._open_sel)
        self.b_ext = icon_button("Extend selected…", "contract", primary=True,
                                 tooltip="Prepare contract extension requests for the selected staff")
        self.b_ext.clicked.connect(self._extend)
        self.b_export = icon_button("Export", "export", tooltip="Save the list as shown to Excel")
        self.b_export.clicked.connect(self._export)
        self.b_import = icon_button("Import Excel…", "import", tooltip="Add or update staff from an Excel staff list")
        self.b_import.clicked.connect(lambda: main.import_excel())
        for b in (self.b_open, self.b_ext, self.b_export, self.b_import):
            bar2.addWidget(b)

        self.table = DataTable(COLUMNS, table_id="staff", hidden=HIDDEN, stretch_key=None,
                               widths={"name": 190, "designation": 210, "_project_short": 200, "emp_no": 86,
                                       "_age": 50, "pmu_om": 80, "_ext": 130, "_state": 150, "work_place": 160},
                               empty_title="No staff to show", empty_text="Change the filters or import the staff list.")
        self.table.activated.connect(lambda r: main.open_employee(r["id"], nav_ids=[x["id"] for x in self.table.visible_rows()]))
        self.table.selection_changed.connect(self._buttons)
        self.table.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.table.customContextMenuRequested.connect(self._menu)
        self.lay.addWidget(self.table, 1)
        self._drill_pred = None

    def refresh(self):
        m = self.main
        self.table.model.mask_nic = not m.can("view_personal")
        fill_combo(self.f_desig, sorted({e.get("designation") for e in m.employees if e.get("designation")}),
                   "All designations")
        self.table.set_rows(m.employees)
        self._apply()
        self.b_ext.setVisible(m.can("ext_create"))
        self.b_import.setVisible(m.can("import"))

    def set_drill(self, title, predicate):
        self._drill_pred = predicate
        self.drill.set(title)
        self._show(1)                       # all records – the link decides which
        self.search.clear()
        self._apply()

    def _show(self, index):
        """Chooses what is shown, without a designation or PMU filter left from before."""
        for box, i in ((self.f_show, index), (self.f_desig, 0), (self.f_pmu, 0)):
            box.blockSignals(True)
            box.setCurrentIndex(i)
            box.blockSignals(False)

    def show_active(self):
        self._drill_pred = None
        self.drill.hide()
        self._show(0)
        self.search.clear()
        self._apply()

    def find(self, text):
        """Lists the staff the text matches, also those who have left when no active one matches."""
        self.show_active()
        self.search.setText(text)
        if not self.table.visible_rows():
            self._show(1)
            self._apply()

    def _clear_drill(self):
        self._drill_pred = None
        self.drill.hide()
        self.f_show.setCurrentIndex(0)
        self._apply()

    def _apply(self, *_):
        show = _show_pred(self.f_show.currentData() or "active")
        desig, pmu, drill = self.f_desig.currentData(), self.f_pmu.currentData(), self._drill_pred
        self.table.proxy.set_predicate(lambda e: show(e) and (not desig or e.get("designation") == desig)
                                       and (not pmu or e.get("pmu_om") == pmu) and (not drill or drill(e)))
        self._buttons()

    def _buttons(self):
        sel = self.table.selected_rows()
        self.b_open.setEnabled(len(sel) == 1)
        self.b_ext.setEnabled(bool(sel))
        self.b_ext.setText(f"Extend {len(sel)} selected…" if len(sel) > 1 else "Extend selected…")

    def _open_sel(self):
        sel = self.table.selected_rows()
        if sel:
            self.main.open_employee(sel[0]["id"], nav_ids=[x["id"] for x in self.table.visible_rows()])

    def _extend(self):
        sel = self.table.selected_rows()
        if len(sel) == 1:
            self.main.open_extension(None, sel[0]["id"])
        elif sel:
            self.main.bulk_extend([e["id"] for e in sel])

    def _menu(self, pos):
        sel = self.table.selected_rows()
        if not sel:
            return
        m = QMenu(self)
        if len(sel) == 1:
            e = sel[0]
            m.addAction(glyph_icon("person", theme.LINK), "Open profile", lambda: self.main.open_employee(e["id"]))
            m.addAction(glyph_icon("contract", theme.LINK), "Contracts && extensions",
                        lambda: self.main.open_employee(e["id"], tab="contracts"))
            m.addAction(glyph_icon("attach", theme.LINK), "Documents", lambda: self.main.open_employee(e["id"], tab="documents"))
        if self.main.can("ext_create"):
            m.addSeparator()
            m.addAction(glyph_icon("contract", theme.LINK), f"Prepare extension for {len(sel)} selected…", self._extend)
        m.addSeparator()
        m.addAction(glyph_icon("copy", theme.LINK), "Copy rows (Ctrl+C)", self.table.copy_selection)
        m.exec(self.table.table.viewport().mapToGlobal(pos))

    def _export(self):
        from .. import exporter
        rows = self.table.visible_rows()
        path, _ = QFileDialog.getSaveFileName(self, "Export staff list", exporter.default_name("Staff list"),
                                              "Excel workbook (*.xlsx)")
        if not path:
            return
        cols = [c for c in self.table.visible_columns() if c[2] != "flags"]
        title = "Project staff" + (f" – {self.drill.lbl.text()[9:]}" if self.drill.isVisible() else
                                   f" – {self.f_show.currentText()}")
        try:
            exporter.export_table(path, title, cols, rows, mask_nic=not self.main.can("view_personal"),
                                  subtitle=self.main.f_proj.currentText())
        except Exception as e:  # noqa: BLE001
            from ..dialogs import error
            error(self, "Export failed", e)
            return
        self.main.db.audit("Exported", "report", None, f"Staff list ({len(rows)} rows) → {path}")
        self.main.toast(f"{len(rows)} staff exported", open_path=path)
