"""Sinhala names from a prepared list: filled only where empty, shown to check, correctable. No translation.
Fictitious staff only."""
import os

import openpyxl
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


def _xlsx(path, rows):
    wb = openpyxl.Workbook()
    for r in rows:
        wb.active.append(r)
    wb.save(path)
    return str(path)


def test_the_list_is_read(tmp_path):
    from wspstaff import importer
    p = _xlsx(tmp_path / "list.xlsx", [
        ["Emp. No.", "Name", "Designation", "Name in Sinhala", "Designation in Sinhala", "To check"],
        [9900501, "A.B. SAMPLE", "Driver", "ඒ.බී. සාම්පල්", "රියදුරු", None],
        ["9900502", "C. EXAMPLE", "Driver", "C. EXAMPLE", None, "not Sinhala"],
        [None, "D. NONUMBER", "Labourer", "ඩී. නොනම්බර්", None, None],
    ])
    lst = importer.sinhala_list(p)
    assert [(x["emp_no"], x["name_si"]) for x in lst["names"]] == [("9900501", "ඒ.බී. සාම්පල්"),
                                                                  (None, "ඩී. නොනම්බර්")]
    assert lst["designations"] == {"driver": "රියදුරු"}
    assert len(lst["skipped"]) == 1                            # Latin letters in the Sinhala column are left out
    with pytest.raises(ValueError):
        importer.sinhala_list(_xlsx(tmp_path / "none.xlsx", [["Emp. No.", "Name"], [1, "X"]]))


def test_staff_import_fills_only_empty_sinhala(db, tmp_path):
    from datetime import date

    from wspstaff import importer
    keep = db.save_employee({"emp_no": "9900511", "name": "E. KEEP", "designation": "Driver",
                             "name_si": "ඊ. කීප් (corrected)"})
    fill = db.save_employee({"emp_no": "9900512", "name": "F. FILL", "designation": "Driver"})
    p = _xlsx(tmp_path / "staff.xlsx", [
        ["EmpNumber", "EmpName", "DesignationName", "Name in Sinhala"],
        ["9900511", "E. KEEP", "Driver", "ඊ. කීප්"],
        ["9900512", "F. FILL", "Driver", "එෆ්. ෆිල්"],
        ["9900513", "G. NEW", "Driver", "ජී. නිව්"],
    ])
    plan = importer.analyse(db, importer.read_workbook(p), date(2026, 12, 1))
    kinds = {i["rec"]["emp_no"]: (i["kind"], i["changes"]) for i in plan["items"]}
    assert kinds["9900511"] == ("same", []) and kinds["9900512"] == ("update", ["name_si"])
    assert kinds["9900513"][0] == "new"
    importer.apply(db, plan)
    assert db.get_employee(keep)["name_si"] == "ඊ. කීප් (corrected)"      # the program's own is kept
    assert db.get_employee(fill)["name_si"] == "එෆ්. ෆිල්"
    assert db.find_employee(emp_no="9900513")["name_si"] == "ජී. නිව්"


def test_fill_from_a_list_then_correct_and_save(app, db, tmp_path, monkeypatch):
    from PySide6.QtGui import QColor

    from wspstaff import sinhala_dialog, theme
    a = db.save_employee({"emp_no": "9900521", "name": "H. ONE", "designation": "Driver"})
    b = db.save_employee({"emp_no": "9900522", "name": "I. TWO", "designation": "Driver"})
    c = db.save_employee({"emp_no": "9900523", "name": "J. THREE", "designation": "Driver", "name_si": "ජේ. ත්‍රී"})
    p = _xlsx(tmp_path / "list.xlsx", [
        ["Emp. No.", "Name", "Name in Sinhala"],
        ["9900521", "H. ONE", "එච්. වන්"],
        ["9900522", "I. TWO", "අයි. ටූ"],
        ["9900523", "J. THREE", "ජේ. ත්‍රී (list)"],
        ["9900599", "K. GONE", "කේ. ගොන්"],
    ])
    shown = []
    monkeypatch.setattr(sinhala_dialog, "info", lambda *a, **k: shown.append(a[2]))
    d = sinhala_dialog.SinhalaFillDialog(Main(db))
    d.show()
    assert [e["emp_no"] for e in d.name_rows] == ["9900521", "9900522"]       # only those with no Sinhala name
    res = d._fill_from_list(p)
    assert (res["filled"], res["have"], res["not_found"]) == (2, 1, ["9900599"]) and shown
    it = d.t_name.item(0, 3)
    assert it.text() == "එච්. වන්" and it.background().color() == QColor(theme.BANNER_INFO_BG)   # light blue: check
    assert d.unsaved()
    d.t_name.item(1, 3).setText("අයි. ටූ (corrected)")                        # the officer corrects one
    assert d.t_name.item(1, 3).background().color().alpha() == 0
    d._save()
    assert db.get_employee(a)["name_si"] == "එච්. වන්"
    assert db.get_employee(b)["name_si"] == "අයි. ටූ (corrected)"
    assert db.get_employee(c)["name_si"] == "ජේ. ත්‍රී"                    # never replaced from a list
