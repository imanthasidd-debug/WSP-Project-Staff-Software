"""Excel import preview: shows what will be added, updated and corrected before anything is written."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog, QLabel, QProgressDialog, QTabWidget

from . import importer, theme
from .dialogs import AppDialog, ask, error, info, open_file
from .widgets import Banner, DataTable

KIND = {"new": "New record", "update": "Will update", "same": "No change", "duplicate": "Typed twice"}


class ImportDialog(AppDialog):
    def __init__(self, main, path=None):
        super().__init__(main, "Import staff list from Excel", "", icon="import", key="import", size=(1180, 760))
        self.main, self.db = main, main.db
        self.plan = None
        self.path = path or self._ask_path()
        if not self.path:
            self._abort = True
            return
        self._abort = False
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            wb = importer.read_workbook(self.path)
            self.plan = importer.analyse(self.db, wb)
        except Exception as e:  # noqa: BLE001
            QGuiApplication.restoreOverrideCursor()
            error(main, "The Excel file could not be read", e)
            self._abort = True
            return
        QGuiApplication.restoreOverrideCursor()
        p = self.plan
        c = p["counts"]
        new_proj = [x for x in p["projects"].values() if not x.get("existing")]
        self.set_title("Import staff list from Excel",
                       f"{os.path.basename(self.path)} · sheet '{wb['sheet']}' · headings on row {wb['header_row']} · "
                       f"{len(wb['rows'])} staff rows")

        parts = [(theme.TEAL, c.get("new", 0), "new staff"), (theme.PRIMARY, c.get("update", 0), "updated"),
                 (theme.MUTED, c.get("same", 0), "unchanged"), (theme.INDIGO, len(new_proj), "new projects"),
                 (theme.AMBER, p["fixes"], "corrections made"),
                 (theme.MUTED, p.get("duplicates", 0), "rows typed twice (merged)"),
                 (theme.ORANGE, p["issues"], "rows to check")]
        summary = QLabel("  ·  ".join(f"<span style='color:{col}; font-size:15pt; font-weight:700'>{val:,}</span> {txt}"
                                      for col, val, txt in parts if val or txt in ("new staff", "updated")))
        summary.setObjectName("ImportSummary")
        summary.setWordWrap(True)
        self.body.addWidget(summary)
        b = Banner("info")
        b.set_text("Staff are matched by Employee No., then NIC, then name and designation. Empty cells never "
                   "erase existing data. <b>ExpecteProjectClosingDate</b> is read as the contract end date"
                   + (" and, for PMU cost centres, as the project closing date (marked 'please confirm')." if new_proj
                      else ".") + " Mistakes in the sheet are corrected as it is read (see <b>Corrections made</b>); "
                   "<b>Save corrected copy</b> writes a fixed Excel file with each change marked in yellow. "
                   "Nothing is written until you click Import.")
        self.body.addWidget(b)

        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        rows = []
        for it in p["items"]:
            r = dict(it["rec"])
            r["_kind"] = KIND[it["kind"]]
            r["_project"] = r.get("_cc_name") or r.get("_cc")
            r["_changes"] = ", ".join(importer.LABELS.get(k, k) for k in it["changes"]) if it["kind"] == "update" else ""
            r["_fixes"] = "; ".join(it["fixes"])
            r["_issues_txt"] = "; ".join(it["issues"])
            r["_muted"] = it["kind"] in ("same", "duplicate")
            rows.append(r)
        self.staff = DataTable([("_row", "Row", "int"), ("_kind", "Result", "chip"), ("name", "Name", "text"),
                                ("_fixes", "Corrections made", "text"), ("_issues_txt", "To check", "text"),
                                ("emp_no", "Emp. No.", "text"), ("designation", "Designation", "text"),
                                ("_project", "Cost centre", "text"), ("nic", "NIC", "text"), ("dob", "Date of birth", "date"),
                                ("contract_end", "Contract until", "date"), ("_changes", "Changes", "text")],
                               table_id="import_staff2", widths={"name": 180, "designation": 170, "_project": 200,
                                                                "_fixes": 260, "_issues_txt": 280})
        self.staff.set_rows(rows)
        tabs.addTab(self.staff, f"Staff ({len(rows)})")
        prow = [dict(x, _state="New" if not x.get("existing") else "Exists") for x in p["projects"].values()]
        proj = DataTable([("cost_centre", "Cost centre", "text"), ("name", "Name", "text"),
                          ("short_name", "Short name", "text"), ("category", "PMU / O&M", "text"),
                          ("closing_date", "Closing date (to confirm)", "date"), ("staff", "Staff", "int")],
                         table_id="import_proj", widths={"name": 320})
        proj.set_rows([r for r in prow if r["_state"] == "New"])
        tabs.addTab(proj, f"New projects ({len(new_proj)})")
        cols = [{"heading": wb["headers"][ci] if ci < len(wb["headers"]) else "", "field": importer.LABELS.get(k, k)}
                for k, ci in sorted(wb["mapping"].items(), key=lambda kv: kv[1])]
        cols += [{"heading": h, "field": "(not used)"} for h in wb["unmapped"]]
        ctab = DataTable([("heading", "Excel heading", "text"), ("field", "Read as", "text")], table_id=None,
                         widths={"heading": 260})
        ctab.set_rows(cols)
        tabs.addTab(ctab, "Columns")
        self.body.addWidget(tabs, 1)

        n = c.get("new", 0) + c.get("update", 0)
        b = self.add_button("Save corrected copy…", "save", slot=self._save_copy, left=True)
        b.setToolTip("Writes a copy of the Excel file with the mistakes corrected: changed cells are yellow and show "
                     "what they held before; two columns list the corrections and what still needs checking. "
                     "The original file is not changed.")
        self.add_button("Cancel", slot=self.reject)
        self.b_go = self.add_button(f"Import {c.get('new', 0)} new and {c.get('update', 0)} updated", "import",
                                    kind="primary", slot=self._apply, default=True)
        self.b_go.setEnabled(n > 0 or bool(new_proj))
        if not n:
            self.b_go.setText("Nothing new to import")

    def exec(self):
        if self._abort:
            return 0
        return super().exec()

    def _ask_path(self):
        path, _ = QFileDialog.getOpenFileName(self.main, "Import staff list", os.path.expanduser("~"),
                                              "Excel workbook (*.xlsx *.xlsm)")
        return path

    def _save_copy(self):
        base, _ext = os.path.splitext(self.path)
        out, _ = QFileDialog.getSaveFileName(self, "Save corrected copy", base + " - corrected.xlsx",
                                             "Excel workbook (*.xlsx)")
        if not out:
            return
        if not out.lower().endswith(".xlsx"):
            out += ".xlsx"
        if os.path.abspath(out) == os.path.abspath(self.path):
            info(self, "Corrected copy", "Choose another name: the original file is kept as it is.", kind="warning")
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            importer.save_corrected(self.plan, out)
        except Exception as e:  # noqa: BLE001
            QGuiApplication.restoreOverrideCursor()
            error(self, "The corrected copy could not be saved", e)
            return
        QGuiApplication.restoreOverrideCursor()
        if ask(self, "Corrected copy saved", f"Saved as <b>{os.path.basename(out)}</b>.<br><br>Changed cells are yellow "
               "(point at one to see what it held before). Rows still to check are orange in the last column.",
               yes="Open it", no="Close", kind="success"):
            open_file(self, out)

    def _apply(self):
        total = len(self.plan["items"])
        prog = QProgressDialog("Importing…", None, 0, total, self)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(300)

        def step(i, t):
            prog.setValue(i)
            QGuiApplication.processEvents()
        try:
            res = importer.apply(self.db, self.plan, step)
        except Exception as e:  # noqa: BLE001
            prog.close()
            error(self, "Import failed – nothing was changed", e)
            return
        prog.close()
        self.main.reload()
        if hasattr(self.main, "notifier"):
            self.main.notifier.check_conditions()
        info(self, "Import finished", f"<b>{res['new']}</b> staff added, <b>{res['updated']}</b> updated, "
             f"{res['same']} unchanged, <b>{res['projects']}</b> projects created.<br><br>"
             "Next: check <b>Projects & Cadre</b> – confirm each project's closing date against its Cabinet decision, "
             "and enter the approved cadre. <b>My work</b> lists the staff whose records still need completing.",
             kind="success")
        self.accept()
