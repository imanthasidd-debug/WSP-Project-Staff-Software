"""The office's own wording for the built-in letter formats (Letters → Letter formats → Change the wording…).
Fictitious staff only."""
import os
import zipfile

import docx
import pytest

from wspstaff import letter_formats as lf
from wspstaff import letters

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _xml(path):
    with zipfile.ZipFile(path) as z:
        return z.read("word/document.xml")


def _texts(path):
    d = docx.Document(path)
    out = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            for c in row.cells:
                out += [p.text for p in c.paragraphs]
    return out


def _build(tmp_path, t, wording=None, name="x.docx"):
    return lf.build(t, str(tmp_path / name), wording)


def test_every_format_has_parts_and_defaults_change_nothing(tmp_path):
    for t in lf.BUILDERS:
        blocks = lf.blocks(t)
        assert len(blocks) >= 7, t
        for key, (label, default, kind) in blocks.items():
            assert label and isinstance(default, str) and kind in lf.KIND_HINTS, key
        same = {k: default for k, (_l, default, _k) in blocks.items()}
        assert _xml(_build(tmp_path, t, None, "a.docx")) == _xml(_build(tmp_path, t, same, "b.docx")), t
    # the letter head is one set of parts, shared by every letter printed on it
    heads = [t for t in lf.BUILDERS if "head.address" in lf.blocks(t)]
    assert sorted(heads) == sorted(["Appointment letter", "Service certificate", "End of service letter",
                                    "Release letter"])


def test_changed_paragraphs_are_numbered_in_the_letters_style(tmp_path):
    body = lf.blocks("Contract extension letter")["ext.body"][1]
    text = _texts(_build(tmp_path, "Contract extension letter", {"ext.body": body + "\n\nනව ඡේදයක් {{emp_no}}."}))
    assert "6.\tනව ඡේදයක් {{emp_no}}." in text
    paras = lf.blocks("End of service letter")["eos.body"][1].split("\n\n")
    text = _texts(_build(tmp_path, "End of service letter", {"eos.body": "\n\n".join([paras[0], "මැද ඡේදය.", paras[1]])}))
    assert "02.\tමැද ඡේදය." in text and any(p.startswith("03.\tඒ අනුව") for p in text)
    # a single line break stays inside its paragraph
    text = _texts(_build(tmp_path, "Appointment letter", {"app.body": "පළමු ඡේදය.\n\nදෙවන පේළිය\nතවත් පේළියක්"}))
    assert "පළමු ඡේදය." in text and "02.\tදෙවන පේළිය\nතවත් පේළියක්" in text
    assert not any(p.startswith("03.") for p in text)


def test_copies_items_lines_and_empty_parts(tmp_path):
    copies = lf.blocks("Release letter")["rel.copies"][1]
    text = _texts(_build(tmp_path, "Release letter", {"rel.copies": copies + "\nලේකම් - දැන ගැනීම සඳහා",
                                                     "rel.subject": "  "}))
    assert "06." in text and "ලේකම්" in text and "-\tදැන ගැනීම සඳහා" in text
    assert not any(p.startswith("ව්‍යාපෘති කොන්ත්‍රාත් සේවය අවසන් කිරීම\n") for p in text)   # the emptied subject is left out
    items = lf.blocks("Service certificate")["cert.items"][1]
    text = _texts(_build(tmp_path, "Service certificate", {"cert.items": items + "\nNIC No : {{nic}}"}))
    assert "7." in text and "NIC No" in text and "{{nic}}" in text
    text = _texts(_build(tmp_path, "Appointment letter", {"app.slip_lines": "අත්සන\nදිනය", "app.copies": ""}))
    assert any(p.startswith("දිනය\t") for p in text) and not any(p.startswith("නම\t") for p in text)
    assert "පිටපත්" not in text                       # no copies: no heading either


def test_bold_and_underline_marks(tmp_path):
    path = _build(tmp_path, "Release letter", {"rel.reference": "මෙය **තද** හා __යටින් ඉරි__ ය. ____ හි ලියන්න."})
    par = next(p for p in docx.Document(path).paragraphs if p.text.startswith("මෙය"))
    runs = {r.text: (bool(r.bold), bool(r.underline)) for r in par.runs}
    assert runs["තද"] == (True, False) and runs["යටින් ඉරි"] == (False, True)
    assert par.text == "මෙය තද හා යටින් ඉරි ය. ____ හි ලියන්න."     # a longer run of _ prints as it is


def test_letter_head_split_by_script(tmp_path):
    parts = lf._by_script("ගාලු පාර, රත්මලාන. Galle Road, Ratmalana.", "si", "en")
    assert parts == [("ගාලු පාර, රත්මලාන. ", "si"), ("Galle Road, Ratmalana.", "en")]
    for t in ("Appointment letter", "Service certificate"):
        text = _texts(_build(tmp_path, t, {"head.contacts": "දු.ක.(Phone):- 011 0000000"}))
        assert "දු.ක.(Phone):- 011 0000000" in text, t


def test_check_wording():
    default = "{{name_si}} මහතා {{service_end:ymd}} දින"
    p = letters.check_wording(default, "{{name_si}} {{nmae}} {{service_end:xyz}} {{broken}", ())
    assert p["missing"] == [] and p["unknown"] == ["nmae"] and p["styles"] == ["service_end:xyz"] and p["broken"]
    p = letters.check_wording(default, "මහතා", ())
    assert p["missing"] == ["name_si", "service_end:ymd"] and not p["broken"]
    assert letters.check_wording(default, default, ()) == {"missing": [], "unknown": [], "styles": [], "broken": False}


def test_wording_is_stored_merged_and_used(db, tmp_path):
    from wspstaff.db import AccessError
    from tests.conftest import sign_in
    assert db.letter_wording() == {}
    db.save_letter_wording({"ext.approved": "අනුමත කළේ / {{gm_name_si}}"}, {"ext.approved": "Extension: approval"})
    db.save_letter_wording({"head.address": "නව ලිපිනය. New Address."})       # another part, saved later
    assert db.letter_wording() == {"ext.approved": "අනුමත කළේ / {{gm_name_si}}", "head.address": "නව ලිපිනය. New Address."}
    path, name = letters.template_for(db, "Contract extension letter")
    assert name == letters.builtin_name("Contract extension letter")
    assert any("අනුමත කළේ / {{gm_name_si}}" in p for p in _texts(path))
    db.save_letter_wording({"ext.approved": None})                                # back to the program's wording
    assert db.letter_wording() == {"head.address": "නව ලිපිනය. New Address."}
    assert any("අ.කළේ / {{gm_name_si}}" in p for p in _texts(letters.template_for(db, "Contract extension letter")[0]))
    log = [a for a in db.list_audit() if a["action"] == "Letter wording changed"]
    assert len(log) == 3 and "Extension: approval: changed" in log[-1]["details"]
    db.set_meta("letter_wording", "not json")
    assert db.letter_wording() == {}                                              # a damaged value: built-in wording
    sign_in(db, "pd")
    with pytest.raises(AccessError):
        db.save_letter_wording({"ext.approved": "x"})


# ---------------------------------------------------------------------------------------------- the window
@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    a = QApplication.instance() or QApplication([])
    from wspstaff import theme
    theme.apply("light")
    yield a


class _Ctrl:
    def rebuild(self, mode=None):
        pass

    def sign_out(self):
        pass

    def switch_database(self, new):
        pass


@pytest.fixture
def win(app, db):
    from wspstaff.app import MainWindow
    u, _ = db.verify_user("admin", "Admin#2026x")
    w = MainWindow(_Ctrl(), db, u)
    w.reload()
    yield w
    w.rebuilding = True
    w.close()
    w.deleteLater()
    app.processEvents()


def test_wording_window(win, monkeypatch, app):
    from wspstaff import dialogs, wording_dialog
    monkeypatch.setattr(wording_dialog, "ask", lambda *a, **k: True)
    monkeypatch.setattr(dialogs, "ask", lambda *a, **k: True)
    d = wording_dialog.WordingDialog(win, "Release letter")
    d.show()
    app.processEvents()
    keys = [d.parts.item(i).data(0x0100) for i in range(d.parts.count())]
    blocks = list(lf.blocks("Release letter"))
    own = [k for k in blocks if not k.startswith("head.")]
    assert keys == own + [None] + [k for k in blocks if k.startswith("head.")] and not d.unsaved()
    assert keys[0] == "rel.ref" and d.parts.currentRow() == 0
    d.parts.setCurrentRow(keys.index("rel.reference"))
    d.editor.setPlainText("නව ආරම්භක පේළිය {{end_letter_date:ymd}}.")
    assert d.unsaved() and d.parts.currentItem().text().startswith("● ")
    assert d.changes() == {"rel.reference": "නව ආරම්භක පේළිය {{end_letter_date:ymd}}."}
    d.f_field.activated.emit(1)                                           # insert a field at the cursor
    assert "{{" in d.editor.toPlainText().replace("{{end_letter_date:ymd}}", "")
    d.editor.setPlainText("නව ආරම්භක පේළිය {{end_letter_date:ymd}}.")
    # the letter head part keeps its place when another letter on the letter head is chosen
    d.parts.setCurrentRow(keys.index("head.address"))
    d.f_type.setCurrentIndex(d.f_type.findData("Appointment letter"))
    assert d.parts.currentItem().data(0x0100) == "head.address" and wording_dialog.SHARED_NOTE in d.hint.text()
    # putting back the original removes the change
    d.f_type.setCurrentIndex(d.f_type.findData("Release letter"))
    d.parts.setCurrentRow(keys.index("rel.subject"))
    d.editor.setPlainText("x")
    d._reset_part()
    assert set(d.changes()) == {"rel.reference"}
    d._save()
    assert win.db.letter_wording() == {"rel.reference": "නව ආරම්භක පේළිය {{end_letter_date:ymd}}."}
    # opened again: the saved wording is shown, and nothing is unsaved
    d2 = wording_dialog.WordingDialog(win, "Release letter")
    d2.show()
    app.processEvents()
    assert not d2.unsaved() and d2.text_of("rel.reference").startswith("නව ආරම්භක")
    d2.parts.setCurrentRow(keys.index("rel.reference"))
    d2.editor.setPlainText("{{nmae}}")
    assert "nmae" in d2.check.text() and "end_letter_date" in d2.check.text()
    d2.done(0)
    d.deleteLater()
    d2.deleteLater()
