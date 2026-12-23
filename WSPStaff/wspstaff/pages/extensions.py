"""Contract Extensions: every request with its workflow status, the officer's own queue,
batch actions and the Excel extension schedule for approval."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QComboBox, QFileDialog, QMenu, QPushButton

from .. import logic, theme
from ..dialogs import TextPromptDialog, error, info
from ..widgets import DataTable, glyph_icon, icon_button
from . import Page, fill_combo, search_box

COLUMNS = [("ref_no", "Request", "text"), ("batch_ref", "Batch", "text"), ("_emp_no", "Emp. No.", "text"),
           ("_name", "Name", "text"), ("_designation", "Designation", "text"), ("_project", "Project", "text"),
           ("current_end", "Present contract until", "date"), ("start_date", "Extend from", "date"),
           ("_end", "Extend to", "date"), ("status", "Status", "chip"), ("_waiting", "Waiting for", "text"),
           ("_age_days", "Days at this step", "int"), ("performance", "Performance", "text"),
           ("request_from", "Requested by", "text"), ("request_ref", "Request letter No.", "text"),
           ("_created_name", "Prepared by", "text"), ("recommended_by", "Recommended by", "text"),
           ("approved_by", "Approved by", "text"), ("letter_no", "Letter No.", "text"),
           ("letter_date", "Letter date", "date"), ("updated_at", "Last action", "date")]
HIDDEN = ("batch_ref", "_emp_no", "performance", "recommended_by", "letter_date", "updated_at", "current_end",
          "request_ref")

VIEWS = [("mine", "My queue"), ("open", "In progress"), ("letter", "Approved – letter to issue"),
         ("done", "Completed"), ("closed", "Not approved / cancelled"), ("all", "All")]


def _view_pred(v):
    if isinstance(v, tuple):
        return lambda x: x["status"] == v[1]
    return {
        "mine": lambda x: x["_mine"], "open": lambda x: x["status"] in logic.EXT_OPEN,
        "letter": lambda x: x["status"] == "Approved", "done": lambda x: x["status"] in logic.EXT_DONE,
        "closed": lambda x: x["status"] in ("Not recommended", "Rejected", "Cancelled"), "all": lambda x: True,
    }[v]


class ExtensionsPage(Page):
    def __init__(self, main):
        super().__init__(main)
        seg = self.toolbar()
        self.views = QButtonGroup(self)
        self.view_btns = {}
        for i, (k, t) in enumerate(VIEWS):
            b = QPushButton(t)
            b.setObjectName("Segment")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.views.addButton(b, i)
            self.view_btns[k] = b
            seg.addWidget(b)
        seg.addStretch(1)
        self.views.idClicked.connect(self._view_clicked)
        self.view_btns["mine"].setChecked(True)
        self._from_link = False         # the status box was set by a link from another page, not by the officer

        bar = self.toolbar()
        self.search = search_box("Search request, batch, name, Emp. No…")
        self.search.textChanged.connect(lambda t: self.table.proxy.set_text(t))
        bar.addWidget(self.search, 2)
        self.f_status = QComboBox()
        fill_combo(self.f_status, logic.EXT_STATUSES, "Any status")
        self.f_status.activated.connect(lambda _i: setattr(self, "_from_link", False))
        self.f_status.currentIndexChanged.connect(self._apply)
        bar.addWidget(self.f_status)
        self.f_batch = QComboBox()
        self.f_batch.setMinimumWidth(150)
        self.f_batch.currentIndexChanged.connect(self._apply)
        bar.addWidget(self.f_batch)
        bar.addStretch(1)
        self.b_open = icon_button("Open", "open")
        self.b_open.clicked.connect(self._open_sel)
        self.b_bulk = icon_button("Act on selected…", "batch", tooltip="Submit, recommend or approve several requests")
        self.b_bulk.clicked.connect(self._bulk_menu)
        self.b_new = icon_button("New extensions…", "add", primary=True,
                                 tooltip="Prepare requests for staff whose contracts end soon")
        self.b_new.clicked.connect(self.new_request)
        self.b_sched = icon_button("Extension schedule", "export",
                                   tooltip="Excel schedule of the selected (or listed) requests, with signature blocks")
        self.b_sched.clicked.connect(self._schedule)
        for b in (self.b_open, self.b_bulk, self.b_sched):
            bar.addWidget(b)
        self.b_new.hide()               # the header has "New extensions"

        self.table = DataTable(COLUMNS, table_id="extensions", hidden=HIDDEN,
                               widths={"ref_no": 120, "_name": 180, "_designation": 170, "_project": 160,
                                       "_waiting": 170, "status": 130},
                               empty_title="Nothing here", empty_text="No requests match this view.")
        self.table.activated.connect(lambda r: main.open_extension(r["id"]))
        self.table.selection_changed.connect(self._buttons)
        self.table.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.table.customContextMenuRequested.connect(self._menu)
        self.lay.addWidget(self.table, 1)

    # ------------------------------------------------------------------
    def refresh(self):
        m = self.main
        self.table.set_rows(m.ext_view)
        fill_combo(self.f_batch, sorted({x["batch_ref"] for x in m.ext_view if x.get("batch_ref")}, reverse=True),
                   "All batches")
        n = sum(1 for x in m.ext_view if x["_mine"])
        self.view_btns["mine"].setText(f"My queue ({n})" if n else "My queue")
        self._apply()

    def _view_clicked(self, _i):
        if self._from_link:             # e.g. "Submitted" set by a link would leave "My queue" empty
            self.f_status.setCurrentIndex(0)
            self._from_link = False
        self._apply()

    def show_view(self, view):
        self.search.clear()
        self.f_batch.setCurrentIndex(0)
        status = view[1] if isinstance(view, tuple) else None
        self.f_status.setCurrentIndex(max(0, self.f_status.findData(status)) if status else 0)
        self.view_btns.get(view if not status else "all", self.view_btns["all"]).setChecked(True)
        self._from_link = bool(status)
        self._apply()

    def _apply(self, *_):
        key = VIEWS[max(0, self.views.checkedId())][0]
        vp = _view_pred(key)
        st, batch = self.f_status.currentData(), self.f_batch.currentData()
        self.table.proxy.set_predicate(lambda x: vp(x) and (not st or x["status"] == st)
                                       and (not batch or x.get("batch_ref") == batch))
        if key == "mine" and not self.table.visible_rows():
            self.table.set_empty_text("Your queue is empty", "No request is waiting for your action.", icon="check")
        else:
            self.table.set_empty_text("Nothing here", "No requests match this view.")
        self._buttons()

    def _buttons(self, *_):
        sel = self.table.selected_rows()
        self.b_open.setEnabled(len(sel) == 1)
        common = self._common_actions(sel)
        self.b_bulk.setEnabled(len(sel) > 1 and bool(common))

    def _common_actions(self, rows):
        if not rows:
            return []
        acts = None
        for x in rows:
            a = {k for k in x["_actions"] if not logic.sod_conflict(x, k, self.main.user_name(), self.main.rules)}
            acts = a if acts is None else acts & a
        order = ["submit", "recommend", "approve", "return_rec", "return_app", "cancel"]
        return [k for k in order if k in (acts or set())]

    def new_request(self):
        """Opens the bulk window with the staff whose contracts end within the warning period."""
        self.main.bulk_extend([])

    def _open_sel(self):
        sel = self.table.selected_rows()
        if sel:
            self.main.open_extension(sel[0]["id"])

    def _menu(self, pos):
        sel = self.table.selected_rows()
        if not sel:
            return
        m = QMenu(self)
        if len(sel) == 1:
            x = sel[0]
            m.addAction(glyph_icon("open", theme.LINK), "Open request", lambda: self.main.open_extension(x["id"]))
            m.addAction(glyph_icon("person", theme.LINK), "Open staff record",
                        lambda: self.main.open_employee(x["employee_id"], tab="contracts"))
            if x["status"] == "Approved" and self.main.can("ext_letter"):
                m.addAction(glyph_icon("mail", theme.LINK), "Issue the extension letter…",
                            lambda: self.main.open_letter(x["employee_id"], "Contract extension letter", x["id"]))
        for k in self._common_actions(sel):
            m.addAction(f"{logic.ACTIONS[k][0]} ({len(sel)})", lambda k=k: self._bulk(k, sel))
        m.addSeparator()
        m.addAction(glyph_icon("export", theme.LINK), "Extension schedule (Excel)…", self._schedule)
        m.addAction(glyph_icon("copy", theme.LINK), "Copy rows (Ctrl+C)", self.table.copy_selection)
        m.exec(self.table.table.viewport().mapToGlobal(pos))

    def _bulk_menu(self):
        sel = self.table.selected_rows()
        m = QMenu(self)
        for k in self._common_actions(sel):
            m.addAction(f"{logic.ACTIONS[k][0]} – {len(sel)} requests", lambda k=k: self._bulk(k, sel))
        m.exec(self.b_bulk.mapToGlobal(self.b_bulk.rect().bottomLeft()))

    def _bulk(self, key, rows):
        label_, _f, _t, _p, needs = logic.ACTIONS[key]
        names = "<br>".join(f"• {x['ref_no']} – {x['_name']}" for x in rows[:12]) + ("<br>…" if len(rows) > 12 else "")
        if key == "submit":
            names += "<br><br>The warnings of each request are recorded with it for the deciding officers."
        if key == "approve":
            names += "<br><br>Each request is approved for the period requested. Open a request to shorten its period."
        d = TextPromptDialog(self, f"{label_} – {len(rows)} requests", names, required=needs, ok=label_,
                             kind="dangersolid" if key in ("cancel",) else "primary", icon="batch")
        if not d.exec():
            return
        done, failed = 0, []
        for x in rows:
            extra = {}
            if key == "submit":
                checks = self._checks(x)
                errs = [msg for lvl, msg in checks if lvl == "error"]
                if errs:
                    failed.append(f"{x['ref_no']}: {errs[0]}")
                    continue
                extra["warnings"] = "\n".join(msg for lvl, msg in checks if lvl == "warn")
            try:
                self.main.db.act_extension(x["id"], key, d.value() or ("Batch action" if len(rows) > 1 else ""), extra,
                                           expected_updated_at=x.get("updated_at"))
                done += 1
            except Exception as e:  # noqa: BLE001
                failed.append(f"{x['ref_no']}: {e}")
        self.main.reload()
        if failed:
            info(self, label_, f"{done} done.<br><br>Not done:<br>" + "<br>".join(failed[:15]), kind="warning")
        else:
            self.main.toast(f"{done} request(s): {logic.ACTION_PAST[key].lower()}")

    def _checks(self, x):
        from ..extension_dialog import _checks
        emp = self.main.emp_by_id.get(x["employee_id"]) or {}
        return _checks(self.main, emp, x.get("start_date"), x.get("end_date"), x.get("cabinet_id"),
                       x.get("performance"), exclude_id=x["id"])

    def _schedule(self):
        from .. import exporter
        rows = self.table.selected_rows()
        if len(rows) < 2:
            rows = self.table.visible_rows()
        if not rows:
            info(self, "Extension schedule", "There are no requests in the list.", kind="warning")
            return
        title = "Schedule of contract extensions"
        batches = {x.get("batch_ref") for x in rows if x.get("batch_ref")}
        if len(batches) == 1:
            title += f" – {next(iter(batches))}"
        path, _ = QFileDialog.getSaveFileName(self, "Extension schedule", exporter.default_name(title),
                                              "Excel workbook (*.xlsx)")
        if not path:
            return
        m = self.main
        try:
            exporter.extension_schedule(path, rows, m.emp_by_id, m.projects, {c["id"]: c for c in m.db.list_cabinet()},
                                        title=title, subtitle=m.f_proj.currentText(),
                                        user=m.user.get("full_name") or m.user_name(),
                                        mask_nic=not m.can("view_personal"), rules=m.rules)
        except Exception as e:  # noqa: BLE001
            error(self, "Export failed", e)
            return
        m.db.audit("Exported", "report", None, f"{title} ({len(rows)} requests) → {path}")
        m.toast(f"Schedule of {len(rows)} requests saved", open_path=path)
