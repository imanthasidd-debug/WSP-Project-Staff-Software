"""`WSP Project Staff.exe --selftest [report.txt]` – checks a built program without anyone at the screen:
creates a throw-away database, imports a small staff list, runs an extension through the whole workflow,
fills every built-in letter format and opens every page off-screen. Exit code 0 = all good. Used by the
Windows build pipeline and handy for IT after installing on a new PC."""
from __future__ import annotations

import faulthandler
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

TIME_LIMIT = 300  # seconds; a hang is reported with a stack dump instead of blocking the build for ever


def run_pdf_part(folder: str) -> int:
    """Makes a PDF of every letter in the folder with the program's own PDF maker. A program of its own, because the
    off-screen mode of the self-test does not see the fonts of Windows. It opens no window. The result is written
    to pdf.txt in the folder."""
    os.environ["WSPSTAFF_SETTINGS"] = "WSPStaffSelfTest"
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv[:1])
        from . import docx_pdf
        font = docx_pdf.sinhala_font()
        if not font:
            raise AssertionError("no Sinhala font on this PC")
        n = 0
        for name in sorted(os.listdir(folder)):
            if name.endswith(".docx"):
                made = os.path.join(folder, name[:-5] + ".pdf")
                docx_pdf.render(os.path.join(folder, name), made)
                with open(made, "rb") as f:
                    if f.read(5) != b"%PDF-":
                        raise AssertionError(f"{name}: the PDF is not a PDF")
                n += 1
        del app
        text, code = f"OK {n} {font}", 0
    except Exception:  # noqa: BLE001
        text, code = traceback.format_exc(), 1
    with open(os.path.join(folder, "pdf.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    return code


def run_selftest(report: str | None = None) -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    lines, ok = [], True
    # the report is written as the test goes, so a crash or hang still shows how far it got
    out = open(report, "w", encoding="utf-8") if report else None  # noqa: SIM115

    def emit(text):
        lines.append(text)
        if out:
            out.write(text + "\n")
            out.flush()

    if out:
        faulthandler.enable(out)
        limit = int(os.environ.get("WSPSTAFF_SELFTEST_TIMEOUT") or TIME_LIMIT)
        faulthandler.dump_traceback_later(limit, exit=True, file=out)

    def step(name, fn):
        nonlocal ok
        if out:
            out.write(f"..    {name}\n")
            out.flush()
        try:
            popups.clear()
            fn()
            if popups:
                raise AssertionError("unexpected message: " + " | ".join(popups))
            emit(f"OK    {name}")
        except Exception:  # noqa: BLE001
            ok = False
            emit(f"FAIL  {name}\n{traceback.format_exc()}")

    tmp = tempfile.mkdtemp(prefix="wspstaff_selftest_")
    os.environ["WSPSTAFF_SETTINGS"] = "WSPStaffSelfTest"
    state = {}

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QLabel
    app = QApplication.instance() or QApplication(sys.argv[:1])

    # Nobody is at the screen: a message box that pops up (an error the program caught and showed) is closed
    # straight away and counted as a failure, instead of waiting for a click that never comes.
    popups = []

    def close_popups():
        from .dialogs import MessageDialog
        w = app.activeModalWidget()
        if isinstance(w, MessageDialog):
            text = " ".join(lb.text() for lb in w.findChildren(QLabel) if lb.text() and len(lb.text()) > 2)
            popups.append(f"{w.windowTitle()}: {text[:400]}")
            w._pick("cancel")

    watchdog = QTimer()
    watchdog.timeout.connect(close_popups)
    watchdog.start(200)

    def db_and_users():
        from .db import Database
        db = Database(os.path.join(tmp, "WSP Staff.db"))
        db.save_user({"username": "admin", "full_name": "Admin", "level": 5}, "Admin#2026x", first_admin=True)
        assert db.verify_user("admin", "Admin#2026x")[0]
        for n, lv in (("deo", 2), ("pd", 3), ("agm", 4)):
            db.save_user({"username": n, "full_name": n, "level": lv}, "Pass#2026x")
        state["db"] = db

    def import_list():
        import openpyxl
        from . import importer
        p = os.path.join(tmp, "list.xlsx")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["EmpNumber", "EmpName", "DesignationName", "NIC", "DOB", "CostCenterCode", "CostCenterName",
                   "PMUorO&M", "DutyReportDate", "ExpecteProjectClosingDate"])
        ws.append([9900001, "A TEST", "Engineer (Civil)", "199012345678", None, 9001, "Test WSP", "PMU",
                   "2024-01-01", "2026-12-31"])
        ws.append([9900002, "B TEST", "Clerk/Typist", "855012345V", None, 9001, "Test WSP", "PMU",
                   "2023-03-01", "2026-12-31"])
        ws.append([9900002, "Mr. B.TEST", "Clerk / Typist", 855012345.0, None, 9001, "Test WSP", "pmu",
                   "N/A", None])                                  # typed twice, with typical mistakes
        wb.save(p)
        plan = importer.analyse(state["db"], importer.read_workbook(p))
        assert plan["duplicates"] == 1 and plan["fixes"] >= 3, plan["counts"]
        fixed = importer.save_corrected(plan, os.path.join(tmp, "list - corrected.xlsx"))
        assert openpyxl.load_workbook(fixed).worksheets[0].max_row == 3
        res = importer.apply(state["db"], plan)
        assert res["new"] == 2, res

    def sinhala_names():
        # Sinhala names from a prepared list: only empty ones are filled, shown to check, then saved (no translation)
        import openpyxl
        from PySide6.QtWidgets import QWidget

        from . import importer, sinhala_dialog
        db = state["db"]
        p = os.path.join(tmp, "sinhala names.xlsx")
        wb = openpyxl.Workbook()
        for r in (["Emp. No.", "Name", "Name in Sinhala"], [9900001, "A TEST", "ඒ. ටෙස්ට්"],
                  [9900002, "B. TEST", "බී. ටෙස්ට්"]):
            wb.active.append(r)
        wb.save(p)
        b = db.find_employee(emp_no="9900002")
        db.save_employee({"id": b["id"], "name_si": "බී. ටෙස්ට් (typed)"})

        class Main(QWidget):
            def __init__(self):
                super().__init__()
                self.db = db

            def in_scope(self, _pid): return True
            def reload(self): pass
            def toast(self, *_a, **_k): pass

        main = Main()
        d = sinhala_dialog.SinhalaFillDialog(main)
        res = d.fill(importer.sinhala_list(p))
        assert res["filled"] == 1 and res["have"] == 1, res
        d._save()
        main.deleteLater()
        assert db.find_employee(emp_no="9900001")["name_si"] == "ඒ. ටෙස්ට්"
        assert db.find_employee(emp_no="9900002")["name_si"] == "බී. ටෙස්ට් (typed)", "a typed name was replaced"

    def workflow():
        db = state["db"]
        eid = db.find_employee(emp_no="9900001")["id"]
        db.verify_user("deo", "Pass#2026x")
        xid = db.create_extension({"employee_id": eid, "start_date": "2027-01-01", "end_date": "2027-12-31"})
        db.act_extension(xid, "submit")
        db.verify_user("pd", "Pass#2026x")
        db.act_extension(xid, "recommend")
        db.verify_user("agm", "Pass#2026x")
        assert db.act_extension(xid, "approve")["status"] == "Approved"
        assert db.get_employee(eid)["contract_end"] == "2027-12-31"
        db.verify_user("admin", "Admin#2026x")

    def letter_formats():
        from . import letter_formats as formats
        from . import letters
        for name in ("letterhead_wsp.png", "letterhead_nwsdb.png"):
            assert os.path.exists(formats.asset(name)), f"letter head picture missing: {name}"
        db = state["db"]
        emp = db.find_employee(emp_no="9900001")
        for t in letters.LETTER_TYPES:
            src = letters.builtin_template(t, tmp)
            vals = letters.context(db, emp, db.get_project(emp["project_id"]))
            out = letters.fill(src, os.path.join(tmp, f"out {t}.docx"), vals)
            assert not letters.scan_placeholders(out)
        # the office's own wording (Letters → Letter formats → Change the wording…) reaches the letters
        assert all(formats.blocks(t) for t in letters.LETTER_TYPES), "a format has no parts to change"
        db.save_letter_wording({"rel.reference": "Self-test wording {{emp_no}}."})
        src, _name = letters.template_for(db, "Release letter", "builtin")
        out = letters.fill(src, os.path.join(tmp, "out wording.docx"), {"emp_no": "9900001"})
        import docx
        assert any(p.text == "Self-test wording 9900001." for p in docx.Document(out).paragraphs), \
            "the office's wording is not used"
        db.save_letter_wording({"rel.reference": None})

    def letters_as_pdf():
        from . import letters, pccheck, pdf
        if sys.platform == "win32":
            import importlib
            importlib.import_module("comtypes.client")  # Word is driven through it: it must be in the program
        # every letter, and the check page, is made into a PDF by the program itself, without Word
        folder = os.path.join(tmp, "pdf")
        os.makedirs(folder, exist_ok=True)
        for t in letters.LETTER_TYPES:
            out = letters.fill(letters.builtin_template(t, tmp), os.path.join(folder, f"{t}.docx"), {})
        pccheck.check_page(folder)
        env = {k: v for k, v in os.environ.items() if sys.platform != "win32" or k != "QT_QPA_PLATFORM"}
        main_py = [] if getattr(sys, "frozen", False) else [
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")]
        subprocess.run([sys.executable, *main_py, "--selftest-pdf", folder], env=env, timeout=120, check=False)
        with open(os.path.join(folder, "pdf.txt"), encoding="utf-8") as f:
            result = f.read()
        assert result.startswith(f"OK {len(letters.LETTER_TYPES) + 1} "), result
        pdf.to_pdf(out, os.path.join(tmp, "letter.pdf"))        # and with what this PC uses

    def circular_texts():
        from . import circulars
        docs = circulars.load_all()
        assert len(docs) == len(circulars.FILES), "a circular text is missing"
        for d in docs:
            assert os.path.exists(d.pdf_path), f"scanned original missing: {d.meta.get('pdf')}"
            assert circulars.document_html(d)
        assert circulars.search(docs, "overtime"), "search found nothing"

    def excel_reports():
        from . import exporter, logic
        db = state["db"]
        emps = [logic.enrich(e, logic.to_date("2026-12-01"), db.rules(), {p["id"]: p for p in db.list_projects()})
                for e in db.list_employees()]
        exporter.export_table(os.path.join(tmp, "list.xlsx"), "Test", [("name", "Name", "text")], emps)
        exporter.project_summary(os.path.join(tmp, "summary.xlsx"), emps, {p["id"]: p for p in db.list_projects()})

    def windows():
        from . import theme
        from .app import PAGES, MainWindow
        theme.apply("light")
        app.setStyleSheet(theme.QSS)

        class _Ctrl:
            def rebuild(self, mode=None): pass
            def sign_out(self): pass
            def switch_database(self, new): pass
        db = state["db"]
        u, _ = db.verify_user("admin", "Admin#2026x")
        w = MainWindow(_Ctrl(), db, u)
        w.show()
        for key, *_ in PAGES:
            w.go(key)
            app.processEvents()
        w.go("library")
        w.pages["library"].show_circular_texts("overtime")
        app.processEvents()
        from .employee_dialog import EmployeeDialog
        from .extension_dialog import ExtensionDialog
        from .letter_dialog import LetterDialog
        eid = db.find_employee(emp_no="9900002")["id"]
        from .import_dialog import ImportDialog
        from .sinhala_dialog import SinhalaFillDialog
        from .wording_dialog import WordingDialog
        for d in (EmployeeDialog(w, eid), EmployeeDialog(w, None), ExtensionDialog(w, None, eid),
                  WordingDialog(w, "Appointment letter"),
                  LetterDialog(w, eid, "Service certificate"), LetterDialog(w, eid, "End of service letter"),
                  LetterDialog(w, eid, "Appointment letter"),
                  LetterDialog(w, eid, "Gratuity particulars"), SinhalaFillDialog(w),
                  ImportDialog(w, os.path.join(tmp, "list.xlsx"))):
            d.show()
            app.processEvents()
            d.done(0)
        # the boxes still to fill in are marked and listed (fill.py)
        d = EmployeeDialog(w, None)
        d.show()
        app.processEvents()
        d.guide.refresh()
        miss = [e.name for e in d.guide.missing()]
        assert "Name with initials" in miss and not d.fill_bar.isHidden(), miss
        d.done(0)
        d = LetterDialog(w, None, "Appointment letter")
        d.show()
        app.processEvents()
        d.guide.refresh()
        miss = [e.name for e in d.guide.missing()]
        assert miss == ["Staff member"], miss          # the rest comes from the staff record once one is chosen
        d.done(0)
        w.rebuilding = True
        w.close()

    def wheel_guard():
        # turning the mouse wheel over a drop-down or a number while scrolling a form must not change it
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtWidgets import QComboBox, QLabel, QScrollArea, QSpinBox, QVBoxLayout, QWidget
        from .widgets import install_wheel_guard
        install_wheel_guard(app)
        sa, host = QScrollArea(), QWidget()
        lay = QVBoxLayout(host)
        combo, spin = QComboBox(), QSpinBox()
        combo.addItems(["a", "b", "c"])
        lay.addWidget(combo)
        lay.addWidget(spin)
        for i in range(40):
            lay.addWidget(QLabel(f"row {i}"))
        sa.setWidget(host)
        sa.resize(300, 200)
        sa.show()
        app.processEvents()
        for wdg in (combo, spin):
            ev = QWheelEvent(QPointF(5, 5), QPointF(wdg.mapToGlobal(QPoint(5, 5))), QPoint(0, 0), QPoint(0, -120),
                             Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
            app.sendEvent(wdg, ev)
            app.processEvents()
        assert combo.currentIndex() == 0 and spin.value() == 0, "the mouse wheel changed a value"
        assert sa.verticalScrollBar().value() > 0, "the mouse wheel did not scroll the page"
        sa.close()

    def typing():
        # Windows: the hook that turns typing programs' Unicode keys into letters (keyinput.py) is in place and sees
        # the program's messages; typing itself is checked on a desktop by tools/typing_check.py in the build
        from . import keyinput
        if sys.platform != "win32":
            assert keyinput.install(app) is None
            return
        import ctypes
        hook = keyinput.install(app)
        assert hook is not None, "the typing hook could not be put in place"
        before = hook.calls
        u32, k32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        assert u32.PostThreadMessageW(k32.GetCurrentThreadId(), 0x8000 + 0x123, 0, 0), "message not posted"
        for _ in range(50):
            app.processEvents()
            if hook.calls > before:
                break
        assert hook.calls > before, "the typing hook saw none of the program's messages"
        assert not hook.errors, hook.errors

    def backups():
        # a checked backup, a second copy on "another drive", and the draft store (nothing typed is lost)
        from . import backup
        db = state["db"]
        db.conn.commit()
        made = backup.make_backup(db.path)
        n = backup.verify(made)
        assert n["staff"] == db.counts()["employees"], n
        other = tempfile.mkdtemp(prefix="WSPStaff second drive ")
        try:
            backup.copy_to(db.path, other)
            assert backup.auto_backups(os.path.join(other, backup.COPY_DIR, backup.BAK_DIR)), "second copy missing"
        finally:
            shutil.rmtree(other, ignore_errors=True)
        assert backup.run(db.path)["made"] is None, "a second backup was made straight away"
        assert db.save_draft("letter", "selftest", {"values": {"a": "ජල"}})
        assert db.get_draft("letter", "selftest")["data"]["values"]["a"] == "ජල"
        db.delete_draft("letter", "selftest")

    for name, fn in (("database and users", db_and_users), ("Excel import", import_list),
                     ("Sinhala names from a list", sinhala_names), ("extension workflow", workflow), ("letter formats (Word)", letter_formats),
                     ("letters as PDF", letters_as_pdf), ("mouse wheel over fields", wheel_guard),
                     ("typing with Sinhala typing programs", typing),
                     ("circular texts", circular_texts),
                     ("Excel reports", excel_reports), ("backups and drafts", backups),
                     ("windows and pages", windows)):
        if "db" not in state and name != "database and users":
            emit(f"SKIP  {name}")
            continue
        step(name, fn)
    watchdog.stop()
    try:
        state["db"].close()
    except Exception:  # noqa: BLE001
        pass
    try:  # remove the throw-away settings key (registry on Windows) so nothing is left behind on the PC
        from PySide6.QtCore import QSettings
        from .widgets import SETTINGS
        if SETTINGS[1] == "WSPStaffSelfTest":
            QSettings(*SETTINGS).clear()
    except Exception:  # noqa: BLE001
        pass
    shutil.rmtree(tmp, ignore_errors=True)
    result = f"RESULT: {'PASSED' if ok else 'FAILED'}"
    text = "\n".join(lines) + f"\n\n{result}\n"
    if out:
        faulthandler.cancel_dump_traceback_later()
        faulthandler.disable()
        out.write(f"\n{result}\n")
        out.close()
    try:
        print(text)
    except Exception:  # noqa: BLE001  (no console in the windowed exe)
        pass
    return 0 if ok else 1
