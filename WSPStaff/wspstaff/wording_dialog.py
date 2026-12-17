"""Letters → Letter formats → Change the wording…: the office changes the words of the built-in letter formats.

Each built-in format is split into parts (the subject, the letter text, the copies, the letter head…). The office's
wording for a part is kept in the database and used for every letter issued from then on; parts it has not changed
keep the built-in wording, so later corrections to the program's wording still reach them.
"""
from __future__ import annotations

import html
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QTextCursor
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QSplitter, QVBoxLayout, QWidget)

from . import letter_formats, letters, pdf, theme
from .dialogs import AppDialog, ask, error, info, open_file
from .widgets import Banner, icon_button, ufont

SHARED_NOTE = ("This is part of the letter head, which is the same in every letter printed on it: a change here shows "
               "in all of them.")


def all_labels() -> dict:
    """Part → the name used for it in the audit trail ("Appointment letter: Letter text", "Letter head: address")."""
    out = {}
    for t in letter_formats.BUILDERS:
        for key, (lbl, _default, _kind) in letter_formats.blocks(t).items():
            out.setdefault(key, lbl if key.startswith(letter_formats.SHARED_PREFIX) else f"{t}: {lbl}")
    return out


def all_defaults() -> dict:
    out = {}
    for t in letter_formats.BUILDERS:
        for key, (_lbl, default, _kind) in letter_formats.blocks(t).items():
            out.setdefault(key, default)
    return out


class WordingDialog(AppDialog):
    """Change the wording of the built-in letter formats."""

    def __init__(self, main, letter_type: str | None = None):
        super().__init__(main, "Wording of the built-in letter formats",
                         "Change the words of the NWSDB formats built into the program. Letters issued from now on "
                         "use your wording; letters already issued do not change.", icon="edit", key="wording",
                         size=(1180, 760), scroll=False)
        self.main = main
        self.saved = main.db.letter_wording()           # the office's wording as stored when the window opened
        self.edits: dict[str, str] = {}                 # part → text typed in this window
        self.defaults = all_defaults()
        self._key = None
        self._loading = False

        top = QHBoxLayout()
        top.addWidget(QLabel("Letter"))
        self.f_type = QComboBox()
        for t in letter_formats.BUILDERS:
            self.f_type.addItem(t, t)
        self.f_type.setMinimumWidth(260)
        top.addWidget(self.f_type)
        top.addStretch(1)
        self.body.addLayout(top)
        self.upload_note = Banner("warn")
        self.body.addWidget(self.upload_note)

        split = QSplitter()
        self.parts = QListWidget()
        self.parts.setMinimumWidth(260)
        self.parts.setFont(ufont(10))
        self.parts.setWordWrap(True)
        self.parts.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.parts.setSpacing(1)
        split.addWidget(self.parts)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(12, 0, 0, 0)
        rl.setSpacing(8)
        self.part_title = QLabel()
        self.part_title.setObjectName("CardTitle")
        rl.addWidget(self.part_title)
        self.hint = QLabel()
        self.hint.setObjectName("Muted")
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.RichText)
        rl.addWidget(self.hint)
        self.editor = QPlainTextEdit()
        self.editor.setFont(ufont(11))
        self.editor.setTabChangesFocus(True)
        self.editor.setPlaceholderText("Empty: this part is left out of the letter.")
        rl.addWidget(self.editor, 3)
        tools = QHBoxLayout()
        self.f_field = QComboBox()
        self.f_field.setMinimumWidth(320)
        self.f_field.setToolTip("Put a field (filled in when the letter is issued) where the cursor is")
        tools.addWidget(self.f_field, 1)
        self.b_reset = icon_button("Put back the original", "return",
                                   tooltip="Put back the program's own wording for this part")
        self.b_reset.clicked.connect(self._reset_part)
        tools.addWidget(self.b_reset)
        rl.addLayout(tools)
        self.check = QLabel()
        self.check.setWordWrap(True)
        self.check.setTextFormat(Qt.RichText)
        rl.addWidget(self.check)
        self.orig_title = QLabel("<b>The program's own wording</b>")
        self.orig_title.setTextFormat(Qt.RichText)
        rl.addWidget(self.orig_title)
        self.original = QPlainTextEdit()
        self.original.setReadOnly(True)
        self.original.setFont(ufont(10))
        self.original.setMaximumHeight(150)
        rl.addWidget(self.original, 1)
        split.addWidget(right)
        split.setSizes([300, 820])
        self.body.addWidget(split, 1)

        self.watch_unsaved()
        self.add_button("Preview…", "view", slot=self._preview, left=True)
        self.add_button("Copy all text", "copy", slot=self._copy_all, left=True)
        self.add_button("Put back all…", "refresh", slot=self._reset_letter, left=True)
        self.add_button("Cancel", slot=self.reject)
        self.add_button("Save", "save", kind="primary", slot=self._save, default=True)

        self.f_type.currentIndexChanged.connect(self._load_letter)
        self.parts.currentRowChanged.connect(self._show_part)
        self.editor.textChanged.connect(self._typed)
        self.f_field.activated.connect(self._insert_field)
        if letter_type and self.f_type.findData(letter_type) >= 0:
            self.f_type.setCurrentIndex(self.f_type.findData(letter_type))
        self._load_letter()

    # ------------------------------------------------------------------ state
    def text_of(self, key: str) -> str:
        if key in self.edits:
            return self.edits[key]
        return self.saved.get(key, self.defaults.get(key, ""))

    def changes(self) -> dict:
        """Part → new text (None: back to the program's own wording), for the parts changed in this window."""
        out = {}
        for key, text in self.edits.items():
            new = None if text == self.defaults.get(key) else text
            if new != self.saved.get(key):
                out[key] = new
        return out

    def wording(self) -> dict:
        """The office's wording with this window's changes, as a letter would be made with it."""
        out = dict(self.saved)
        for key, text in self.changes().items():
            if text is None:
                out.pop(key, None)
            else:
                out[key] = text
        return out

    def unsaved(self) -> bool:
        return bool(self.changes())

    def _blocks(self) -> dict:
        return letter_formats.blocks(self.f_type.currentData())

    # ------------------------------------------------------------------ showing
    def _load_letter(self, *_):
        t = self.f_type.currentData()
        uploaded = [f for f in self.main.db.list_templates() if f["active"] and f["letter_type"] == t]
        self.upload_note.set_text(
            f"An uploaded Word format (<b>{html.escape(uploaded[0]['name'])}</b>) is in use for the {t.lower()}. "
            "The wording here is used only when “NWSDB format (built in)” is chosen in the letter window, or after "
            "the uploaded format is switched off." if uploaded else "")
        blocks = self._blocks()
        # fields: those of this letter first, then every other field the program fills
        self.f_field.blockSignals(True)
        self.f_field.clear()
        self.f_field.addItem("Insert a field…", None)
        seen = []
        for _lbl, default, _kind in blocks.values():
            for tok in letters.field_tokens(default):
                if tok not in seen:
                    seen.append(tok)
        names = {t.split(":")[0] for t in seen}
        meaning = dict(letters.EXTRA_LABELS)
        meaning.update(letters.PLACEHOLDERS)
        for tok in seen:
            self.f_field.addItem(f"{{{{{tok}}}}}  –  {meaning.get(tok.split(':')[0], '')}".rstrip(" –"), tok)
        self.f_field.insertSeparator(self.f_field.count())
        for k, v in meaning.items():
            if k not in names:
                self.f_field.addItem(f"{{{{{k}}}}}  –  {v}", k)
        self.f_field.blockSignals(False)
        # the letter's own parts first, then the letter head (the same in every letter printed on it)
        own = [k for k in blocks if not k.startswith(letter_formats.SHARED_PREFIX)]
        head = [k for k in blocks if k.startswith(letter_formats.SHARED_PREFIX)]
        self.parts.blockSignals(True)
        self.parts.clear()
        for key in own:
            self._add_item(key, blocks[key][0])
        if head:
            sec = QListWidgetItem("Letter head – the same in every letter printed on it")
            sec.setFlags(Qt.NoItemFlags)
            f = sec.font()
            f.setBold(True)
            sec.setFont(f)
            sec.setForeground(QColor(theme.TITLE))
            self.parts.addItem(sec)
            for key in head:
                name = blocks[key][0].split(": ", 1)[-1]
                self._add_item(key, "    " + name[:1].upper() + name[1:])
        order = own + [None] + head if head else own
        keep = order.index(self._key) if self._key in blocks else 0      # e.g. the same letter head part
        self.parts.setCurrentRow(keep)
        self.parts.blockSignals(False)
        self._mark_items()
        self._show_part(keep)

    def _add_item(self, key, text):
        it = QListWidgetItem(text)
        it.setData(Qt.UserRole, key)
        it.setData(Qt.UserRole + 1, text)
        self.parts.addItem(it)

    def _mark_items(self):
        for i in range(self.parts.count()):
            it = self.parts.item(i)
            key = it.data(Qt.UserRole)
            if not key:
                continue
            lbl = it.data(Qt.UserRole + 1)
            changed = self.text_of(key) != self.defaults.get(key)
            lead = len(lbl) - len(lbl.lstrip())
            it.setText(lbl[:lead] + ("● " if changed else "") + lbl[lead:])
            f = it.font()
            f.setWeight(QFont.DemiBold if changed else QFont.Normal)
            it.setFont(f)
            it.setToolTip("Your office's wording" if changed else "The program's own wording")

    def _show_part(self, row):
        it = self.parts.item(row) if row is not None and row >= 0 else None
        if it is None or not it.data(Qt.UserRole):
            return
        key = it.data(Qt.UserRole)
        lbl, default, kind = self._blocks()[key]
        self._key = key
        self.part_title.setText(lbl)
        hint = letter_formats.KIND_HINTS.get(kind, "") + " " + letter_formats.MARKS_HINT
        if key.startswith(letter_formats.SHARED_PREFIX):
            hint = f"<b>{SHARED_NOTE}</b><br>{html.escape(hint)}"
        else:
            hint = html.escape(hint)
        self.hint.setText(hint)
        self._loading = True
        self.editor.setPlainText(self.text_of(key))
        self._loading = False
        self.original.setPlainText(default)
        self._refresh_part()

    def _refresh_part(self):
        key = self._key
        if key is None:
            return
        text = self.editor.toPlainText()
        changed = text != self.defaults.get(key)
        self.b_reset.setEnabled(changed)
        self.orig_title.setVisible(changed)
        self.original.setVisible(changed)
        self.check.setText(self._problems_html(key, text))

    def _problems_html(self, key: str, text: str) -> str:
        p = letters.check_wording(self.defaults.get(key, ""), text, self.defaults_fields())
        out = []
        if p["missing"]:
            out.append("No longer in the text: " + ", ".join(f"<b>{{{{{html.escape(t)}}}}}</b>" for t in p["missing"])
                       + " – the letter will not show these details.")
        if p["unknown"]:
            out.append("Not a field the program fills: " + ", ".join(f"<b>{{{{{html.escape(t)}}}}}</b>"
                                                                    for t in p["unknown"])
                       + " – it will be a box to fill in when the letter is issued. Check the spelling.")
        if p["styles"]:
            out.append("Unknown date style: " + ", ".join(f"<b>{{{{{html.escape(t)}}}}}</b>" for t in p["styles"])
                       + " – use :ymd, :dmy, :long or :month_si.")
        if p["broken"]:
            out.append("Some braces do not make a field: write fields as <b>{{name}}</b>, with two braces on each "
                       "side.")
        if not out:
            return ""
        return f"<span style='color:{theme.WARNING}'>" + "<br>".join(out) + "</span>"

    def defaults_fields(self) -> set:
        if not hasattr(self, "_fields"):
            self._fields = {t.split(":")[0] for d in self.defaults.values() for t in letters.field_tokens(d)}
        return self._fields

    # ------------------------------------------------------------------ editing
    def _typed(self):
        if self._loading or self._key is None:
            return
        self.edits[self._key] = self.editor.toPlainText()
        self._mark_items()
        self._refresh_part()

    def _insert_field(self, index):
        tok = self.f_field.itemData(index)
        self.f_field.setCurrentIndex(0)
        if not tok:
            return
        self.editor.insertPlainText(f"{{{{{tok}}}}}")
        self.editor.setFocus()

    def _reset_part(self):
        if self._key is None:
            return
        self.editor.setPlainText(self.defaults.get(self._key, ""))
        self.editor.moveCursor(QTextCursor.End)

    def _reset_letter(self):
        t = self.f_type.currentData()
        own = [k for k in self._blocks() if not k.startswith(letter_formats.SHARED_PREFIX)
               and self.text_of(k) != self.defaults.get(k)]
        if not own:
            info(self, "Put back all", f"The {t.lower()} already has the program's own wording. (The letter head "
                 "is put back part by part.)")
            return
        if not ask(self, "Put back all", f"Put back the program's own wording in all {len(own)} changed parts of the "
                   f"{t.lower()}?<br><br>The letter head is left as it is. Nothing is saved until you press Save.",
                   yes="Put back", danger=True):
            return
        for k in own:
            self.edits[k] = self.defaults.get(k, "")
        self._show_part(self.parts.currentRow())
        self._mark_items()

    # ------------------------------------------------------------------ actions
    def _preview(self):
        t = self.f_type.currentData()
        try:
            src = letters.builtin_template(t, pdf.preview_dir(), wording=self.wording())
        except Exception as e:  # noqa: BLE001
            error(self, "Preview failed", e)
            return
        if pdf.engines():
            out = pdf.make_pdf(self, src, os.path.splitext(src)[0] + ".pdf", what=f"the {t.lower()}")
            if out:
                open_file(self, out)
        else:
            open_file(self, src)

    def _copy_all(self):
        t = self.f_type.currentData()
        parts = [f"{t}\n"]
        for key, (lbl, _default, _kind) in self._blocks().items():
            parts.append(f"[{lbl}]\n{self.text_of(key)}\n")
        QGuiApplication.clipboard().setText("\n".join(parts))
        self.main.toast(f"The wording of the {t.lower()} is copied")

    def _save(self):
        ch = self.changes()
        if not ch:
            self.accept()
            return
        labels = all_labels()
        worry = []
        for key, text in ch.items():
            if text is None:
                continue
            p = letters.check_wording(self.defaults.get(key, ""), text, self.defaults_fields())
            if p["missing"] or p["styles"] or p["broken"]:
                worry.append(f"<b>{html.escape(labels.get(key, key))}</b>")
        if worry and not ask(self, "Check the fields", "Some parts have fields missing or written wrongly:<br>"
                             + "<br>".join(worry) + "<br><br>Save anyway?", yes="Save anyway", no="Go back"):
            return
        try:
            self.main.db.save_letter_wording(ch, labels)
        except Exception as e:  # noqa: BLE001
            error(self, "Wording not saved", e)
            return
        n = len(ch)
        self.main.toast(f"Wording saved ({n} part{'s' if n != 1 else ''}) – new letters use it")
        self.accept()
