"""Excel outputs: staff lists, the extension schedule sent for approval, project and cadre summaries,
data-quality and audit reports. Dates are written as real Excel dates; every sheet has a title block,
frozen header row and filters, and prints landscape on A4 fitted to the page width."""
from __future__ import annotations

import os
from collections import Counter, defaultdict
from datetime import date, datetime

from . import logic, theme

NAVY, TEAL, HEAD_BG, ZEBRA = "0B1F3A", "0E7490", "E6F2F7", "F7FBFD"


def documents_dir() -> str:
    d = os.path.join(os.path.expanduser("~"), "Documents")
    return d if os.path.isdir(d) else os.path.expanduser("~")


def default_name(title: str, ext="xlsx") -> str:
    safe = "".join(c for c in title if c not in '\\/:*?"<>|').strip()
    return os.path.join(documents_dir(), f"{safe} {date.today():%Y-%m-%d}.{ext}")


def _styles():
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    thin = Side(style="thin", color="C9D6E2")
    return {
        "title": Font(name="Calibri", size=15, bold=True, color=NAVY),
        "sub": Font(name="Calibri", size=10, color="475569"),
        "org": Font(name="Calibri", size=10, bold=True, color=TEAL),
        "head": Font(name="Calibri", size=10, bold=True, color=NAVY),
        "head_fill": PatternFill("solid", fgColor=HEAD_BG),
        "zebra": PatternFill("solid", fgColor=ZEBRA),
        "border": Border(left=thin, right=thin, top=thin, bottom=thin),
        "wrap": Alignment(wrap_text=True, vertical="top"),
        "center": Alignment(horizontal="center", vertical="top", wrap_text=True),
        "bold": Font(name="Calibri", size=10, bold=True),
        "normal": Font(name="Calibri", size=10),
        "red": Font(name="Calibri", size=10, color="DC2626", bold=True),
    }


def _title_block(ws, title, subtitle, ncols, user=None):
    st = _styles()
    ws["A1"] = theme.ORG_NAME
    ws["A1"].font = st["org"]
    _put(ws["A2"], title)
    ws["A2"].font = st["title"]
    sub = " · ".join(x for x in (subtitle, f"Prepared {datetime.now():%d %b %Y %H:%M}" + (f" by {user}" if user else ""))
                     if x)
    _put(ws["A3"], sub)
    ws["A3"].font = st["sub"]
    for r in (1, 2, 3):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=max(1, ncols))
    return 5


def _page_setup(ws, header_row, ncols, landscape=True):
    from openpyxl.utils import get_column_letter
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{header_row}:{header_row}"
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.oddFooter.center.text = "Page &P of &N"
    ws.oddFooter.right.text = theme.APP_NAME
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    if ncols:
        ws.auto_filter.ref = f"A{header_row}:{get_column_letter(ncols)}{max(ws.max_row, header_row + 1)}"


def _value(r, key, kind, mask_nic=False):
    v = r.get(key)
    if kind == "date":
        return logic.to_date(v)
    if kind in ("money",):
        return logic.to_num(v)
    if kind in ("int", "days", "num"):
        return v if isinstance(v, (int, float)) else (logic.to_num(v) if v not in (None, "") else None)
    if kind == "nic":
        return logic.mask_nic(v) if (mask_nic and v) else v
    if v is None:
        return None
    if isinstance(v, (list, tuple, set)):
        return "; ".join(str(x) for x in v)
    return str(v)


def _put(cell, v):
    """Text goes in as text: a remark that starts with "=" is not a formula, and characters Excel does not accept
    (copied from scans and old lists) are left out instead of stopping the export."""
    if not isinstance(v, str):
        cell.value = v
        return
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    cell.value = ILLEGAL_CHARACTERS_RE.sub("", v)
    if cell.data_type != "s" and cell.value:
        cell.data_type = "s"


def write_table(ws, start_row, cols, rows, mask_nic=False, widths=None):
    """cols: (key, header, kind). Returns the last row written."""
    from openpyxl.utils import get_column_letter
    st = _styles()
    for ci, (_k, h, _kind) in enumerate(cols, start=1):
        c = ws.cell(row=start_row, column=ci, value=h.replace("\n", " "))
        c.font, c.fill, c.border, c.alignment = st["head"], st["head_fill"], st["border"], st["center"]
    for ri, r in enumerate(rows, start=start_row + 1):
        for ci, (k, _h, kind) in enumerate(cols, start=1):
            c = ws.cell(row=ri, column=ci)
            _put(c, _value(r, k, kind, mask_nic))
            c.border, c.font = st["border"], st["normal"]
            c.alignment = st["wrap"]
            if kind == "date":
                c.number_format = "dd-mmm-yyyy"
                c.alignment = st["center"]
            elif kind == "money":
                c.number_format = "#,##0.00"
            elif kind in ("int", "days"):
                c.number_format = "#,##0"
            elif kind == "num":
                c.number_format = "0.0"
            if kind == "days" and isinstance(c.value, (int, float)) and c.value < 0:
                c.font = st["red"]
            if (ri - start_row) % 2 == 0:
                c.fill = st["zebra"]
    widths = widths or {}
    for ci, (k, h, kind) in enumerate(cols, start=1):
        w = widths.get(k) or {"date": 13, "money": 14, "int": 8, "days": 9, "num": 9, "nic": 14, "chip": 16}.get(kind)
        if not w:
            longest = max([len(str(_value(r, k, kind) or "")) for r in rows[:300]] + [len(h)])
            w = min(max(10, longest + 2), 45)
        ws.column_dimensions[get_column_letter(ci)].width = w
    return start_row + len(rows)


def _book():
    import openpyxl
    wb = openpyxl.Workbook()
    return wb, wb.active


def _save(wb, path):
    tmp = path + ".part.xlsx"
    try:
        wb.save(tmp)
        os.replace(tmp, path)
    except PermissionError:
        raise OSError(f"{os.path.basename(path)} cannot be written. If it is open in Excel, close it and export "
                      "again, or give the file another name.") from None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


def export_table(path, title, cols, rows, mask_nic=False, subtitle=None, user=None, sheet="Staff"):
    wb, ws = _book()
    ws.title = sheet[:31]
    hr = _title_block(ws, title, subtitle, len(cols), user)
    write_table(ws, hr, cols, rows, mask_nic)
    _page_setup(ws, hr, len(cols))
    return _save(wb, path)


# ---------------------------------------------------------------------------
# extension schedule (what goes to the Recommending / Approving officers)
# ---------------------------------------------------------------------------
SCHEDULE_COLS = [
    ("_no", "No.", "int"), ("_emp_no", "Emp. No.", "text"), ("_name", "Name", "text"),
    ("_designation", "Designation", "text"), ("_nic", "NIC", "nic"), ("_project", "Project / cost centre", "text"),
    ("_work_place", "Work place", "text"), ("_duty", "Duty reported", "date"), ("current_end", "Present contract until", "date"),
    ("start_date", "Extension from", "date"), ("_to", "Extension to", "date"), ("_age_end", "Age at end", "int"),
    ("performance", "Performance", "text"), ("status", "Status", "text"), ("_cabinet", "Cabinet decision", "text"),
    ("_remarks", "Remarks / checks", "text"),
]


def extension_schedule(path, exts, emp_by_id, projects, cabinet_by_id, title=None, subtitle=None, user=None,
                       mask_nic=False, rules=None):
    rules = rules or logic.DEFAULT_RULES
    rows = []
    for i, x in enumerate(exts, start=1):
        e = emp_by_id.get(x["employee_id"]) or {}
        p = projects.get(e.get("project_id")) or {}
        cab = cabinet_by_id.get(x.get("cabinet_id")) or {}
        to = x.get("approved_end") or x.get("end_date")
        warn = []
        lim = logic.limit_date(e.get("dob"), rules)
        if lim and logic.to_date(to) and logic.to_date(to) > lim:
            warn.append("past age limit")
        close = logic.to_date(p.get("closing_date"))
        if close and logic.to_date(to) and logic.to_date(to) > close:
            warn.append("past project closing")
        rows.append({**x, "_no": i, "_emp_no": e.get("emp_no"), "_name": e.get("name"),
                     "_designation": e.get("designation"), "_nic": e.get("nic"),
                     "_project": p.get("name"), "_work_place": e.get("work_place"), "_duty": e.get("duty_report_date"),
                     "_to": to, "_age_end": logic.age_on(e.get("dob"), logic.to_date(to)) if to else None,
                     "_cabinet": " ".join(v for v in (cab.get("ref_no"), logic.fmt_date(cab.get("decision_date"))) if v),
                     "_remarks": "; ".join(warn + ([x["justification"]] if x.get("justification") else []))})
    wb, ws = _book()
    ws.title = "Schedule"
    title = title or "Schedule of project staff – extension of contract period"
    hr = _title_block(ws, title, subtitle, len(SCHEDULE_COLS), user)
    last = write_table(ws, hr, SCHEDULE_COLS, rows, mask_nic, widths={"_remarks": 34, "_name": 24, "_designation": 24,
                                                                     "_project": 28})
    st = _styles()
    r = last + 3
    roles = [("Prepared by", "Data Entry Officer"), ("Checked / recommended by", "Recommending Officer"),
             ("Approved by", "Approving Officer")]
    col = 2
    for lbl, role in roles:
        ws.cell(row=r, column=col, value="......................................").font = st["normal"]
        ws.cell(row=r + 1, column=col, value=lbl).font = st["bold"]
        ws.cell(row=r + 2, column=col, value=f"{role}   Date: ............").font = st["normal"]
        col += 5
    _page_setup(ws, hr, len(SCHEDULE_COLS))
    ws.auto_filter.ref = None
    return _save(wb, path)


# ---------------------------------------------------------------------------
# summaries
# ---------------------------------------------------------------------------
def project_summary(path, employees, projects, user=None, subtitle=None):
    active = [e for e in employees if e.get("status") == "Active"]
    by_p = defaultdict(list)
    for e in active:
        by_p[e.get("project_id")].append(e)
    rows = []
    for pid, es in sorted(by_p.items(), key=lambda t: -len(t[1])):
        p = projects.get(pid) or {}
        st = Counter(e["_state"] for e in es)
        rows.append({"cc": p.get("cost_centre"), "name": p.get("name") or "(no project)", "cat": p.get("category"),
                     "close": p.get("closing_date"), "staff": len(es),
                     "pmu": sum(1 for e in es if e.get("pmu_om") == "PMU"),
                     "om": sum(1 for e in es if e.get("pmu_om") == "O&M"),
                     "due30": st.get("Expires ≤ 30 days", 0), "due90": st.get("Expiring soon", 0),
                     "expired": st.get("Expired", 0), "noend": st.get("No end date", 0),
                     "beyond": sum(1 for e in es if e["_beyond_project"])})
    cols = [("cc", "Cost centre", "text"), ("name", "Project / cost centre", "text"), ("cat", "Type", "text"),
            ("close", "Closing date", "date"), ("staff", "Active staff", "int"), ("pmu", "PMU", "int"),
            ("om", "O&M", "int"), ("due30", "End ≤ 30 days", "int"), ("due90", "End 31–90 days", "int"),
            ("expired", "Expired", "int"), ("noend", "No end date", "int"), ("beyond", "Past project closing", "int")]
    wb, ws = _book()
    ws.title = "By project"
    hr = _title_block(ws, "Project-wise staff summary", subtitle, len(cols), user)
    last = write_table(ws, hr, cols, rows, widths={"name": 46})
    stl = _styles()
    ws.cell(row=last + 1, column=2, value="Total").font = stl["bold"]
    for ci, (k, _h, kind) in enumerate(cols, start=1):
        if kind == "int":
            ws.cell(row=last + 1, column=ci, value=sum(r[k] for r in rows)).font = stl["bold"]
    _page_setup(ws, hr, len(cols))
    # designation x project pivot
    ws2 = wb.create_sheet("By designation")
    desigs = sorted({e.get("designation") or "(not set)" for e in active})
    cols2 = [("name", "Project / cost centre", "text")] + [(d, d, "int") for d in desigs] + [("_t", "Total", "int")]
    rows2 = []
    for pid, es in sorted(by_p.items(), key=lambda t: (projects.get(t[0]) or {}).get("name") or ""):
        c = Counter(e.get("designation") or "(not set)" for e in es)
        rows2.append({"name": (projects.get(pid) or {}).get("name") or "(no project)", **{d: c.get(d) or None for d in desigs},
                      "_t": len(es)})
    hr2 = _title_block(ws2, "Active staff by project and designation", subtitle, len(cols2), user)
    write_table(ws2, hr2, cols2, rows2, widths={"name": 44, **{d: 11 for d in desigs}})
    from openpyxl.styles import Alignment
    for ci in range(2, len(cols2) + 1):
        ws2.cell(row=hr2, column=ci).alignment = Alignment(text_rotation=90, horizontal="center", vertical="bottom")
    ws2.row_dimensions[hr2].height = 150
    _page_setup(ws2, hr2, len(cols2))
    return _save(wb, path)


def cadre_report(path, cadre, projects, user=None):
    rows = []
    for c in cadre:
        p = projects.get(c.get("project_id")) or {}
        rows.append({**c, "_project": p.get("name"), "_cc": p.get("cost_centre")})
    rows.sort(key=lambda r: (r["_project"] or "", r.get("designation") or ""))
    cols = [("_cc", "Cost centre", "text"), ("_project", "Project", "text"), ("designation", "Designation", "text"),
            ("approved", "Approved cadre", "int"), ("_filled", "Filled", "int"), ("_vacant", "Vacant (+) / excess (–)", "int"),
            ("approval_ref", "MSD / DMS approval ref.", "text"), ("approval_date", "Approval date", "date"),
            ("valid_until", "Valid until", "date"), ("notes", "Notes", "text")]
    return export_table(path, "Approved cadre and filled positions", cols, rows, user=user, sheet="Cadre")


def issues_report(path, employees, user=None, mask_nic=False):
    rows = []
    for e in employees:
        for i in e.get("_issues") or []:
            rows.append({**e, "_issue": i})
    cols = [("emp_no", "Emp. No.", "text"), ("name", "Name", "text"), ("designation", "Designation", "text"),
            ("_project_short", "Project", "text"), ("nic", "NIC", "nic"), ("dob", "Date of birth", "date"),
            ("_issue", "What to correct", "text")]
    return export_table(path, "Staff records with data to correct", cols, rows, mask_nic=mask_nic, user=user,
                        sheet="Data to correct")


def audit_report(path, rows, user=None):
    cols = [("ts", "Date / time", "text"), ("user", "User", "text"), ("action", "Action", "text"),
            ("entity", "Record type", "text"), ("entity_id", "Record id", "int"), ("details", "Details", "text")]
    return export_table(path, "Audit log", cols, rows, user=user, sheet="Audit log")
