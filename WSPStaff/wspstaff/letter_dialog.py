"""Letter window: choose the letter type, format and staff member, check the filled-in values,
preview in Word, then issue (numbered, saved to the staff member's documents and the letters register)."""
from __future__ import annotations

import os
import tempfile
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QCompleter, QFrame, QLabel, QLineEdit, QPlainTextEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from . import letters, logic, theme
from .dialogs import AppDialog, FormGrid, ask, error, info, open_file
from .widgets import Banner, DateField

MULTILINE = {"body", "copies_to", "office_address", "addressed_to"}
HEAD_KEYS = {"office_name", "office_sub", "office_address", "signatory_name", "signatory_designation",
             "signatory_for", "copies_to", "prepared_by"}


class EmployeePicker(QComboBox):
    """Type-to-search staff picker (name, Emp. No., designation, NIC)."""

    def __init__(self, employees, current=None, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setMinimumWidth(320)
        self.addItem("", None)
        for e in sorted(employees, key=lambda e: (e.get("name") or "").lower()):
            self.addItem(f"{e.get('name')} – {e.get('designation') or ''} ({e.get('emp_no') or 'no Emp. No.'})", e["id"])
        c = QCompleter(self.model(), self)
        c.setFilterMode(Qt.MatchContains)
        c.setCaseSensitivity(Qt.CaseInsensitive)
        c.setCompletionMode(QCompleter.PopupCompletion)
        self.setCompleter(c)
        self.lineEdit().setPlaceholderText("Type a name, Emp. No. or designation…")
        if current:
            i = self.findData(current)
            if i >= 0:
                self.setCurrentIndex(i)

    def value(self):
        i = self.findText(self.currentText().strip())
        return self.itemData(i) if i >= 0 else None


class LetterDialog(AppDialog):
    def __init__(self, main, employee_id=None, letter_type=None, extension_id=None):
        super().__init__(main, "Issue a letter", "Letters are numbered, saved in the staff member's documents and "
                         "listed in the letters register.", icon="mail", key="letter", size=(980, 760))
        self.main, self.db = main, main.db
        self.issued = None
        self.fields: dict[str, QWidget] = {}
        self.edited: set[str] = set()
        self._loading = False
        self.ctx = {}
        self.ext_ids = []
        if extension_id and not employee_id:
            x = self.db.get_extension(extension_id)
            employee_id = x["employee_id"] if x else None
        if extension_id and not letter_type:
            letter_type = "Contract extension letter"

        g = FormGrid(2)
        self.f_type = g.add("Letter type", QComboBox())
        for t in letters.LETTER_TYPES:
            self.f_type.addItem(t, t)
        if letter_type:
            self.f_type.setCurrentIndex(max(0, self.f_type.findData(letter_type)))
        self.f_tpl = g.add("Format", QComboBox(), tip="Uploaded NWSDB formats for this letter type, or the built-in "
                                                       "default. Upload formats in Letters → Letter formats.")
        emps = [e for e in self.main.employees_all if not e.get("deleted")]
        self.f_emp = g.add("Staff member", EmployeePicker(emps, employee_id), span=2)
        self.f_ext = g.add("Extension request", QComboBox(), span=2)
        self.lbl_ext = g.itemAtPosition(2, 0).widget() if g.itemAtPosition(2, 0) else None
        self.f_no = g.add("Letter No.", QLineEdit(), tip="Given automatically – you can change it to match the file "
                                                          "number used in the office.")
        self.f_date = g.add("Letter date", DateField())
        self.f_date.set_value(date.today())
        self.body.addLayout(g)

        self.banner = Banner("info")
        self.banner.hide()
        self.body.addWidget(self.banner)

        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        self.form_host = QWidget()
        self.form_lay = QVBoxLayout(self.form_host)
        self.form_lay.setContentsMargins(0, 0, 8, 0)
        sa.setWidget(self.form_host)
        self.body.addWidget(sa, 1)
        hint = QLabel("Values come from the staff record, the project, its Cabinet decision and the letter settings. "
                      "Change any of them for this letter only. Anything left empty prints as “……………………”.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        self.body.addWidget(hint)

        self.add_button("Open format", "open", slot=self._open_format, left=True)
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Preview in Word", "view", slot=self._preview)
        self.b_issue = self.add_button("Issue letter", "send", kind="primary", slot=self._issue, default=True)

        self._want_ext = extension_id
        self.f_type.currentIndexChanged.connect(self._type_changed)
        self.f_tpl.currentIndexChanged.connect(self._build_form)
        self.f_emp.currentIndexChanged.connect(self._emp_changed)
        self.f_emp.lineEdit().editingFinished.connect(self._emp_changed)
        self.f_ext.currentIndexChanged.connect(self._refill)
        self._current_emp = None
        self._type_changed()

    # ------------------------------------------------------------------ choices
    @property
    def letter_type(self):
        return self.f_type.currentData()

    def _type_changed(self):
        t = self.letter_type
        self.f_tpl.blockSignals(True)
        self.f_tpl.clear()
        rows = [r for r in self.db.list_templates() if r["letter_type"] == t and r["active"]]
        for r in sorted(rows, key=lambda r: r.get("updated_at") or "", reverse=True):
            self.f_tpl.addItem(r["name"], r["id"])
        self.f_tpl.addItem("Built-in default format", "builtin")
        self.f_tpl.blockSignals(False)
        self.f_no.setText(letters.next_letter_no(self.db, t))
        is_ext = t == "Contract extension letter"
        self.f_ext.setVisible(is_ext)
        if self.lbl_ext:
            self.lbl_ext.setVisible(is_ext)
        self._fill_ext_combo()
        self._build_form()

    def _emp_changed(self):
        eid = self.f_emp.value()
        if eid == self._current_emp:
            return
        self._current_emp = eid
        self._fill_ext_combo()
        self._refill()

    def _fill_ext_combo(self):
        eid = self.f_emp.value()
        self.f_ext.blockSignals(True)
        self.f_ext.clear()
        self.f_ext.addItem("(none – use the latest contract record)", None)
        if eid:
            for x in self.db.list_extensions():
                if x["employee_id"] == eid and x["status"] in ("Approved", "Letter issued", "Recommended", "Submitted"):
                    end = x.get("approved_end") or x.get("end_date")
                    self.f_ext.addItem(f"{x['ref_no']} · {logic.fmt_date(x.get('start_date'))} – {logic.fmt_date(end)} "
                                       f"· {x['status']}", x["id"])
            want = self._want_ext
            i = self.f_ext.findData(want) if want else (1 if self.f_ext.count() > 1 else 0)
            self.f_ext.setCurrentIndex(max(0, i))
        self.f_ext.blockSignals(False)

    def _template(self):
        return letters.template_for(self.db, self.letter_type, self.f_tpl.currentData())

    # ------------------------------------------------------------------ fields
    def _build_form(self):
        try:
            self.tpl_path, self.tpl_name = self._template()
            names = letters.scan_placeholders(self.tpl_path)
        except Exception as e:  # noqa: BLE001
            error(self, "Letter format", f"The format could not be read:\n{e}")
            names = []
        self.names = names
        while self.form_lay.count():
            it = self.form_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                _clear(it.layout())
        self.fields.clear()
        self.edited.clear()
        ctx_keys = set(letters.PLACEHOLDERS) | {"addressed_to", "leave_type"}
        names = [n for n in names if n not in ("letter_no", "letter_date")]
        groups = [("To fill in for this letter", [n for n in names if n not in ctx_keys or n in ("addressed_to",
                                                                                              "leave_type")]),
                  ("From the staff record and approvals", [n for n in names if n in ctx_keys and n not in HEAD_KEYS
                                                           and n not in ("addressed_to", "leave_type")]),
                  ("Letter head and signature", [n for n in names if n in HEAD_KEYS])]
        holder = QWidget()
        gl = FormGrid(2)
        for title, keys in groups:
            if not keys:
                continue
            gl.section(title)
            for k in keys:
                if k in MULTILINE:
                    w = QPlainTextEdit()
                    w.setFixedHeight(90 if k == "body" else 64)
                    if k == "body":
                        w.setFixedHeight(160)
                    w.textChanged.connect(lambda k=k: self._mark(k))
                    gl.add(letters.label(k), w, span=2, tip=f"{{{{{k}}}}} in the Word format")
                else:
                    w = QLineEdit()
                    w.textEdited.connect(lambda _t, k=k: self._mark(k))
                    if letters.is_date_field(k):
                        w.setPlaceholderText("e.g. 15 Jan 2027")
                    gl.add(letters.label(k), w, span=2 if k in ("subject", "project", "purpose") else 1,
                           tip=f"{{{{{k}}}}} in the Word format")
                self.fields[k] = w
        holder.setLayout(gl)
        self.form_lay.addWidget(holder)
        self.form_lay.addStretch(1)
        unknown = [n for n in self.names if n not in ctx_keys and n not in ("letter_no", "letter_date")
                   and n not in letters.EXTRA_LABELS]
        if self.f_tpl.currentData() == "builtin" and self.f_tpl.count() == 1:
            self.banner.set_text(f"No NWSDB format has been uploaded for <b>{self.letter_type.lower()}s</b> yet, so the "
                                 "built-in default is used. Upload the approved format in <b>Letters → Letter formats</b>.")
            self.banner.show()
        elif unknown:
            self.banner.set_text("This format has fields the program does not know: <b>" + ", ".join(unknown) +
                                 "</b>. Type them below.")
            self.banner.show()
        else:
            self.banner.hide()
        self._refill()

    def _mark(self, k):
        if not self._loading:
            self.edited.add(k)

    def _refill(self):
        eid = self.f_emp.value()
        emp = self.db.get_employee(eid) if eid else None
        ext = self.db.get_extension(self.f_ext.currentData()) if not self.f_ext.isHidden() and self.f_ext.currentData() else None
        if emp:
            proj = self.db.get_project(emp.get("project_id"))
            self.ctx = letters.context(self.db, emp, proj, ext, self.main.user, self.letter_type)
        else:
            self.ctx = letters.context(self.db, {"name": ""}, None, None, self.main.user, self.letter_type)
            for k in list(self.ctx):
                if k not in HEAD_KEYS and k not in ("today", "letter_date", "addressed_to", "leave_type"):
                    self.ctx[k] = ""
        self._loading = True
        for k, w in self.fields.items():
            if k in self.edited:
                continue
            v = self.ctx.get(k, "")
            if isinstance(w, QPlainTextEdit):
                w.setPlainText(v)
            else:
                w.setText(v)
                w.setCursorPosition(0)
            w.setStyleSheet("" if v else f"background: {theme.BANNER_WARN_BG};")
        self._loading = False

    def values(self) -> dict:
        v = dict(self.ctx)
        for k, w in self.fields.items():
            t = w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()
            t = t.strip()
            if t and letters.is_date_field(k) and logic.to_date(t) and not t[-4:].isalpha():
                t = logic.fmt_date(t)
            v[k] = t
        v["letter_no"] = self.f_no.text().strip()
        v["letter_date"] = logic.fmt_date(self.f_date.value()) or logic.fmt_date(date.today())
        return v

    # ------------------------------------------------------------------ actions
    def _open_format(self):
        open_file(self, self.tpl_path)

    def _render(self, folder) -> str:
        v = self.values()
        emp_name = (self.db.get_employee(self.f_emp.value()) or {}).get("name") or "staff"
        name = letters.safe_filename(f"{v['letter_no'].replace('/', '-')} {self.letter_type} - {emp_name}") + ".docx"
        os.makedirs(folder, exist_ok=True)
        return letters.fill(self.tpl_path, os.path.join(folder, name), v)

    def _preview(self):
        try:
            path = self._render(os.path.join(tempfile.gettempdir(), "WSPStaff", "preview"))
        except PermissionError:
            info(self, "Preview", "The previous preview is still open in Word. Close it and try again.", kind="warning")
            return
        except Exception as e:  # noqa: BLE001
            error(self, "Preview failed", e)
            return
        open_file(self, path)

    def _issue(self):
        eid = self.f_emp.value()
        if not eid:
            info(self, "Staff member", "Choose the staff member the letter is for.", kind="warning")
            self.f_emp.setFocus()
            return
        no = self.f_no.text().strip()
        if not no:
            info(self, "Letter No.", "Enter the letter number.", kind="warning")
            return
        if any((r.get("letter_no") or "").lower() == no.lower() for r in self.db.list_letters()):
            if not ask(self, "Letter number used", f"Letter No. <b>{no}</b> is already in the register. Issue another "
                       "letter with the same number?", yes="Use it anyway"):
                return
        empty = [letters.label(k) for k, w in self.fields.items()
                 if not (w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()).strip()]
        if empty and not ask(self, "Some fields are empty", "These fields are empty and will print as "
                             "“……………………”:<br><b>" + "<br>".join(empty[:12]) + ("<br>…" if len(empty) > 12 else "")
                             + "</b><br><br>Issue the letter anyway?", yes="Issue anyway"):
            return
        ext_id = self.f_ext.currentData() if not self.f_ext.isHidden() else None
        v = self.values()
        emp = self.db.get_employee(eid) or {}
        subject = v.get("subject") if self.letter_type == "Other letter" and v.get("subject") else \
            f"{self.letter_type} – {emp.get('name')}"
        tmpdir = tempfile.mkdtemp(prefix="wspstaff_letter_")
        try:
            path = self._render(tmpdir)
            lid = self.db.add_letter({"letter_no": no, "letter_date": self.f_date.value() or date.today().isoformat(),
                                      "letter_type": self.letter_type, "template": self.tpl_name, "employee_id": eid,
                                      "extension_id": ext_id, "subject": subject,
                                      "fields": {k: v.get(k) for k in self.names}}, path)
        except Exception as e:  # noqa: BLE001
            error(self, "The letter was not issued", e)
            return
        finally:
            try:
                for f in os.listdir(tmpdir):
                    os.remove(os.path.join(tmpdir, f))
                os.rmdir(tmpdir)
            except OSError:
                pass
        row = next((r for r in self.db.list_letters(eid) if r["id"] == lid), {})
        doc = next((d for d in self.db.list_documents("employee", eid) if d["id"] == row.get("document_id")), None)
        self.issued = {"id": lid, "letter_no": no, "letter_date": self.f_date.value(), "path": doc and doc["path"]}
        # extension letters close the workflow step
        if ext_id:
            x = self.db.get_extension(ext_id)
            if x and x["status"] == "Approved" and "letter" in logic.allowed_actions(x, self.db.level, self.db.user,
                                                                                  self.db.rules()):
                try:
                    self.db.act_extension(ext_id, "letter", extra={"letter_no": no, "letter_date": self.f_date.value()})
                except Exception as e:  # noqa: BLE001
                    info(self, "Extension request", f"The letter was issued, but request {x['ref_no']} could not be "
                         f"marked as 'Letter issued':<br>{e}", kind="warning")
        if doc:
            open_file(self, doc["path"])
        self.main.toast(f"Letter {no} issued and saved to {emp.get('name')}'s documents")
        self.accept()


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            it.widget().deleteLater()
        elif it.layout():
            _clear(it.layout())
