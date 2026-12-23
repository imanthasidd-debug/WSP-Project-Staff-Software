"""Contract extension request window (one staff member) and the bulk window (many at once).

Draft → Submitted → Recommended → Approved → Letter issued, with Return / Not recommend / Reject /
Cancel. Each button appears only for an officer whose authority level allows it, and the officer
who prepared or recommended a request cannot approve it (separation of duties).

Most requests come from the Project Director by letter: the request is typed in, and the scanned letter
is saved in the staff member's documents. A Project Director who submits a request recommends it too."""
from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QItemSelectionModel, Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QPlainTextEdit, QPushButton, QRadioButton, QSpinBox,
                               QSplitter, QTabWidget, QVBoxLayout, QWidget)
from shiboken6 import isValid

from . import logic, theme
from .db import AccessError, ConflictError
from .dialogs import (AppDialog, DocumentsPanel, FormGrid, MessageDialog, TextPromptDialog, amount_ok, ask, combo,
                      error, info, open_file, save_first, set_combo)
from .drafts import DraftKeeper, when
from .widgets import Banner, DataTable, DateField

ICON_OK, ICON_WARN, ICON_ERR = "✔", "⚠", "✖"
# the usual reasons, offered in a drop-down so the justification need not be typed
JUSTIFICATIONS = [
    "The project work is in progress and the services of the officer are needed until it is completed.",
    "The officer supervises construction contracts that are still in progress.",
    "The officer's performance is satisfactory and there is no replacement for the post.",
    "The officer is needed for the operation and maintenance of the completed schemes until they are handed over.",
    "The officer is needed until the end of the defects liability period of the contracts.",
    "The officer is needed for the financial closing and final accounts of the project.",
]


def justification_choices(db) -> list:
    """The usual reasons, then the justifications written for earlier requests (most used first)."""
    past = [r[0] for r in db.conn.execute(
        "SELECT justification FROM extensions WHERE justification IS NOT NULL AND justification<>'' "
        "GROUP BY justification ORDER BY COUNT(*) DESC, MAX(id) DESC LIMIT 20")]
    return JUSTIFICATIONS + [j for j in past if j not in JUSTIFICATIONS]


def request_from_choices(main, project_id) -> list[str]:
    """Who usually asks for an extension: the Project Director of the staff member's project, then the senders
    typed in earlier requests."""
    p = main.projects.get(project_id) or {}
    proj = p.get("short_name") or p.get("name") or ""
    out = []
    if proj:
        out.append(f"Project Director, {proj}")
        if (p.get("director") or "").strip():
            out.append(f"{p['director'].strip()}, Project Director, {proj}")
    out.append("Project Director")
    for r in main.db.conn.execute("SELECT DISTINCT request_from FROM extensions WHERE request_from IS NOT NULL "
                                  "ORDER BY request_from"):
        if r[0] and r[0] not in out:
            out.append(r[0])
    return out


def _cabinet_options(main, project_id):
    rows = [c for c in main.cabinet if c.get("project_id") == project_id] + \
           [c for c in main.cabinet if not c.get("project_id")]
    return [(c["id"], f"{c.get('ref_no') or 'No ref.'} · {logic.fmt_date(c.get('decision_date'))} · "
                      f"{(c.get('subject') or '')[:70]}") for c in rows]


def _default_cabinet(main, project_id):
    rows = sorted([c for c in main.cabinet if c.get("project_id") == project_id],
                  key=lambda c: (c.get("approved_until") or "", c.get("decision_date") or ""), reverse=True)
    return rows[0]["id"] if rows else None


def _circulars_for(main, project_id, keep=()) -> list[dict]:
    """The circulars in force that apply to the project (and the ones in `keep`, already chosen)."""
    return [c for c in main.circulars if c["id"] in keep
            or (c.get("status") == "In force" and (not c["_ids"] or project_id in c["_ids"]))]


# relied on by nearly every extension: ticked when a request is prepared
USUAL_CIRCULARS = ("Contract extension", "Cadre approval", "Retirement / age limit")


def usual_circulars(main, project_id) -> str | None:
    return ",".join(str(c["id"]) for c in _circulars_for(main, project_id)
                    if c.get("category") in USUAL_CIRCULARS) or None


def _cadre_for(main, emp):
    d = (emp.get("designation") or "").lower()
    return next((c for c in main.cadre if c.get("project_id") == emp.get("project_id")
                 and (c.get("designation") or "").lower() == d), None)


def _checks(main, emp, start, end, cabinet_id, performance, exclude_id=None):
    proj = main.projects.get(emp.get("project_id"))
    other = main.db.open_extension_for(emp["id"], exclude_id=exclude_id) is not None
    return logic.check_extension(emp, proj, start, end, main.rules, cabinet=main.db.get_cabinet(cabinet_id),
                                 cadre=_cadre_for(main, emp), performance=performance, other_open=other,
                                 issues=emp.get("_issues"))


def _checks_html(items):
    col = {"ok": theme.SUCCESS, "warn": theme.WARNING, "error": theme.DANGER}
    ic = {"ok": ICON_OK, "warn": ICON_WARN, "error": ICON_ERR}
    return "".join(f"<p style='margin:0 0 6px 0'><span style='color:{col[k]}; font-weight:700'>{ic[k]}</span>&nbsp; "
                   f"{m}</p>" for k, m in items)


class ExtensionDialog(AppDialog):
    def __init__(self, main, ext_id=None, employee_id=None):
        super().__init__(main, "Contract extension", "", icon="contract", key="extension", size=(1120, 780))
        self.main, self.db = main, main.db
        self.ext_id = ext_id
        self.ext = self.db.get_extension(ext_id) if ext_id else {}
        self.employee_id = self.ext.get("employee_id") if self.ext else employee_id
        self.emp = main.emp_by_id.get(self.employee_id) or {}
        if not self.emp:
            raw = self.db.get_employee(self.employee_id)
            self.emp = logic.enrich(raw, date.today(), main.rules, main.projects) if raw else {}

        self.items = []
        self.summary = Banner("info")
        self.body.addWidget(self.summary)
        split = QSplitter()
        self.body.addWidget(split, 1)

        # ------------------------------------------------------------ left: the request
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 10, 0)
        g = FormGrid(2)
        g.section("Request")
        self.f_req_from = g.add("Requested by", combo(request_from_choices(main, self.emp.get("project_id")),
                                                      editable=True), span=2,
                                tip="Who asked for the extension – usually the Project Director, by letter")
        self.f_req_ref = g.add("Their letter No.", QLineEdit())
        self.f_req_date = g.add("Letter date", DateField())
        self.f_req_text = QPlainTextEdit()
        self.f_req_text.setPlaceholderText("Type the request as it is in the letter")
        self.f_req_text.setMinimumHeight(70)
        self.f_req_text.setMaximumHeight(120)
        g.add("Request", self.f_req_text, span=2)
        rq = QHBoxLayout()
        rq.setContentsMargins(0, 0, 0, 0)
        self.req_doc_lbl = QLabel()
        self.req_doc_lbl.setObjectName("Muted")
        self.req_doc_lbl.setWordWrap(True)
        rq.addWidget(self.req_doc_lbl, 1)
        self.b_req_view = QPushButton("Open")
        self.b_req_view.clicked.connect(self._view_request_letter)
        self.b_req_attach = QPushButton("Attach scanned letter…")
        self.b_req_attach.setToolTip("The scanned letter is saved in the staff member's documents (Documents tab of "
                                     "the staff record) and linked to this request")
        self.b_req_attach.clicked.connect(self._attach_request_letter)
        rq.addWidget(self.b_req_view)
        rq.addWidget(self.b_req_attach)
        rqw = QWidget()
        rqw.setLayout(rq)
        g.add("Scanned letter", rqw, span=2)
        g.section("Extension period")
        self.f_start = g.add("From *", DateField())
        self.f_end = g.add("To *", DateField())
        quick = QHBoxLayout()
        quick.setSpacing(6)
        self.quick_btns = []
        for label_, months in (("6 months", 6), ("1 year", 12), ("2 years", 24), ("Project end", "project"),
                               ("Age limit", "age")):
            b = QPushButton(label_)
            b.setObjectName("Chip")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, m=months: self._quick(m))
            quick.addWidget(b)
            self.quick_btns.append(b)
        quick.addStretch(1)
        qw = QWidget()
        qw.setLayout(quick)
        quick.setContentsMargins(0, 0, 0, 0)
        g.add("Quick period", qw, span=2)
        self.quick_w = qw
        self.quick_lbl = g.itemAtPosition(g.getItemPosition(g.indexOf(qw))[0], 0).widget()
        self.period_lbl = QLabel()
        self.period_lbl.setObjectName("Muted")
        g.add("", self.period_lbl, span=2)
        g.section("Terms")
        self.f_salary = g.add("Monthly salary (Rs.)", QLineEdit())
        self.f_scale = g.add("Salary scale / code", combo(self.db.salary_scales(), editable=True))
        self.f_perf = g.add("Performance", combo(logic.PERFORMANCE, blank=False))
        self.f_batch = g.add("Batch", QLineEdit())
        self.f_batch.setReadOnly(True)
        self.f_batch.setPlaceholderText("(single request)")
        g.section("Approvals relied on")
        self.f_cab = g.add("Cabinet decision", combo(_cabinet_options(main, self.emp.get("project_id"))), span=2)
        if self.f_cab.count() <= 1:
            self.f_cab.setToolTip("No Cabinet decision is recorded for this project (Approvals & Circulars).")
        self.f_circ = QListWidget()
        self.f_circ.setMaximumHeight(120)
        g.add("Circulars", self.f_circ, span=2)
        g.section("Justification")
        self.f_just_pick = combo([(j, j) for j in justification_choices(self.db)])
        self.f_just_pick.setItemText(0, "Add a usual reason…")
        self.f_just_pick.activated.connect(self._pick_just)
        g.add("Usual reasons", self.f_just_pick, span=2,
              tip="Choose a reason to add it to the justification – edit the text afterwards if needed")
        self.f_just = QPlainTextEdit()
        self.f_just.setPlaceholderText("Choose usual reasons above, or write why the extension is needed")
        self.f_just.setMinimumHeight(80)
        g.add("Justification", self.f_just, span=2)
        ll.addLayout(g)
        ll.addStretch(1)
        split.addWidget(left)

        # ------------------------------------------------------------ right: checks, trail, documents
        self.rtabs = QTabWidget()
        self.rtabs.setDocumentMode(True)
        cw = QWidget()
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(4, 10, 4, 4)
        self.checks_lbl = QLabel()
        self.checks_lbl.setWordWrap(True)
        self.checks_lbl.setTextFormat(Qt.RichText)
        self.checks_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        cl.addWidget(self.checks_lbl)
        self.ack_lbl = QLabel()
        self.ack_lbl.setWordWrap(True)
        self.ack_lbl.setObjectName("Muted")
        cl.addWidget(self.ack_lbl)
        cl.addStretch(1)
        self.rtabs.addTab(cw, "Checks")
        self.trail = DataTable([("ts", "When", "text"), ("user", "Officer", "text"), ("action", "Action", "text"),
                                ("to_status", "Status", "chip"), ("remarks", "Remarks", "text")], table_id="ext_trail",
                               multi=False, widths={"ts": 130, "action": 150}, stretch_key="remarks",
                               empty_title="Not saved yet", empty_text="The approval trail starts when you save.")
        self.rtabs.addTab(self.trail, "Approval trail")
        self.docs = DocumentsPanel(main, "extension", ext_id, can_edit=main.can("documents"),
                                   default_type="Performance evaluation")
        self.rtabs.addTab(self.docs, "Documents")
        split.addWidget(self.rtabs)
        split.setSizes([620, 460])

        for w in (self.f_start, self.f_end):
            w.changed.connect(self._update_checks)
        self.f_perf.currentIndexChanged.connect(self._update_checks)
        self.f_cab.currentIndexChanged.connect(self._update_checks)

        # ------------------------------------------------------------ footer
        self.b_cancel_req = self.add_button("Cancel request", "close", kind="danger", slot=lambda: self._act("cancel"),
                                            left=True)
        self.b_staff = self.add_button("Staff record", "person", left=True, slot=self._staff_record)
        self.b_close = self.add_button("Close", slot=self.reject)
        self.b_save = self.add_button("Save draft", "save", slot=self._save_clicked)
        self.action_btns = {}
        for key, icon, kind in (("submit", "send", "primary"), ("return_rec", "return", "default"),
                                ("not_recommend", "reject", "danger"), ("recommend", "approve", "primary"),
                                ("return_app", "return", "default"), ("reject", "reject", "danger"),
                                ("approve", "approve", "primary"), ("letter", "mail", "primary")):
            label_ = logic.ACTIONS[key][0] if key != "letter" else "Issue letter…"
            self.action_btns[key] = self.add_button(label_, icon, kind=kind, slot=lambda _=False, k=key: self._act(k))
        # what is typed is kept as a draft until it is saved (drafts.py)
        self.drafts = DraftKeeper(self, self.db, "extension", self._draft_data,
                                  title=lambda: str(self.emp.get("name") or ""))
        self._offered: set[str] = set()
        self._load()
        for sig in (self.f_start.changed, self.f_end.changed, self.f_req_date.changed, self.f_salary.textChanged,
                    self.f_scale.currentTextChanged, self.f_perf.currentIndexChanged, self.f_cab.currentIndexChanged,
                    self.f_circ.itemChanged, self.f_just.textChanged, self.f_req_from.currentTextChanged,
                    self.f_req_ref.textChanged, self.f_req_text.textChanged):
            sig.connect(self.drafts.touch)

    # ================================================================== load / state
    def _load(self):
        x = self.ext
        e = self.emp
        new = not self.ext_id
        self.editable = (new or x.get("status") in ("Draft", "Returned")) and self.main.can("ext_create")
        p = self.main.projects.get(e.get("project_id")) or {}
        title = f"Extension request {x['ref_no']}" if x else "New contract extension"
        self.set_title(title, f"{e.get('name')} · {e.get('designation') or ''} · {e.get('_project') or ''}"
                       + (f" · Emp. No. {e['emp_no']}" if e.get("emp_no") else "")
                       + (f"   —   {x['status']}" if x else ""))
        cur_end = x.get("current_end") if x and x.get("status") not in ("Draft", "Returned") else e.get("contract_end")
        parts = [f"<b>Present contract until:</b> {logic.fmt_date(cur_end) or 'not recorded'}"]
        if e.get("_days_left") is not None and not x.get("approved_at"):
            parts.append(f"({e['_days_left']} days)" if e["_days_left"] >= 0 else f"(expired {-e['_days_left']} days ago)")
        if e.get("_service_txt"):
            parts.append(f"<b>Service:</b> {e['_service_txt']}")
        if e.get("_age") is not None:
            parts.append(f"<b>Age:</b> {e['_age']}")
        if e.get("_limit"):
            parts.append(f"<b>Age limit:</b> {logic.fmt_date(e['_limit'])}")
        if p.get("closing_date"):
            parts.append(f"<b>Project closes:</b> {logic.fmt_date(p['closing_date'])}")
        self.summary.set_text(" &nbsp; ".join(parts))

        # circulars that apply to the project and are in force
        self.f_circ.clear()
        pid = e.get("project_id")
        chosen = {int(i) for i in str((usual_circulars(self.main, pid) if new else x.get("circular_ids")) or "").split(",")
                  if i.strip().isdigit()}
        for c in _circulars_for(self.main, pid, keep=chosen):
            it = QListWidgetItem(f"{c.get('number') or ''} – {c.get('subject') or ''} ({c.get('issued_by') or ''})")
            it.setData(Qt.UserRole, c["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if c["id"] in chosen else Qt.Unchecked)
            self.f_circ.addItem(it)
        if not self.f_circ.count():
            it = QListWidgetItem("No circulars in force are recorded (Approvals & Circulars).")
            it.setFlags(Qt.NoItemFlags)
            self.f_circ.addItem(it)

        self._loading = True
        if new:
            s, en, why = logic.suggest_period(e, p, self.main.rules)
            self.f_start.set_value(s)
            self.f_end.set_value(en)
            self.period_lbl.setText(f"Suggested: {why}.")
            self.f_salary.setText(logic.fmt_money(e["current_salary"]) if e.get("current_salary") else "")
            set_combo(self.f_scale, e.get("salary_scale"))
            set_combo(self.f_perf, "Not evaluated")
            set_combo(self.f_cab, _default_cabinet(self.main, pid))
            self.f_batch.clear()
            self.f_just.setPlainText("")
            # a Project Director entering their own request: suggested (light blue) – otherwise chosen or typed
            own = logic.submit_recommends(self.db.level, self.main.rules)
            choices = request_from_choices(self.main, pid)
            set_combo(self.f_req_from, choices[0] if own and choices else None)
            self.guide.set_check(self.f_req_from, own and bool(choices))
            self.f_req_ref.clear()
            self.f_req_date.set_value(None)
            self.f_req_text.setPlainText("")
        else:
            self.f_start.set_value(x.get("start_date"))
            self.f_end.set_value(x.get("end_date"))
            self.f_salary.setText(logic.fmt_money(x["salary"]) if x.get("salary") else "")
            set_combo(self.f_scale, x.get("salary_scale"))
            set_combo(self.f_perf, x.get("performance") or "Not evaluated")
            set_combo(self.f_cab, x.get("cabinet_id"))
            self.f_batch.setText(x.get("batch_ref") or "")
            self.f_just.setPlainText(x.get("justification") or "")
            set_combo(self.f_req_from, x.get("request_from"))
            self.guide.set_check(self.f_req_from, False)
            self.f_req_ref.setText(x.get("request_ref") or "")
            self.f_req_date.set_value(x.get("request_date"))
            self.f_req_text.setPlainText(x.get("request_text") or "")
            if x.get("approved_end") and x["approved_end"] != x.get("end_date"):
                self.period_lbl.setText(f"Approved until {logic.fmt_date(x['approved_end'])} "
                                        f"(requested {logic.fmt_date(x['end_date'])}).")
            else:
                self.period_lbl.setText(f"{logic.fmt_period(x.get('start_date'), (logic.to_date(x.get('end_date')) or date.today()) + timedelta(days=1))}")
        self._loading = False
        ro = not self.editable
        for w in (self.f_start, self.f_end):
            w.set_read_only(ro)
        self.f_salary.setReadOnly(ro)
        self.f_scale.setEnabled(not ro)
        self.f_just.setReadOnly(ro)
        self.f_just_pick.setVisible(not ro)
        for w in (self.f_perf, self.f_cab):
            w.setEnabled(not ro)
        self.f_circ.setEnabled(not ro)
        self.f_req_from.setEnabled(not ro)
        self.f_req_ref.setReadOnly(ro)
        self.f_req_date.set_read_only(ro)
        self.f_req_text.setReadOnly(ro)
        doc = self.db.request_letter(x) if x else None
        self.req_doc_lbl.setText(f"{doc['filename']} – in the staff member's documents" if doc else
                                 "No scanned letter attached yet")
        self.b_req_view.setVisible(bool(doc))
        self.b_req_attach.setText("Replace scanned letter…" if doc else "Attach scanned letter…")
        self.b_req_attach.setVisible(self.main.can("ext_create") and self.main.can("documents")
                                     and (x or {}).get("status", "Draft") in logic.EXT_OPEN)
        self.quick_w.setVisible(not ro)
        self.quick_lbl.setVisible(not ro)

        rows = self.db.ext_actions(self.ext_id) if self.ext_id else []
        for r in rows:
            r["ts"] = (r.get("ts") or "").replace("T", " ")[:16]
        self.trail.set_rows(list(reversed(rows)))
        self.docs.set_owner(self.ext_id)
        self._original, self._salary_was = self._collect(), self.f_salary.text().strip()
        self._update_checks()
        self._buttons()
        key = None if not self.editable else str(self.ext_id) if self.ext_id else f"new:{self.employee_id}"
        self.drafts.start(key)
        if key and key not in self._offered:
            QTimer.singleShot(0, self._offer_draft)       # once the window is on the screen

    def _staff_record(self):
        self.main.open_employee(self.employee_id, tab="contracts")
        self.emp = self.main.emp_by_id.get(self.employee_id) or self.emp
        if self._dirty():
            self._update_checks()                         # with the corrected record; what is typed here stays
        else:
            self._load()

    def _buttons(self):
        x = self.ext or {"status": "Draft", "created_by": self.db.user}
        allowed = logic.allowed_actions(x, self.db.level, self.db.user, self.main.rules) if self.ext_id else \
            (["submit"] if self.main.can("ext_submit") else [])
        for k, b in self.action_btns.items():
            show = k in allowed
            b.setVisible(show)
            if show:
                why = logic.sod_conflict(x, k, self.db.user, self.main.rules)
                b.setEnabled(not why)
                b.setToolTip(why or "")
        self.b_cancel_req.setVisible("cancel" in allowed)
        self.b_save.setVisible(self.editable)
        self.b_save.setText("Save draft")
        if "submit" in allowed and not int(self.main.rules.get("require_recommendation", 1)):
            self.action_btns["submit"].setText("Submit for approval")
        elif "submit" in allowed and logic.submit_recommends(self.db.level, self.main.rules):
            self.action_btns["submit"].setText("Submit with my recommendation")

    def _collect(self) -> dict:
        circ = []
        for i in range(self.f_circ.count()):
            it = self.f_circ.item(i)
            if it.data(Qt.UserRole) and it.checkState() == Qt.Checked:
                circ.append(str(it.data(Qt.UserRole)))
        return {"start_date": self.f_start.value(), "end_date": self.f_end.value(),
                "salary": logic.to_num(self.f_salary.text()), "salary_scale": self.f_scale.currentText().strip() or None,
                "performance": self.f_perf.currentData(), "cabinet_id": self.f_cab.currentData(),
                "circular_ids": ",".join(circ) or None, "justification": self.f_just.toPlainText().strip() or None,
                "request_from": self.f_req_from.currentText().strip() or None,
                "request_ref": self.f_req_ref.text().strip() or None, "request_date": self.f_req_date.value(),
                "request_text": self.f_req_text.toPlainText().strip() or None}

    def _dirty(self):
        return self.editable and (self._collect() != self._original or self.f_salary.text().strip() != self._salary_was)

    # ================================================================== draft of what is typed
    def _draft_data(self):
        if not self._dirty():
            return None
        d = {k: v for k, v in self._collect().items() if v != self._original.get(k)}
        if self.f_salary.text().strip() != self._salary_was:
            d["salary"] = self.f_salary.text().strip()
        return {"fields": d, "employee_id": self.employee_id} if d else None

    def _put(self, k, v):
        box = {"start_date": self.f_start, "end_date": self.f_end, "request_date": self.f_req_date,
               "salary": self.f_salary, "request_ref": self.f_req_ref, "justification": self.f_just,
               "request_text": self.f_req_text, "salary_scale": self.f_scale, "performance": self.f_perf,
               "cabinet_id": self.f_cab, "request_from": self.f_req_from}.get(k)
        if k == "circular_ids":
            ids = set(str(v or "").split(","))
            for i in range(self.f_circ.count()):
                it = self.f_circ.item(i)
                if it.data(Qt.UserRole):
                    it.setCheckState(Qt.Checked if str(it.data(Qt.UserRole)) in ids else Qt.Unchecked)
        elif isinstance(box, DateField):
            box.set_value(v)
        elif isinstance(box, QLineEdit):
            box.setText(str(v or ""))
        elif isinstance(box, QPlainTextEdit):
            box.setPlainText(str(v or ""))
        elif box is not None:
            set_combo(box, v)

    def _offer_draft(self):
        key = self.drafts.key if isValid(self) else None
        if not key or key in self._offered:
            return
        self._offered.add(key)
        d = self.drafts.saved()
        fields = ((d or {}).get("data") or {}).get("fields") or {}
        if not fields:
            return
        self.drafts.paused = True
        m = MessageDialog(self, "Unfinished request found",
                          f"What you typed in the extension request of <b>{self.emp.get('name') or ''}</b> on "
                          f"{when(d.get('saved_at'))} was not saved (the window was closed, or the program or the PC "
                          "stopped).<br><br>Put it back? Check it, then save or submit.", kind="question",
                          buttons=(("Discard it", "fresh", "default"), ("Put it back", "restore", "primary")))
        m.exec()
        self.drafts.paused = False
        if m.result_key == "restore":
            for k, v in fields.items():
                self._put(k, v)
            self._update_checks()
            self.drafts.touch()
            self.main.toast("What you typed was put back – check it, then save")
        elif m.result_key == "fresh":
            self.drafts.discard()

    def _quick(self, m):
        s = logic.to_date(self.f_start.value())
        if not s:
            return
        if m == "project":
            d = logic.to_date((self.main.projects.get(self.emp.get("project_id")) or {}).get("closing_date"))
            if not d:
                info(self, "Project end", "The project closing date is not recorded.", kind="warning")
                return
        elif m == "age":
            d = logic.limit_date(self.emp.get("dob"), self.main.rules)
            if not d:
                info(self, "Age limit", "The date of birth is not recorded.", kind="warning")
                return
        else:
            d = logic.add_months(s, m) - timedelta(days=1)
        self.f_end.set_value(d)

    def _update_checks(self, *_):
        if getattr(self, "_loading", False) or not self.emp:
            return
        d = self._collect()
        if self.editable:
            items = _checks(self.main, self.emp, d["start_date"], d["end_date"], d["cabinet_id"], d["performance"],
                            exclude_id=self.ext_id)
            self.items = items
            self.checks_lbl.setText(_checks_html(items))
            s, e = logic.to_date(d["start_date"]), logic.to_date(d["end_date"])
            if s and e and e >= s:
                self.period_lbl.setText(f"Period: {logic.fmt_period(s, e + timedelta(days=1))}")
            self.ack_lbl.setText("Warnings do not stop the request, but they are recorded with it and shown to the "
                                 "recommending and approving officers. Errors must be corrected before submitting.")
        else:
            saved = (self.ext.get("warnings") or "").strip()
            items = [("warn", w) for w in saved.split("\n") if w.strip()]
            self.items = items
            self.checks_lbl.setText(("<b>Warnings acknowledged when the request was submitted:</b><br><br>"
                                     + _checks_html(items)) if items else
                                    f"<span style='color:{theme.SUCCESS}'>{ICON_OK}</span> No warnings were recorded "
                                    "when the request was submitted.")
            self.ack_lbl.setText("")

    # ================================================================== saving & workflow
    def _save(self) -> bool:
        if not self.editable:
            return True
        d = self._collect()
        if not d["start_date"] or not d["end_date"]:
            self.guide.require(title="Extension period")
            return False
        if not amount_ok(self, self.f_salary, "Monthly salary"):
            return False
        try:
            if not self.ext_id:
                self.ext_id = self.db.create_extension({**d, "employee_id": self.employee_id})
            elif self._dirty():
                self.db.update_extension(self.ext_id, d, expected_updated_at=self.ext.get("updated_at"))
        except ConflictError as e:
            self.drafts.save_now()                 # what was typed here is kept, and offered again after the reload
            info(self, "Changed by someone else", f"{e}<br>The request is reloaded. What you typed is kept, and you "
                 "are asked whether to put it back.", kind="warning")
            self._offered.discard(self.drafts.key or "")
            self._reload()
            return False
        except Exception as e:  # noqa: BLE001
            error(self, "Not saved", e)
            return False
        self.drafts.discard()                      # saved: the draft is no longer needed
        self._reload()
        return True

    def _save_clicked(self):
        if self._save():
            self.main.toast(f"Request {self.ext.get('ref_no')} saved as a draft")

    def _reload(self):
        self.ext = self.db.get_extension(self.ext_id) if self.ext_id else {}
        self.main.reload()
        self.emp = self.main.emp_by_id.get(self.employee_id) or self.emp
        self._load()

    def _act(self, key):
        if key == "letter":
            return self._letter()
        # (a saved request with nothing changed here is not saved again: that would load, and submit unseen, what
        # another officer changed meanwhile)
        if key == "submit" and (self._dirty() or not self.ext_id) and not self._save():
            return
        label_, _f, to, _p, needs = logic.ACTIONS[key]
        extra, layout = {}, None
        if key == "submit":
            errors = [m for k, m in self.items if k == "error"]
            warns = [m for k, m in self.items if k == "warn"]
            if errors:
                info(self, "Cannot submit yet", "Please correct these first:<br>• " + "<br>• ".join(errors), kind="warning")
                return
            if warns:
                if not ask(self, "Submit with warnings?", "The request will be submitted with these notes for the "
                           "recommending and approving officers:<br><br>• " + "<br>• ".join(warns),
                           yes="Submit with these notes", kind="warning"):
                    return
            extra["warnings"] = "\n".join(warns)
        approved_end = None
        if key == "approve":
            layout = FormGrid(1)
            approved_end = layout.add("Approve until", DateField())
            approved_end.set_value(self.ext.get("end_date"))
        prompt = {
            "submit": (f"Submit <b>{self.ext.get('ref_no')}</b> with your recommendation? It goes to the approving "
                       "officer (another officer must approve it)."
                       if logic.submit_recommends(self.db.level, self.main.rules) else
                       f"Submit <b>{self.ext.get('ref_no')}</b> for "
                       f"{'recommendation' if int(self.main.rules.get('require_recommendation', 1)) else 'approval'}?"),
            "recommend": "Recommend this extension for approval?",
            "not_recommend": "Why is the extension not recommended?",
            "return_rec": "What must be corrected? The request goes back to the officer who prepared it.",
            "return_app": "What must be corrected? The request goes back to the officer who prepared it.",
            "approve": f"Approve the extension of <b>{self.emp.get('name')}</b> from "
                       f"{logic.fmt_date(self.ext.get('start_date'))}. You may shorten the period below.",
            "reject": "Why is the extension rejected?",
            "cancel": "Why is the request cancelled?",
        }[key]
        dlg = TextPromptDialog(self, label_, prompt, required=needs, ok=label_,
                               kind="dangersolid" if key in ("reject", "not_recommend", "cancel") else "primary",
                               icon={"approve": "approve", "reject": "reject", "submit": "send"}.get(key, "edit"),
                               extra=layout)
        if not dlg.exec():
            return
        if approved_end is not None:
            extra["approved_end"] = approved_end.value()
            longer = logic.to_date(extra["approved_end"]), logic.to_date(self.ext.get("end_date"))
            if all(longer) and longer[0] > longer[1] and not ask(
                    self, "Longer than requested", f"The request is until {logic.fmt_date(longer[1])}. Approve it until "
                    f"<b>{logic.fmt_date(longer[0])}</b>?", yes="Approve the longer period", kind="warning"):
                return
        try:
            # decided on the request as it is shown here: a change made on another PC meanwhile is shown first
            self.ext = self.db.act_extension(self.ext_id, key, dlg.value(), extra,
                                             expected_updated_at=self.ext.get("updated_at"))
        except (AccessError, ValueError, ConflictError) as e:
            info(self, "Not done", str(e) + ("<br><br>The request is reloaded: check it again."
                                             if isinstance(e, ConflictError) else ""), kind="warning")
            self._reload()
            return
        except Exception as e:  # noqa: BLE001
            error(self, "Not done", e)
            return
        done = "submitted and recommended" if key == "submit" and self.ext.get("status") == "Recommended" else \
            logic.ACTION_PAST[key].lower()
        self.main.toast(f"{self.ext['ref_no']}: {done}")
        self._reload()
        if key == "approve" and self.main.can("ext_letter") and ask(
                self, "Approved", f"The contract of {self.emp.get('name')} is now extended until "
                f"<b>{logic.fmt_date(self.ext.get('approved_end'))}</b>.<br><br>Prepare the extension letter now?",
                yes="Prepare letter", kind="success"):
            self._letter_from_format()

    def _attach_request_letter(self):
        if self.editable and (not self.ext_id or self._dirty()) and not self._save():
            return
        if not self.ext_id:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Scanned request letter", "",
                                              "Scanned letters (*.pdf *.jpg *.jpeg *.png *.tif *.tiff);;All files (*)")
        if not path:
            return
        try:
            self.db.attach_request_letter(self.ext_id, path)
        except Exception as e:  # noqa: BLE001
            error(self, "The letter was not attached", e)
            return
        self.main.toast(f"Request letter saved to {self.emp.get('name')}'s documents")
        self._reload()

    def _view_request_letter(self):
        doc = self.db.request_letter(self.ext)
        if doc:
            open_file(self, doc["path"])
        else:
            info(self, "Request letter", "The scanned letter is no longer in the staff member's documents.",
                 kind="warning")

    def _letter(self):
        m = QMenu(self)
        m.addAction("Prepare the letter from the letter format…", self._letter_from_format)
        m.addAction("Record a letter issued outside the program…", self._letter_manual)
        b = self.action_btns["letter"]
        m.exec(b.mapToGlobal(b.rect().topLeft()) if b.isVisible() else self.mapToGlobal(self.rect().center()))

    def _pick_just(self, i):
        reason = self.f_just_pick.itemData(i)
        self.f_just_pick.setCurrentIndex(0)
        if not reason:
            return
        cur = self.f_just.toPlainText().strip()
        if reason in cur:
            return
        self.f_just.setPlainText(f"{cur} {reason}".strip())

    def _letter_from_format(self):
        res = self.main.open_letter(self.employee_id, "Contract extension letter", self.ext_id)
        if res:
            self._reload()

    def _letter_manual(self):
        g = FormGrid(1)
        no = g.add("Letter No. *", QLineEdit())
        dt = g.add("Letter date", DateField())
        dt.set_value(date.today())
        d = TextPromptDialog(self, "Record letter issued", f"Record the letter issued for <b>{self.ext.get('ref_no')}</b>.",
                             ok="Record", extra=g)
        if not d.exec():
            return
        try:
            self.ext = self.db.act_extension(self.ext_id, "letter", d.value(),
                                             {"letter_no": no.text(), "letter_date": dt.value()},
                                             expected_updated_at=self.ext.get("updated_at"))
        except Exception as e:  # noqa: BLE001
            info(self, "Not recorded", str(e), kind="warning")
            self._reload()
            return
        self._reload()

    def reject(self):
        if self._dirty():
            c = save_first(self, "Save what you typed in this request?" if self.ext_id else
                           "Save this new request as a draft?")
            if c is None or (c == "save" and not self._save()):
                return
            self.drafts.discard()
        self.drafts.stop()
        super().reject()


# ======================================================================================
class BulkExtensionDialog(AppDialog):
    """Prepares extension requests for many staff members at once (one batch reference)."""

    COLS = [("emp_no", "Emp. No.", "text"), ("name", "Name", "text"), ("designation", "Designation", "text"),
            ("_project_short", "Project", "text"), ("contract_end", "Contract until", "date"),
            ("_days_left", "Days left", "days"), ("_from", "Extend from", "date"), ("_to", "Extend to", "date"),
            ("_why", "Basis", "text"), ("_check", "Checks", "text")]

    def __init__(self, main, employee_ids):
        super().__init__(main, "Prepare contract extensions", "One request per staff member, all under one batch "
                         "reference. Select the rows to include.", icon="batch", key="bulk_ext", size=(1180, 760))
        self.main, self.db = main, main.db
        if employee_ids:
            emps = [main.emp_by_id[i] for i in employee_ids if i in main.emp_by_id]
        else:
            warn = int(main.rules.get("warn_days", 90))
            emps = [e for e in main.employees if e.get("status") == "Active" and e.get("_days_left") is not None
                    and e["_days_left"] <= warn and e.get("_ext") not in logic.EXT_OPEN]
            emps.sort(key=lambda e: e["_days_left"])
        self.skipped = [e for e in emps if e.get("_ext") in logic.EXT_OPEN or e.get("status") != "Active"]
        self.emps = [e for e in emps if e not in self.skipped]

        g = FormGrid(3)
        self.mode = QButtonGroup(self)
        mw = QWidget()
        ml = QHBoxLayout(mw)
        ml.setContentsMargins(0, 0, 0, 0)
        for i, t in enumerate(("Suggested period for each", "Fixed number of months", "Same dates for all")):
            r = QRadioButton(t)
            self.mode.addButton(r, i)
            ml.addWidget(r)
        ml.addStretch(1)
        self.mode.button(0).setChecked(True)
        g.add("Period", mw, span=3)
        self.months = g.add("Months", QSpinBox())
        self.months.setRange(1, 60)
        self.months.setValue(int(main.rules.get("default_months", 12)))
        self.months.setMaximumWidth(110)
        self.d_from = g.add("From", DateField(), required=True, star=False)      # needed for "Same dates for all"
        self.d_to = g.add("To", DateField(), required=True, star=False)
        self.perf = g.add("Performance", combo(logic.PERFORMANCE, blank=False, current="Not evaluated"))
        self.cap = g.add("", QLabel("Periods stop at the project closing date and the age limit (see Data & Settings "
                                    "→ Rules)."), span=2)
        self.cap.setObjectName("Muted")
        self.just = g.add("Justification", combo(justification_choices(main.db), editable=True), span=3,
                          tip="Common justification for the batch – choose a usual reason or type "
                              "(each request can be edited later)")
        self.just.lineEdit().setPlaceholderText("Choose a usual reason or type (each request can be edited later)")
        self.body.addLayout(g)
        if self.skipped:
            b = Banner("warn")
            b.set_text(f"{len(self.skipped)} selected staff member(s) are left out: an extension is already in progress "
                       "or the status is not Active – " + ", ".join(e["name"] for e in self.skipped[:6])
                       + ("…" if len(self.skipped) > 6 else ""))
            self.body.addWidget(b)
        self.table = DataTable(self.COLS, table_id="bulk_ext", widths={"name": 180, "designation": 180, "_check": 260,
                                                                       "_why": 170},
                               empty_title="No staff to extend",
                               empty_text="No active staff have contracts ending soon without a request in progress.")
        self.table.selection_changed.connect(self._count)
        self.body.addWidget(self.table, 1)

        self.b_submit = self.add_button("Prepare && submit", "send", kind="primary", slot=lambda: self._go(True))
        self.watch_unsaved()                    # ask before closing with changes not saved
        self.add_button("Cancel", slot=self.reject)
        self.b_draft = self.add_button("Prepare as drafts", "save", slot=lambda: self._go(False))
        self.footer.removeWidget(self.b_submit)
        self.footer.addWidget(self.b_submit)
        self.b_submit.setVisible(main.can("ext_submit"))
        self.mode.idToggled.connect(lambda *_: self._recalc())
        for w in (self.d_from, self.d_to):
            w.changed.connect(self._recalc)
        self.months.valueChanged.connect(self._recalc)
        self.perf.currentIndexChanged.connect(self._recalc)
        self._recalc()
        self.table.table.selectAll()

    def _period(self, e):
        p = self.main.projects.get(e.get("project_id"))
        mode = self.mode.checkedId()
        s, en, why = logic.suggest_period(e, p, self.main.rules)
        if mode == 1:
            rules = dict(self.main.rules, default_months=self.months.value())
            s, en, why = logic.suggest_period(e, p, rules)
        elif mode == 2:
            s, en = logic.to_date(self.d_from.value()), logic.to_date(self.d_to.value())
            why = "same dates for all"
        return s, en, why

    def _recalc(self, *_):
        mode = self.mode.checkedId()
        self.months.setEnabled(mode == 1)
        self.d_from.setEnabled(mode == 2)
        self.d_to.setEnabled(mode == 2)
        rows = []
        for e in self.emps:
            r = dict(e)
            s, en, why = self._period(e)
            r["_from"], r["_to"], r["_why"] = s and s.isoformat(), en and en.isoformat(), why
            items = _checks(self.main, e, s, en, _default_cabinet(self.main, e.get("project_id")),
                            self.perf.currentData())
            errs = [m for k, m in items if k == "error"]
            warns = [m for k, m in items if k == "warn"]
            r["_items"] = items
            r["_check"] = (f"✖ {errs[0]}" if errs else f"⚠ {len(warns)} warning(s)" if warns else "✔ OK")
            r["_bold"] = bool(errs)
            rows.append(r)
        sel = {r["id"] for r in self.table.selected_rows()}
        self.table.set_rows(rows)
        if sel:
            m = self.table.table.selectionModel()
            for i in range(self.table.proxy.rowCount()):
                rec = self.table.proxy.index(i, 0).data(Qt.UserRole + 1)
                if rec and rec["id"] in sel:
                    m.select(self.table.proxy.index(i, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self._count()

    def _count(self):
        n = len(self.table.selected_rows())
        self.b_draft.setText(f"Prepare {n} as drafts")
        self.b_submit.setText(f"Prepare && submit {n}")
        self.b_draft.setEnabled(n > 0)
        self.b_submit.setEnabled(n > 0)

    def _go(self, submit):
        if self.mode.checkedId() == 2 and not self.guide.require(title="Same dates for all"):
            return
        rows = self.table.selected_rows()
        bad = [r for r in rows if any(k == "error" for k, _m in r["_items"])]
        if bad and not ask(self, "Some rows have errors", f"{len(bad)} row(s) have errors and will be left out:<br>"
                           + "<br>".join(f"• {r['name']}: {r['_check'][2:]}" for r in bad[:8]) + "<br><br>Continue?",
                           yes="Continue", kind="warning"):
            return
        rows = [r for r in rows if r not in bad]
        if not rows:
            return
        recommends = submit and logic.submit_recommends(self.db.level, self.main.rules)
        if submit and not ask(self, "Submit", f"Prepare and submit <b>{len(rows)}</b> extension request(s)"
                              + (" with your recommendation? They go to the approving officer. Warnings are recorded "
                                 "with each request for the approving officer." if recommends else
                                 "? Warnings are recorded with each request for the recommending and approving "
                                 "officers."), yes="Submit"):
            return
        batch = self.db.new_batch_ref() if len(rows) > 1 else None
        made, failed = [], []
        for r in rows:
            try:
                warns = "\n".join(m for k, m in r["_items"] if k == "warn") or None
                with self.db.change():             # prepared and submitted, or not at all
                    xid = self.db.create_extension({
                        "employee_id": r["id"], "start_date": r["_from"], "end_date": r["_to"],
                        "salary": r.get("current_salary"), "salary_scale": r.get("salary_scale"),
                        "performance": self.perf.currentData(),
                        "cabinet_id": _default_cabinet(self.main, r.get("project_id")),
                        "circular_ids": usual_circulars(self.main, r.get("project_id")),
                        "justification": self.just.currentText().strip() or None, "batch_ref": batch,
                        "warnings": warns})
                    if submit:
                        self.db.act_extension(xid, "submit", "Batch submission" if batch else "")
                made.append(r["name"])
            except Exception as e:  # noqa: BLE001
                failed.append(f"{r['name']}: {e}")
        self.main.reload()
        msg = f"<b>{len(made)}</b> request(s) prepared" + (" as drafts" if not submit else " and submitted"
                                                           + (" with your recommendation" if recommends else "")) + \
              (f" under batch <b>{batch}</b>" if batch and made else "") + "."
        if failed:
            info(self, "Extensions", msg + "<br><br>Not prepared:<br>" + "<br>".join(failed), kind="warning")
        else:
            self.main.toast(msg.replace("<b>", "").replace("</b>", ""))
        self.accept()
        if made:
            self.main.drill_extensions("mine" if not submit else ("status", "Recommended" if recommends else "Submitted"))
