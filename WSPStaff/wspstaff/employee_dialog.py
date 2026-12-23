"""Staff member window: profile, contracts & extensions, documents, letters and history (Cabinet decisions and
circulars have their own section, Approvals & Circulars). With no id it is the 'New appointment' form, which also
records the first contract and can go straight on to the appointment letter."""
from __future__ import annotations

import os
from datetime import date, timedelta

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit,
                               QScrollArea, QFrame, QTabWidget, QVBoxLayout, QWidget)
from shiboken6 import isValid

from . import letters, logic, theme
from .db import AccessError, ConflictError
from .dialogs import (AppDialog, DocumentsPanel, FormGrid, MessageDialog, amount_ok, ask, combo, combo_value, error,
                      info, save_first, set_combo)
from .drafts import DraftKeeper, when
from .widgets import Banner, DataTable, DateField, icon_button, tool_button

TITLES = ["Mr.", "Mrs.", "Ms.", "Miss", "Dr.", "Eng."]
GENDERS = ["Male", "Female"]
CONTRACT_KINDS = ["Initial appointment", "Extension", "Re-appointment", "Present contract (from staff list)", "Other"]
TAB_KEYS = ["profile", "contracts", "documents", "letters", "history"]
DATE_KEYS = {"dob", "appointment_date", "duty_report_date", "contract_end", "status_date"}
MONEY_KEYS = {"salary", "current_salary"}


def _ro_line(w, ro):
    if isinstance(w, QLineEdit):
        w.setReadOnly(ro)
    elif isinstance(w, QPlainTextEdit):
        w.setReadOnly(ro)
    elif isinstance(w, QComboBox):
        w.setEnabled(not ro)
    elif isinstance(w, DateField):
        w.set_read_only(ro)


class EmployeeDialog(AppDialog):
    def __init__(self, main, emp_id=None, tab=None, nav_ids=None):
        super().__init__(main, "New appointment", "", icon="addperson" if emp_id is None else "person",
                         key="employee", size=(1060, 780))
        self.main, self.db = main, main.db
        self._loading = False
        self._si_copied = False                # Sinhala designation copied from other staff (to check)
        self.nav_ids = list(nav_ids or [])
        self.emp_id = emp_id
        self.emp = {}
        self.can_edit = main.can("edit_staff")
        self.personal = main.can("view_personal")

        # header: previous / next
        self.b_prev = tool_button("left", "Previous staff member (Alt+Left)", "white")
        self.b_next = tool_button("right", "Next staff member (Alt+Right)", "white")
        self.b_prev.clicked.connect(lambda: self._step(-1))
        self.b_next.clicked.connect(lambda: self._step(1))
        self.b_prev.setShortcut("Alt+Left")
        self.b_next.setShortcut("Alt+Right")
        self.pos_lbl = QLabel()
        self.pos_lbl.setStyleSheet("color: #CFE3F5; background: transparent;")
        for w in (self.b_prev, self.pos_lbl, self.b_next):
            self.header_right.addWidget(w)

        self.facts = Banner("info")
        self.body.addWidget(self.facts)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.body.addWidget(self.tabs, 1)
        self._build_profile()
        self._build_contracts()
        self.docs = DocumentsPanel(main, "employee", None, can_edit=self.can_edit)
        self.tabs.addTab(self.docs, "Documents")
        self._build_letters()
        self._build_history()
        self.tabs.currentChanged.connect(lambda i: self._tab_shown(i))

        self.b_delete = self.add_button("Delete record", "delete", kind="danger", slot=self._delete, left=True)
        self.b_extend = self.add_button("Prepare extension…", "contract", slot=self._extend, left=True)
        self.b_letter = self.add_button("Letter…", "mail", slot=self._letter_menu, left=True)
        self.b_close = self.add_button("Close", slot=self.reject)
        self.b_save = self.add_button("Save", "save", kind="primary", slot=self._save, default=True)
        # what is typed is kept as a draft until it is saved (drafts.py)
        self.drafts = DraftKeeper(self, self.db, "staff", self._draft_data, title=self._draft_title)
        self._offered: set[str] = set()
        self.guide.changed.connect(self.drafts.touch)
        self.guide.track(self.f["status_date"], "Status date (the last day of service)", rule=self._status_dated)
        self.f["status"].currentIndexChanged.connect(self.guide.later)
        self.load(emp_id)
        if tab in TAB_KEYS:
            self.tabs.setCurrentIndex(TAB_KEYS.index(tab))

    # ================================================================== building
    def _build_profile(self):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(4, 10, 12, 10)
        g = FormGrid(2)
        f = self.f = {}
        m = self.main
        g.section("Identity")
        f["emp_no"] = g.add("Employee No.", QLineEdit())
        f["title"] = g.add("Title", combo(TITLES, editable=True))
        f["name"] = g.add("Name with initials *", QLineEdit(), span=2)
        f["name"].setPlaceholderText("e.g. H.M.K. Perera")
        f["full_name"] = g.add("Full name", QLineEdit(), span=2)
        f["name_si"] = g.add("Name in Sinhala", QLineEdit(), span=2,
                             tip="Name with initials in Sinhala, for the Sinhala letters (extension, end of service, "
                                 "release). Write the name only: මයා / මිය is added from the title.")
        f["name_si"].setPlaceholderText("e.g. ඒ.බී. පෙරේරා")
        f["nic"] = g.add("NIC No.", QLineEdit(), tip="Old (9 digits + V/X) or new (12 digits). Date of birth and "
                                                    "gender are read from it.")
        self.nic_lbl = QLabel()
        self.nic_lbl.setObjectName("Muted")
        g.add("", self.nic_lbl)
        f["dob"] = g.add("Date of birth", DateField())
        f["gender"] = g.add("Gender", combo(GENDERS))
        f["nic"].textChanged.connect(self._nic_changed)

        g.section("Appointment")
        f["designation"] = g.add("Designation *", combo(self.db.distinct("designation"), editable=True))
        f["designation_si"] = g.add("Designation in Sinhala", combo(self.db.distinct("designation_si"), editable=True),
                                    tip="For the Sinhala letters, e.g. ලිපිකරු/ය.ලේඛක. If it is left empty, the letters "
                                        "use the Sinhala designation typed for other staff with the same designation.")
        f["designation"].editTextChanged.connect(lambda _t: self._same_designation_si())
        f["designation_si"].lineEdit().textEdited.connect(lambda _t: self._si_typed())
        f["project_id"] = g.add("Cost centre / project *", combo(
            [(p["id"], f"{p.get('cost_centre') or ''} – {p['name']}".strip(" –")) for p in m.visible_projects()]))
        f["work_place"] = g.add("Current work place", combo(self.db.distinct("work_place"), editable=True))
        f["pmu_om"] = g.add("PMU / O&M", combo(logic.PMU_OM))
        f["appointment_basis"] = g.add("Appointment basis", combo(logic.APPOINTMENT_BASIS, editable=True))
        f["personal_file_no"] = g.add("Personal file No.", QLineEdit())
        f["salary_scale"] = g.add("Salary scale / code", combo(self.db.salary_scales(), editable=True),
                                  tip="Choose from the list (scales already used, then the PA circular 10/2025 codes) "
                                      "or type")
        f["salary"] = g.add("Salary at recruitment (Rs.)", QLineEdit())
        f["current_salary"] = g.add("Present salary (Rs.)", QLineEdit())
        f["appointment_date"] = g.add("Appointment date", DateField())
        f["duty_report_date"] = g.add("Duty report date", DateField())
        f["contract_end"] = g.add("Contract valid until", DateField(),
                                  tip="Changes automatically when an extension is approved or a contract record is "
                                      "added in the Contracts tab.")
        f["project_id"].currentIndexChanged.connect(self._suggest_first_end)
        # a new appointment: the usual salary scale / salary for the designation and the usual work place for the
        # project are filled in, so they need not be typed
        f["designation"].currentTextChanged.connect(lambda _t: self._suggest_terms())
        f["project_id"].currentIndexChanged.connect(lambda _i: self._suggest_terms())
        lay.addLayout(g)

        # first contract – new appointments only
        self.first_box = QWidget()
        fg = FormGrid(2)
        fg.setContentsMargins(0, 0, 0, 0)
        fg.section("First contract")
        self.fc_start = fg.add("Contract from *", DateField())
        self.fc_end = fg.add("Contract to *", DateField())
        self.fc_hint = QLabel()
        self.fc_hint.setObjectName("Muted")
        fg.add("", self.fc_hint, span=2)
        self.fc_letter_no = fg.add("Appointment letter No.", QLineEdit())
        self.fc_letter_no.setPlaceholderText("Leave empty to issue it from the program")
        self.fc_make_letter = fg.add("", QCheckBox("Prepare the appointment letter after saving"))
        self.fc_make_letter.setChecked(True)
        self.first_box.setLayout(fg)
        self.fc_start.changed.connect(self._suggest_first_end)
        f["duty_report_date"].changed.connect(self._sync_first_start)
        f["appointment_date"].changed.connect(self._sync_first_start)
        lay.addWidget(self.first_box)
        self._fc_auto_end = None

        g = FormGrid(2)
        g.section("Status")
        f["status"] = g.add("Status", combo(logic.EMP_STATUSES, blank=False))
        f["status_date"] = g.add("Status date", DateField(), tip="The last day of service when the staff member has "
                                 "left. Service, letters and the gratuity form are worked out to this date.")
        f["status_note"] = g.add("Status note", combo(self.db.distinct("status_note"), editable=True), span=2)
        g.section("Contact and other details")
        f["mobile"] = g.add("Mobile", QLineEdit())
        f["email"] = g.add("E-mail", QLineEdit())
        f["address"] = g.add("Address", QPlainTextEdit(), span=2)
        f["address"].setFixedHeight(56)
        f["qualifications"] = g.add("Qualifications", QPlainTextEdit(), span=2)
        f["qualifications"].setFixedHeight(56)
        f["notes"] = g.add("Notes", QPlainTextEdit(), span=2)
        f["notes"].setFixedHeight(56)
        lay.addLayout(g)
        lay.addStretch(1)
        sa.setWidget(host)
        self.tabs.addTab(sa, "Profile")

    def _build_contracts(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 10, 0, 0)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("<b>Contract history</b>"))
        bar.addStretch(1)
        self.b_c_add = icon_button("Add contract record…", "add")
        self.b_c_add.clicked.connect(lambda: self._edit_contract(None))
        self.b_c_edit = icon_button("Edit…", "edit")
        self.b_c_edit.clicked.connect(lambda: self._edit_contract(self._sel(self.c_table)))
        self.b_c_del = icon_button("Delete", "delete", danger=True)
        self.b_c_del.clicked.connect(self._delete_contract)
        for b in (self.b_c_add, self.b_c_edit, self.b_c_del):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.c_table = DataTable([("kind", "Type", "text"), ("start_date", "From", "date"), ("end_date", "To", "date"),
                                  ("_period", "Period", "text"), ("salary", "Salary", "money"),
                                  ("salary_scale", "Scale", "text"), ("letter_no", "Letter No.", "text"),
                                  ("letter_date", "Letter date", "date"), ("approval_ref", "Approval", "text"),
                                  ("notes", "Notes", "text")], table_id="emp_contracts", multi=False,
                                 widths={"kind": 170, "approval_ref": 260, "_period": 120},
                                 empty_title="No contract records", empty_text="Add the appointment and each extension.")
        self.c_table.activated.connect(self._edit_contract)
        self.c_table.selection_changed.connect(self._buttons)
        lay.addWidget(self.c_table, 3)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("<b>Extension requests</b>"))
        bar.addStretch(1)
        self.b_x_new = icon_button("Prepare extension…", "contract", primary=True)
        self.b_x_new.clicked.connect(self._extend)
        self.b_x_open = icon_button("Open request", "open")
        self.b_x_open.clicked.connect(lambda: self._open_ext(self._sel(self.x_table)))
        bar.addWidget(self.b_x_new)
        bar.addWidget(self.b_x_open)
        lay.addLayout(bar)
        self.x_table = DataTable([("ref_no", "Request", "text"), ("start_date", "From", "date"),
                                  ("_end", "To", "date"), ("status", "Status", "chip"), ("performance", "Performance", "text"),
                                  ("created_by", "Prepared by", "text"), ("approved_by", "Approved by", "text"),
                                  ("letter_no", "Letter No.", "text"), ("updated_at", "Last action", "date")],
                                 table_id="emp_ext", multi=False, widths={"ref_no": 130},
                                 empty_title="No extension requests", empty_text="Use Prepare extension.")
        self.x_table.activated.connect(self._open_ext)
        self.x_table.selection_changed.connect(self._buttons)
        lay.addWidget(self.x_table, 2)
        self.tabs.addTab(w, "Contracts && extensions")

    def _build_letters(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 10, 0, 0)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Letters issued to this staff member. The Word files are in the Documents tab too."))
        bar.addStretch(1)
        self.b_l_new = icon_button("New letter…", "mail", primary=True)
        self.b_l_new.clicked.connect(self._letter_menu)
        self.b_l_open = icon_button("Open", "open", tooltip="Open the letter in Word")
        self.b_l_open.clicked.connect(lambda: self._open_letter(self._sel(self.l_table)))
        self.b_l_pdf = icon_button("View PDF", "view", tooltip="See the letter as a PDF")
        self.b_l_pdf.clicked.connect(lambda: self._open_letter(self._sel(self.l_table), pdf=True))
        self.b_l_save_pdf = icon_button("Save as PDF…", "download", tooltip="Save the letter as a PDF file")
        self.b_l_save_pdf.clicked.connect(lambda: self._open_letter(self._sel(self.l_table), pdf=True, save=True))
        self.b_l_del = icon_button("Delete", "delete", danger=True, tooltip="Delete a letter issued by mistake")
        self.b_l_del.clicked.connect(self._delete_letter)
        for b in (self.b_l_new, self.b_l_pdf, self.b_l_save_pdf, self.b_l_open, self.b_l_del):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.l_table = DataTable([("letter_no", "Letter No.", "text"), ("letter_date", "Date", "date"),
                                  ("letter_type", "Type", "text"), ("subject", "Subject", "text"),
                                  ("template", "Format", "text"), ("created_by", "Issued by", "text")],
                                 table_id="emp_letters", multi=False, widths={"letter_no": 170, "subject": 300},
                                 empty_title="No letters yet", empty_text="Use New letter.")
        self.l_table.activated.connect(self._open_letter)
        self.l_table.selection_changed.connect(self._buttons)
        lay.addWidget(self.l_table, 1)
        self.tabs.addTab(w, "Letters")

    def _build_history(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 10, 0, 0)
        self.h_table = DataTable([("ts", "When", "text"), ("user", "User", "text"), ("action", "Action", "text"),
                                  ("details", "Details", "text")], table_id="emp_hist", multi=False,
                                 widths={"ts": 150, "action": 190}, stretch_key="details",
                                 empty_title="No history", empty_text="")
        lay.addWidget(self.h_table, 1)
        self.tabs.addTab(w, "History")

    # ================================================================== loading
    def load(self, emp_id):
        self.emp_id = emp_id
        self.emp = (self.db.get_employee(emp_id) or {}) if emp_id else {}
        if emp_id and not self.emp:
            info(self, "Not found", "This staff record no longer exists.", kind="warning")
            self.reject()
            return
        new = not emp_id
        f = self.f
        self._loading = True
        for k, w in f.items():
            v = self.emp.get(k)
            if isinstance(w, DateField):
                w.set_value(v)
            elif isinstance(w, QComboBox):
                set_combo(w, v if v is not None else ("Active" if k == "status" else None))
            elif isinstance(w, QPlainTextEdit):
                w.setPlainText(v or "")
            elif k in MONEY_KEYS:
                w.setText(logic.fmt_money(v) if v not in (None, "") else "")
            else:
                w.setText("" if v is None else str(v))
        if new:
            set_combo(f["status"], "Active")
            set_combo(f["appointment_basis"], "Project Contract")
            cur = self.main.f_proj.currentData() if hasattr(self.main, "f_proj") else None
            if cur:
                set_combo(f["project_id"], cur)
            self.fc_start.set_value(None)
            self.fc_end.set_value(None)
            self._fc_auto_end = None
            self.fc_letter_no.clear()
        self._loading = False
        self.first_box.setVisible(new)
        f["contract_end"].setVisible(not new)
        lbl = self._label_of(f["contract_end"])
        if lbl:
            lbl.setVisible(not new)
        # personal data
        if not self.personal and not new:
            f["nic"].setText(logic.mask_nic(self.emp.get("nic")))
            f["dob"].set_value(None)
            f["dob"].setToolTip("Hidden at your authority level")
        ro = not self.can_edit
        for k, w in f.items():
            _ro_line(w, ro)
        self._si_copied = False
        if self.can_edit:
            self._same_designation_si()
        self._original = self._collect()
        self._nic_changed()
        # tabs other than profile need a saved record
        for i in range(1, self.tabs.count()):
            self.tabs.setTabEnabled(i, not new)
        if new:
            self.tabs.setCurrentIndex(0)
            self.set_title("New appointment", "Enter the new staff member's details and the first contract. "
                           "Fields marked * are required.")
            self.facts.hide()
        else:
            self._header()
            self.db.log_view("employee", emp_id, f"{self.emp.get('emp_no') or ''} {self.emp.get('name')}")
        self.docs.set_owner(emp_id)
        self._refresh_tabs()
        self._buttons()
        self.f["name"].setFocus()
        if self.can_edit:
            key = "new" if new else str(emp_id)
            self.drafts.start(key)
            if key not in self._offered:
                QTimer.singleShot(0, self._offer_draft)       # once the window is on the screen

    def _label_of(self, widget):
        """FormGrid puts a field's label in the column before it."""
        for grid in self._grids():
            idx = grid.indexOf(widget)
            if idx >= 0:
                r, c, _rs, _cs = grid.getItemPosition(idx)
                it = grid.itemAtPosition(r, c - 1)
                return it.widget() if it else None
        return None

    def _grids(self):
        out = []
        host = self.f["name"].parentWidget()
        if host and host.layout():
            for i in range(host.layout().count()):
                it = host.layout().itemAt(i)
                if isinstance(it.layout(), FormGrid):
                    out.append(it.layout())
        return out

    def _header(self):
        m = self.main
        e = m.emp_by_id.get(self.emp_id) or logic.enrich(self.emp, date.today(), m.rules, m.projects)
        self.set_title(e.get("name") or "Staff member",
                       f"{e.get('designation') or ''} · {e.get('_project') or 'no project'}"
                       + (f" · Emp. No. {e['emp_no']}" if e.get("emp_no") else ""))
        parts = [f"<b>Contract:</b> {e['_state']}"
                 + (f" – until {logic.fmt_date(e.get('contract_end'))}" if e.get("contract_end") else "")
                 + (f" ({e['_days_left']} days)" if isinstance(e.get("_days_left"), int) and e["_days_left"] >= 0 else "")]
        if e.get("_service_txt"):
            parts.append(f"<b>Service:</b> {e['_service_txt']}")
        if e.get("_age") is not None:
            parts.append(f"<b>Age:</b> {e['_age']}" + (f" (age limit on {logic.fmt_date(e['_limit'])})" if e.get("_limit")
                                                        else ""))
        if e.get("_project_close"):
            parts.append(f"<b>Project closes:</b> {logic.fmt_date(e['_project_close'])}")
        if e.get("_ext") in logic.EXT_OPEN:
            parts.append(f"<b>Extension:</b> {e['_ext']}")
        warn = []
        if e.get("_past_limit"):
            warn.append("The contract runs past the age-limit date.")
        if e.get("_beyond_project"):
            warn.append("The contract runs past the project closing date.")
        warn += e.get("_issues") or []
        html = " &nbsp;·&nbsp; ".join(parts)
        if warn:
            html += "<br><span style='color:%s'>⚠ %s</span>" % (theme.DANGER if e.get("_past_limit") or
                                                               e.get("_beyond_project") else theme.WARNING,
                                                               " · ".join(warn))
        self.facts.set_text(html)
        self.facts.show()
        if self.nav_ids and self.emp_id in self.nav_ids:
            i = self.nav_ids.index(self.emp_id)
            self.pos_lbl.setText(f"{i + 1} of {len(self.nav_ids)}")
            self.b_prev.setEnabled(i > 0)
            self.b_next.setEnabled(i < len(self.nav_ids) - 1)
        for w in (self.b_prev, self.b_next, self.pos_lbl):
            w.setVisible(bool(self.nav_ids) and self.emp_id in self.nav_ids)

    def _refresh_tabs(self):
        if not self.emp_id:
            for t in (self.c_table, self.x_table, self.l_table, self.h_table):
                t.set_rows([])
            return
        eid = self.emp_id
        cons = self.db.list_contracts(eid)
        for c in cons:
            c["_period"] = logic.fmt_period(c.get("start_date"), (logic.to_date(c.get("end_date")) or date.today())
                                            + timedelta(days=1)) if c.get("start_date") else ""
        self.c_table.set_rows(list(reversed(cons)))
        xs = [dict(x) for x in self.db.list_extensions() if x["employee_id"] == eid]
        for x in xs:
            x["_end"] = x.get("approved_end") or x.get("end_date")
        self.x_table.set_rows(xs)
        self.l_table.set_rows(self.db.list_letters(eid))
        hist = self.db.list_audit(limit=500, entity="employee", entity_id=eid)
        for h in hist:
            h["ts"] = (h.get("ts") or "").replace("T", "  ")[:17]
        self.h_table.set_rows([h for h in hist if h.get("action") != "Viewed" or self.main.can("audit")])

    def _tab_shown(self, i):
        if TAB_KEYS[i] == "documents":
            self.docs.refresh()

    def _buttons(self):
        new = not self.emp_id
        m = self.main
        self.b_save.setVisible(self.can_edit)
        self.b_save.setText("Save appointment" if new else "Save")
        self.b_close.setText("Cancel" if new else "Close")
        self.b_delete.setVisible(not new and m.can("delete"))
        self.b_extend.setVisible(not new and m.can("ext_create"))
        self.b_letter.setVisible(not new and m.can("ext_letter"))
        self.b_c_add.setVisible(self.can_edit)
        self.b_c_edit.setVisible(self.can_edit)
        self.b_c_del.setVisible(m.can("delete"))
        sel_c = bool(self.c_table.selected_rows())
        self.b_c_edit.setEnabled(sel_c)
        self.b_c_del.setEnabled(sel_c)
        self.b_x_new.setVisible(m.can("ext_create"))
        self.b_x_open.setEnabled(bool(self.x_table.selected_rows()))
        self.b_l_new.setVisible(m.can("ext_letter"))
        sel_l = self.l_table.selected_rows()
        for b in (self.b_l_open, self.b_l_pdf, self.b_l_save_pdf):
            b.setEnabled(bool(sel_l))
        self.b_l_del.setVisible(m.can("ext_letter"))
        self.b_l_del.setEnabled(bool(sel_l and self.db.can_delete_letter(sel_l[0])))

    # ================================================================== profile helpers
    def _nic_changed(self, *_):
        t = self.f["nic"].text().strip()
        if not t or "•" in t:
            self.nic_lbl.setText("")
            return
        n = logic.nic_info(t)
        if not n["valid"]:
            self.nic_lbl.setText(f"<span style='color:{theme.DANGER}'>{n.get('error') or 'Not a valid NIC No.'}</span>")
            return
        dob_now = self.f["dob"].value()
        msg = f"{n['kind']} NIC · born {logic.fmt_date(n['dob'])} · {n['gender']}"
        if dob_now and logic.iso(dob_now) != n["dob"].isoformat():
            msg = f"<span style='color:{theme.WARNING}'>NIC gives {logic.fmt_date(n['dob'])} – the date of birth " \
                  f"entered is {logic.fmt_date(dob_now)}</span>"
        self.nic_lbl.setText(msg)
        if not self._loading and self.can_edit:
            if not dob_now:
                self.f["dob"].set_value(n["dob"])
            if not combo_value(self.f["gender"]):
                set_combo(self.f["gender"], n["gender"])

    def _sync_first_start(self):
        if self._loading or self.emp_id:
            return
        d = self.f["duty_report_date"].value() or self.f["appointment_date"].value()
        if d and not self.fc_start.value():
            self.fc_start.set_value(d)

    def _suggest_first_end(self, *_):
        if self._loading or self.emp_id:
            return
        start = logic.to_date(self.fc_start.value())
        if not start:
            self.fc_hint.setText("")
            return
        p = self.main.projects.get(combo_value(self.f["project_id"])) or {}
        emp = {"contract_end": (start - timedelta(days=1)).isoformat(), "dob": self.f["dob"].value()}
        _s, end, why = logic.suggest_period(emp, p, self.main.rules, start)
        cur = self.fc_end.value()
        if not cur or cur == self._fc_auto_end:
            self.fc_end.set_value(end)
            self._fc_auto_end = end.isoformat()
        self.fc_hint.setText(f"Suggested: until {logic.fmt_date(end)} ({why})."
                             + (f" Project closes {logic.fmt_date(p['closing_date'])}." if p.get("closing_date") else ""))

    def _suggest_terms(self):
        if self._loading or self.emp_id or not self.can_edit:
            return
        f = self.f
        pid = combo_value(f["project_id"])
        terms = self.db.usual_terms(f["designation"].currentText().strip(), pid)
        if not f["salary_scale"].currentText().strip() and terms.get("salary_scale"):
            set_combo(f["salary_scale"], terms["salary_scale"])
        pay = terms.get("current_salary") or terms.get("salary")
        for k in ("salary", "current_salary"):
            if pay and not f[k].text().strip():
                f[k].setText(logic.fmt_money(pay))
                f[k].setToolTip("Filled in from other staff with the same designation – check it")
        if pid and not f["work_place"].currentText().strip():
            r = self.db.conn.execute("SELECT work_place FROM employees WHERE project_id=? AND deleted=0 AND "
                                     "work_place IS NOT NULL AND work_place<>'' GROUP BY work_place "
                                     "ORDER BY COUNT(*) DESC LIMIT 1", (pid,)).fetchone()
            if r:
                set_combo(f["work_place"], r[0])

    # ------------------------------------------------------------------ Sinhala designation
    def _same_designation_si(self):
        """An empty Sinhala designation takes the one typed for other staff with the same designation (marked light
        blue to check). The program does not translate: names and anything not typed before are left to the officer."""
        if self._loading:
            return
        w = self.f["designation_si"]
        if w.currentText().strip() and not self._si_copied:
            return                             # typed or saved by an officer: leave it
        val = self.db.sinhala_designation(self.f["designation"].currentText()) or ""
        self._loading = True
        w.setEditText(val)
        self._loading = False
        self._si_copied = bool(val)
        self._mark_si()

    def _si_typed(self):
        self._si_copied = False
        self._mark_si()

    def _mark_si(self):
        w = self.f["designation_si"]
        self.guide.set_check(w, self._si_copied)
        w.setToolTip("Taken from other staff with the same designation – check it, then save" if self._si_copied
                     else "")

    def _collect(self) -> dict:
        d = {}
        for k, w in self.f.items():
            if isinstance(w, DateField):
                d[k] = w.value()
            elif isinstance(w, QComboBox):
                d[k] = combo_value(w)
            elif isinstance(w, QPlainTextEdit):
                d[k] = w.toPlainText().strip() or None
            else:
                d[k] = w.text().strip() or None
        if not self.personal and self.emp_id:
            d.pop("nic", None)
            d.pop("dob", None)
        return d

    @staticmethod
    def _differs(k, x, y) -> bool:
        if k in MONEY_KEYS:
            x, y = logic.to_num(x), logic.to_num(y)
        return (x or None) != (y or None) and str(x) != str(y)

    def dirty(self) -> bool:
        if not self.can_edit:
            return False
        a, b = self._collect(), self._original
        return any(self._differs(k, a.get(k), b.get(k)) for k in a)

    # ================================================================== drafts
    def _draft_data(self):
        if not self.can_edit or self._loading or not hasattr(self, "_original"):
            return None
        a, b = self._collect(), self._original
        changed = {k: v for k, v in a.items() if self._differs(k, v, b.get(k))}
        first = {}
        if not self.emp_id and changed:
            first = {k: v for k, v in (("start", self.fc_start.value()), ("end", self.fc_end.value()),
                                       ("letter_no", self.fc_letter_no.text().strip())) if v}
        return {"fields": changed, "first": first} if changed else None

    def _draft_title(self):
        return "New appointment" if not self.emp_id else f"{self.emp.get('name') or ''}"

    def _put(self, k, v):
        w = self.f.get(k)
        if w is None:
            return
        if isinstance(w, DateField):
            w.set_value(v)
        elif isinstance(w, QComboBox):
            set_combo(w, v)
        elif isinstance(w, QPlainTextEdit):
            w.setPlainText(v or "")
        else:
            w.setText("" if v is None else str(v))

    def _offer_draft(self):
        key = self.drafts.key
        if not key or key in self._offered or not self.can_edit or not isValid(self):
            return
        self._offered.add(key)
        d = self.drafts.saved()
        data = (d or {}).get("data") or {}
        fields, first = data.get("fields") or {}, data.get("first") or {}
        if not fields:
            return
        who = "the new appointment" if key == "new" else f"the record of <b>{self.emp.get('name') or ''}</b>"
        self.drafts.paused = True
        m = MessageDialog(self, "Unsaved changes found",
                          f"Changes you made to {who} on {when(d.get('saved_at'))} were not saved (the window was "
                          "closed, or the program or the PC stopped).<br><br>Put them back? Check them, then save.",
                          kind="question", buttons=(("Discard them", "fresh", "default"),
                                                    ("Put them back", "restore", "primary")))
        m.exec()
        self.drafts.paused = False
        if m.result_key == "restore":
            if not self.personal and self.emp_id:
                fields = {k: v for k, v in fields.items() if k not in ("nic", "dob")}
            for k, v in fields.items():
                self._put(k, v)
            if first and not self.emp_id:
                self.fc_start.set_value(first.get("start"))
                self.fc_end.set_value(first.get("end"))
                self.fc_letter_no.setText(first.get("letter_no") or "")
            self.guide.later()
            self.drafts.touch()
            self.main.toast(f"{len(fields)} change(s) put back – check them, then save")
        elif m.result_key == "fresh":
            self.drafts.discard()

    # ================================================================== saving
    def _validate(self, d) -> bool:
        new = not self.emp_id
        miss = self.guide.missing()
        if not new:                            # older records: only the name is needed to save a correction
            miss = [e for e in miss if e.widget in (self.f["name"], self.f["status_date"])]
        if not self.guide.require(miss):
            return False
        if not all(amount_ok(self, self.f[k]) for k in MONEY_KEYS):
            return False
        warn = []
        if d.get("nic"):
            n = logic.nic_info(d["nic"])
            if not n["valid"]:
                warn.append(f"The NIC No. is not valid ({n.get('error')}).")
            elif d.get("dob") and logic.iso(d["dob"]) != n["dob"].isoformat():
                warn.append(f"The date of birth does not match the NIC (NIC gives {logic.fmt_date(n['dob'])}).")
            other = self.db.find_employee(nic=d["nic"])
            if other and other["id"] != self.emp_id:
                warn.append(f"The NIC No. is already used by <b>{other['name']}</b> ({other.get('designation') or ''}).")
        if d.get("emp_no"):
            other = self.db.find_employee(emp_no=d["emp_no"])
            if other and other["id"] != self.emp_id:
                info(self, "Employee No.", f"Employee No. {d['emp_no']} already belongs to <b>{other['name']}</b>.",
                     kind="warning")
                return False
        if new:
            s, e = logic.to_date(self.fc_start.value()), logic.to_date(self.fc_end.value())
            if e < s:
                info(self, "First contract", "The contract ends before it starts.", kind="warning")
                return False
            lim = logic.limit_date(d.get("dob"), self.main.rules)
            if lim and e > lim:
                warn.append(f"The contract runs past the age-limit date ({logic.fmt_date(lim)}).")
            p = self.main.projects.get(d.get("project_id")) or {}
            close = logic.to_date(p.get("closing_date"))
            if close and e > close:
                warn.append(f"The contract runs past the project closing date ({logic.fmt_date(close)}).")
        if warn and not ask(self, "Please check", "<br>".join(f"• {w}" for w in warn) + "<br><br>Save anyway?",
                            yes="Save anyway", kind="warning"):
            return False
        return True

    def _left_now(self, d) -> bool:
        """The status was changed here from Active to one of the leaving statuses."""
        return d.get("status") != "Active" and (self.emp.get("status") or "Active") == "Active"

    def _status_dated(self) -> bool:
        """The date is needed when somebody leaves; records that came without one can still be corrected."""
        st = combo_value(self.f["status"])
        return bool(self.f["status_date"].value()) or st == "Active" or (bool(self.emp_id) and
                                                                         st == self.emp.get("status"))

    def _offer_cancel_extension(self, status):
        x = self.db.open_extension_for(self.emp_id)
        if x and ask(self, "Extension request still open", f"Extension request <b>{x['ref_no']}</b> ({x['status']}) of "
                     f"{self.emp.get('name') or 'this staff member'} is still open, and nobody can decide on it now that "
                     f"the status is <b>{status}</b>.<br><br>Cancel the request?", yes="Cancel the request",
                     no="Leave it open"):
            try:
                self.db.close_open_extension(self.emp_id, f"Status changed to {status}")
            except Exception as e:  # noqa: BLE001
                error(self, "Request not cancelled", e)

    def _save(self) -> bool:
        if not self.can_edit:
            return False
        d = self._collect()
        if not self._validate(d):
            return False
        new = not self.emp_id
        try:
            if new:
                d.pop("contract_end", None)
                with self.db.change():             # the staff record with its first contract, or neither
                    eid = self.db.save_employee(d)
                    self.db.add_contract({"employee_id": eid, "kind": "Initial appointment",
                                          "start_date": self.fc_start.value(), "end_date": self.fc_end.value(),
                                          "salary": d.get("salary"), "salary_scale": d.get("salary_scale"),
                                          "letter_no": self.fc_letter_no.text().strip() or None})
            else:
                eid = self.db.save_employee({**d, "id": self.emp_id}, expected_updated_at=self.emp.get("updated_at") or "")
        except ConflictError as e:
            if ask(self, "Changed by someone else", f"{e}<br><br>Reload the record with the other officer's changes? "
                   "What you typed is kept, and you are asked to put it back afterwards.", yes="Reload"):
                self.drafts.save_now()
                self._offered.discard(self.drafts.key or "")
                self.load(self.emp_id)
            return False
        except (ValueError, AccessError) as e:
            info(self, "Not saved", str(e), kind="warning")
            return False
        except Exception as e:  # noqa: BLE001
            error(self, "Not saved", e)
            return False
        self.drafts.discard()                  # saved: the draft is no longer needed
        if not new and self._left_now(d):
            self._offer_cancel_extension(d["status"])
        self.main.reload()
        make_letter = new and self.fc_make_letter.isChecked() and self.main.can("ext_letter") \
            and not self.fc_letter_no.text().strip()
        self.main.toast("New appointment recorded" if new else "Saved")
        if new and eid not in self.nav_ids:
            self.nav_ids = []
        self.load(eid)
        if make_letter:
            self.main.open_letter(eid, "Appointment letter")
            self._refresh_tabs()
            self.tabs.setCurrentIndex(TAB_KEYS.index("letters"))
        return True

    def _confirm_leave(self) -> bool:
        if not self.dirty():
            return True
        c = save_first(self, "Save the changes to this record?" if self.emp_id else "Save this new appointment?")
        if c == "save":
            return self._save()
        if c == "discard":
            self.drafts.discard()
            return True
        return False

    def reject(self):
        if self._confirm_leave():
            self.drafts.stop()
            super().reject()

    def _step(self, d):
        if self.emp_id not in self.nav_ids or not self._confirm_leave():
            return
        i = self.nav_ids.index(self.emp_id) + d
        if 0 <= i < len(self.nav_ids):
            cur = self.tabs.currentIndex()
            self.load(self.nav_ids[i])
            self.tabs.setCurrentIndex(cur)

    def _delete(self):
        if not ask(self, "Delete staff record", f"Delete <b>{self.emp.get('name')}</b>?<br><br>The record is hidden "
                   "from all lists but kept in the database with its history for audit.", yes="Delete", danger=True):
            return
        try:
            self.db.delete_employee(self.emp_id)
        except Exception as e:  # noqa: BLE001
            error(self, "Not deleted", e)
            return
        self.drafts.discard()
        self.drafts.stop()
        self.main.reload()
        self.main.toast("Staff record deleted")
        self._original = self._collect()
        super().reject()

    # ================================================================== other tabs
    def _sel(self, table):
        s = table.selected_rows()
        return s[0] if s else None

    def _extend(self):
        if self.dirty() and not self._save():
            return
        self.main.open_extension(None, self.emp_id)
        self._after_child()

    def _open_ext(self, row):
        if row:
            self.main.open_extension(row["id"], self.emp_id)
            self._after_child()

    def _after_child(self):
        self.emp = self.db.get_employee(self.emp_id) or self.emp
        self._original_from_db()
        self._header()
        self._refresh_tabs()

    def _original_from_db(self):
        # contract_end may change through extensions; keep the form in step without losing edits
        v = self.emp.get("contract_end")
        if self.f["contract_end"].value() == self._original.get("contract_end"):
            self._loading = True
            self.f["contract_end"].set_value(v)
            self._loading = False
        self._original["contract_end"] = logic.iso(v) if v else None
        self._original["updated_at"] = self.emp.get("updated_at")

    def _edit_contract(self, row):
        if not self.can_edit:
            return
        d = ContractDialog(self, self.emp_id, row)
        if d.exec():
            self.main.reload()
            self._after_child()

    def _delete_contract(self):
        r = self._sel(self.c_table)
        if r and ask(self, "Delete contract record", f"Delete the {r.get('kind') or ''} record "
                     f"{logic.fmt_date(r.get('start_date'))} – {logic.fmt_date(r.get('end_date'))}?<br><br>"
                     "The 'Contract valid until' date is not changed automatically.", yes="Delete", danger=True):
            try:
                self.db.delete_contract(r["id"])
            except Exception as e:  # noqa: BLE001
                error(self, "Not deleted", e)
                return
            self.main.reload()
            self._after_child()

    def _letter_menu(self):
        if self.dirty() and not self._save():
            return
        m = QMenu(self)
        for t in letters.LETTER_TYPES:
            m.addAction(t, lambda t=t: self._new_letter(t))
        btn = self.sender() if self.sender() else self.b_letter
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _new_letter(self, t):
        ext = None
        if t == "Contract extension letter":
            xs = [x for x in self.db.list_extensions() if x["employee_id"] == self.emp_id and x["status"] == "Approved"]
            ext = xs[0]["id"] if xs else None
        self.main.open_letter(self.emp_id, t, ext)
        self._after_child()
        self.tabs.setCurrentIndex(TAB_KEYS.index("letters"))

    def _delete_letter(self):
        from .letter_dialog import delete_issued_letter
        if delete_issued_letter(self, self.main, self._sel(self.l_table)):
            self.main.reload()
            self._after_child()
            self.docs.refresh()

    def _open_letter(self, row, pdf=False, save=False):
        if not row:
            return
        doc = next((d for d in self.db.list_documents("employee", self.emp_id) if d["id"] == row.get("document_id")), None)
        if doc and pdf and os.path.exists(doc["path"]):
            from . import pdf as pdf_mod
            pdf_mod.view_or_save(self, doc["path"], save, what=f"letter {row.get('letter_no') or ''}".strip(),
                                 main=self.main)
        elif doc:
            from . import pdf as pdf_mod
            pdf_mod.open_word(self, doc["path"])
        else:
            info(self, "Letter", "The Word file of this letter is no longer in the documents.", kind="warning")


class ContractDialog(AppDialog):
    """Add or correct one contract record (appointment, extension, re-appointment)."""

    def __init__(self, parent, employee_id, row=None):
        super().__init__(parent, "Contract record", "Each appointment and extension of the staff member.",
                         icon="contract", size=(640, 460), resizable=False)
        self.db, self.employee_id, self.row = parent.db, employee_id, row or {}
        r = self.row
        g = FormGrid(2)
        self.kind = g.add("Type", combo(CONTRACT_KINDS, editable=True, current=r.get("kind") or "Extension"), span=2)
        self.start = g.add("From *", DateField())
        self.start.set_value(r.get("start_date"))
        self.end = g.add("To *", DateField())
        self.end.set_value(r.get("end_date"))
        self.salary = g.add("Salary (Rs.)", QLineEdit(logic.fmt_money(r["salary"]) if r.get("salary") else ""))
        self.scale = g.add("Salary scale", combo(self.db.salary_scales(), editable=True, current=r.get("salary_scale")))
        self.letter_no = g.add("Letter No.", QLineEdit(r.get("letter_no") or ""))
        self.letter_date = g.add("Letter date", DateField())
        self.letter_date.set_value(r.get("letter_date"))
        refs = [x[0] for x in self.db.conn.execute(
            "SELECT approval_ref FROM contracts WHERE approval_ref IS NOT NULL AND approval_ref<>'' "
            "GROUP BY approval_ref ORDER BY MAX(id) DESC LIMIT 30")]
        self.approval = g.add("Approval reference", combo(refs, editable=True, current=r.get("approval_ref")), span=2)
        self.notes = g.add("Notes", QLineEdit(r.get("notes") or ""), span=2)
        self.update_end = g.add("", QCheckBox("Update 'Contract valid until' to the latest contract end"), span=2)
        self.update_end.setChecked(True)
        self.body.addLayout(g)
        self.body.addStretch(1)
        self.watch_unsaved()                    # ask before closing with changes not saved
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Save", "save", kind="primary", slot=self._save, default=True)
        if r.get("extension_id"):
            for w in (self.start, self.end):
                w.set_read_only(True)
            self.sub_lbl.setText("Created by an approved extension request – the period can only be changed there.")

    def _save(self):
        if not self.guide.require() or not amount_ok(self, self.salary):
            return
        data = {"id": self.row.get("id"), "employee_id": self.employee_id, "kind": combo_value(self.kind),
                "start_date": self.start.value(), "end_date": self.end.value(), "salary": self.salary.text(),
                "salary_scale": self.scale.currentText().strip(), "letter_no": self.letter_no.text(),
                "letter_date": self.letter_date.value(), "approval_ref": self.approval.currentText().strip(),
                "notes": self.notes.text(), "extension_id": self.row.get("extension_id")}
        try:
            self.db.add_contract(data, update_employee=self.update_end.isChecked())
        except Exception as e:  # noqa: BLE001
            error(self, "Not saved", e)
            return
        self.accept()

