"""Sinhala text written by the program, and the values suggested so that officers type less."""
from wspstaff import letters, sinhala


def test_names_follow_the_office_spelling_of_initials():
    assert sinhala.name_si("W.V.L. Fernando") == "ඩබ්.වී.එල්. ප්‍රනාන්දු"
    assert sinhala.name_si("H.K.P.K. JINADASA") == "එච්.කේ.පී.කේ. ජිනදාස"
    assert sinhala.name_si("") in (None, "")


def test_designations_regions_offices_and_projects():
    assert sinhala.designation_si("Engineering Assistant (Civil)") == "ඉංජිනේරු සහකාර (සිවිල්)"
    assert sinhala.designation_si("Technical Officer Grade II") == "තාක්ෂණ නිලධාරී II ශ්‍රේණිය"
    assert sinhala.designation_si("Underwater Basket Weaver") is None          # unknown: left for the officer
    assert sinhala.region_si("Ampara") == "නියෝජ්‍ය සාමාන්‍යාධිකාරී (නැගෙනහිර)"
    assert sinhala.office_si("Ampara") == "කළමණාකරු (අම්පාර)"
    assert sinhala.project_si("Greater Kurunegala Water Supply and Sanitation Project") == \
        "මහා කුරුණෑගල ජල සම්පාදන හා සනීපාරක්ෂක ව්‍යාපෘතිය"
    assert sinhala.region_choices() and sinhala.office_choices()


def _staff(db):
    pid = db.save_project({"cost_centre": "9001", "name": "Ampara Water Supply Project", "closing_date": "2027-06-30"})
    eid = db.save_employee({"emp_no": "9900001", "name": "W.V.L. Fernando", "designation": "Engineer (Civil)",
                            "project_id": pid, "work_place": "Ampara", "status": "Active", "title": "Mr.",
                            "salary_scale": "MN 4-2025", "current_salary": 85000})
    return pid, eid


def test_letters_get_sinhala_and_typed_values_win(db):
    pid, eid = _staff(db)
    emp, proj = db.get_employee(eid), db.get_project(pid)
    ctx = letters.context(db, emp, proj)
    assert ctx["name_si"] == "ඩබ්.වී.එල්. ප්‍රනාන්දු"
    assert ctx["office_si"] == "කළමණාකරු (අම්පාර)"
    guessed = set(ctx[letters.GUESSED_KEY].split(","))
    assert {"name_si", "office_si", "region_si"} <= guessed            # shown in light blue for checking
    # a value typed in an earlier letter is remembered and preferred
    db.add_letter({"letter_no": "X/1", "letter_date": "2026-12-01", "letter_type": "Contract extension letter",
                   "employee_id": eid, "fields": {"name_si": "ඩබ්ලිව්.වී.එල්. ප්‍රනාන්දු"}})
    assert letters.remembered(db, emp)["name_si"] == "ඩබ්ලිව්.වී.එල්. ප්‍රනාන්දු"
    # a Sinhala name saved in the record is used as it is, and not marked as the program's
    db.save_employee({"id": eid, "name_si": "වී. ප්‍රනාන්දු"})
    ctx = letters.context(db, db.get_employee(eid), proj)
    assert ctx["name_si"] == "වී. ප්‍රනාන්දු" and "name_si" not in ctx[letters.GUESSED_KEY].split(",")


def test_leave_days_and_report_back_are_worked_out():
    v = {"leave_from": "10 Jan 2027", "leave_to": "22 Jan 2027"}        # 22 Jan 2027 is a Friday
    assert letters.derive("leave_days", v) == "13"
    assert letters.derive("report_back", v) == "25 Jan 2027"            # the next Monday
    assert letters.derive("leave_days", {"leave_from": "10 Jan 2027"}) == ""
    assert "leave_days" in letters.DERIVED_FROM and "country" in letters.CHOICES


def test_earlier_answers_and_staff_names_are_offered(db):
    pid, eid = _staff(db)
    other = db.save_employee({"name": "A.B. Perera", "designation": "Engineering Assistant", "project_id": pid,
                              "status": "Active", "title": "Mr."})
    for no, purpose in (("X/1", "Visiting my daughter"), ("X/2", "Visiting my daughter"), ("X/3", "Pilgrimage")):
        db.add_letter({"letter_no": no, "letter_date": "2026-12-01", "letter_type": "Foreign travel approval",
                       "employee_id": eid, "fields": {"purpose": purpose, "body": "a\nb"}})
    past = letters.past_values(db, ["purpose", "body"])
    assert past["purpose"] == ["Visiting my daughter", "Pilgrimage"]      # most used first
    assert "body" not in past                                             # several lines are not offered
    assert letters.staff_choices(db, db.get_employee(eid)) == ["Mr. A.B. Perera, Engineering Assistant"]
    assert other


def test_new_appointment_terms_and_salary_codes(db):
    pid, _eid = _staff(db)
    terms = db.usual_terms("engineer (civil)", pid)
    assert terms["salary_scale"] == "MN 4-2025" and terms["current_salary"] == 85000
    assert db.usual_terms("Driver") == {}
    scales = db.salary_scales()
    assert scales[0] == "MN 4-2025" and "PL 1-2025" in scales and scales.count("MN 4-2025") == 1
