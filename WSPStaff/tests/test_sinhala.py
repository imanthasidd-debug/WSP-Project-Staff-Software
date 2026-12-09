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
    assert sinhala.office_si("Ampara") == "කළමනාකරු (අම්පාර)"
    assert sinhala.project_si("Greater Kurunegala Water Supply and Sanitation Project") == \
        "මහා කුරුණෑගල ජල සම්පාදන හා සනීපාරක්ෂක ව්‍යාපෘතිය"
    assert sinhala.region_choices() and sinhala.office_choices()


def test_abbreviations_and_offices_are_written_in_sinhala_not_spelled_out():
    # no English word spelled out letter by letter (WSP was "ව්ස්ප්", Manager "මනගෙර්")
    assert sinhala.project_si("Kandy Hills WSP") == "මහනුවර කඳුකර ජල සම්පාදන ව්‍යාපෘතිය"
    assert sinhala.project_si("Regional Manager (Trincomalee)") == "ප්‍රාදේශීය කළමනාකරු (ත්‍රිකුණාමලය)"
    assert sinhala.project_si("RSC (North)") == "ප්‍රාදේශීය සහාය මධ්‍යස්ථානය (උතුර)"
    assert sinhala.project_si("RSC (North Central)").endswith("(උතුරු මැද)")
    assert sinhala.project_si("Additional General Manager - Uva Office") == "අතිරේක සාමාන්‍යාධිකාරී - ඌව කාර්යාලය"
    assert sinhala.project_si("Colombo Water & Waste Water Management - A D B") == \
        "කොළඹ ජල හා අපජල කළමනාකරණ - ඒ.ඩී.බී."
    assert sinhala.project_si("Matara Stage IV WSP") == "මාතර IV අදියර ජල සම්පාදන ව්‍යාපෘතිය"
    assert sinhala.office_si("OIC (Kaduwela)") == "භාර නිලධාරී (කඩුවෙල)"
    assert sinhala.office_si("Regional Manager (Kegalle)") == "ප්‍රාදේශීය කළමනාකරු (කෑගල්ල)"
    assert sinhala.designation_si("GIS Technician") == "භූගෝලීය තොරතුරු පද්ධති කාර්මික ශිල්පී"
    assert sinhala.short_si("මහනුවර උතුරු පාතදුම්බර ඒකාබද්ධ ජල සම්පාදන ව්‍යාපෘතිය") == "ම.උ.පා.ඒ.ජ.ස.ව්‍යා."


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
    assert ctx["office_si"] == "කළමනාකරු (අම්පාර)"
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


def test_appointment_salutation_and_period_are_worked_out():
    assert letters.derive("salutation_si", {"title_si": "මිය"}) == "මහත්මියනි"
    assert letters.derive("salutation_si", {"title_si": "මයා"}) == "මහත්මයාණෙනි"
    assert letters.derive("salutation_si", {"title_si": "මෙනවිය"}) == "මෙනවියනි"
    assert letters.derive("period_si", {"from_date": "01 Jun 2026", "to_date": "31 May 2027"}) == "වසරක"
    assert letters.period_si("2026-06-01", "2026-11-30") == "මාස හයක"
    assert letters.period_si("2026-06-01", "2028-05-31") == "වසර දෙකක"
    assert letters.period_si("2026-06-01", None) == ""


def test_gratuity_is_worked_out_as_on_the_office_form():
    v = {"salary": "150,000.00", "cola": "17,800.00", "professional_allowance": "", "compensatory_allowance": "",
         "appointment_date": "18 Nov 2013", "service_end": "30 Jun 2026", "deduction": "Nil"}
    for k in ("total_salary", "completed_years", "gratuity_rate", "gratuity_gross", "gratuity_net"):
        v[k] = letters.derive(k, v)
    assert (v["total_salary"], v["completed_years"], v["gratuity_rate"], v["gratuity_gross"], v["gratuity_net"]) == \
        ("167,800.00", "Twelve (12) Years", "83,900.00", "1,006,800.00", "1,006,800.00")
    assert letters.derive("gratuity_net", {**v, "deduction": "6,800"}) == "1,000,000.00"
    # 12 months make a year: the last day of service counts
    assert letters.completed_years("2014-07-01", "2026-06-30") == 12
    assert letters.completed_years("2014-07-02", "2026-06-30") == 11
    assert letters.years_words(1) == "One (01) Year" and letters.years_in("Twenty-one (21) Years") == 21
    # under five completed years the form warns
    short = {"completed_years": "Four (04) Years", "service_end": "30 Jun 2026"}
    assert any("five completed years" in w for w in letters.warnings("Gratuity particulars", short))
    assert letters.warnings("Gratuity particulars", v) == []


def test_earlier_answers_and_staff_names_are_offered(db):
    pid, eid = _staff(db)
    other = db.save_employee({"name": "A.B. Perera", "designation": "Engineering Assistant", "project_id": pid,
                              "status": "Active", "title": "Mr."})
    for no, purpose in (("X/1", "Visiting my daughter"), ("X/2", "Visiting my daughter"), ("X/3", "Pilgrimage")):
        db.add_letter({"letter_no": no, "letter_date": "2026-12-01", "letter_type": "Release letter",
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


def test_reviewed_spellings():
    """Corrections from the office's review of the conversion list."""
    from wspstaff import sinhala as S
    assert S.place_si("Muttur") == "මුතූර්"
    assert S.place_si("Kotmale") == "කොත්මලේ"
    assert S.place_si("Hettipola") == "හෙට්ටිපොළ"
    assert S.designation_si("Draughtsman") == "සැලසුම් ශිල්පී"
    assert S.designation_si("ICT Officer") == "තොරතුරු හා සන්නිවේදන තාක්ෂණ නිලධාරී"
    assert S.project_si("PMU – NRW Reduction Project") == \
        "ව්‍යාපෘති කළමනාකරණ ඒකකය – ආදායම් නොලබන ජලය අඩු කිරීමේ ව්‍යාපෘතිය"
    assert S.project_si("ADB Funded Matale WSS") == "ඒ.ඩී.බී. අරමුදල් සපයන මාතලේ ජල සම්පාදන යෝජනා ක්‍රමය"
