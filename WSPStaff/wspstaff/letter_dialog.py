"""Letter window: choose the letter type, format and staff member, check the filled-in values,
preview it as a PDF (or open it in Word), save a PDF, then issue it (numbered, saved to the staff member's
documents and the letters register)."""
from __future__ import annotations

import os
import tempfile
from datetime import date

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QFrame, QLabel, QLineEdit, QPlainTextEdit,
                               QScrollArea, QVBoxLayout, QWidget)
from shiboken6 import isValid

from . import keyinput, letters, logic, pdf, theme
from .db import ConflictError
from .dialogs import AppDialog, FormGrid, MessageDialog, ask, choice, error, info, open_file
from .drafts import DraftKeeper, when
from .widgets import SETTINGS, Banner, DateField, DateLine

DAY_BLANK_KEY = "letters/day_blank"


def _get(w) -> str:
    if isinstance(w, QPlainTextEdit):
        return w.toPlainText()
    if isinstance(w, QComboBox):
        return w.currentText()
    return w.text()


def _set(w, v: str):
    if isinstance(w, QPlainTextEdit):
        w.setPlainText(v)
    elif isinstance(w, QComboBox):
        w.setEditText(v)
        w.lineEdit().setCursorPosition(0)
    else:
        w.setText(v)
        w.setCursorPosition(0)


def _choice_box() -> QComboBox:
    """An editable drop-down that does not widen the form for long entries (the list still shows them in full)."""
    w = QComboBox()
    w.setEditable(True)
    keyinput.safe_completion(w)        # earlier answers listed under the box; typed text is never changed
    w.setInsertPolicy(QComboBox.NoInsert)
    w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.setMinimumContentsLength(12)
    w.view().setMinimumWidth(360)
    return w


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
        self.lineEdit().editingFinished.connect(self._pick_only_match)

    def _pick_only_match(self):
        """Enter or Tab after typing part of a name or an Emp. No. that fits one person only: that person."""
        t = self.currentText().strip().lower()
        if t and self.value() is None:
            hits = [i for i in range(1, self.count()) if t in self.itemText(i).lower()]
            if len(hits) == 1:
                self.setCurrentIndex(hits[0])
                self.setEditText(self.itemText(hits[0]))

    def value(self):
        i = self.findText(self.currentText().strip())
        return self.itemData(i) if i >= 0 else None

    def fill_empty(self) -> bool:
        return self.value() is None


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
        # what the officer types is kept as a draft until the letter is issued (drafts.py)
        self.drafts = DraftKeeper(self, self.db, "letter", self._draft_data, title=self._draft_title)
        self._offered: set[str] = set()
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
        self.f_emp = g.add("Staff member", EmployeePicker(emps, employee_id), span=2, required=True, star=False)
        self.f_ext = g.add("Extension request", QComboBox(), span=2)
        self.lbl_ext = g.itemAtPosition(2, 0).widget() if g.itemAtPosition(2, 0) else None
        self.f_no = g.add("Letter No.", QLineEdit(), tip="Given automatically – you can change it to match the file "
                                                          "number used in the office.", required=True, star=False)
        self.f_date = g.add("Letter date", DateField(), required=True, star=False)
        self.f_date.set_value(date.today())
        self.f_day_blank = g.add("", QCheckBox("Leave the day of the date blank (e.g. 2026.09.) for the signing "
                                               "officer to write in"), span=2)
        self.f_day_blank.setChecked(QSettings(*SETTINGS).value(DAY_BLANK_KEY, True, type=bool))
        self.f_day_blank.setToolTip("As in the office's letters: the date is completed by hand when the letter is "
                                    "signed. The letters register keeps the letter date above.")
        self.body.addLayout(g)

        self.banner = Banner("info")
        self.banner.hide()
        self.body.addWidget(self.banner)
        self.warn = Banner("warn")                 # points to check in the values (e.g. under 5 years for gratuity)
        self.warn.hide()
        self.body.addWidget(self.warn)

        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)       # the boxes narrow rather than scroll sideways
        self.form_host = QWidget()
        self.form_lay = QVBoxLayout(self.form_host)
        self.form_lay.setContentsMargins(0, 0, 8, 0)
        sa.setWidget(self.form_host)
        self.body.addWidget(sa, 1)
        hint = QLabel("Values come from the staff record, the project, its Cabinet decision and the letter settings; "
                      "change any of them for this letter only. <b style='color:%s'>Amber boxes are empty</b> – fill "
                      "them in, or they print as “……………………”. <b>Light blue boxes were filled in by the program</b> "
                      "(amounts worked out, values typed in an earlier letter) – check them. The program does not translate: "
                      "type any Sinhala that is not in the records; it is kept for the next letter. Click a name in the "
                      "strip below to go to its box." % theme.FILL_NEED_TEXT)
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        self.body.addWidget(hint)

        self.add_button("Open format", "open", slot=self._open_format, left=True)
        self.add_button("Cancel", slot=self.reject)
        b = self.add_button("Open in Word", "doc", slot=self._preview)
        b.setToolTip("Open the filled-in letter in Word, e.g. to check it or make a one-off change")
        b = self.add_button("Save as PDF…", "download", slot=self._save_pdf)
        b.setToolTip("Save the filled-in letter as a PDF file")
        b = self.add_button("Preview PDF", "view", slot=self._preview_pdf)
        b.setToolTip("See the filled-in letter as a PDF, exactly as it will print")
        self.b_issue = self.add_button("Issue letter", "send", kind="primary", slot=self._issue, default=True)

        self._want_ext = extension_id
        self.f_type.currentIndexChanged.connect(self._type_changed)
        self.f_tpl.currentIndexChanged.connect(self._build_form)
        self.f_emp.currentIndexChanged.connect(self._emp_changed)
        self.f_emp.lineEdit().editingFinished.connect(self._emp_changed)
        self.f_ext.currentIndexChanged.connect(self._refill)
        self._current_emp = None
        self.guide.need_word = "fill in for this letter"
        self.guide.first = self.f_emp
        self.guide.first_note = "the program then fills in what it can from the staff record and approvals"
        self.guide.changed.connect(self._section_counts)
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
        self.f_tpl.addItem(letters.builtin_name(t), "builtin")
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
                self.guide.drop_under(it.widget())
                it.widget().deleteLater()
            elif it.layout():
                _clear(it.layout())
        self.drafts.save_now()                 # what was typed for the letter shown so far stays in its draft
        if self.drafts.key:
            self._offered.discard(self.drafts.key)
        self.drafts.start(None)
        self.fields.clear()
        self.edited.clear()
        known = set(letters.PLACEHOLDERS) | letters.SUGGESTED
        names = [n for n in names if n not in ("letter_no", "letter_date")]
        worked = [n for n in names if n in letters.DERIVED_FROM]
        typed = [n for n in names if (n not in known or n in letters.SUGGESTED) and n not in worked]
        groups = [("To fill in for this letter", typed),
                  ("Worked out by the program – check them", worked),
                  ("From the staff record and approvals", [n for n in names if n not in typed and n not in worked
                                                           and n not in letters.HEAD_KEYS]),
                  ("Letter head and signature", [n for n in names if n in letters.HEAD_KEYS and n not in typed
                                                 and n not in worked])]
        past = letters.past_values(self.db, [n for n in typed if not letters.is_date_field(n)
                                             and n not in letters.MULTILINE])
        holder = QWidget()
        gl = FormGrid(2)
        self.sections = []
        for title, keys in groups:
            if not keys:
                continue
            self.sections.append((gl.section(title), title, keys))
            for k in keys:
                tip = f"{{{{{k}}}}} in the Word format"
                req = dict(required=k not in letters.OPTIONAL, star=False)
                name = letters.label(k) + (" (optional)" if k in letters.OPTIONAL else "")
                if k in letters.MULTILINE:
                    w = QPlainTextEdit()
                    w.setFixedHeight(88 if k in ("address", "projects_served", "bank_details") else 64)
                    w.setTabChangesFocus(True)
                    if k in letters.HINTS:
                        w.setPlaceholderText(letters.HINTS[k])
                    w.textChanged.connect(lambda k=k: self._changed(k))
                    gl.add(name, w, span=2, tip=tip, **req)
                elif k in letters.CHOICES:
                    w = _choice_box()
                    w.addItems(letters.CHOICES[k] + [x for x in past.get(k, []) if x not in letters.CHOICES[k]])
                    w.editTextChanged.connect(lambda _t, k=k: self._changed(k))
                    if k in letters.HINTS:
                        w.lineEdit().setPlaceholderText(letters.HINTS[k])
                    gl.add(name, w, span=2 if k.endswith("_si") else 1, tip=tip, **req)
                elif letters.is_date_field(k):
                    w = DateLine()                         # calendar button: pick the date instead of typing it
                    w.textEdited.connect(lambda _t, k=k: self._changed(k))
                    w.picked.connect(lambda _t, k=k: self._changed(k))
                    gl.add(name, w, tip=tip + " – pick it from the calendar at the right", **req)
                elif k in letters.STAFF_FIELDS or past.get(k):
                    # answers typed in earlier letters (and the staff of the same project) are in the list
                    w = _choice_box()
                    w.addItems(past.get(k, []))
                    w.editTextChanged.connect(lambda _t, k=k: self._changed(k))
                    if k in letters.HINTS:
                        w.lineEdit().setPlaceholderText(letters.HINTS[k])
                    wide = k in ("subject", "project", "purpose") or k.endswith("_si") or k in letters.STAFF_FIELDS
                    gl.add(name, w, span=2 if wide else 1,
                           tip=tip + " – choose from the list (earlier answers) or type", **req)
                else:
                    w = QLineEdit()
                    w.textEdited.connect(lambda _t, k=k: self._changed(k))
                    if k in letters.HINTS:
                        w.setPlaceholderText(letters.HINTS[k])
                    wide = k in ("subject", "project", "purpose") or k.endswith("_si")     # Sinhala names are long
                    gl.add(name, w, span=2 if wide else 1, tip=tip, **req)
                self.fields[k] = w
        holder.setLayout(gl)
        for lb in holder.findChildren(QLabel, "FilterLabel"):     # long labels wrap rather than squeeze the boxes
            if lb.sizeHint().width() > 210:
                lb.setWordWrap(True)
                lb.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                lb.setFixedWidth(210)
        self.form_lay.addWidget(holder)
        self.form_lay.addStretch(1)
        self.guide.scan(holder)
        unknown = [n for n in self.names if n not in known and n not in ("letter_no", "letter_date")
                   and n not in letters.EXTRA_LABELS]
        if unknown:
            self.banner.set_text("This format has fields the program does not know: <b>" + ", ".join(unknown) +
                                 "</b>. Type them below.")
            self.banner.show()
        else:
            self.banner.hide()
        self._refill()

    def _changed(self, k):
        """The officer typed in field k: keep the value, and recalculate the fields worked out from it."""
        if self._loading:
            return
        self.edited.add(k)
        self.guide.set_check(self.fields[k], False)
        self._rework([k])
        self._check()
        self.drafts.touch()

    def _rework(self, changed):
        """Work out again the fields that come from the changed ones, and those that come from them in turn
        (salary → total → gratuity for each year → gross → net), unless the officer typed over them."""
        todo, done = list(changed), set()
        while todo:
            k = todo.pop(0)
            for d, sources in letters.DERIVED_FROM.items():
                if k in sources and d in self.fields and d not in self.edited and d not in done:
                    self._show(d, letters.derive(d, self.values()))
                    done.add(d)
                    todo.append(d)

    def _check(self):
        items = letters.warnings(self.letter_type, self.values()) if self.f_emp.value() else []
        self.warn.set_text("<br>".join(items))
        self.guide.later()

    def _section_counts(self):
        """Each group's title says how many of its boxes are still empty."""
        need = {id(e.widget) for e in self.guide.missing()}
        check = {id(e.widget) for e in self.guide.to_check()}
        for lb, title, keys in getattr(self, "sections", []):
            if not isValid(lb):
                continue
            ws = [self.fields[k] for k in keys if k in self.fields]
            if self.f_emp.value() is None:              # nothing to count until the staff member is chosen
                lb.setText(title)
                continue
            n = sum(1 for w in ws if id(w) in need)
            c = sum(1 for w in ws if id(w) in check)
            tail = []
            if n:
                tail.append(f"<span style='color:{theme.FILL_NEED_TEXT}'>{n} to fill in</span>")
            if c:
                tail.append(f"<span style='color:{theme.LINK}'>{c} to check</span>")
            if not n and ws:
                tail.insert(0, f"<span style='color:{theme.SUCCESS}'>✓</span>")
            lb.setText(title + ("&nbsp;&nbsp;<span style='font-size:9pt; font-weight:600;'>" + " · ".join(tail)
                                + "</span>" if tail else ""))

    def _show(self, k, v):
        w = self.fields[k]
        self._loading = True
        _set(w, v)
        earlier = bool(v) and k in getattr(self, "earlier", ()) and k not in self.edited
        worked = bool(v) and k in letters.DERIVED_FROM and k not in self.edited
        self.guide.set_check(w, earlier or worked)     # light blue: filled in by the program – check it
        w.setToolTip("As typed in an earlier letter – check it, or type over it" if earlier
                     else "Worked out by the program – check it, or type over it" if worked
                     else f"{{{{{k}}}}} in the Word format")
        self._loading = False

    def _refill(self):
        eid = self.f_emp.value()
        emp = self.db.get_employee(eid) if eid else None
        ext = self.db.get_extension(self.f_ext.currentData()) if not self.f_ext.isHidden() and self.f_ext.currentData() else None
        if emp:
            proj = self.db.get_project(emp.get("project_id"))
            self.ctx = letters.context(self.db, emp, proj, ext, self.main.user, self.letter_type)
            earlier = set()
            for k, v in letters.remembered(self.db, emp).items():
                if not self.ctx.get(k):                 # not in the records: what was typed in an earlier letter
                    self.ctx[k] = v
                    earlier.add(k)
            self.earlier = earlier
        else:
            self.earlier = set()
            self.ctx = letters.context(self.db, {"name": ""}, None, None, self.main.user, self.letter_type)
            for k in list(self.ctx):
                if k not in letters.HEAD_KEYS and k not in ("today", "letter_date") and k not in letters.SUGGESTED:
                    self.ctx[k] = ""
        staff = letters.staff_choices(self.db, emp or {}) if any(k in letters.STAFF_FIELDS for k in self.fields) else []
        for k in letters.STAFF_FIELDS & set(self.fields):
            w = self.fields[k]
            if isinstance(w, QComboBox):           # the staff of this project first, then earlier answers
                self._loading = True
                keep = w.currentText()
                old = [w.itemText(i) for i in range(w.count())]
                w.clear()
                w.addItems(staff + [x for x in old if x not in staff and x not in getattr(self, "_staff_items", [])])
                w.setEditText(keep)
                self._loading = False
        self._staff_items = staff
        for k in self.fields:
            if k not in self.edited:
                self._show(k, self.ctx.get(k, ""))
        self._check()
        key = f"{self.letter_type}|{eid}" if eid else None
        if key != self.drafts.key:
            self.drafts.start(key)
            if key and key not in self._offered:
                QTimer.singleShot(0, self._offer_draft)       # once the window is on the screen

    def values(self) -> dict:
        v = dict(self.ctx)
        for k, w in self.fields.items():
            t = _get(w).strip()
            if t and letters.is_date_field(k) and logic.to_date(t) and not t[-4:].isalpha():
                t = logic.fmt_date(t)
            v[k] = t
        v["letter_no"] = self.f_no.text().strip()
        v["letter_date"] = logic.fmt_date(self.f_date.value()) or logic.fmt_date(date.today())
        v[letters.DAY_BLANK] = "1" if self.f_day_blank.isChecked() else ""
        return v

    # ------------------------------------------------------------------ actions
    def _open_format(self):
        open_file(self, self.tpl_path)

    def _render(self, folder) -> str:
        QSettings(*SETTINGS).setValue(DAY_BLANK_KEY, self.f_day_blank.isChecked())
        v = self.values()
        emp_name = (self.db.get_employee(self.f_emp.value()) or {}).get("name") or "staff"
        name = letters.safe_filename(f"{v['letter_no'].replace('/', '-')} {self.letter_type} - {emp_name}") + ".docx"
        os.makedirs(folder, exist_ok=True)
        return letters.fill(self.tpl_path, os.path.join(folder, name), v)

    def _need_staff(self) -> bool:
        if self.f_emp.value():
            return True
        info(self, "Staff member", "Choose the staff member first, so that the letter is filled in with their "
             "details.", kind="warning")
        self.f_emp.setFocus()
        return False

    def _preview(self):
        if not self._need_staff():
            return
        try:
            path = self._render(pdf.preview_dir())
        except Exception as e:  # noqa: BLE001
            error(self, "Preview failed", e)
            return
        pdf.open_word(self, path)

    def _render_pdf(self, pdf_path=None) -> str | None:
        """The filled-in letter as a PDF (in a new preview folder each time, so an open preview never blocks it)."""
        try:
            src = self._render(pdf.preview_dir())
        except Exception as e:  # noqa: BLE001
            error(self, "The letter could not be made", e)
            return None
        return pdf.make_pdf(self, src, pdf_path, what=f"the {self.letter_type.lower()}")

    def _preview_pdf(self):
        if not self._need_staff():
            return
        out = self._render_pdf()
        if out:
            open_file(self, out)

    def _save_pdf(self):
        if not self._need_staff():
            return
        v = self.values()
        emp_name = (self.db.get_employee(self.f_emp.value()) or {}).get("name") or "staff"
        name = letters.safe_filename(f"{v['letter_no'].replace('/', '-')} {self.letter_type} - {emp_name}") + ".pdf"
        path = pdf.ask_save_path(self, name)
        if not path:
            return
        out = self._render_pdf(path)
        if out:
            self.main.toast(f"Saved {os.path.basename(out)}", open_path=out)

    def _issue(self):
        self.drafts.save_now()
        eid = self.f_emp.value()
        if not eid:
            info(self, "Staff member", "Choose the staff member the letter is for.", kind="warning")
            self.guide.jump(self.f_emp)
            return
        no = self.f_no.text().strip()
        if not no:
            info(self, "Letter No.", "Enter the letter number.", kind="warning")
            self.guide.jump(self.f_no)
            return
        same_no = False                        # the officer wants a number that is in the register already
        if self.db.letter_no_used(no):
            nxt = letters.next_letter_no(self.db, self.letter_type)
            c = choice(self, "Letter number used", f"Letter No. <b>{no}</b> is already in the register.<br><br>"
                       f"The next free number is <b>{nxt}</b>.",
                       [("cancel", "Cancel", "default"), ("same", "Use the same number", "default"),
                        ("next", "Use the next number", "primary")], kind="warning")
            if c is None:
                self.guide.jump(self.f_no)
                return
            same_no = c == "same"
            if c == "next":
                self.f_no.setText(nxt)
                no = nxt
        empty = [(letters.label(k), w) for k, w in self.fields.items()
                 if not _get(w).strip() and k not in letters.OPTIONAL]
        if empty and not ask(self, "Some boxes are empty", "These boxes (amber) are empty and will print as "
                             "“……………………”:<br><b>" + "<br>".join(n for n, _w in empty[:12])
                             + ("<br>…" if len(empty) > 12 else "") + "</b><br><br>Issue the letter anyway?",
                             yes="Issue anyway", no="Fill them in"):
            self.guide.jump(empty[0][1])
            return
        check = letters.warnings(self.letter_type, self.values())
        if check and not ask(self, "Check before issuing", "<br><br>".join(check) + "<br><br>Issue the "
                             f"{self.letter_type.lower()} anyway?", yes="Issue anyway"):
            return
        ext_id = self.f_ext.currentData() if not self.f_ext.isHidden() else None
        emp = self.db.get_employee(eid) or {}
        subject = f"{self.letter_type} – {emp.get('name')}"
        tmpdir = tempfile.mkdtemp(prefix="wspstaff_letter_")
        lid = None
        try:
            while lid is None:
                path = self._render(tmpdir)
                v = self.values()
                try:
                    lid = self.db.add_letter(
                        {"letter_no": no, "letter_date": self.f_date.value() or date.today().isoformat(),
                         "letter_type": self.letter_type, "template": self.tpl_name, "employee_id": eid,
                         "extension_id": ext_id, "subject": subject,
                         "fields": {**{k: v.get(k) for k in self.names}, letters.TYPED_SI: 1}}, path,
                        new_no=not same_no)
                except ConflictError as e:     # the same number was given to a letter on another PC just now
                    no = letters.next_letter_no(self.db, self.letter_type)
                    if not ask(self, "Letter number used", f"{e}<br><br>Issue this letter as <b>{no}</b>?",
                               yes=f"Issue as {no}", kind="warning"):
                        return
                    self.f_no.setText(no)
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
        self.drafts.discard()                  # issued: the draft is no longer needed
        self.drafts.stop()
        row = next((r for r in self.db.list_letters(eid) if r["id"] == lid), {})
        doc = next((d for d in self.db.list_documents("employee", eid) if d["id"] == row.get("document_id")), None)
        self.issued = {"id": lid, "letter_no": no, "letter_date": self.f_date.value(), "path": doc and doc["path"]}
        self._keep_sinhala(emp)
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
            pdf.show_issued(self, doc["path"])
        self.main.toast(f"Letter {no} issued and saved to {emp.get('name')}'s documents")
        self.accept()


    # ------------------------------------------------------------------ drafts
    def _draft_data(self):
        eid = self.f_emp.value()
        typed = {k: _get(self.fields[k]) for k in self.edited if k in self.fields}
        if not eid or not typed:
            return None
        return {"letter_type": self.letter_type, "employee_id": eid, "values": typed,
                "letter_date": self.f_date.value(), "day_blank": self.f_day_blank.isChecked()}

    def _draft_title(self):
        emp = self.db.get_employee(self.f_emp.value()) or {}
        return f"{self.letter_type} – {emp.get('name') or ''}"

    def _offer_draft(self):
        key = self.drafts.key
        if not key or key in self._offered or not isValid(self):
            return
        self._offered.add(key)
        d = self.drafts.saved()
        vals = ((d or {}).get("data") or {}).get("values") or {}
        if not vals:
            return
        emp = self.db.get_employee(self.f_emp.value()) or {}
        m = MessageDialog(self, "Unfinished letter",
                          f"You started this <b>{self.letter_type.lower()}</b> for <b>{emp.get('name') or ''}</b> on "
                          f"{when(d.get('saved_at'))} and it was not issued (the window was closed, or the program or "
                          "the PC stopped).<br><br>Put back what you typed then?", kind="question",
                          buttons=(("Start again", "fresh", "default"), ("Put it back", "restore", "primary")))
        m.exec()
        if m.result_key == "restore":
            keys = [k for k in vals if k in self.fields]
            self._loading = True
            for k in keys:
                _set(self.fields[k], vals[k])
                self.edited.add(k)
                self.guide.set_check(self.fields[k], False)
            self._loading = False
            data = d["data"]
            if data.get("letter_date"):
                self.f_date.set_value(data["letter_date"])
            if "day_blank" in data:
                self.f_day_blank.setChecked(bool(data["day_blank"]))
            self._rework(keys)
            self._check()
            self.main.toast(f"{len(keys)} box(es) put back from the draft")
        elif m.result_key == "fresh":
            self.drafts.discard()

    def reject(self):
        if self.issued is None and self.drafts.key and self._draft_data():
            m = MessageDialog(self, "Close the letter?",
                              "This letter has not been issued. What you typed is kept as a draft and offered again "
                              "when you open this letter for this staff member.", kind="question",
                              buttons=(("Keep working", "cancel", "default"), ("Discard what I typed", "discard", "danger"),
                                       ("Close – keep the draft", "keep", "primary")))
            m.exec()
            if m.result_key == "keep":
                self.drafts.save_now()
            elif m.result_key == "discard":
                self.drafts.discard()
            else:
                return
        self.drafts.stop()
        super().reject()

    def _keep_sinhala(self, emp: dict):
        """Sinhala typed for this letter goes into the staff and project records that have none, so the next letter
        has it (a record that has one is not changed: a different value typed here is for this letter only)."""
        typed = {k: _get(w).strip() for k, w in self.fields.items()}
        if self.main.can("edit_staff"):
            upd = {k: typed[k] for k in ("name_si", "designation_si") if typed.get(k) and not emp.get(k)}
            if upd:
                try:
                    self.db.save_employee({"id": emp["id"], **upd}, action="Sinhala details from a letter")
                except Exception:  # noqa: BLE001 – the letter is issued; the record can be completed later
                    pass
        proj = self.db.get_project(emp.get("project_id")) if emp.get("project_id") else None
        if proj and self.main.can("edit_projects"):
            upd = {col: typed[k] for k, col in (("project_si", "name_si"), ("project_short_si", "short_name_si"))
                   if typed.get(k) and not proj.get(col)}
            if upd.get("short_name_si") and upd["short_name_si"] in (proj.get("name_si"), upd.get("name_si")):
                del upd["short_name_si"]       # the full name stood in for the short name: not a short name
            if upd:
                try:
                    self.db.save_project({"id": proj["id"], **upd})
                except Exception:  # noqa: BLE001
                    pass


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            it.widget().deleteLater()
        elif it.layout():
            _clear(it.layout())


def delete_issued_letter(parent, main, row: dict) -> bool:
    """Asks, then deletes an issued letter (register entry and its saved Word file). True when it was deleted."""
    if not row:
        return False
    db = main.db
    if not db.can_delete_letter(row):
        info(parent, "Delete letter", "Only the officer who issued this letter, an AGM or the administrator can "
             "delete it.", kind="warning")
        return False
    x = db.get_extension(row["extension_id"]) if row.get("extension_id") else None
    ext_note = (f"<br><br>Extension request <b>{x['ref_no']}</b> goes back to <b>Approved</b>, so that a corrected "
                "letter can be issued." if x and x.get("status") == "Letter issued"
                and (x.get("letter_no") or "") == (row.get("letter_no") or "") else "")
    if not ask(parent, "Delete letter",
               f"Delete letter <b>{row.get('letter_no') or '(no number)'}</b> – {row.get('letter_type') or ''}?<br><br>"
               "It is taken out of the letters register and its Word file out of the staff member's documents (the "
               "file is kept in the documents folder's “_removed” folder). The deletion is written in the history."
               + ext_note, yes="Continue…", danger=True):
        return False
    reason = confirm_letter_delete(parent, row)
    if reason is None:
        return False
    try:
        db.delete_letter(row["id"], reason)
    except Exception as e:  # noqa: BLE001
        error(parent, "The letter was not deleted", e)
        return False
    main.toast(f"Letter {row.get('letter_no') or ''} deleted".replace("  ", " "))
    return True


def confirm_letter_delete(parent, row: dict) -> str | None:
    """The second step: the letter number typed again and the reason. Returns the reason, or None when cancelled."""
    from .dialogs import TextPromptDialog
    word = (row.get("letter_no") or "").strip() or "DELETE"
    g = FormGrid(1)
    box = g.add("Letter No.", QLineEdit())
    box.setPlaceholderText(f"type {word}")
    d = TextPromptDialog(parent, "Confirm the deletion", f"To delete this letter, type its number "
                         f"<b>{word}</b> again, and write why it is deleted (the reason is kept in the history).",
                         required=True, ok="Delete letter", kind="dangersolid", icon="delete", extra=g)
    d.text.setPlaceholderText("Why is the letter deleted? (required) – e.g. issued with a wrong date")

    def same(*_):
        d.ok.setEnabled(box.text().strip().lower() == word.lower())
    box.textChanged.connect(same)
    same()
    box.setFocus()
    if not d.exec() or box.text().strip().lower() != word.lower():
        return None
    return d.value()
