"""Sinhala in the letters: only what the office typed (no translation), and the values suggested so that officers
type less."""
from wspstaff import letters


def test_there_is_no_translator():
    import importlib.util
    assert importlib.util.find_spec("wspstaff.sinhala") is None


def _staff(db):
    pid = db.save_project({"cost_centre": "9001", "name": "Ampara Water Supply Project", "closing_date": "2027-06-30"})
    eid = db.save_employee({"emp_no": "9900001", "name": "W.V.L. Fernando", "designation": "Engineer (Civil)",
                            "project_id": pid, "work_place": "Ampara", "status": "Active", "title": "Mr.",
                            "salary_scale": "MN 4-2025", "current_salary": 85000})
    return pid, eid


def test_letters_use_only_typed_sinhala(db):
    pid, eid = _staff(db)
    emp, proj = db.get_employee(eid), db.get_project(pid)
    ctx = letters.context(db, emp, proj)
    # nothing in the records: nothing written by the program, the letter window asks for it (amber)
    for k in ("name_si", "designation_si", "project_si", "project_short_si", "office_si", "region_si"):
        assert ctx[k] == "", k
    assert "_guessed" not in ctx
    # a value typed in an earlier letter is remembered, exactly as typed
    db.add_letter({"letter_no": "X/1", "letter_date": "2026-12-01", "letter_type": "Contract extension letter",
                   "employee_id": eid, "fields": {"name_si": "ඩබ්.වී.එල්. ප්‍රනාන්දු", "office_si": "කළමණාකරු (අම්පාර)",
                                                         letters.TYPED_SI: 1}})
    mem = letters.remembered(db, emp)
    assert mem["name_si"] == "ඩබ්.වී.එල්. ප්‍රනාන්දු" and mem["office_si"] == "කළමණාකරු (අම්පාර)"
    # Sinhala saved in the records is used as it is; a Sinhala designation typed for other staff is shared
    db.save_employee({"id": eid, "name_si": "වී. ප්‍රනාන්දු"})
    db.save_employee({"name": "A.B. Perera", "designation": "Engineer (Civil)", "designation_si": "ඉංජිනේරු (සිවිල්)",
                      "project_id": pid, "status": "Active"})
    db.save_project({"id": pid, "name_si": "අම්පාර ජල සම්පාදන ව්‍යාපෘතිය"})
    ctx = letters.context(db, db.get_employee(eid), db.get_project(pid))
    assert ctx["name_si"] == "වී. ප්‍රනාන්දු" and ctx["designation_si"] == "ඉංජිනේරු (සිවිල්)"
    assert ctx["project_si"] == ctx["project_short_si"] == "අම්පාර ජල සම්පාදන ව්‍යාපෘතිය"


def test_letter_words_as_in_the_office_letters(tmp_path):
    """The fixed wording is the office's own, with the spelling mistakes of the office's letters corrected
    (nothing is translated)."""
    import docx
    from wspstaff import letter_formats as lf

    def text(builder):
        d = docx.Document(builder(str(tmp_path / (builder.__name__ + ".docx"))))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts += [c.text for c in row.cells]
        return "\n".join(parts)
    typos = ("කළමණා", "පරිඝණක", "යාවත් කාලීන", "සාමානාධීකාරී", "( අ/වි)", "( මුදල්)", "සදහා", "පීවන", "වාර්ථා",
             "භාහිරාදිය", "පිලිබඳ", "ගාලුපාර ,", "කිරිම", "සිදුකරනු", "ස්ථීර", "භුක්තිවිඳිමට", "බාරදී", "සළකා",
             "Gross of amount", "willful", "less of goods", "Addl GM", "months salary", "item overleaf",
             "කළමනාකාරීත්ව", "රාජකාරී ", "රාජකාරීන්", "දරණ", "නොවුණහොත්", "කොන්දේසි වල", "නියුක්තිකයින්",
             "සේවකයින්", "අර්ථ සාධක", "යුතුවේ", "යටත්වේ", "අවලංගුවේ", "පක්ෂයක්", "කිසි ලෙසකින් වත්", "රු {{",
             "කළයුතු", "භාරදී", "ඉටුවූ", "අධ්‍යක්ෂක", "තාවය", "ජලසම්පාදන", "සේවාකාලය", "ඔබව ", "කල් දීම",
             "සහතික පිටපත්", "8% ", "කාර්යාලය යටතේ", "}} දිනය වේ", "ව්‍යාපෘති යටතේ {{project_si}}")
    ext = text(lf.extension_letter)
    for w in ("කළමනාකාරිත්වයේ", "ජීවන වියදම් දීමනාවද", "පරිගණක පද්ධතිය යාවත්කාලීන කිරීමට", "සාමාන්‍යාධිකාරී (අ/වි)",
              "දැන ගැනීම සඳහා", "සේවයේ අවශ්‍යතාව මත", "කොන්ත්‍රාත් සේවා කාලය දීර්ඝ කිරීම", "ගෙවනු ලැබේ.)",
              "ලිපියෙන් ඔබ මණ්ඩලය යටතේ ක්‍රියාත්මක වන {{project_si}} හි", "ජාතික ජල සම්පාදන හා ජලාපවහන මණ්ඩලය",
              "අ.කළේ / {{gm_name_si}}"):
        assert w in ext, w
    eos = text(lf.end_of_service_letter)
    for w in ("වාර්තාවක් එවීම සඳහා", "බාහිරාදිය", "ඒ පිළිබඳ වාර්තාවක්", "ගාලු පාර, රත්මලාන.", "දැ.ගැ.ස.",
              "{{office_si}} කාර්යාලයේ ව්‍යාපෘති කොන්ත්‍රාත් පදනම මත", "අවසන් දිනය {{last_day:ymd}} වේ.",
              "ජල සම්පාදන ව්‍යාපෘති අංශය"):
        assert w in eos, w
    rel = text(lf.release_letter)
    assert "අවසන් කිරීම" in rel and "කෘතඥතාවද" in rel and "ව්‍යාපෘති අධ්‍යක්ෂ ({{project_short_si}})" in rel
    app = text(lf.appointment_letter)
    for w in ("ගෙවීම් කටයුතු, සේවක", "සිදු කරනු ඇත", "ස්ථිර තනතුරක්", "භුක්ති විඳීමට", "දීමනාවද ගෙවනු ලැබේ.)",
              "වෙත භාර දී", "සලකා බලනු", "වාර්තා කළ යුතු",
              "1958 අංක 15 දරන සේවක අර්ථසාධක අරමුදල් පනත", "සේවා නියුක්තිකයන්ගේ භාර අරමුදල", "රාජකාරි මොනවාද",
              "පත් නොවුවහොත්", "කොන්දේසිවලට යටත්ව", "කවර හෝ පාර්ශ්වයක් විසින් ලිත් මසක", "එවිය යුතු වේ.", "ජාතික ජල සම්පාදන හා ජලාපවහන මණ්ඩලය",
              "ව්‍යාපෘති අධ්‍යක්ෂවරයාය", "පරිපාලනමය අවශ්‍යතාව මත", "ඔබ කිසි ලෙසකින්වත්", "පෙර දැනුම්දීමක් ඇතිව",
              "ඔබගේ සහතික පත්‍ර හා ඒවායේ සහතික කළ පිටපත්", "8%ක් ගෙවිය යුතු",
              "ඔබ මෙම පත්වීම එහි සඳහන් කොන්දේසිවලට යටත්ව භාර ගන්නේ නම්", "මෙයට විශ්වාසී,", "සතුටින් දන්වමි"):
        assert w in app, w
    gra = text(lf.gratuity_form)
    for w in ("(Consolidated / Wage)", "Gross amount of Gratuity due", "wilful damage", "loss of goods",
              "Addl. GM's approval", "Half a month's salary", "14 days' salary", "Total of item 6 overleaf"):
        assert w in gra, w
    for name, t in (("extension", ext), ("end of service", eos), ("release", rel), ("appointment", app),
                    ("gratuity", gra)):
        for w in typos:
            assert w not in t, (name, w)
    assert letters.SI_MONTHS[9] == "ඔක්තෝබර්"
    assert letters.REASON_PERMANENT_SI == "මණ්ඩලීය ස්ථිර පත්වීම් ලැබීම"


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
