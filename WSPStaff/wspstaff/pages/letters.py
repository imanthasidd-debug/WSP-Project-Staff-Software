"""Letters: the register of letters issued, and the Word formats (templates) used to make them."""
from __future__ import annotations

import os
import shutil

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSplitter, QTabWidget, QVBoxLayout, QWidget)

from .. import letters, theme
from ..dialogs import AppDialog, FormGrid, ask, error, info, open_file
from ..widgets import Banner, DataTable, FlowBar, icon_button
from . import Page, fill_combo, label, search_box

REG_COLS = [("letter_no", "Letter No.", "text"), ("letter_date", "Date", "date"), ("letter_type", "Letter type", "text"),
            ("_emp_no", "Emp. No.", "text"), ("_name", "Staff member", "text"), ("_designation", "Designation", "text"),
            ("_project", "Project", "text"), ("subject", "Subject", "text"), ("template", "Format used", "text"),
            ("created_by", "Issued by", "text"), ("created_at", "Recorded", "date")]
FMT_COLS = [("letter_type", "Letter type", "text"), ("name", "Format name", "text"), ("filename", "Word file", "text"),
            ("_active", "In use", "chip"), ("_fields", "Fields", "int"), ("updated_at", "Updated", "date"),
            ("updated_by", "By", "text"), ("notes", "Notes", "text")]


class LettersPage(Page):
    def __init__(self, main):
        super().__init__(main)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.lay.addWidget(self.tabs, 1)

        # ---------------------------------------------------------------- register
        reg = QWidget()
        rl = QVBoxLayout(reg)
        rl.setContentsMargins(0, 10, 0, 0)
        bar = FlowBar()
        self.search = search_box("Search letter No., name, subject…")
        self.search.textChanged.connect(lambda t: self.table.proxy.set_text(t))
        bar.addWidget(self.search, 2)
        self.f_type = QComboBox()
        fill_combo(self.f_type, list(letters.LETTER_TYPES), "All letter types")
        self.f_type.currentIndexChanged.connect(self._apply)
        bar.addWidget(self.f_type)
        bar.addStretch(1)
        self.b_new = icon_button("New letter…", "mail", primary=True)
        self.b_new.clicked.connect(lambda: self.main.open_letter())
        self.b_open = icon_button("Open letter", "open", tooltip="Open the issued letter in Word")
        self.b_open.clicked.connect(self._open_letter)
        self.b_pdf = icon_button("View PDF", "view", tooltip="See the issued letter as a PDF")
        self.b_pdf.clicked.connect(lambda: self._letter_pdf(save=False))
        self.b_save_pdf = icon_button("Save as PDF…", "download", tooltip="Save the issued letter as a PDF file")
        self.b_save_pdf.clicked.connect(lambda: self._letter_pdf(save=True))
        self.b_staff = icon_button("Staff member", "person")
        self.b_staff.clicked.connect(self._open_staff)
        self.b_export = icon_button("Export", "export")
        self.b_export.clicked.connect(self._export)
        self.b_del = icon_button("Delete letter", "delete", danger=True,
                                 tooltip="Delete a letter issued by mistake (its Word file is taken out of the documents)")
        self.b_del.clicked.connect(self._delete_letter)
        self.b_new.hide()               # the header has "New letter"
        for b in (self.b_pdf, self.b_save_pdf, self.b_open, self.b_staff, self.b_export, self.b_del):
            bar.addWidget(b)
        rl.addLayout(bar)
        self.table = DataTable(REG_COLS, table_id="letters", hidden=("template", "created_at", "_emp_no"),
                               widths={"letter_no": 170, "letter_type": 170, "_name": 190, "subject": 300},
                               empty_title="No letters issued yet",
                               empty_text="Use New letter, or issue the letter from an approved extension request.")
        self.table.activated.connect(lambda r: self._open_letter())
        self.table.selection_changed.connect(self._buttons)
        rl.addWidget(self.table, 1)
        self.tabs.addTab(reg, "Letters register")

        # ---------------------------------------------------------------- formats
        fmt = QWidget()
        fl = QVBoxLayout(fmt)
        fl.setContentsMargins(0, 10, 0, 0)
        self.fmt_banner = Banner("info")
        fl.addWidget(self.fmt_banner)
        split = QSplitter()
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        fb = FlowBar()
        self.b_up = icon_button("Upload format…", "import", primary=True,
                                tooltip="Add an NWSDB letter format (Word .docx with {{fields}})")
        self.b_up.clicked.connect(lambda: self._edit_format(None))
        self.b_edit = icon_button("Edit / replace…", "edit")
        self.b_edit.clicked.connect(lambda: self._edit_format(self._sel_fmt()))
        self.b_fopen = icon_button("Open", "open")
        self.b_fopen.clicked.connect(lambda: self._sel_fmt() and open_file(self, self._sel_fmt()["path"]))
        self.b_fdel = icon_button("Remove", "delete", danger=True)
        self.b_fdel.clicked.connect(self._remove_format)
        self.b_builtin = icon_button("Get built-in format…", "download",
                                     tooltip="Save a built-in default format as a Word file to start your own from")
        self.b_builtin.clicked.connect(self._save_builtin)
        self.b_wording = icon_button("Change the wording…", "edit",
                                     tooltip="Change the words of the built-in formats in the program, without Word")
        self.b_wording.clicked.connect(self._edit_wording)
        for b in (self.b_up, self.b_edit, self.b_fopen, self.b_fdel):
            fb.addWidget(b)
        fb.addStretch(1)
        fb.addWidget(self.b_wording)
        fb.addWidget(self.b_builtin)
        ll.addLayout(fb)
        self.fmt_table = DataTable(FMT_COLS, table_id="formats", hidden=("notes",), multi=False,
                                   widths={"letter_type": 180, "name": 220, "filename": 220},
                                   empty_title="No formats uploaded yet",
                                   empty_text="The built-in default formats are used until you upload NWSDB's own.")
        self.fmt_table.activated.connect(lambda r: self._edit_format(r))
        self.fmt_table.selection_changed.connect(self._buttons)
        ll.addWidget(self.fmt_table, 1)
        split.addWidget(left)

        right = QWidget()
        rr = QVBoxLayout(right)
        rr.setContentsMargins(12, 0, 0, 0)
        rr.addWidget(label("<b>Fields you can type in a Word format</b><br>Write them with double braces, e.g. "
                           "<code>{{name}}</code>. Double-click a row to copy it. Any other name you invent, such as "
                           "<code>{{flight_no}}</code>, becomes a box to fill in when the letter is issued.<br>"
                           "Dates can be given a style: <code>{{to_date:ymd}}</code> → 2027.03.31, "
                           "<code>{{to_date:dmy}}</code> → 31.03.2027, <code>{{to_date:month_si}}</code> → 2027 මාර්තු.<br>"
                           "Capitals and spaces do not matter, and usual other names work too: "
                           "<code>{{Employee Name}}</code>, <code>{{NIC No}}</code>, <code>{{Ref No}}</code>.",
                           "Muted"))
        self.ph_table = DataTable([("ph", "Field", "text"), ("meaning", "Filled with", "text")], table_id=None,
                                  widths={"ph": 190}, multi=False)
        rows = [{"ph": f"{{{{{k}}}}}", "meaning": v} for k, v in letters.PLACEHOLDERS.items()]
        rows += [{"ph": f"{{{{{k}}}}}", "meaning": f"{v} (typed in the letter window)"} for k, v in
                 letters.EXTRA_LABELS.items() if k not in letters.PLACEHOLDERS]
        self.ph_table.set_rows(rows)
        self.ph_table.activated.connect(self._copy_ph)
        rr.addWidget(self.ph_table, 1)
        split.addWidget(right)
        split.setSizes([640, 420])
        fl.addWidget(split, 1)
        self.tabs.addTab(fmt, "Letter formats")

    # ------------------------------------------------------------------ data
    def refresh(self):
        m = self.main
        ids = {e["id"] for e in m.employees}
        rows = []
        for r in m.db.list_letters():
            e = m.emp_by_id.get(r.get("employee_id"))
            if r.get("employee_id") and r["employee_id"] not in ids:
                continue
            r["_emp_no"], r["_name"] = (e or {}).get("emp_no"), (e or {}).get("name")
            r["_designation"], r["_project"] = (e or {}).get("designation"), (e or {}).get("_project_short")
            rows.append(r)
        self.table.set_rows(rows)
        # letter types offered now, then any older type still in the register (letters issued before)
        types = list(letters.LETTER_TYPES)
        types += sorted({r.get("letter_type") for r in rows if r.get("letter_type") and r["letter_type"] not in types})
        fill_combo(self.f_type, types, "All letter types")
        self._apply()
        fmts = m.db.list_templates()
        for f in fmts:
            f["_active"] = "In use" if f["active"] else "Not used"
            try:
                f["_fields"] = len(letters.scan_placeholders(f["path"])) if f.get("path") and os.path.exists(f["path"]) else None
            except Exception:  # noqa: BLE001
                f["_fields"] = None
        self.fmt_table.set_rows(fmts)
        changed = len(m.db.letter_wording())
        self.fmt_banner.set_text("The office's own formats are built in for: <b>" + ", ".join(letters.LETTER_TYPES)
                                 + "</b>. To change their words, use <b>Change the wording…</b>"
                                 + (f" ({changed} part{'s' if changed != 1 else ''} already changed)" if changed else "")
                                 + ". Upload a Word format only when the office changes the layout of a letter.")
        for b in (self.b_up, self.b_edit, self.b_fdel, self.b_wording):
            b.setVisible(m.can("letter_formats"))
        self._buttons()

    def _apply(self, *_):
        t = self.f_type.currentData()
        self.table.proxy.set_predicate(lambda r: not t or r.get("letter_type") == t)

    def _buttons(self, *_):
        sel = self.table.selected_rows()
        for b in (self.b_open, self.b_pdf, self.b_save_pdf):
            b.setEnabled(bool(sel and sel[0].get("document_id")))
        self.b_staff.setEnabled(bool(sel and sel[0].get("employee_id")))
        self.b_del.setVisible(self.main.can("ext_letter"))
        self.b_del.setEnabled(bool(sel and self.main.db.can_delete_letter(sel[0])))
        f = self._sel_fmt()
        self.b_edit.setEnabled(bool(f))
        self.b_fopen.setEnabled(bool(f))
        self.b_fdel.setEnabled(bool(f))

    def _sel_fmt(self):
        s = self.fmt_table.selected_rows()
        return s[0] if s else None

    # ------------------------------------------------------------------ register actions
    def _letter_doc(self):
        """The selected letter's Word file (from the staff member's documents), or None after saying why."""
        sel = self.table.selected_rows()
        if not sel:
            return None, None
        r = sel[0]
        doc = next((d for d in self.main.db.list_documents("employee", r["employee_id"]) if d["id"] == r.get("document_id")),
                   None)
        if not doc or not os.path.exists(doc["path"]):
            info(self, "Letter", "The Word file of this letter is no longer in the staff member's documents.",
                 kind="warning")
            return r, None
        return r, doc

    def _open_letter(self):
        from .. import pdf
        r, doc = self._letter_doc()
        if doc:
            pdf.open_word(self, doc["path"])

    def _letter_pdf(self, save=False):
        from .. import pdf
        r, doc = self._letter_doc()
        if doc:
            pdf.view_or_save(self, doc["path"], save, what=f"letter {r.get('letter_no') or ''}".strip(), main=self.main)

    def _delete_letter(self):
        from ..letter_dialog import delete_issued_letter
        sel = self.table.selected_rows()
        if sel and delete_issued_letter(self, self.main, sel[0]):
            self.main.reload()

    def _open_staff(self):
        sel = self.table.selected_rows()
        if sel and sel[0].get("employee_id"):
            self.main.open_employee(sel[0]["employee_id"], tab="letters")

    def _export(self):
        from .. import exporter
        rows = self.table.visible_rows()
        path, _ = QFileDialog.getSaveFileName(self, "Export letters register", exporter.default_name("Letters register"),
                                              "Excel workbook (*.xlsx)")
        if not path:
            return
        try:
            exporter.export_table(path, "Letters register", [c for c in self.table.visible_columns()], rows,
                                  subtitle=self.main.f_proj.currentText())
        except Exception as e:  # noqa: BLE001
            error(self, "Export failed", e)
            return
        self.main.toast(f"{len(rows)} letters exported", open_path=path)

    # ------------------------------------------------------------------ formats
    def _copy_ph(self, r):
        QGuiApplication.clipboard().setText(r["ph"])
        self.main.toast(f"{r['ph']} copied – paste it into the Word format")

    def _edit_format(self, row):
        if not self.main.can("letter_formats"):
            if row:
                open_file(self, row["path"])
            return
        if FormatDialog(self.main, row).exec():
            self.main.reload()

    def _remove_format(self):
        f = self._sel_fmt()
        if f and ask(self, "Remove format", f"Stop using and remove <b>{f['name']}</b> ({f['letter_type']})?<br><br>"
                     "Letters already issued are not affected.", yes="Remove", danger=True):
            try:
                self.main.db.delete_template(f["id"])
            except Exception as e:  # noqa: BLE001
                error(self, "Remove format", e)
                return
            self.main.reload()

    def _edit_wording(self):
        if not self.main.can("letter_formats"):
            return
        from ..wording_dialog import WordingDialog
        sel = self._sel_fmt()
        if WordingDialog(self.main, sel["letter_type"] if sel else None).exec():
            self.main.reload()

    def _save_builtin(self):
        from ..dialogs import choice
        opts = [(t, t, "default") for t in letters.LETTER_TYPES] + [("cancel", "Cancel", "default")]
        t = choice(self, "Built-in format", "Which built-in format do you want to save as a Word file? It is saved with "
                   "your office's wording. Edit it in Word (keep the {{fields}} you need), then upload it here.", opts)
        if not t:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save built-in format",
                                              os.path.join(os.path.expanduser("~"), "Documents", f"{t} format.docx"),
                                              "Word document (*.docx)")
        if not path:
            return
        try:
            shutil.copy2(letters.builtin_template(t, wording=self.main.db.letter_wording()), path)
        except Exception as e:  # noqa: BLE001
            error(self, "Save failed", e)
            return
        self.main.toast("Built-in format saved", open_path=path)


class FormatDialog(AppDialog):
    """Upload a Word letter format, or rename / replace / switch off an uploaded one."""

    def __init__(self, main, row=None):
        super().__init__(main, "Letter format" if row else "Upload letter format",
                         "A Word (.docx) file. Fields written as {{name}} are filled in when a letter is issued.",
                         icon="mail", size=(720, 520), resizable=False)
        self.main, self.row, self.src = main, row, None
        g = FormGrid(1)
        self.f_type = g.add("Letter type", QComboBox())
        for t in letters.LETTER_TYPES:
            self.f_type.addItem(t, t)
        if row:
            self.f_type.setCurrentIndex(max(0, self.f_type.findData(row["letter_type"])))
        self.f_name = g.add("Format name", QLineEdit((row or {}).get("name") or ""))
        self.f_name.setPlaceholderText("e.g. Contract extension – PMU staff (2026 format)")
        fh = QHBoxLayout()
        self.f_file = QLabel((row or {}).get("filename") or "No file chosen")
        self.f_file.setObjectName("Muted")
        pick = QPushButton("Choose Word file…" if not row else "Replace file…")
        pick.clicked.connect(self._pick)
        fh.addWidget(self.f_file, 1)
        fh.addWidget(pick)
        w = QWidget()
        w.setLayout(fh)
        fh.setContentsMargins(0, 0, 0, 0)
        g.add("Word file", w, required=not row)
        self.f_active = g.add("", QCheckBox("Use this format for new letters"))
        self.f_active.setChecked(bool((row or {}).get("active", 1)))
        self.f_notes = g.add("Notes", QLineEdit((row or {}).get("notes") or ""))
        self.body.addLayout(g)
        if not row:
            self.guide.track(w, "Word file", rule=lambda: bool(self.src))
        self.found = label("", "Muted")
        self.body.addWidget(self.found)
        self.body.addStretch(1)
        if row and row.get("path"):
            self._show_fields(row["path"])
        self.watch_unsaved()                    # ask before closing with changes not saved
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Save", "save", kind="primary", slot=self._save, default=True)

    def _pick(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose the Word letter format", "", "Word document (*.docx)")
        if not path:
            return
        self.src = path
        self.f_file.setText(os.path.basename(path))
        self.guide.later()
        if not self.f_name.text().strip():
            self.f_name.setText(os.path.splitext(os.path.basename(path))[0])
        self._show_fields(path)

    def _show_fields(self, path):
        try:
            names = letters.scan_placeholders(path)
        except Exception as e:  # noqa: BLE001
            self.found.setText(f"<span style='color:{theme.DANGER}'>The file could not be read as a Word document: {e}</span>")
            return
        if not names:
            self.found.setText("<b>No {{fields}} found.</b> The letter will be issued exactly as written (numbered and "
                               "registered only). Type fields such as {{name}} or {{to_date}} where the details go.")
            return
        known = [n for n in names if n in letters.PLACEHOLDERS]
        other = [n for n in names if n not in letters.PLACEHOLDERS]
        self.found.setText(f"<b>{len(names)} fields found.</b> Filled automatically: {', '.join(known) or '–'}."
                           + (f"<br>Typed in the letter window: <b>{', '.join(other)}</b>." if other else ""))

    def _save(self):
        if not self.guide.require():
            return
        data = {"id": (self.row or {}).get("id"), "letter_type": self.f_type.currentData(),
                "name": self.f_name.text().strip() or os.path.basename(self.src or ""),
                "active": self.f_active.isChecked(), "notes": self.f_notes.text().strip() or None}
        try:
            self.main.db.save_template(data, self.src)
        except Exception as e:  # noqa: BLE001
            error(self, "Format not saved", e)
            return
        self.main.toast("Letter format saved")
        self.accept()
