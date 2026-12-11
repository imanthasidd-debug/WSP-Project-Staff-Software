"""Windows driven offscreen with a small stand-in for the main window (fictitious staff only)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from wspstaff import theme
    theme.apply("light")
    yield a


class Main(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db, self.toasts = db, []

    def in_scope(self, _pid):
        return True

    def reload(self):
        pass

    def toast(self, msg, **_k):
        self.toasts.append(msg)


def test_sinhala_list_keeps_different_saved_values_apart(app, db):
    from wspstaff.sinhala_dialog import SinhalaFillDialog
    ids = {}
    for no, name, des, si in (("9900011", "A SAMPLE", "Engineer (Civil)", "ඉංජිනේරු (සිවිල්)"),
                              ("9900012", "B SAMPLE", "Engineer (Civil)", "ඉංජිනේරු (සිවිල්)"),
                              ("9900013", "C SAMPLE", "Engineer (Civil)", "සිවිල් ඉංජිනේරු"),
                              ("9900014", "D SAMPLE", "Technical Officer", None)):
        ids[no] = db.save_employee({"emp_no": no, "name": name, "designation": des, "designation_si": si,
                                    "name_si": None if si is None else name + " (si)"})
    m = Main(db)
    d = SinhalaFillDialog(m)                       # only what is missing
    assert d.des_keys == [("Technical Officer", "")]
    assert [e["emp_no"] for e in d.name_rows] == ["9900014"]
    d.done(0)
    d = SinhalaFillDialog(m, show_all=True)        # each saved value is a row of its own
    assert d.des_keys == [("Engineer (Civil)", "ඉංජිනේරු (සිවිල්)"), ("Engineer (Civil)", "සිවිල් ඉංජිනේරු"),
                          ("Technical Officer", "")]
    assert d.t_des.item(0, 1).text() == "2"
    d.t_des.item(1, 2).setText("ඉංජිනේරු (සිවිල්)")     # correct the odd one only
    assert d._changed
    d._save()
    assert {no: db.get_employee(i)["designation_si"] for no, i in ids.items()} == {
        "9900011": "ඉංජිනේරු (සිවිල්)", "9900012": "ඉංජිනේරු (සිවිල්)", "9900013": "ඉංජිනේරු (සිවිල්)",
        "9900014": None}


def test_ticking_show_all_asks_before_losing_typed_values(app, db, monkeypatch):
    from wspstaff import sinhala_dialog
    db.save_employee({"emp_no": "9900021", "name": "E SAMPLE", "designation": "Technical Officer"})
    asked = []
    monkeypatch.setattr(sinhala_dialog, "ask", lambda *a, **k: asked.append(a[2]) or False)
    d = sinhala_dialog.SinhalaFillDialog(Main(db))
    d.t_name.item(0, 3).setText("ඊ සාම්පල්")
    d.all_box.setChecked(True)                     # declined: stays on this list, with what was typed
    assert asked and not d.all_box.isChecked() and d.t_name.item(0, 3).text() == "ඊ සාම්පල්"
    d.done(0)


def test_deleting_a_letter_needs_its_number_typed_again(app, db, monkeypatch):
    from PySide6.QtWidgets import QLineEdit

    from wspstaff import dialogs, letter_dialog
    row = {"id": 1, "letter_no": "WSP/HRO/SC/2026/0007", "letter_type": "Service certificate"}
    seen = {}

    def run(d, typed, reason):
        box = next(w for w in d.findChildren(QLineEdit) if w.placeholderText().startswith("type "))
        box.setText("WSP/HRO/SC/2026/0001")              # another letter's number: cannot go on
        seen["wrong"] = d.ok.isEnabled()
        box.setText(typed)
        seen["right"] = d.ok.isEnabled()
        d.text.setPlainText(reason)
        return True
    monkeypatch.setattr(dialogs.TextPromptDialog, "exec", lambda d: run(d, " wsp/hro/sc/2026/0007 ", "Wrong date"))
    assert letter_dialog.confirm_letter_delete(None, row) == "Wrong date"
    assert seen == {"wrong": False, "right": True}
    monkeypatch.setattr(dialogs.TextPromptDialog, "exec", lambda d: run(d, "WSP/HRO/SC/2026/0001", "x") and False)
    assert letter_dialog.confirm_letter_delete(None, row) is None


def test_letter_delete_reason_is_kept(db, tmp_path):
    pid = db.save_project({"cost_centre": "9001", "name": "Sample Valley WSP"})
    eid = db.save_employee({"emp_no": "9900031", "name": "F SAMPLE", "designation": "Driver", "project_id": pid})
    lid = db.add_letter({"letter_no": "X/9", "letter_type": "Service certificate", "employee_id": eid})
    db.delete_letter(lid, "Issued with a wrong date")
    h = db.list_audit(limit=10, entity="employee", entity_id=eid)
    assert any(a["action"] == "Letter deleted" and "Issued with a wrong date" in (a.get("details") or "") for a in h)
