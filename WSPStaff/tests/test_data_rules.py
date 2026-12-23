"""Rules that keep the data right: one change is saved whole or not at all, present contracts are not shortened by
history, no one approves their own request, and the like (fictitious staff only)."""
import os
import sqlite3
from datetime import date

import pytest
from conftest import sign_in

from wspstaff import letters, logic, notifications
from wspstaff.db import AccessError, ConflictError, Database

PERIOD = {"start_date": "2027-04-01", "end_date": "2028-03-31"}


def staff(db, no="1", **kw):
    return db.save_employee({"name": f"STAFF {no}", "emp_no": no, "contract_end": "2027-03-31", **kw})


def test_a_failed_change_is_undone_and_leaves_nothing_open(db, monkeypatch):
    eid = staff(db)
    other = Database(db.path)
    real = db.audit

    def fail(*_a, **_k):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(db, "audit", fail)
    for change in (lambda: db.save_employee({"id": eid, "name": "CHANGED"}),
                   lambda: db.save_project({"name": "P"}),
                   lambda: db.add_contract({"employee_id": eid, "start_date": "2027-04-01", "end_date": "2028-03-31"}),
                   lambda: db.create_extension({"employee_id": eid, **PERIOD}),
                   lambda: db.save_cadre({"designation": "Engineer", "approved": 1}),
                   lambda: db.delete_employee(eid)):
        with pytest.raises(sqlite3.OperationalError):
            change()
        assert not db.conn.in_transaction
    monkeypatch.setattr(db, "audit", real)
    other.save_employee({"name": "FROM ANOTHER PC", "emp_no": "2"})        # not locked out
    assert db.save_draft("staff", eid, {"a": 1})
    e = db.get_employee(eid)
    assert (e["name"], e["contract_end"], e["deleted"]) == ("STAFF 1", "2027-03-31", 0)
    assert not db.list_projects() and not db.list_contracts(eid) and not db.list_extensions() and not db.list_cadre()
    other.close()


def test_a_failed_alert_check_can_be_repeated(db, monkeypatch):
    eid = staff(db, contract_end=date.today().isoformat())
    rows = [logic.enrich(db.get_employee(eid), date.today(), db.rules(), {})]
    real = db.notify
    monkeypatch.setattr(db, "notify", lambda *_a, **_k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        notifications.check_conditions(db, rows, {}, [], db.rules())
    assert not db.conn.in_transaction
    monkeypatch.setattr(db, "notify", real)
    assert notifications.check_conditions(db, rows, {}, [], db.rules()) == 1      # not lost by the failed check


def test_old_contracts_do_not_shorten_the_present_one(db):
    eid = staff(db)
    old = db.add_contract({"employee_id": eid, "kind": "Initial appointment", "start_date": "2024-01-01",
                           "end_date": "2024-12-31"})
    assert db.get_employee(eid)["contract_end"] == "2027-03-31"
    now = db.add_contract({"employee_id": eid, "kind": "Extension", **PERIOD})
    assert db.get_employee(eid)["contract_end"] == "2028-03-31"
    # correcting the record the present end came from moves it, also to an earlier day
    db.add_contract({"id": now, "employee_id": eid, "kind": "Extension", "start_date": "2027-04-01",
                     "end_date": "2027-12-31"})
    assert db.get_employee(eid)["contract_end"] == "2027-12-31"
    db.add_contract({"id": old, "employee_id": eid, "kind": "Initial appointment", "start_date": "2024-01-01",
                     "end_date": "2024-06-30"})
    assert db.get_employee(eid)["contract_end"] == "2027-12-31"


def test_employee_number_stays_unique(db):
    staff(db, "1")
    two = staff(db, "2")
    with pytest.raises(ValueError, match="already exists"):
        db.save_employee({"id": two, "emp_no": "1"})
    db.save_employee({"id": two, "emp_no": "2", "name": "NEW NAME"})
    assert db.get_employee(two)["name"] == "NEW NAME"


def test_the_officer_who_prepared_a_request_cannot_approve_it(db):
    eid = staff(db)
    sign_in(db, "agm")
    x = db.create_extension({"employee_id": eid, **PERIOD})
    sign_in(db, "deo")
    db.act_extension(x, "submit")                      # someone else sends it
    sign_in(db, "pd")
    db.act_extension(x, "recommend")
    sign_in(db, "agm")
    with pytest.raises(AccessError):
        db.act_extension(x, "approve")
    sign_in(db, "admin", "Admin#2026x")
    assert db.act_extension(x, "approve")["status"] == "Approved"


def test_a_directors_own_request_sent_by_another_officer_can_be_recommended(db):
    eid = staff(db)
    sign_in(db, "pd")
    x = db.create_extension({"employee_id": eid, **PERIOD})
    sign_in(db, "deo")
    db.act_extension(x, "submit")
    sign_in(db, "pd")
    assert db.act_extension(x, "recommend")["status"] == "Recommended"


def test_one_return_button_without_the_recommendation_step():
    rules = dict(logic.DEFAULT_RULES, require_recommendation=0)
    x = {"status": "Submitted", "created_by": "deo", "submitted_by": "deo"}
    assert logic.allowed_actions(x, 4, "agm", rules) == ["approve", "reject", "return_app", "cancel"]
    assert "recommend" in logic.allowed_actions(x, 3, "pd", rules)


def test_staff_who_left_are_not_extended(db):
    eid, gone = staff(db, "1"), staff(db, "2")
    sign_in(db, "deo")
    x, y = (db.create_extension({"employee_id": e, **PERIOD}) for e in (eid, gone))
    db.act_extension(x, "submit")
    sign_in(db, "pd")
    db.act_extension(x, "recommend")
    db.save_employee({"id": eid, "status": "Resigned", "status_date": "2026-12-01"})
    sign_in(db, "agm")
    with pytest.raises(ValueError, match="Resigned"):
        db.act_extension(x, "approve")
    assert db.get_employee(eid)["contract_end"] == "2027-03-31"
    assert db.close_open_extension(eid, "Resigned") == [db.get_extension(x)["ref_no"]]
    assert db.get_extension(x)["status"] == "Cancelled" and db.ext_actions(x)[-1]["remarks"] == "Resigned"
    sign_in(db, "admin", "Admin#2026x")
    db.delete_employee(gone)
    assert db.get_extension(y)["status"] == "Cancelled"


def test_users(db):
    with pytest.raises(ValueError, match="already used"):
        db.save_user({"username": "DEO", "full_name": "x", "level": 2}, "Pass#2026x")
    db.save_user({"username": "admin2", "full_name": "x", "level": 5}, "Pass#2026x")
    a2 = next(u for u in db.list_users() if u["username"] == "admin2")
    db.save_user({**a2, "scope": [], "active": 0})
    db.save_user({**a2, "scope": [], "active": 0, "full_name": "y"})              # a disabled one can be corrected
    a1 = next(u for u in db.list_users() if u["username"] == "admin")
    with pytest.raises(ValueError, match="At least one"):
        db.save_user({**a1, "scope": [], "active": 0})


def test_project_closing_date_when_a_decision_is_moved_or_deleted(db):
    p1, p2 = db.save_project({"name": "P1"}), db.save_project({"name": "P2"})
    c1 = db.save_cabinet({"project_id": p1, "ref_no": "C1", "approved_until": "2028-12-31"})
    c2 = db.save_cabinet({"project_id": p2, "ref_no": "C2", "approved_until": "2030-12-31"})
    db.save_cabinet({"id": c1, "project_id": p2, "ref_no": "C1", "approved_until": "2028-12-31"})
    assert "Please check" in db.get_project(p1)["closing_source"]
    assert db.get_project(p2)["closing_date"] == "2030-12-31"
    db.delete_cabinet(c2)
    assert (db.get_project(p2)["closing_date"], db.get_project(p2)["closing_source"]) == ("2028-12-31",
                                                                                          "Cabinet decision C1")
    db.save_project({"id": p2, "closing_date": "2029-06-30", "closing_source": "Typed"})
    db.delete_cabinet(c1)
    assert db.get_project(p2)["closing_source"] == "Typed"                        # not from a decision: left alone


def test_an_older_backup_is_brought_up_to_date(db, tmp_path):
    staff(db)
    old = str(tmp_path / "older.db")
    db.backup_to(old)
    con = sqlite3.connect(old)
    con.executescript("DROP TABLE drafts; ALTER TABLE extensions DROP COLUMN request_from; "
                      "ALTER TABLE employees DROP COLUMN name_si;")
    con.close()
    db.restore_from(old)
    assert db.save_draft("staff", 1, {"a": 1}) and db.get_employee(1)["name_si"] is None
    db.create_extension({"employee_id": 1, "request_from": "PD", **PERIOD})


def test_the_database_in_use_is_not_a_backup(db):
    staff(db)
    for f in (db.backup_to, db.restore_from):
        with pytest.raises(ValueError, match="in use"):          # it used to hang for ever
            f(db.path)
    assert db.counts()["employees"] == 1


def test_old_and_new_nic_are_the_same_person(db):
    eid = staff(db, nic="851234567V")
    assert db.find_employee(nic="198512304567")["id"] == eid
    rows = [{"nic": "851234567V"}, {"nic": "198512304567"}, {"nic": "851234568V"}]
    dup, _no = logic.duplicates(rows)
    assert dup == {"198512304567"}
    day = date(2026, 12, 23)
    assert any("same NIC" in i for i in logic.data_issues(rows[0], day, dup))
    assert not any("same NIC" in i for i in logic.data_issues(rows[2], day, dup))


def test_impossible_nic_dates():
    assert "year" in logic.nic_info("000112345678")["error"]
    n = logic.nic_info("850604567V")                              # day 60 = 29 February; 1985 had none
    assert not n["valid"] and n["dob"] is None and "29 February" in n["error"]
    assert logic.nic_info("840604567V")["dob"] == date(1984, 2, 29)


def test_service_of_staff_who_left_stops_when_they_left(db):
    eid = staff(db, duty_report_date="2015-01-01", status="Resigned", status_date="2020-01-01")
    e = logic.enrich(db.get_employee(eid), date(2026, 12, 23), db.rules(), {})
    assert e["_service_txt"] == "5 years" and e["_service"] == 5.0
    assert letters.context(db, db.get_employee(eid))["service_period"] == "5 years"
    assert logic.enrich({**e, "status_date": None}, date(2026, 12, 23), db.rules(), {})["_service_txt"] == ""


def test_a_letter_period_is_never_rounded():
    assert letters.period_si("2026-06-01", "2027-06-01") == "වසරක"             # a day over is not another period
    assert letters.period_si("2026-01-01", "2026-02-14") == ""
    assert letters.period_si("2026-03-15", "2026-12-31") == ""
    assert letters.period_si("2026-01-31", "2026-04-29") == "මාස තුනක"


def test_a_letter_is_recorded_with_its_file_or_not_at_all(db, tmp_path, monkeypatch):
    eid = staff(db)
    f = tmp_path / "letter.docx"
    f.write_bytes(b"x" * 10)
    data = {"letter_no": "X/2026/0001", "letter_type": "Release letter", "employee_id": eid}
    db.add_letter(data, str(f), new_no=True)
    with pytest.raises(ConflictError, match="moment ago"):       # the number was taken on another PC meanwhile
        db.add_letter({**data, "letter_no": "x/2026/0001 "}, str(f), new_no=True)
    db.add_letter(data, str(f))                                  # the officer chose to use it again
    folder = os.path.join(db.documents_dir, "employee", str(eid))
    assert sorted(os.listdir(folder)) == ["letter (2).docx", "letter.docx"]
    assert len(db.list_letters(eid)) == len(db.list_documents("employee", eid)) == 2


def test_files_of_the_same_name_removed_together_are_both_kept(db, tmp_path):
    f = tmp_path / "scan.pdf"
    a, b = db.save_circular({"number": "1"}), db.save_circular({"number": "2"})
    for c, text in ((a, b"one"), (b, b"two")):
        f.write_bytes(text)
        db.add_document("circular", c, str(f))
    db.delete_circular(a)
    db.delete_circular(b)
    gone = os.path.join(db.documents_dir, "_removed")
    assert {open(os.path.join(gone, n), "rb").read() for n in os.listdir(gone)} == {b"one", b"two"}


def test_deleting_a_project_removes_the_documents_of_its_decisions(db, tmp_path):
    f = tmp_path / "decision.pdf"
    f.write_bytes(b"x")
    pid = db.save_project({"name": "P1"})
    cid = db.save_cabinet({"project_id": pid, "ref_no": "C1"})
    db.add_document("cabinet", cid, str(f))
    db.delete_project(pid)
    assert not db.list_documents("cabinet", cid) and not db.list_cabinet()
    assert len(os.listdir(os.path.join(db.documents_dir, "_removed"))) == 1
