"""Circular texts: read, search and filter the circulars built into the program (see circulars.py)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QSplitter, QTextBrowser, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import circulars, theme
from ..dialogs import error, open_file
from ..runtime import LOG
from ..widgets import FlowBar, icon_button
from . import fill_combo, search_box

ROLE = Qt.UserRole


def style() -> circulars.Style:
    return circulars.Style(text=theme.TEXT, muted=theme.MUTED, faint=theme.FAINT, border=theme.BORDER,
                           grid="#B6C2D1" if theme.MODE != "dark" else "#3B4C69",
                           header=theme.HEADER, note_bg=theme.BANNER_INFO_BG, note_border=theme.BANNER_INFO_BORDER,
                           link=theme.LINK, title=theme.TITLE)


class CircularReader(QWidget):
    def __init__(self, main=None, parent=None):
        super().__init__(parent)
        self.main = main
        self.docs: list = []
        self.query = circulars.Query()
        self.hits: list = []
        self.current = None          # (doc, section or None) being read; None when the home / results page shows
        self._html_key = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)

        bar = FlowBar()
        self.search = search_box("Search the circulars – words, a phrase, a section No. (2.2.9) or a salary code…")
        self.search.setToolTip("Finds every section that has all the words (or the exact phrase).\n"
                               "Part of a word is enough: “retire” also finds “retirement”.\n"
                               "Put words in \"quotes\" to keep them together.")
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(280)
        self._timer.timeout.connect(self.apply)
        self.search.textChanged.connect(lambda _t: self._timer.start())
        self.search.returnPressed.connect(self.apply)
        bar.addWidget(self.search, 3)
        self.f_doc = QComboBox()
        self.f_doc.setToolTip("Which circular to search and show")
        self.f_doc.currentIndexChanged.connect(self._doc_changed)
        bar.addWidget(self.f_doc)
        self.f_topic = QComboBox()
        self.f_topic.setToolTip("Show only the sections on one topic, from all the circulars together")
        self.f_topic.currentIndexChanged.connect(self.apply)
        bar.addWidget(self.f_topic)
        bar.addStretch(1)
        self.b_pdf = icon_button("Open original PDF", "doc", tooltip="Open the scanned circular")
        self.b_pdf.clicked.connect(self.open_pdf)
        bar.addWidget(self.b_pdf)
        lay.addLayout(bar)

        split = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Contents", "Page"])
        self.tree.setColumnCount(2)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(16)
        self.tree.setMinimumWidth(240)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, self.tree.header().ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, self.tree.header().ResizeMode.ResizeToContents)
        self.tree.itemClicked.connect(self._item_clicked)
        self.tree.itemActivated.connect(self._item_clicked)
        split.addWidget(self.tree)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(10, 0, 0, 0)
        rl.setSpacing(6)
        nav = QHBoxLayout()
        self.b_back = icon_button("Back to results", "left", tooltip="Return to the list of sections found")
        self.b_back.clicked.connect(self.show_results)
        nav.addWidget(self.b_back)
        self.loc = QLabel()
        self.loc.setObjectName("Muted")
        self.loc.setTextFormat(Qt.PlainText)
        nav.addWidget(self.loc, 1)
        rl.addLayout(nav)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._link)
        self.view.document().setDocumentMargin(14)
        rl.addWidget(self.view, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([330, 820])
        lay.addWidget(split, 1)
        self.load()

    # ------------------------------------------------------------------ data
    def load(self):
        try:
            self.docs = circulars.load_all()
        except Exception as e:  # noqa: BLE001 – a damaged install must not stop the page from opening
            LOG.exception("Circular texts could not be read")
            self.docs = []
            self.view.setHtml(f"<p>The circular texts could not be read:</p><p>{e}</p>")
        fill_combo(self.f_doc, [(d.id, d.short) for d in self.docs], "All circulars")
        tags = set().union(*(d.tags() for d in self.docs)) if self.docs else set()
        fill_combo(self.f_topic, [(t, lbl) for t, lbl in circulars.TOPICS.items() if t in tags], "All topics")
        self._build_tree()
        self.apply()

    def doc(self, doc_id):
        return next((d for d in self.docs if d.id == doc_id), None)

    def _docs_shown(self):
        d = self.f_doc.currentData()
        return [x for x in self.docs if not d or x.id == d]

    # ------------------------------------------------------------------ contents tree
    def _build_tree(self):
        self.tree.clear()
        self._items = {}
        bold = QFont(self.tree.font())
        bold.setBold(True)
        for d in self.docs:
            top = QTreeWidgetItem([f"{d.short} – {d.title}", ""])
            top.setFont(0, bold)
            top.setToolTip(0, f"{d.number}\n{d.title}")
            top.setData(0, ROLE, (d.id, None))
            self.tree.addTopLevelItem(top)
            self._items[(d.id, None)] = top
            for s in d.sections:
                if not s.level:
                    continue
                parent = self._items[(d.id, s.parent.index)] if s.parent else top
                it = QTreeWidgetItem([s.heading, str(s.page)])
                it.setToolTip(0, s.heading)
                it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                it.setData(0, ROLE, (d.id, s.index))
                if not s.title and s.caption:
                    it.setToolTip(0, f"{s.heading}\n(the caption was added in this program)")
                parent.addChild(it)
                self._items[(d.id, s.index)] = it

    def _filter_tree(self):
        shown_docs = {d.id for d in self._docs_shown()}
        active = self.query.active or self.f_topic.currentData()
        hit_keys = {(s.doc.id, s.index) for s in self.hits}
        keep = set()
        for doc_id, idx in hit_keys:
            keep.add((doc_id, None))
            s = self.doc(doc_id).sections[idx]
            for p in s.path:
                keep.add((doc_id, p.index))
        normal, faint, hitc = QBrush(QColor(theme.TEXT)), QBrush(QColor(theme.FAINT)), QBrush(QColor(theme.LINK))
        for key, it in self._items.items():
            doc_id, idx = key
            if doc_id not in shown_docs:
                it.setHidden(True)
                continue
            if not active:
                it.setHidden(False)
                it.setForeground(0, normal)
                if idx is not None:
                    f = it.font(0)
                    f.setBold(False)
                    it.setFont(0, f)
                continue
            it.setHidden(key not in keep)
            if idx is not None:
                is_hit = key in hit_keys
                it.setForeground(0, hitc if is_hit else faint)
                f = it.font(0)
                f.setBold(is_hit)
                it.setFont(0, f)
        if active:
            self.tree.expandAll()
        else:
            self.tree.collapseAll()
            for i in range(self.tree.topLevelItemCount()):
                self.tree.topLevelItem(i).setExpanded(len(shown_docs) == 1)

    # ------------------------------------------------------------------ actions
    def _doc_changed(self, *_):
        self.current = None
        self.apply()

    def apply(self, *_):
        self._timer.stop()
        docs = self._docs_shown()
        self.query = circulars.make_query(self.search.text(), docs)
        topic = self.f_topic.currentData()
        self.hits = circulars.search(docs, self.query, tag=topic) if (self.query.active or topic) else []
        self._filter_tree()
        if self.query.active or topic:
            self.show_results()
        elif self.current:
            self.show_section(*self.current)
        elif len(docs) == 1:
            self.show_section(docs[0], None)
        else:
            self.show_home()

    def show_home(self):
        self.current = None
        self._set_html(("home",), lambda: circulars.home_html(self.docs, style()))
        self.loc.setText("")
        self.b_back.hide()
        self._pdf_button()

    def show_results(self):
        self.current = None
        topic = self.f_topic.currentData()
        key = ("results", self.f_doc.currentData(), self.query.text, topic)
        self._set_html(key, lambda: circulars.results_html(self.hits, style(), self.query, topic))
        self.view.verticalScrollBar().setValue(0)
        self.loc.setText("")
        self.b_back.hide()
        self._pdf_button()

    def show_section(self, d, s=None):
        if d is None:
            return
        self.current = (d, s)
        key = ("doc", d.id, self.query.text if self.query.active else "")
        self._set_html(key, lambda: circulars.document_html(d, style(), self.query if self.query.active else None))
        if s is not None and s.level:
            QTimer.singleShot(0, lambda: self.view.scrollToAnchor(s.anchor))
            self.loc.setText(f"{d.short} › {s.breadcrumb} · {s.pages} of the original")
        else:
            QTimer.singleShot(0, lambda: self.view.verticalScrollBar().setValue(0))
            self.loc.setText(d.number)
        self.b_back.setVisible(bool(self.query.active or self.f_topic.currentData()))
        it = self._items.get((d.id, s.index if s is not None and s.level else None))
        if it is not None and self.tree.currentItem() is not it:
            self.tree.setCurrentItem(it)
        self._pdf_button()

    def _set_html(self, key, make):
        key = key + (theme.MODE,)
        if key != self._html_key:
            self.view.setHtml(make())
            self._html_key = key

    def _item_clicked(self, it, _col=0):
        data = it.data(0, ROLE)
        if not data:
            return
        d = self.doc(data[0])
        self.show_section(d, d.sections[data[1]] if data[1] is not None else None)

    def _link(self, url):
        u = url.toString()
        if u.startswith("sec:"):
            _, doc_id, idx = u.split(":")
            d = self.doc(doc_id)
            if d:
                self.show_section(d, d.sections[int(idx)])
        elif u.startswith("doc:"):
            self.show_section(self.doc(u[4:]), None)

    def _pdf_doc(self):
        if self.current:
            return self.current[0]
        docs = self._docs_shown()
        return docs[0] if len(docs) == 1 else None

    def _pdf_button(self):
        d = self._pdf_doc()
        self.b_pdf.setEnabled(bool(d and d.pdf_path))
        if d and self.current and self.current[1] is not None:
            self.b_pdf.setToolTip(f"Open the scanned {d.short}. This section is on {self.current[1].pages}.")
        elif d:
            self.b_pdf.setToolTip(f"Open the scanned {d.short}")
        else:
            self.b_pdf.setToolTip("Pick a circular, or open a section, to open its scanned original")

    def open_pdf(self):
        d = self._pdf_doc()
        if not d:
            return
        try:
            open_file(self, d.pdf_path)
        except Exception as e:  # noqa: BLE001
            error(self, "Not opened", e)
            return
        s = self.current[1] if self.current else None
        if s is not None and s.level and self.main is not None and hasattr(self.main, "toast"):
            self.main.toast(f"Opened {d.short}. “{s.heading[:60]}” is on {s.pages}.", kind="info")
