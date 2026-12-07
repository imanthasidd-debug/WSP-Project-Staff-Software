"""Approvals & Circulars: Cabinet decisions on the projects, and MSD / DMS, Treasury and NWSDB circulars,
each with its documents (PDF scans) and the projects it applies to; and the searchable full text of the
circulars built into the program (Circular texts)."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from .. import logic
from ..dialogs import ask, error
from ..widgets import DataTable, icon_button
from . import Page, fill_combo, search_box
from .circular_reader import CircularReader

CAB_COLS = [("ref_no", "Decision No.", "text"), ("decision_date", "Date", "date"), ("_project", "Project", "text"),
            ("subject", "Subject", "text"), ("approved_until", "Project period until", "date"),
            ("approved_cost", "Approved cost", "text"), ("_docs", "Docs", "int"), ("updated_by", "Updated by", "text")]
CIRC_COLS = [("number", "Circular No.", "text"), ("issue_date", "Date", "date"), ("issued_by", "Issued by", "text"),
             ("subject", "Subject", "text"), ("category", "Category", "text"), ("status", "Status", "chip"),
             ("_applies", "Applies to", "text"), ("superseded_by", "Superseded by", "text"), ("_docs", "Docs", "int")]


class LibraryPage(Page):
    def __init__(self, main):
        super().__init__(main)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.lay.addWidget(self.tabs, 1)

        # Cabinet decisions
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 10, 0, 0)
        bar = QHBoxLayout()
        self.search = search_box("Search decision No., subject, project…")
        self.search.textChanged.connect(lambda t: self.cab.proxy.set_text(t))
        bar.addWidget(self.search, 2)
        bar.addStretch(1)
        self.b_cab_open = icon_button("Open", "open")
        self.b_cab_open.clicked.connect(lambda: self._sel(self.cab) and self.open_record("cabinet", self._sel(self.cab)["id"]))
        self.b_cab_del = icon_button("Delete", "delete", danger=True)
        self.b_cab_del.clicked.connect(lambda: self._delete("cabinet"))
        self.b_cab_add = icon_button("Add Cabinet decision", "add", primary=True)
        self.b_cab_add.clicked.connect(lambda: self.open_record("cabinet", None))
        for b in (self.b_cab_open, self.b_cab_del, self.b_cab_add):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.cab = DataTable(CAB_COLS, table_id="cabinet", hidden=("updated_by",),
                             widths={"subject": 380, "_project": 240, "ref_no": 130},
                             empty_title="No Cabinet decisions yet",
                             empty_text="Add each Cabinet decision on a project's period or cost, with the scanned "
                                        "decision. The latest one sets the project closing date.")
        self.cab.activated.connect(lambda r: self.open_record("cabinet", r["id"]))
        self.cab.selection_changed.connect(self._buttons)
        lay.addWidget(self.cab, 1)
        self.tabs.addTab(w, "Cabinet decisions")

        # circulars
        w2 = QWidget()
        l2 = QVBoxLayout(w2)
        l2.setContentsMargins(0, 10, 0, 0)
        bar2 = QHBoxLayout()
        self.c_search = search_box("Search circular No., subject, summary…")
        self.c_search.textChanged.connect(lambda t: self.circ.proxy.set_text(t))
        bar2.addWidget(self.c_search, 2)
        self.f_cat = QComboBox()
        fill_combo(self.f_cat, logic.CIRCULAR_CATEGORIES, "All categories")
        self.f_cat.currentIndexChanged.connect(self._apply)
        bar2.addWidget(self.f_cat)
        self.f_status = QComboBox()
        fill_combo(self.f_status, logic.CIRCULAR_STATUS, "Any status")
        self.f_status.setCurrentIndex(1)
        self.f_status.currentIndexChanged.connect(self._apply)
        bar2.addWidget(self.f_status)
        bar2.addStretch(1)
        self.b_c_open = icon_button("Open", "open")
        self.b_c_open.clicked.connect(lambda: self._sel(self.circ) and self.open_record("circular", self._sel(self.circ)["id"]))
        self.b_c_del = icon_button("Delete", "delete", danger=True)
        self.b_c_del.clicked.connect(lambda: self._delete("circular"))
        self.b_c_add = icon_button("Add circular", "add", primary=True)
        self.b_c_add.clicked.connect(lambda: self.open_record("circular", None))
        for b in (self.b_c_open, self.b_c_del, self.b_c_add):
            bar2.addWidget(b)
        l2.addLayout(bar2)
        self.circ = DataTable(CIRC_COLS, table_id="circulars", hidden=("superseded_by",),
                              widths={"subject": 360, "issued_by": 220, "_applies": 200, "number": 130},
                              empty_title="No circulars yet",
                              empty_text="Add the MSD / DMS, Public Administration, Treasury and NWSDB circulars on "
                                         "contract staff, with the PDF.")
        self.circ.activated.connect(lambda r: self.open_record("circular", r["id"]))
        self.circ.selection_changed.connect(self._buttons)
        l2.addWidget(self.circ, 1)
        self.tabs.addTab(w2, "Circulars")

        # the full text of the built-in circulars
        self.reader = CircularReader(main)
        i = self.tabs.addTab(self.reader, "Circular texts")
        self.tabs.setTabToolTip(i, "Read and search the full text of MSD Circular 02/2026 and Public Administration "
                                   "Circular 10/2025, built into the program")
        self.tabs.currentChanged.connect(lambda _i: self.main._update_primary() if hasattr(self.main, "_update_primary")
                                         else None)

    def refresh(self):
        m = self.main
        p = m.f_proj.currentData() if hasattr(m, "f_proj") else None
        self.cab.set_rows([c for c in m.cabinet if not p or not c.get("project_id") or c.get("project_id") == p])
        self.circ.set_rows([c for c in m.circulars if not p or not c["_ids"] or p in c["_ids"]])
        for b in (self.b_cab_add, self.b_c_add):
            b.setVisible(m.can("edit_library"))
        for b in (self.b_cab_del, self.b_c_del):
            b.setVisible(m.can("delete"))
        self._apply()
        self._buttons()

    def _apply(self, *_):
        cat, st = self.f_cat.currentData(), self.f_status.currentData()
        self.circ.proxy.set_predicate(lambda c: (not cat or c.get("category") == cat) and (not st or c.get("status") == st))

    def _buttons(self, *_):
        for t, bs in ((self.cab, (self.b_cab_open, self.b_cab_del)), (self.circ, (self.b_c_open, self.b_c_del))):
            for b in bs:
                b.setEnabled(bool(t.selected_rows()))

    def _sel(self, t):
        s = t.selected_rows()
        return s[0] if s else None

    # API used by the main window and other windows
    def add_current(self):
        if self.tabs.currentIndex() < 2:
            self.open_record("cabinet" if self.tabs.currentIndex() == 0 else "circular", None)

    def current_search(self):
        return [self.search, self.c_search, self.reader.search][min(self.tabs.currentIndex(), 2)]

    def show_circular_texts(self, query=""):
        self.tabs.setCurrentWidget(self.reader)
        if query:
            self.reader.search.setText(query)
            self.reader.apply()

    def open_record(self, kind, rid):
        from ..project_dialog import CabinetDialog, CircularDialog
        m = self.main
        if rid is None and not m.can("edit_library"):
            return
        if kind == "cabinet":
            row = m.db.get_cabinet(rid) if rid else None
            d = CabinetDialog(m, row, project_id=m.f_proj.currentData() if rid is None else None)
        else:
            row = m.db.get_circular(rid) if rid else None
            d = CircularDialog(m, row)
        if rid:
            m.db.log_view(kind, rid, (row or {}).get("ref_no") or (row or {}).get("number") or "")
        if d.exec():
            m.reload()

    def _delete(self, kind):
        t = self.cab if kind == "cabinet" else self.circ
        r = self._sel(t)
        if not r:
            return
        label = r.get("ref_no") if kind == "cabinet" else r.get("number")
        if not ask(self, "Delete", f"Delete {'Cabinet decision' if kind == 'cabinet' else 'circular'} <b>{label or ''}</b> "
                   "and its documents?", yes="Delete", danger=True):
            return
        try:
            (self.main.db.delete_cabinet if kind == "cabinet" else self.main.db.delete_circular)(r["id"])
        except Exception as e:  # noqa: BLE001
            error(self, "Not deleted", e)
            return
        self.main.reload()
