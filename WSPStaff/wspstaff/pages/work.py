"""My work: what needs doing now, each list with the button that does it.

Unfinished letters, extension requests and staff records (auto-saved drafts), requests waiting for this officer,
letters to issue, contracts ending with no extension started, records to complete and what is coming up. A row that
needs nothing (for example a letter issued outside the program) can be set aside with "Not needed"; it comes back
only if its dates change."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QCompleter, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from .. import logic, theme
from ..dialogs import ask
from ..drafts import when
from ..widgets import Card, DataTable, FlowBar, icon_button, scroll_page

DISMISS_KEY = "work_not_needed"
END_LETTER_STATUSES = ("Resigned", "Contract ended", "Vacated post", "Terminated", "Retired")
MAX_ROWS = 7


def dismissed(db) -> set:
    """Rows set aside with "Not needed"."""
    try:
        return set(json.loads(db.get_meta(DISMISS_KEY) or "[]"))
    except ValueError:
        return set()


def letters_due(m, today: date) -> list[dict]:
    """Letters and forms the office still has to issue: approved extensions; for staff who left in the last year
    the end of service letter, then the release letter, and the gratuity form after five completed years; and
    the appointment letter of a new appointment."""
    from .. import letters
    have = defaultdict(set)
    for r in m.db.list_letters():
        have[r.get("employee_id")].add(r.get("letter_type"))
    rows = []
    for x in getattr(m, "ext_view", []):
        if x["status"] == "Approved" and "letter" in x["_actions"]:
            rows.append({"_letter": "Contract extension letter", "employee_id": x["employee_id"],
                         "extension_id": x["id"], "_name": x["_name"], "_designation": x["_designation"],
                         "_project": x["_project"], "_why": f"Request {x['ref_no']} approved",
                         "_key": f"letter:ext:{x['id']}"})
    if not m.can("ext_letter"):
        return rows
    for e in m.employees:
        st = e.get("status") or "Active"
        got = have.get(e["id"], set())
        base = {"employee_id": e["id"], "_name": e.get("name"), "_designation": e.get("designation"),
                "_project": e.get("_project_short")}
        if st in END_LETTER_STATUSES:
            sd = logic.to_date(e.get("status_date"))
            if not sd or (today - sd).days > 365:
                continue
            if "End of service letter" not in got:
                rows.append({**base, "_letter": "End of service letter", "_why": f"{st} – {logic.fmt_date(sd)}",
                             "_key": f"letter:eos:{e['id']}:{sd}"})
            elif "Release letter" not in got:
                rows.append({**base, "_letter": "Release letter", "_why": "End of service letter issued",
                             "_key": f"letter:rel:{e['id']}:{sd}"})
            years = letters.completed_years(e.get("appointment_date") or e.get("duty_report_date"), sd)
            if years is not None and years >= 5 and "Gratuity particulars" not in got:
                left = (today - sd).days
                rows.append({**base, "_letter": "Gratuity particulars",
                             "_why": f"{years} completed years – " + (f"left {left} days ago; payable within 30 days"
                                                                      if left >= 0 else "leaving soon"),
                             "_key": f"letter:gra:{e['id']}:{sd}"})
        elif st == "Active":
            ad = logic.to_date(e.get("appointment_date") or e.get("duty_report_date"))
            if ad and -30 <= (today - ad).days <= 60 and "Appointment letter" not in got:
                rows.append({**base, "_letter": "Appointment letter",
                             "_why": f"Appointed {logic.fmt_date(ad)}", "_key": f"letter:app:{e['id']}:{ad}"})
    return rows


def _dot(color: str) -> QIcon:
    pm = QPixmap(24, 24)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(4, 4, 16, 16)
    p.end()
    return QIcon(pm)


class Section(Card):
    """A card with a title, a count, buttons and a short list."""

    def __init__(self, key, title, hint, columns, widths=None, multi=False):
        super().__init__(title, hint)
        self.setObjectName("WorkCard")
        self.key = key
        self.count = QLabel()
        self.count.setObjectName("CountChip")
        self.head.insertWidget(1, self.count)
        self.bar = FlowBar()
        self.bar.addStretch(1)
        self.lay.addLayout(self.bar)
        self.table = DataTable(columns, table_id=None, multi=multi, widths=widths or {})
        self.table.count_lbl.hide()            # the count is shown next to the title
        self.table.selection_changed.connect(self._buttons)
        self.lay.addWidget(self.table)
        self.buttons = []                  # (button, needs: "one" | "some" | "none")

    def add(self, text, icon, slot, needs="one", primary=False, tip=None):
        b = icon_button(text, icon, primary=primary, tooltip=tip)
        b.clicked.connect(slot)
        self.bar.insertWidget(self.bar.count() - 1, b)         # before the stretch: buttons on the left
        self.buttons.append((b, needs))
        return b

    def selected(self):
        return self.table.selected_rows()

    def set_rows(self, rows):
        self.table.set_rows(rows)
        n = len(rows)
        self.count.setText(str(n))
        shown = min(max(n, 1), MAX_ROWS)
        head = max(self.table.table.horizontalHeader().height(), 34)
        self.table.setFixedHeight(head + shown * 34 + 4 + 14)      # room for the sideways scroll bar too
        self.setVisible(bool(rows))
        if rows:
            self.table.table.selectRow(0)
        self._buttons()

    def _buttons(self):
        n = len(self.selected())
        for b, needs in self.buttons:
            b.setEnabled(needs == "none" or (needs == "one" and n == 1) or (needs == "some" and n >= 1))


class WorkPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        outer, self.sa, _body, lay = scroll_page()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(outer)

        # ---------------------------------------------------------------- find + quick actions
        top = Card()
        top.setObjectName("WorkCard")
        tl = QHBoxLayout()
        tl.setSpacing(8)
        self.find = QLineEdit()
        self.find.setObjectName("FindStaff")
        self.find.setPlaceholderText("Find a staff member – type a name, Emp. No. or NIC and press Enter")
        self.find.setClearButtonEnabled(True)
        self.find.setMinimumHeight(38)
        self.find.returnPressed.connect(self._find)
        self.completer = QCompleter([])
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchContains)
        self.completer.setMaxVisibleItems(12)
        self.completer.activated.connect(self._picked)
        self.find.setCompleter(self.completer)
        tl.addWidget(self.find, 1)
        top.lay.addLayout(tl)
        ql = FlowBar()
        self.quick = []
        for text, icon, perm, slot in (
                ("New appointment", "addperson", "edit_staff", lambda: main.open_employee(None)),
                ("Extend contracts", "contract", "ext_create", lambda: main.bulk_extend([])),
                ("New letter", "mail", "ext_letter", lambda: main.open_letter()),
                ("Import Excel staff list", "import", "import", lambda: main.import_excel()),
                ("Reports", "report", None, lambda: main.go("reports"))):
            b = icon_button(text, icon)
            b.clicked.connect(slot)
            b._perm = perm
            self.quick.append(b)
            ql.addWidget(b)
        ql.addStretch(1)
        top.lay.addLayout(ql)
        lay.addWidget(top)

        # ---------------------------------------------------------------- counts (jump to a list)
        self.chips_row = FlowBar()
        self.chips = {}
        lay.addLayout(self.chips_row)

        self.done = QLabel()
        self.done.setObjectName("AllDone")
        self.done.setAlignment(Qt.AlignCenter)
        self.done.setWordWrap(True)
        self.done.setTextFormat(Qt.RichText)
        lay.addWidget(self.done)

        # ---------------------------------------------------------------- lists
        self.s_drafts = Section(
            "drafts", "Unfinished work", "Letters, extension requests and staff records you started and did not finish. What you typed "
            "was kept (also if the program or the PC stopped): open one and press Put it back.",
            [("_what", "What", "text"), ("_who", "Staff member", "text"), ("_saved", "Last typed", "text")],
            widths={"_what": 240, "_who": 300}, multi=True)
        self.s_drafts.add("Continue", "forward", self._continue_draft, primary=True)
        self.s_drafts.add("Discard", "close", self._discard_drafts, needs="some",
                          tip="Throw away what was typed in the selected items")
        self.s_drafts.table.activated.connect(lambda r: self._continue_draft())

        self.s_wait = Section(
            "wait", "Waiting for your action", "Extension requests at your step: check them and recommend, approve "
            "or return. Drafts and returned requests you prepared are here too.",
            [("ref_no", "Request No.", "text"), ("_name", "Staff member", "text"), ("_designation", "Designation", "text"),
             ("_project", "Project", "text"), ("status", "Status", "chip"), ("_waiting", "Next step", "text"),
             ("_age_days", "Days waiting", "int")], widths={"_name": 200, "_waiting": 200})
        self.s_wait.add("Open request", "forward", self._open_request, primary=True)
        self.s_wait.table.activated.connect(lambda r: self._open_request())

        self.s_letters = Section(
            "letters", "Letters to issue", "Approved extensions; staff who have left (end of service letter, then "
            "release letter, and the gratuity form after five completed years); new appointments without an "
            "appointment letter.",
            [("_letter", "Letter", "text"), ("_name", "Staff member", "text"), ("_designation", "Designation", "text"),
             ("_project", "Project", "text"), ("_why", "Why", "text")],
            widths={"_letter": 190, "_name": 200, "_why": 260})
        self.s_letters.add("Prepare letter", "mail", self._letter, primary=True)
        self.s_letters.add("Not needed", "close", lambda: self._dismiss(self.s_letters), needs="some",
                           tip="The letter was issued outside the program, or is not needed: take it off this list")
        self.s_letters.table.activated.connect(lambda r: self._letter())

        self.s_ending = Section(
            "ending", "Contracts ending – extension not started", "Active staff whose contract ends soon (or has "
            "ended) with no extension request yet. Select several to prepare their extensions together.",
            [("emp_no", "Emp. No.", "text"), ("name", "Name", "text"), ("designation", "Designation", "text"),
             ("_project_short", "Project", "text"), ("contract_end", "Contract ends", "date"),
             ("_days_left", "Days left", "days"), ("_note", "Note", "text")],
            widths={"name": 200, "_note": 220}, multi=True)
        self.s_ending.add("Prepare extension", "contract", self._extend, needs="some", primary=True,
                          tip="One request for one staff member, or a batch for several")
        self.s_ending.add("Staff record", "person", lambda: self._record(self.s_ending))
        self.s_ending.add("Not extending", "close", lambda: self._dismiss(self.s_ending), needs="some",
                          tip="The contract will not be extended: take it off this list (update the staff member's "
                              "status when they leave)")
        self.s_ending.table.activated.connect(lambda r: self._extend())

        self.s_records = Section(
            "records", "Records to complete", "Details missing or inconsistent in the staff records. Letters and "
            "checks use them.",
            [("emp_no", "Emp. No.", "text"), ("name", "Name", "text"), ("_project_short", "Project", "text"),
             ("_what", "To complete", "text")], widths={"name": 200, "_what": 420}, multi=True)
        self.s_records.add("Open record", "edit", lambda: self._record(self.s_records), primary=True)
        self.s_records.b_si = self.s_records.add(
            "Type Sinhala details", "edit", self._fill_sinhala, needs="none",
            tip="Type the Sinhala name and designation used in the letters for every staff member who has none, "
                "in one list")
        self.s_records.table.activated.connect(lambda r: self._record(self.s_records))

        self.s_soon = Section(
            "soon", "Coming up", "Staff reaching the age limit and projects closing in the next months.",
            [("_what", "What", "text"), ("_who", "Staff member / project", "text"), ("_date", "Date", "date"),
             ("_days", "Days", "days")], widths={"_what": 240, "_who": 300})
        self.s_soon.add("Open", "open", self._open_soon, primary=True)
        self.s_soon.table.activated.connect(lambda r: self._open_soon())

        self.sections = [self.s_drafts, self.s_wait, self.s_letters, self.s_ending, self.s_records, self.s_soon]
        for s in self.sections:
            lay.addWidget(s)
        lay.addStretch(1)

    # ------------------------------------------------------------------ data
    def _preds(self):
        """Staff lists opened from the notification panel's glance tiles."""
        return {
            "active": ("Active staff", lambda e: e.get("status") == "Active"),
            "due30": ("Contracts ending within 30 days", lambda e: e["_state"] == "Expires ≤ 30 days"),
            "due90": ("Contracts ending in 31–90 days", lambda e: e["_state"] == "Expiring soon"),
            "expired": ("Expired contracts (not extended)", lambda e: e["_state"] == "Expired"),
            "age": ("Reaching the age limit within 12 months", lambda e: e["_age_soon"]),
            "beyond": ("Contract past the project closing date",
                       lambda e: e["_beyond_project"] and e.get("status") == "Active"),
            "issues": ("Records with data to correct", lambda e: bool(e["_issues"]) and e.get("status") == "Active"),
        }

    def _dismissed(self) -> set:
        return dismissed(self.main.db)

    def refresh(self):
        m = self.main
        today = date.today()
        gone = self._dismissed()
        warn = int(m.rules.get("warn_days", 90))
        for b in self.quick:
            b.setVisible(b._perm is None or m.can(b._perm))

        # find a staff member
        self._find_map = {}
        for e in sorted(m.employees, key=lambda e: (e.get("status") != "Active", e.get("name") or "")):
            label = f"{e.get('name') or '?'} – {e.get('designation') or ''} · {e.get('emp_no') or ''}" + \
                (f" · {e['nic']}" if e.get("nic") and m.can("view_personal") else "") + \
                ("" if e.get("status") == "Active" else f" ({e.get('status')})")
            self._find_map[label] = e["id"]
        self.completer.model().setStringList(list(self._find_map))

        # unfinished work (drafts kept while typing, drafts.py)
        self.s_drafts.set_rows(self._drafts())

        # waiting for me (letters are listed with the letters)
        wait = [x for x in m.ext_view if x["_mine"] and x["status"] != "Approved"]
        self.s_wait.set_rows(sorted(wait, key=lambda x: -(x["_age_days"] or 0)))

        # letters to issue
        rows = letters_due(m, today)
        self.s_letters.set_rows([r for r in rows if r["_key"] not in gone])

        # contracts ending with no extension started
        rows = []
        if m.can("ext_create"):
            for e in m.employees:
                d = e.get("_days_left")
                if e.get("status") != "Active" or d is None or d > warn:
                    continue
                if e.get("_ext") in logic.EXT_OPEN:
                    continue                     # (an approved one has moved the contract end already)
                key = f"ext:{e['id']}:{e.get('contract_end')}"
                if key in gone:
                    continue
                note = []
                if e.get("_past_limit") or e.get("_age_soon"):
                    note.append(f"age limit {logic.fmt_date(e.get('_limit'))}")
                if e.get("_beyond_project"):
                    note.append("project closes first")
                rows.append({**e, "_note": "; ".join(note), "_key": key})
        self.s_ending.set_rows(sorted(rows, key=lambda r: r["_days_left"]))

        # records to complete
        rows = []
        for e in m.employees:
            if e.get("status") != "Active":
                continue
            what = list(e.get("_issues") or [])
            if not e.get("name_si"):
                what.append("Sinhala name")
            if not e.get("designation_si"):
                what.append("Sinhala designation")
            if what:
                rows.append({**e, "_what": "; ".join(what)})
        self.s_records.set_rows(rows)
        self.s_records.b_si.setVisible(m.can("edit_staff") and any("Sinhala" in r["_what"] for r in rows))

        # coming up
        rows = []
        for e in m.employees:
            lim = e.get("_limit")
            if e.get("status") == "Active" and lim and 0 <= (lim - today).days <= 180:
                rows.append({"_what": "Reaches the age limit", "_who": f"{e.get('name')} – {e.get('designation') or ''}",
                             "_date": lim.isoformat(), "_days": (lim - today).days, "employee_id": e["id"]})
        for p in m.visible_projects():
            if m.global_project() and p["id"] != m.global_project():
                continue
            d = logic.to_date(p.get("closing_date"))
            if d and -30 <= (d - today).days <= 120:
                rows.append({"_what": "Project closes", "_who": p.get("name"), "_date": d.isoformat(),
                             "_days": (d - today).days, "project_id": p["id"]})
        self.s_soon.set_rows(sorted(rows, key=lambda r: r["_days"]))

        # counts that jump to each list
        while self.chips_row.count():
            it = self.chips_row.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        any_rows = False
        for s, label, col in ((self.s_drafts, "unfinished", theme.AMBER),
                              (self.s_wait, "waiting for you", theme.PURPLE),
                              (self.s_letters, "letters to issue", theme.TEAL),
                              (self.s_ending, "contracts ending", theme.ORANGE),
                              (self.s_records, "records to complete", theme.INFO),
                              (self.s_soon, "coming up", theme.INDIGO)):
            n = len(s.table.model.rows)
            if not n:
                continue
            any_rows = True
            b = QPushButton(f"{n}  {label}")
            b.setObjectName("JumpChip")
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(_dot(col))
            b.clicked.connect(lambda _=False, s=s: self.sa.ensureWidgetVisible(s, 0, 0))
            self.chips_row.addWidget(b)
        self.chips_row.addStretch(1)
        name = (m.user.get("full_name") or m.user["username"]).split()[0]
        self.done.setText(f"<span style='font-size:15pt; font-weight:600'>All done, {name}.</span><br>"
                          "Nothing is waiting for you. Use the buttons above to start new work.")
        self.done.setVisible(not any_rows)

    def _drafts(self) -> list[dict]:
        m, rows = self.main, []
        try:
            drafts = m.db.list_drafts()
        except Exception:  # noqa: BLE001 – a database made by an older version may not have them yet
            return []
        for d in drafts:
            row = {**d, "_saved": when(d.get("saved_at"))}
            if d["kind"] == "letter" and m.can("ext_letter"):
                letter_type, _sep, eid = d["key"].rpartition("|")
                e = m.emp_by_id.get(int(eid)) if eid.isdigit() else None
                if not e or not m.in_scope(e.get("project_id")):
                    continue
                row.update(_what=letter_type, _who=f"{e.get('name')} – {e.get('designation') or ''}",
                           _eid=e["id"], _type=letter_type)
            elif d["kind"] == "staff" and m.can("edit_staff"):
                if d["key"] == "new":
                    row.update(_what="New appointment (not saved)", _who=d.get("title") or "", _eid=None)
                else:
                    e = m.emp_by_id.get(int(d["key"])) if d["key"].isdigit() else None
                    if not e or not m.in_scope(e.get("project_id")):
                        continue
                    row.update(_what="Changes to the staff record (not saved)",
                               _who=f"{e.get('name')} – {e.get('designation') or ''}", _eid=e["id"])
            elif d["kind"] == "extension" and m.can("ext_create"):
                new, _sep, eid = d["key"].rpartition(":")
                x = next((x for x in m.extensions if str(x["id"]) == d["key"]), None) if not new else None
                e = m.emp_by_id.get(int(eid) if new and eid.isdigit() else (x or {}).get("employee_id"))
                if not e or not m.in_scope(e.get("project_id")):
                    continue
                row.update(_what=f"Changes to request {x['ref_no']} (not saved)" if x else
                           "Extension request (not saved)", _eid=e["id"], _xid=x["id"] if x else None,
                           _who=f"{e.get('name')} – {e.get('designation') or ''}")
            else:
                continue
            rows.append(row)
        return rows

    def _continue_draft(self):
        r = self._one(self.s_drafts)
        if not r:
            return
        if r["kind"] == "letter":
            self.main.open_letter(r["_eid"], r["_type"])
        elif r["kind"] == "extension":
            self.main.open_extension(r["_xid"], r["_eid"])
        else:
            self.main.open_employee(r["_eid"])
            self.main.reload()
        self.refresh()

    def _discard_drafts(self):
        rows = self.s_drafts.selected()
        if not rows or not ask(self, "Discard unfinished work",
                               f"Throw away what was typed in {len(rows)} unfinished item(s)? It cannot be put "
                               "back afterwards.", yes="Discard", no="Keep them", danger=True):
            return
        for r in rows:
            self.main.db.delete_draft(r["kind"], r["key"])
        self.refresh()

    # ------------------------------------------------------------------ actions
    def _one(self, section):
        s = section.selected()
        return s[0] if s else None

    def _open_request(self):
        x = self._one(self.s_wait)
        if x:
            self.main.open_extension(x["id"])
            self.main.reload()

    def _letter(self):
        """The letter, then – when it was issued – the next one on the list, if the officer wants."""
        r = self._one(self.s_letters)
        while r:
            at = [x["_key"] for x in self.s_letters.table.visible_rows()].index(r["_key"])
            done = self.main.open_letter(r["employee_id"], r["_letter"], r.get("extension_id"))
            self.refresh()
            rows = self.s_letters.table.visible_rows()
            if not done or not rows:
                return
            r = rows[min(at, len(rows) - 1)]
            if not ask(self, "Next letter", f"Letter <b>{done['letter_no']}</b> was issued.<br><br>{len(rows)} more on the "
                       f"list. Next: <b>{r['_letter']}</b> – {r['_name']}.", yes="Open the next letter", no="Not now"):
                return

    def _extend(self):
        rows = self.s_ending.selected()
        if len(rows) == 1:
            self.main.open_extension(None, rows[0]["id"])
            self.main.reload()
        elif rows:
            self.main.bulk_extend([r["id"] for r in rows])

    def _record(self, section):
        r = self._one(section)
        if r:
            ids = [x["id"] for x in section.table.visible_rows() if x.get("id")]
            self.main.open_employee(r["id"], nav_ids=ids or None)

    def _dismiss(self, section):
        rows = section.selected()
        if not rows:
            return
        with self.main.db.change():              # another PC may take something off the list at the same time
            gone = self._dismissed() | {r["_key"] for r in rows if r.get("_key")}
            self.main.db.set_meta(DISMISS_KEY, json.dumps(sorted(gone)))
        self.main.toast(f"{len(rows)} taken off the list")
        self.refresh()

    def _fill_sinhala(self):
        from ..sinhala_dialog import open_list
        open_list(self.main)

    def _open_soon(self):
        r = self._one(self.s_soon)
        if not r:
            return
        if r.get("employee_id"):
            self.main.open_employee(r["employee_id"])
        elif r.get("project_id"):
            self.main.open_project(r["project_id"])

    def _picked(self, text):
        eid = self._find_map.get(text)
        if eid:
            # the completer writes the chosen line into the box after this: clear and open once it has
            QTimer.singleShot(0, lambda: (self.find.clear(), self.main.open_employee(eid)))

    def _find(self):
        t = self.find.text().strip()
        if not t:
            return
        if t in self._find_map:
            self._picked(t)
            return
        hits = [lbl for lbl in self._find_map if t.lower() in lbl.lower()]
        if len(hits) == 1:
            self._picked(hits[0])
            return
        self.main.go("staff")
        self.main.pages["staff"].find(t)

    def current_search(self):
        return self.find
