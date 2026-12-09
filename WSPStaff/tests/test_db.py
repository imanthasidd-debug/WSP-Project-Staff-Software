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
    no = letters.next_letter_no(db, "Service certificate")
    assert no.endswith("/SC/" + no.split("/")[-2] + "/0001")
    emp = db.get_employee(eid)
    path = letters.fill(letters.builtin_template("Service certificate", str(tmp_path)), str(tmp_path / "out.docx"),
                        {**letters.context(db, emp, db.get_project(pid)), "letter_no": no, "purpose": "a bank loan"})
    lid = db.add_letter({"letter_no": no, "letter_date": "2026-12-03", "letter_type": "Service certificate",
                         "employee_id": eid, "subject": "Service certificate"}, path)
    assert db.list_letters(eid)[0]["id"] == lid
    assert letters.next_letter_no(db, "Service certificate").endswith("0002")
    docs = db.list_documents("employee", eid)
    assert len(docs) == 1 and os.path.exists(docs[0]["path"])
    with pytest.raises(ValueError):
        db.save_template({"letter_type": "Service certificate", "name": "x"}, str(tmp_path / "x.doc"))
    sign_in(db, "pd")
    with pytest.raises(AccessError):                  # level 3 cannot change letter formats
        db.save_template({"letter_type": "Service certificate", "name": "x"}, path)


def test_letter_context_for_the_office_formats(db):
    from wspstaff import letters
    pid, eid = _staff(db)
    db.save_employee({"id": eid, "designation_si": "ඉංජිනේරු (සිවිල්)", "name_si": "ඒ. සාම්පල්", "title": "Mr."})
    other = db.save_employee({"emp_no": "9900002", "name": "B SAMPLE", "designation": "Engineer (Civil)", "project_id": pid})
    db.add_contract({"employee_id": eid, "kind": "Initial appointment", "start_date": "2024-01-01",
                     "end_date": "2026-12-31", "letter_no": "WSP/APP/7", "letter_date": "2023-12-15"})
    emp = db.get_employee(eid)
    v = letters.context(db, emp, db.get_project(pid), letter_type="Contract extension letter")
    # the extension is not recorded yet: it starts the day after the present contract
    assert (v["current_end"], v["from_date"], v["to_date"]) == ("31 Dec 2026", "01 Jan 2027", "")
    assert (v["appointment_letter_no"], v["appointment_letter_date"]) == ("WSP/APP/7", "15 Dec 2023")
    assert v["name_si"] == "ඒ. සාම්පල්" and v["title_si"] == "මයා"
    assert letters.derive("current_end", {"from_date": "2027-04-01"}) == "31 Mar 2027"
    # Sinhala designation suggested from other staff with the same designation
    assert letters.context(db, db.get_employee(other), db.get_project(pid))["designation_si"] == "ඉංජිනේරු (සිවිල්)"
    # end of service: the status date, and the last working day before it
    db.save_employee({"id": eid, "status": "Resigned", "status_date": "2026-08-10"})       # a Monday
    v = letters.context(db, db.get_employee(eid), db.get_project(pid), letter_type="End of service letter")
    assert (v["service_end"], v["last_day"]) == ("10 Aug 2026", "07 Aug 2026")
    assert v["leaving_reason"] == "Resignation" and v["reason_si"] == letters.CHOICES["reason_si"][1]
    assert v["projects_served"].startswith("Sample Valley WSP.\nFrom ") and v["projects_served"].endswith("10.08.2026")


def test_older_database_is_migrated(tmp_path):
    from wspstaff.db import SCHEMA_VERSION, Database
    path = str(tmp_path / "old.db")
    db = Database(path)
    db.conn.execute("INSERT INTO letters (letter_no, letter_type) VALUES ('A/1', 'Service letter')")
    for table, col in (("employees", "name_si"), ("employees", "designation_si"), ("projects", "name_si"),
                       ("projects", "short_name_si")):
        db.conn.execute(f"ALTER TABLE {table} DROP COLUMN {col}")
    db.set_meta("schema_version", 1)
    db.close()
    db = Database(path)
    assert "name_si" in {r[1] for r in db.conn.execute("PRAGMA table_info(employees)")}
    assert db.conn.execute("SELECT letter_type FROM letters").fetchone()[0] == "Service certificate"
    assert int(db.get_meta("schema_version")) == SCHEMA_VERSION
    db.close()


def test_letter_values_from_records_and_earlier_letters(db, tmp_path):
    from wspstaff import letters
    pid, eid = _staff(db)
    db.save_project({"id": pid, "cost_centre": "9001", "name": "Sample Valley WSP", "director": "Eng. P. Director"})
    db.save_employee({"id": eid, "work_place": "Ampara", "mobile": "0770000000", "email": "a@b.lk"})
    other = db.save_employee({"emp_no": "9900002", "name": "B SAMPLE", "designation": "Driver", "project_id": pid,
                              "work_place": "ampara "})
    away = db.save_employee({"emp_no": "9900003", "name": "C SAMPLE", "designation": "Driver", "project_id": pid,
                             "work_place": "Kandy"})
    db.add_contract({"employee_id": eid, "kind": "Initial appointment", "start_date": "2024-01-02",
                     "end_date": "2026-12-31"})
    emp = db.get_employee(eid)
    v = letters.context(db, emp, db.get_project(pid), letter_type="Appointment letter")
    assert (v["from_date"], v["to_date"], v["mobile"], v["email"], v["project_director"]) == \
        ("02 Jan 2024", "31 Dec 2026", "0770000000", "a@b.lk", "Eng. P. Director")
    assert v["period_si"] == "වසර තුනක" and v["salutation_si"] == "මහත්මයාණෙනි"
    # the office and region typed in a letter for another staff member at the same project and work place
    db.add_letter({"letter_no": "A/1", "letter_type": "Contract extension letter", "employee_id": other,
                   "fields": {"office_si": "අම්පාර", "region_si": "නැගෙනහිර", "subject": "not shared"}})
    db.add_letter({"letter_no": "A/2", "letter_type": "Contract extension letter", "employee_id": away,
                   "fields": {"office_si": "මහනුවර", "region_si": "මධ්‍යම"}})
    mem = letters.remembered(db, emp)
    assert mem.get("office_si") == "අම්පාර" and "subject" not in mem
    assert mem.get("region_si") in ("නැගෙනහිර", "මධ්‍යම")             # the region needs the project only
    # the staff member's own earlier letter comes first
    db.add_letter({"letter_no": "A/3", "letter_type": "Contract extension letter", "employee_id": eid,
                   "fields": {"office_si": "අම්පාර කාර්යාලය"}})
    assert letters.remembered(db, emp)["office_si"] == "අම්පාර කාර්යාලය"
    # the project office address typed in another staff member's appointment letter (same project)
    db.add_letter({"letter_no": "A/4", "letter_type": "Appointment letter", "employee_id": away,
                   "fields": {"project_address_si": "පහළ වීදිය,\nමහනුවර."}})
    assert letters.remembered(db, emp)["project_address_si"] == "පහළ වීදිය,\nමහනුවර."
