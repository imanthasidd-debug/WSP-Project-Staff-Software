"""The office windows in daily use: extension requests, letters, staff, project and approval records, My work.
Fictitious staff only."""
import json
from datetime import date, timedelta

import pytest

from conftest import sign_in


def _iso(days):
    return (date.today() + timedelta(days=days)).isoformat()


@pytest.fixture
def ask_box(monkeypatch):
    """Answers the message boxes in turn (the last answer is repeated); `asked` holds the titles shown."""
    from wspstaff import dialogs

    class Box:
        asked, texts, answers = [], [], [None]

        def __call__(self, *answers):
            self.answers = list(answers)
            self.asked.clear()
            return self
    box = Box()
    box.asked, box.texts = [], []

    def run(d):
        box.asked.append(d.windowTitle())
        d.result_key = box.answers.pop(0) if len(box.answers) > 1 else box.answers[0]
        return int(d.result_key not in (None, "cancel"))
    monkeypatch.setattr(dialogs.MessageDialog, "exec", run)
    return box


@pytest.fixture
def staff(db, eid):
    """The sample staff member with a contract that ends in 40 days."""
    db.save_employee({"id": eid, "dob": "1990-05-05", "appointment_date": _iso(-325), "salary": 50000})
    db.add_contract({"employee_id": eid, "kind": "Initial appointment", "start_date": _iso(-325), "end_date": _iso(40)})
    return eid


def _ext(win, xid=None, eid=None):
    from wspstaff.extension_dialog import ExtensionDialog
    return ExtensionDialog(win, xid, eid)


def _shown_draft(d, app):
    app.processEvents()                     # the offer is made once the window is on the screen
    return d


# ---------------------------------------------------------------------- extension requests
def test_request_typed_and_not_saved_is_offered_again(app, win, db, staff, ask_box):
    d = _ext(win, eid=staff)
    d.f_just.setPlainText("Continuous monitoring of the sample scheme")
    d.f_salary.setText("61,000.00")
    d.drafts.save_now()                     # what the timer does shortly after typing stops
    d.drafts.stop()                         # the program or the PC stops here
    rows = db.list_drafts("extension")
    assert [r["key"] for r in rows] == [f"new:{staff}"]
    win.reload()
    listed = win.pages["dashboard"]._drafts()
    assert [(r["kind"], r["_eid"], r["_xid"]) for r in listed] == [("extension", staff, None)]
    ask_box("restore")
    d2 = _shown_draft(_ext(win, eid=staff), app)
    assert ask_box.asked == ["Unfinished request found"]
    assert d2.f_just.toPlainText().startswith("Continuous") and d2.f_salary.text() == "61,000.00"
    assert d2._save()
    assert db.list_drafts("extension") == []         # saved: no draft left behind
    x = db.open_extension_for(staff)
    assert x["salary"] == 61000 and x["justification"].startswith("Continuous")
    d2.reject()


def test_a_salary_that_is_not_an_amount_is_not_lost_silently(app, win, db, staff, ask_box):
    d = _ext(win, eid=staff)
    d.f_salary.setText("sixty thousand")
    ask_box("ok")
    assert not d._save()
    assert ask_box.asked == ["Monthly salary"] and db.open_extension_for(staff) is None
    d.drafts.stop()


def test_a_change_on_another_pc_is_shown_before_a_decision(app, win, db, staff, ask_box):
    xid = db.create_extension({"employee_id": staff, "start_date": _iso(41), "end_date": _iso(400)})
    d = _ext(win, xid)
    db.conn.execute("UPDATE extensions SET end_date=?, updated_at='2020-01-01T00:00:00' WHERE id=?", (_iso(300), xid))
    db.conn.commit()
    from wspstaff import extension_dialog
    extension_dialog.TextPromptDialog, keep = _Prompt, extension_dialog.TextPromptDialog
    try:
        ask_box("yes")
        d._act("submit")
    finally:
        extension_dialog.TextPromptDialog = keep
    assert "Not done" in ask_box.asked and db.get_extension(xid)["status"] == "Draft"
    assert d.f_end.value() == _iso(300)              # the other officer's change is on the screen now
    d.drafts.stop()


class _Prompt:
    """The remarks box, accepted with no remarks."""
    def __init__(self, *a, **k):
        pass

    def exec(self):
        return 1

    def value(self):
        return ""


def test_notes_are_saved_with_the_submission_or_not_at_all(db, staff):
    xid = db.create_extension({"employee_id": staff, "start_date": _iso(41), "end_date": _iso(400)})
    x = db.act_extension(xid, "submit", extra={"warnings": "Past the project closing date"})
    assert x["warnings"] == "Past the project closing date" and x["status"] == "Submitted"


def test_batch_requests_have_the_usual_circulars(app, win, db, staff, ask_box):
    cid = db.save_circular({"number": "S 1/2026", "subject": "Sample", "category": "Contract extension",
                            "status": "In force", "project_ids": []})
    db.save_circular({"number": "S 0/2020", "subject": "Old", "category": "Contract extension", "status": "Superseded",
                      "project_ids": []})
    win.reload()
    from wspstaff.extension_dialog import usual_circulars
    assert usual_circulars(win, win.emp_by_id[staff]["project_id"]) == str(cid)


def test_a_link_to_a_status_does_not_empty_the_queue(app, win, db, staff):
    db.create_extension({"employee_id": staff, "start_date": _iso(41), "end_date": _iso(400)})
    win.reload()
    win.go("extensions")
    p = win.pages["extensions"]
    p.show_view(("status", "Submitted"))
    assert p.f_status.currentData() == "Submitted" and p.table.visible_rows() == []
    p.view_btns["all"].setChecked(True)
    p._view_clicked(0)
    assert p.f_status.currentData() is None and len(p.table.visible_rows()) == 1


# ---------------------------------------------------------------------- My work and the staff list
def test_contract_ending_after_an_earlier_approval_is_listed(app, win, db, staff):
    xid = db.create_extension({"employee_id": staff, "start_date": _iso(41), "end_date": _iso(60)})
    for a in ("submit", "recommend", "approve"):
        db.conn.execute("UPDATE extensions SET created_by='x', submitted_by='y', recommended_by='z' WHERE id=?", (xid,))
        db.conn.commit()
        db.act_extension(xid, a)
    assert db.get_extension(xid)["status"] == "Approved"
    win.reload()
    win.go("dashboard")
    win.pages["dashboard"].refresh()
    assert staff in [r["id"] for r in win.pages["dashboard"].s_ending.table.model.rows]


def test_finding_staff_clears_filters_left_from_before(app, win, db, staff):
    win.reload()
    win.go("staff")
    p = win.pages["staff"]
    p.set_drill("Nobody", lambda e: False)
    assert p.table.visible_rows() == []
    p.find("sample")
    assert [e["id"] for e in p.table.visible_rows()] == [staff] and p.drill.isHidden()
    db.save_employee({"id": staff, "status": "Resigned", "status_date": _iso(-1)})
    win.reload()
    p.refresh()
    p.find("sample")                                  # also somebody who has left
    assert [e["id"] for e in p.table.visible_rows()] == [staff]


def test_side_bar_counts_what_its_lists_show(app, win, db, staff):
    other = db.save_project({"cost_centre": "9002", "name": "Second Sample WSP"})
    db.save_employee({"emp_no": "9900042", "name": "H SAMPLE", "designation": "Driver", "project_id": other})
    win.reload()
    texts = []
    for i in range(win.f_proj.count()):
        if win.f_proj.itemData(i) in (None, other):
            win.f_proj.setCurrentIndex(i)
            app.processEvents()
            texts.append(len(win.employees))
    assert sorted(texts) == [1, 2]


# ---------------------------------------------------------------------- staff
def test_leaving_needs_a_date_and_offers_to_cancel_the_request(app, win, db, staff, ask_box):
    from wspstaff.dialogs import set_combo
    from wspstaff.employee_dialog import EmployeeDialog
    xid = db.create_extension({"employee_id": staff, "start_date": _iso(41), "end_date": _iso(400)})
    win.reload()
    d = EmployeeDialog(win, staff)
    set_combo(d.f["status"], "Resigned")
    ask_box("ok")
    assert not d._save() and ask_box.asked == ["Fill in the amber boxes"]
    d.f["status_date"].set_value(_iso(-2))
    ask_box("yes")
    assert d._save()
    assert "Extension request still open" in ask_box.asked
    assert db.get_extension(xid)["status"] == "Cancelled"
    d.drafts.stop()


def test_record_without_a_leaving_date_can_still_be_corrected(app, win, db, staff, ask_box):
    from wspstaff.employee_dialog import EmployeeDialog
    db.save_employee({"id": staff, "status": "Resigned"})       # as it came from an old list
    win.reload()
    d = EmployeeDialog(win, staff)
    d.f["mobile"].setText("0770000000")
    ask_box("yes")
    assert d._save() and db.get_employee(staff)["mobile"] == "0770000000"
    d.drafts.stop()


def test_new_appointment_is_saved_whole_or_not_at_all(app, win, db, eid, monkeypatch, ask_box):
    from wspstaff.employee_dialog import EmployeeDialog
    n = len(db.list_employees())
    d = EmployeeDialog(win, None)
    monkeypatch.setattr(d, "_validate", lambda _d: True)
    monkeypatch.setattr(db, "add_contract", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("network")))
    d.f["name"].setText("K SAMPLE")
    ask_box("ok")
    assert not d._save() and len(db.list_employees()) == n
    d.drafts.stop()


# ---------------------------------------------------------------------- letters
def test_picker_takes_the_only_person_that_fits(app):
    from wspstaff.letter_dialog import EmployeePicker
    p = EmployeePicker([{"id": 5, "name": "G SAMPLE", "designation": "Driver", "emp_no": "9900041"},
                        {"id": 6, "name": "H SAMPLE", "designation": "Driver", "emp_no": "9900042"}])
    p.setEditText("sample")
    p._pick_only_match()
    assert p.value() is None                          # two fit: the officer chooses
    p.setEditText("9900042")
    p._pick_only_match()
    assert p.value() == 6


def test_a_used_letter_number_offers_the_next_one(app, win, db, staff, ask_box, monkeypatch):
    from wspstaff import letter_dialog, letters
    t = "Service certificate"
    no = letters.next_letter_no(db, t)
    d = letter_dialog.LetterDialog(win, staff, t)
    db.add_letter({"letter_no": no, "letter_type": t, "employee_id": staff})     # issued on another PC meanwhile
    monkeypatch.setattr(letter_dialog, "open_file", lambda *a: None)
    monkeypatch.setattr(letter_dialog, "choice", lambda *a, **k: "next")
    ask_box("yes")
    d._issue()
    nos = sorted(r["letter_no"] for r in db.list_letters(staff))
    assert len(nos) == 2 and nos[0] == no and nos[1] != no and d.issued["letter_no"] == nos[1]


# ---------------------------------------------------------------------- projects and approvals
def test_project_save_keeps_a_change_made_on_another_pc(app, win, db, eid):
    from wspstaff.project_dialog import ProjectDialog
    pid = db.get_employee(eid)["project_id"]
    d = ProjectDialog(win, pid)
    db.save_project({"id": pid, "funding": "ADB"})
    d.f["short_name"].setText("Sample")
    assert d._save()
    p = db.get_project(pid)
    assert p["funding"] == "ADB" and p["short_name"] == "Sample"
    d.reject()


def test_typed_project_details_stay_when_a_decision_is_added(app, win, db, eid):
    from wspstaff.project_dialog import ProjectDialog
    pid = db.get_employee(eid)["project_id"]
    d = ProjectDialog(win, pid)
    d.f["short_name"].setText("Typed")
    db.save_cabinet({"project_id": pid, "ref_no": "26/1", "approved_until": "2030-12-31"})
    d._after()
    assert d.f["short_name"].text() == "Typed" and d.f["closing_date"].value() == "2030-12-31"
    assert d._save() and db.get_project(pid)["closing_date"] == "2030-12-31"
    d.reject()


def test_decision_window_asks_before_typed_text_is_lost(app, win, db, eid, ask_box):
    from wspstaff.db import ConflictError
    from wspstaff.project_dialog import CabinetDialog
    cid = db.save_cabinet({"ref_no": "26/1", "subject": "Sample"})
    row = db.get_cabinet(cid)
    d = CabinetDialog(win, row)
    d.show()
    app.processEvents()
    ask_box("cancel")
    d.subject.setText("Typed and not saved")
    d.reject()
    assert ask_box.asked == ["Unsaved changes"] and d.isVisible()
    ask_box("yes")
    d.reject()
    assert not d.isVisible() and db.get_cabinet(cid)["subject"] == "Sample"
    db.conn.execute("UPDATE cabinet SET updated_at='2020-01-01T00:00:00' WHERE id=?", (cid,))
    db.conn.commit()
    with pytest.raises(ConflictError):
        db.save_cabinet({"id": cid, "ref_no": "26/1", "updated_at": row["updated_at"]})
    db.delete_cabinet(cid)
    with pytest.raises(ConflictError):
        db.save_cabinet({"id": cid, "ref_no": "26/1"})


def test_circular_keeps_projects_the_officer_does_not_see(app):
    from wspstaff.dialogs import ProjectChecklist
    c = ProjectChecklist([{"id": 1, "name": "One"}], [1, 2, 9], other=[1, 2])
    assert sorted(c.selected()) == [1, 2]             # 2 is outside the officer's authority, 9 no longer exists


# ---------------------------------------------------------------------- Excel
def test_export_writes_odd_text_as_text(tmp_path):
    from openpyxl import load_workbook

    from wspstaff import exporter
    path = str(tmp_path / "list.xlsx")
    rows = [{"name": "=1+1", "n": "scan\x0btext"}, {"name": "-", "n": None}]
    exporter.export_table(path, "Sample", [("name", "Name", "text"), ("n", "Notes", "text")], rows)
    ws = load_workbook(path).active
    cells = {c.value: c.data_type for r in ws.iter_rows() for c in r if c.value}
    assert cells["=1+1"] in ("s", "inlineStr") and "scantext" in cells
    assert [f.name for f in tmp_path.iterdir()] == ["list.xlsx"]


# ---------------------------------------------------------------------- Data & Settings, opening the database
def test_update_folder_being_typed_is_not_wiped(app, win, db):
    win.go("settings")
    p = win.pages["settings"]
    p.upd_folder.setText(r"\\server\HR\Updates")
    p.refresh()
    assert p.upd_folder.text() == r"\\server\HR\Updates" and any("update" in x for x in p.unsaved())
    p._save_update_folder()
    assert db.get_meta("update_folder") == r"\\server\HR\Updates" and p.unsaved() == []


def test_unreachable_shared_database_is_never_replaced_silently(app, tmp_path, monkeypatch):
    from wspstaff import app as app_mod
    own = str(tmp_path / "own" / "WSP Staff.db")
    monkeypatch.setattr(app_mod, "default_db_path", lambda: own)
    seen = []

    def answer(_p, _t, _x, options, kind=None):
        seen.append([k for k, _l, _r in options])
        return {1: "retry", 2: None}[len(seen)]
    monkeypatch.setattr(app_mod, "choice", answer)
    assert app_mod.Controller.open_db(str(tmp_path / "gone" / "x" / "WSP Staff.db")) is None
    assert seen == [["cancel", "own", "retry"]] * 2 and not (tmp_path / "own").exists()


def test_deciding_queue_leaves_out_own_requests(app, db, staff):
    from wspstaff.app import MainWindow
    u = sign_in(db, "agm")
    xid = db.create_extension({"employee_id": staff, "start_date": _iso(41), "end_date": _iso(400)})
    db.act_extension(xid, "submit")
    db.conn.execute("UPDATE extensions SET status='Recommended', recommended_by='pd' WHERE id=?", (xid,))
    db.conn.commit()
    w = MainWindow(type("C", (), {"rebuild": None, "sign_out": None, "switch_database": None})(), db, u)
    w.reload()
    try:
        assert w.my_queue() == []                     # the AGM prepared it: another officer decides
    finally:
        w.rebuilding = True
        w.close()
    assert json.loads(db.get_meta("work_not_needed") or "[]") == []


# ---------------------------------------------------------------------- everyday comfort
def test_letters_of_the_list_one_after_another(app, win, db, staff, ask_box, monkeypatch):
    for n in ("H", "K"):
        db.save_employee({"emp_no": f"99000{ord(n)}", "name": f"{n} SAMPLE", "designation": "Driver",
                          "project_id": db.get_employee(staff)["project_id"], "status": "Resigned",
                          "status_date": _iso(-5)})
    win.reload()
    page = win.pages["dashboard"]
    page.refresh()
    opened = []

    def issue(eid, letter, _ext=None):
        opened.append(eid)
        db.add_letter({"letter_no": f"N{len(opened)}", "letter_type": letter, "employee_id": eid})
        win.reload()
        return {"letter_no": f"N{len(opened)}"}
    monkeypatch.setattr(win, "open_letter", issue)
    page.s_letters.table.table.selectRow(0)
    ask_box("yes", "yes", "yes", "cancel")
    page._letter()
    assert len(opened) == 4 and len(set(opened)) == 2           # end of service, then release letters
    assert ask_box.asked == ["Next letter"] * 3 or ask_box.asked == ["Next letter"] * 4


def test_present_salary_behind_the_extended_contract_is_pointed_out(app, win, db, staff, monkeypatch):
    db.save_employee({"id": staff, "current_salary": 50000})
    db.add_contract({"employee_id": staff, "kind": "Extension", "start_date": _iso(-3), "end_date": _iso(300),
                     "salary": 60000})
    db.add_contract({"employee_id": staff, "kind": "Extension", "start_date": _iso(301), "end_date": _iso(600),
                     "salary": 70000})                       # not in force yet
    win.reload()
    assert any("60,000.00" in i for i in win.emp_by_id[staff]["_issues"])
    monkeypatch.setattr(win, "level", 1)                     # a viewer is not told the amount
    win.reload()
    assert "Present salary is not updated" in win.emp_by_id[staff]["_issues"]
    monkeypatch.setattr(win, "level", 5)
    db.save_employee({"id": staff, "current_salary": 60000})
    win.reload()
    assert not any("salary" in i for i in win.emp_by_id[staff]["_issues"])


def test_ctrl_s_saves(app, win, eid):
    from wspstaff.employee_dialog import EmployeeDialog
    d = EmployeeDialog(win, eid)
    assert d.b_save.shortcut().toString() == "Ctrl+S"
    d.drafts.stop()
