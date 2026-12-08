"""Writes samples/Sample staff list.xlsx: FICTITIOUS project staff in the same layout as the NWSDB
EmployeeDetails.xlsx export (same column headings), for training, demonstrations and tests.
Real staff lists hold personal data (NIC, dates of birth) and must not be put in the repository.

    python tools/make_sample_data.py [rows]
"""
from __future__ import annotations

import os
import random
import sys
from datetime import date, datetime, timedelta

HEADINGS = ["EmpNumber", "EmpName", "DesignationName", "NIC", "DOB", "CostCenterCode", "CostCenterName",
            "PersonalFileNo", "CurrentWorkPlase", "PMUorO&M", "ApointmentBasis", "SalaryatRecruitment",
            "AppointmentDate", "DutyReportDate", "ExpecteProjectClosingDate"]
INITIALS = ["A", "B", "C", "D", "G", "H", "J", "K", "L", "M", "N", "P", "R", "S", "T", "W"]
SURNAMES = ["SAMPLEPERERA", "TESTFERNANDO", "DEMOSILVA", "SAMPLEBANDARA", "TESTRATHNAYAKE", "DEMOKUMARA",
            "SAMPLEDISSANAYAKE", "TESTWIJESINGHE", "DEMOJAYASINGHE", "SAMPLEHERATH", "TESTGUNAWARDENA",
            "DEMOSENEVIRATNE"]
DESIGNATIONS = [("Engineering Assistant (Civil)", 0.45, 52000), ("Engineer (Civil)", 0.18, 78000),
                ("Engineering Assistant (Mechanical)", 0.07, 52000), ("Labour", 0.08, 36000),
                ("Clerk/Typist", 0.07, 40000), ("Project Secretary", 0.05, 42000), ("Driver", 0.05, 38000),
                ("Accountant", 0.05, 82000)]
PROJECTS = [("9001", "Sample Valley Integrated Water Supply Project", "Sample Valley WSP", "PMU", date(2027, 6, 30)),
            ("9002", "Demo Coastal Water Supply Scheme", "Demo Coastal WSS", "PMU", date(2026, 12, 31)),
            ("9003", "Test Hills Water Supply Project", "Test Hills WSP", "PMU", date(2027, 12, 31)),
            ("9101", "Sample Region O&M", "Sample Region O&M", "O&M", None)]
_MONTH_DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def nic_for(dob: date, female: bool, rnd: random.Random, old: bool) -> str:
    doy = sum(_MONTH_DAYS[:dob.month - 1]) + dob.day + (500 if female else 0)
    if old:
        return f"{dob.year % 100:02d}{doy:03d}{rnd.randint(1000, 9999):04d}V"
    return f"{dob.year}{doy:03d}{rnd.randint(1000, 9999):04d}{rnd.randint(0, 9)}"


def make(path: str, rows: int = 40, seed: int = 7) -> str:
    import openpyxl
    rnd = random.Random(seed)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "EmployeeDetails"
    ws.append(HEADINGS)
    today = date(2026, 12, 1)
    for i in range(rows):
        desig, _w, salary = rnd.choices(DESIGNATIONS, weights=[d[1] for d in DESIGNATIONS])[0]
        cc, cc_name, short, pmu, close = rnd.choice(PROJECTS)
        female = rnd.random() < 0.3
        dob = date(rnd.randint(1968, 2000), rnd.randint(1, 12), rnd.randint(1, 28))
        nic = nic_for(dob, female, rnd, old=dob.year < 1995 and rnd.random() < 0.7)
        appointed = today - timedelta(days=rnd.randint(120, 2400))
        if pmu == "PMU":
            end = close
        else:
            end = rnd.choice([date(2026, 12, 31), date(2027, 3, 31), date(2027, 6, 30), None])
        name = f"{''.join(rnd.sample(INITIALS, rnd.randint(1, 3)))} {rnd.choice(SURNAMES)}"
        ws.append([9900000 + i, name, desig.upper() if rnd.random() < 0.2 else desig, nic,
                   datetime.combine(dob, datetime.min.time()), int(cc), cc_name,
                   f"WSP/HRO/SAMPLE/PF/{i + 1:03d}", short, pmu, "Project Contract", salary,
                   datetime.combine(appointed, datetime.min.time()),
                   datetime.combine(appointed + timedelta(days=rnd.randint(0, 20)), datetime.min.time()),
                   datetime.combine(end, datetime.min.time()) if end else None])
    # a few typical problems of real staff lists, so the import checks can be seen working
    ws.cell(row=3, column=4, value="12/05/1990")          # a date typed in the NIC column
    ws.cell(row=4, column=4).value = None                 # NIC missing
    ws.cell(row=5, column=15).value = None                # contract end missing
    ws.cell(row=6, column=2, value="Mr. " + ws.cell(row=6, column=2).value)       # title typed in the name
    ws.cell(row=7, column=12, value=f"Rs. {ws.cell(row=7, column=12).value:,}/=")  # salary typed as text
    ws.cell(row=8, column=14, value="N/A")                                         # 'N/A' for a date
    ws.cell(row=9, column=3, value="Engineering Asst. (Civil)")                    # short form of the designation
    ws.cell(row=10, column=13, value=ws.cell(row=10, column=13).value.strftime("%d/%m/%Y"))   # date typed as text
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    wb.save(path)
    return path


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    print(make(os.path.join(root, "samples", "Sample staff list.xlsx"), n))
