from make_sample_data import make
from wspstaff import importer


def test_sample_import_and_reimport(db, tmp_path):
    path = make(str(tmp_path / "sample.xlsx"), rows=30)
    plan = importer.analyse(db, importer.read_workbook(path))
    assert plan["counts"]["new"] == 30
    assert plan["fixes"] >= 1                      # the date typed in the NIC column is moved
    res = importer.apply(db, plan)
    assert res["new"] == 30 and res["projects"] >= 1
    again = importer.analyse(db, importer.read_workbook(path))
    assert again["counts"].get("same") == 30 and not again["counts"].get("new")
    e = db.find_employee(emp_no="9900000")
    assert e and e["project_id"] and e["nic"]


HEAD = ["EmpNumber", "EmpName", "DesignationName", "NIC", "DOB", "CostCenterCode", "CostCenterName",
        "CurrentWorkPlase", "PMUorO&M", "ApointmentBasis", "SalaryatRecruitment", "AppointmentDate", "DutyReportDate",
        "ExpecteProjectClosingDate", "Mobile", "Email"]


def _messy(path):
    import openpyxl
    from datetime import datetime
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(HEAD)
    end = datetime(2027, 6, 30)
    ws.append([9900001.0, "Mr. H.M.K.Perera", "Engineering Asst. (Civil)", 850721234.0, datetime(1985, 12, 3), 9001,
               "Sample Valley WSP", "Sample Valley", "pmu", "project contract", "Rs. 52,000/=", "05/01/2023", "N/A",
               end, 771234567.0, " Kamal@Gmail.com "])
    ws.append([9900001, "H.M.K. PERERA", "Engineering Assistant (Civil)", None, None, 9001, "Sample Valley WSP",
               None, "PMU", None, None, None, "2023-01-05", end, None, None])                        # typed twice
    ws.append([9900002, "a.b. silva", "ENGINEERING ASSISTANT (CIVIL)", datetime(1990, 1, 15), "199001501234",
               9001, "Sample Valley WSP", "Sample Valley", "PMU", "Project Contract", 52000, datetime(2024, 2, 1),
               datetime(2024, 2, 1), None, "+94 71 234 5678", "-"])                    # NIC and DOB swapped
    ws.append([9900003, "C.D. Fernando", "Engineering Assistant (Civil)", "199101501234", None, 9001, None,
               "Sample Valley", "PMU", "Project Contract", "52,000", datetime(2024, 3, 2), datetime(2024, 2, 3),
               end, None, None])                                             # duty date with day/month swapped
    ws.append([9900003, "E.F. Bandara", "Driver", "198801501234", None, 9001, "Sample Valley WSP", "Sample Valley",
               "PMU", "Project Contract", 38000, datetime(2024, 3, 1), datetime(2024, 3, 1), end, None, None])
    wb.save(path)
    return path


def test_typing_mistakes_are_corrected(db, tmp_path):
    plan = importer.analyse(db, importer.read_workbook(_messy(str(tmp_path / "messy.xlsx"))))
    rows = {it["rec"]["_row"]: it for it in plan["items"]}
    a = rows[2]["rec"]
    assert a["name"] == "H.M.K.Perera".replace("K.", "K. ") and a["title"] == "Mr."
    assert a["nic"] == "850721234V" and a["dob"] == "1985-03-12" and a["gender"] == "Male"
    assert a["designation"] == "Engineering Assistant (Civil)" and a["salary"] == 52000
    assert a["mobile"] == "0771234567" and a["email"] == "kamal@gmail.com"
    assert a["pmu_om"] == "PMU" and a["appointment_basis"] == "Project Contract"
    assert a["duty_report_date"] == "2023-01-05" and a["appointment_date"] == "2023-01-05"
    assert rows[3]["kind"] == "duplicate" and any("merged" in f for f in rows[2]["fixes"])
    b = rows[4]["rec"]
    assert b["name"] == "A.B. SILVA" and b["nic"] == "199001501234" and b["dob"] == "1990-01-15"
    assert b["designation"] == "Engineering Assistant (Civil)" and b["mobile"] == "0712345678"
    assert b["contract_end"] == "2027-06-30"                        # the project closing date of the others
    c = rows[5]["rec"]
    assert c["duty_report_date"] == "2024-03-02" and c["_cc_name"] == "Sample Valley WSP"
    # the same Emp. No. for another person is not merged but shown for checking
    assert rows[6]["kind"] == "new" and any("same Emp. No." in i for i in rows[6]["issues"])
    assert plan["counts"]["new"] == 4 and plan["duplicates"] == 1
    res = importer.apply(db, plan)
    assert res["new"] == 4


def test_corrected_copy(db, tmp_path):
    import openpyxl
    src = _messy(str(tmp_path / "messy.xlsx"))
    plan = importer.analyse(db, importer.read_workbook(src))
    out = importer.save_corrected(plan, str(tmp_path / "fixed.xlsx"))
    wb = openpyxl.load_workbook(out)
    ws = wb.worksheets[0]
    head = [c.value for c in ws[1]]
    assert head[-2:] == ["Corrections (WSP Staff)", "To check (WSP Staff)"]
    assert ws.max_row == 5                                  # the duplicate row was removed
    assert ws.cell(2, 4).value == "850721234V" and ws.cell(2, 2).value == "H.M.K. Perera"
    assert ws.cell(2, 4).comment is not None                  # what the cell held before
    assert "Removed duplicates" in wb.sheetnames
    # the corrected copy imports without further corrections of the same kind
    again = importer.analyse(db, importer.read_workbook(out))
    assert again["counts"]["new"] == 4 and not again["duplicates"]
    assert not any("swapped" in f or "missing" in f for it in again["items"] for f in it["fixes"])


# --- corrections seen in real staff lists (all names and numbers below are made up) ---------------------------
def _rows(*recs):
    return [(dict(r), []) for r in recs]


def test_nic_with_an_extra_digit_is_put_right_from_the_date_of_birth():
    from datetime import date
    from wspstaff import sheetfix
    nic, note = sheetfix.nic("1851234567V", date(1985, 5, 2))
    assert nic == "851234567V" and "date of birth" in note
    nic, note = sheetfix.nic("1851234567V")                    # no date of birth: not guessed
    assert nic == "1851234567V"
    nic, _n = sheetfix.nic("1851234567V", date(1985, 5, 3))     # no reading fits the date: left
    assert nic == "1851234567V"


def test_reversed_year_and_impossible_birth_date():
    from datetime import date
    from wspstaff import sheetfix
    rec, fixes = {"nic": "851234567V", "dob": "1958-05-02"}, []
    sheetfix.check_dob(rec, fixes)
    assert rec["dob"] == "1985-05-02" and "typed as 1958 instead of 1985" in fixes[0]
    rec, fixes = importer.clean_row({"name": "AB SILVA", "dob": date(2026, 10, 1)}, date(2026, 12, 8))
    assert "dob" not in rec and any("not possible" in f for f in fixes)


def test_initials_get_dots_and_capitals_when_the_sheet_uses_them():
    from wspstaff import sheetfix
    names = ["ABC PERERA", "KM SILVA", "HMRKGCP BANDARA", "Wm Fernando", "EA Kumari", "N RAJAN", "SAMAN KUMARASINGHE",
             "RP DIAS", "HMS GAMAGE", "T NADARAJAH"]
    cleaned = _rows(*({"name": n, "_name_in": n} for n in names))
    sheetfix.tidy_names(cleaned)
    got = [r["name"] for r, _f in cleaned]
    assert got[:3] == ["A.B.C. PERERA", "K.M. SILVA", "H.M.R.K.G.C.P. BANDARA"]
    assert got[4] == "E.A. KUMARI" and got[5] == "N RAJAN"       # one initial: left for sheetfix.name
    assert got[6] == "SAMAN KUMARASINGHE"                         # a given name is not split into initials
    assert cleaned[0][1] and not cleaned[6][1]
    few = _rows({"name": "ab perera", "_name_in": "ab perera"})
    sheetfix.tidy_names(few)                                     # too few rows to know the sheet's style
    assert few[0][0]["name"] == "ab perera"


def test_project_and_work_place_spellings():
    from wspstaff import sheetfix
    assert sheetfix.tidy_place("Matale Intergrated WSP") == "Matale Integrated WSP"
    assert sheetfix.tidy_place("Procurement Planinig & Monitoring Unit") == "Procurement Planning & Monitoring Unit"
    assert sheetfix.tidy_place("AGM (NRW South)Head Office") == "AGM (NRW South) Head Office"
    assert sheetfix.tidy_place("CE ( Mapping) ") == "CE (Mapping)"
    assert sheetfix.tidy_place("Kandy integrated WSP") == "Kandy Integrated WSP"
    cc = {"_cc": "500", "_cc_name": "RSC (East)"}
    hill = {"_cc": "600", "_cc_name": "Hillpota WSP"}
    town = {"_cc": "700", "_cc_name": "Town WSP"}
    cleaned = _rows(dict(cc, work_place="RSC(E)"), dict(cc, work_place="RSc(East)"), dict(cc, work_place="RSC(East)"),
                    dict(cc, work_place="RSC(Esatern Office)"),
                    dict(hill, work_place="Hilpota WSP"), dict(hill, work_place="hilpota WSP"),
                    dict(town, work_place="Twn(N) II"), dict(town, work_place="Twn(N) II"), dict(town, work_place="Twn(N) I"),
                    dict(town, work_place="Coporate Planning"))
    sheetfix.tidy_work_places(cleaned)
    got = [r["work_place"] for r, _f in cleaned]
    assert got[:3] == ["RSC (East)"] * 3
    assert got[3] == "RSC (Eastern Office)"
    assert got[4:6] == ["Hillpota WSP"] * 2
    assert got[6:9] == ["Twn (N) II", "Twn (N) II", "Twn (N) I"]   # phase I and phase II are different places
    assert got[9] == "Corporate Planning"
    assert all(len(f) == 1 for _r, f in cleaned[:6])               # one note for each changed cell


def test_dates_are_not_copied_into_a_column_left_empty():
    from wspstaff import sheetfix
    cleaned = _rows({"duty_report_date": "2024-01-02"}, {"duty_report_date": "2024-02-03"})
    sheetfix.fill_dates(cleaned)
    assert all("appointment_date" not in r for r, _f in cleaned)
    cleaned = _rows({"duty_report_date": "2024-01-02"}, {"appointment_date": "2024-02-01", "duty_report_date": "2024-02-03"})
    sheetfix.fill_dates(cleaned)
    assert cleaned[0][0]["appointment_date"] == "2024-01-02"


def test_appointment_basis_from_the_whole_sheet():
    from wspstaff import sheetfix
    cleaned = _rows(*([{"appointment_basis": "Project Contract"}] * 9 + [{}]))
    sheetfix.fill_from_sheet(cleaned, "appointment_basis", "appointment basis")
    assert cleaned[-1][0]["appointment_basis"] == "Project Contract"
    cleaned = _rows(*([{"appointment_basis": "Project Contract"}] * 3 + [{"appointment_basis": "Permanent"}] * 3 + [{}]))
    sheetfix.fill_from_sheet(cleaned, "appointment_basis", "appointment basis")
    assert "appointment_basis" not in cleaned[-1][0]
