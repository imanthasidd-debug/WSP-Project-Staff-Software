import os

import pytest

from conftest import sign_in
from wspstaff.db import AccessError


def _staff(db):
    pid = db.save_project({"cost_centre": "9001", "name": "Sample Valley WSP", "closing_date": "2027-06-30"})
    eid = db.save_employee({"emp_no": "9900001", "name": "A SAMPLE", "designation": "Engineer (Civil)",
                            "nic": "199012345678", "dob": "1990-05-04", "project_id": pid, "pmu_om": "PMU",
                            "contract_end": "2026-12-31"})
    return pid, eid


def test_extension_workflow_with_separation_of_duties(db):
    pid, eid = _staff(db)
    sign_in(db, "deo")
    xid = db.create_extension({"employee_id": eid, "start_date": "2027-01-01", "end_date": "2027-12-31"})
    db.act_extension(xid, "submit")
    with pytest.raises(AccessError):
        db.act_extension(xid, "recommend")            # level 2 cannot recommend
    sign_in(db, "pd")
    db.act_extension(xid, "recommend", "Work in progress")
    with pytest.raises(AccessError):
        db.act_extension(xid, "approve")              # level 3 cannot approve
    sign_in(db, "agm")
    x = db.act_extension(xid, "approve", extra={"approved_end": "2027-06-30"})
    assert x["status"] == "Approved" and x["approved_end"] == "2027-06-30"
    assert db.get_employee(eid)["contract_end"] == "2027-06-30"
    assert db.list_contracts(eid)[-1]["kind"] == "Extension"
    sign_in(db, "deo")
    x = db.act_extension(xid, "letter", extra={"letter_no": "WSP/HRO/EXT/2026/0001", "letter_date": "2026-12-05"})
    assert x["status"] == "Letter issued"
    actions = [a["action"] for a in db.ext_actions(xid)]
    assert actions[0] == "Prepared" and actions[-1] == "Letter issued"
    # notifications reached the right people
    pd_notes = db.notifications_for("pd", 3, set())
    assert any("Recommendation needed" in n["title"] for n in pd_notes)
    deo_notes = db.notifications_for("deo", 2, set())
    assert any("approved" in n["title"].lower() for n in deo_notes)
    assert not any("Recommendation needed" in n["title"] for n in deo_notes)


def test_recommender_cannot_approve(db):
    pid, eid = _staff(db)
    db.save_user({"username": "dgm", "full_name": "DGM", "level": 4}, "Pass#2026x")
    sign_in(db, "deo")
    xid = db.create_extension({"employee_id": eid, "start_date": "2027-01-01", "end_date": "2027-06-30"})
    db.act_extension(xid, "submit")
    sign_in(db, "dgm")
    db.act_extension(xid, "recommend")
    with pytest.raises(AccessError):
        db.act_extension(xid, "approve")


def test_one_open_request_per_employee(db):
    pid, eid = _staff(db)
    db.create_extension({"employee_id": eid, "start_date": "2027-01-01", "end_date": "2027-06-30"})
    with pytest.raises(ValueError):
        db.create_extension({"employee_id": eid, "start_date": "2027-01-01", "end_date": "2027-06-30"})


def test_viewer_cannot_edit(db):
    pid, eid = _staff(db)
    sign_in(db, "view")
    with pytest.raises(AccessError):
        db.save_employee({"id": eid, "name": "changed"})


def test_cabinet_sets_project_closing(db):
    pid, eid = _staff(db)
    db.save_cabinet({"project_id": pid, "ref_no": "24/1/2", "decision_date": "2024-01-10", "approved_until": "2028-03-31"})
    p = db.get_project(pid)
    assert p["closing_date"] == "2028-03-31" and "Cabinet" in p["closing_source"]


def test_letters_register_and_formats(db, tmp_path):
    from wspstaff import letters
    pid, eid = _staff(db)
    no = letters.next_letter_no(db, "Service letter")
    assert no.endswith("/SL/" + no.split("/")[-2] + "/0001")
    emp = db.get_employee(eid)
    path = letters.fill(letters.builtin_template("Service letter", str(tmp_path)), str(tmp_path / "out.docx"),
                        {**letters.context(db, emp, db.get_project(pid)), "letter_no": no, "purpose": "a bank loan"})
    lid = db.add_letter({"letter_no": no, "letter_date": "2026-12-03", "letter_type": "Service letter",
                         "employee_id": eid, "subject": "Service letter"}, path)
    assert db.list_letters(eid)[0]["id"] == lid
    assert letters.next_letter_no(db, "Service letter").endswith("0002")
    docs = db.list_documents("employee", eid)
    assert len(docs) == 1 and os.path.exists(docs[0]["path"])
    with pytest.raises(ValueError):
        db.save_template({"letter_type": "Service letter", "name": "x"}, str(tmp_path / "x.doc"))
    sign_in(db, "pd")
    with pytest.raises(AccessError):                  # level 3 cannot change letter formats
        db.save_template({"letter_type": "Service letter", "name": "x"}, path)
