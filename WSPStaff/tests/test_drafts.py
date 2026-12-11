"""Nothing typed is lost: auto-saved drafts, the questions before closing and Data & Settings keeping typed values.
Fictitious staff only."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from wspstaff import theme
    theme.apply("light")
    yield a


class _Ctrl:
    def rebuild(self, mode=None):
        pass

    def sign_out(self):
        pass

    def switch_database(self, new):
        pass


@pytest.fixture
def eid(db):
    pid = db.save_project({"cost_centre": "9001", "name": "Sample Valley WSP"})
    return db.save_employee({"emp_no": "9900041", "name": "G SAMPLE", "designation": "Driver", "project_id": pid,
                             "gender": "Male", "title": "Mr."})


@pytest.fixture
def win(app, db, eid):
    from wspstaff.app import MainWindow
    u, _ = db.verify_user("admin", "Admin#2026x")
    w = MainWindow(_Ctrl(), db, u)
    w.reload()
    yield w
    w.rebuilding = True
    w.close()
    w.deleteLater()
    app.processEvents()


def _answer(monkeypatch, key):
    """Every MessageDialog shown is answered with `key`; returns the titles asked."""
    from wspstaff import dialogs
    asked = []

    def run(d):
        asked.append(d.windowTitle())
        d.result_key = key
        return 0
    monkeypatch.setattr(dialogs.MessageDialog, "exec", run)
    return asked


def test_drafts_are_kept_per_user(db):
    assert db.save_draft("letter", "Service certificate|7", {"values": {"x": "ජල"}}, "a title")
    d = db.get_draft("letter", "Service certificate|7")
    assert d["data"] == {"values": {"x": "ජල"}} and d["title"] == "a title" and d["saved_at"]
    assert [r["key"] for r in db.list_drafts("letter")] == ["Service certificate|7"]
    db.user = "deo"                                       # another officer does not see it
    assert db.get_draft("letter", "Service certificate|7") is None and db.list_drafts() == []
    db.user = "admin"
    db.conn.execute("BEGIN")                              # never commits someone else's half-done change
    assert db.save_draft("letter", "k", {"a": 1}) is False
    db.conn.rollback()
    db.delete_draft("letter", "Service certificate|7")
    assert db.get_draft("letter", "Service certificate|7") is None


def test_keeper_does_not_remove_a_draft_it_did_not_write(app, db):
    from wspstaff.drafts import DraftKeeper
    db.save_draft("staff", "5", {"fields": {"name": "H SAMPLE"}})
    data = {"now": None}
    k = DraftKeeper(None, db, "staff", lambda: data["now"])
    k.start("5")
    k.save_now()                                          # nothing typed yet: the old draft must stay to be offered
    assert db.get_draft("staff", "5")
    data["now"] = {"fields": {"name": "H SAMPLE 2"}}
    k.save_now()
    assert db.get_draft("staff", "5")["data"]["fields"]["name"] == "H SAMPLE 2"
    data["now"] = None                                    # everything typed was taken back
    k.save_now()
    assert db.get_draft("staff", "5") is None
    k.paused = True
    data["now"] = {"fields": {"name": "x"}}
    k.save_now()
    assert db.get_draft("staff", "5") is None


def test_unfinished_letter_is_offered_again(win, db, eid, monkeypatch):
    from wspstaff import letter_dialog
    d = letter_dialog.LetterDialog(win, eid, "End of service letter")
    k = next(k for k, w in d.fields.items() if k not in letter_dialog.letters.STAFF_FIELDS
             and isinstance(w, letter_dialog.QLineEdit))
    QTest.keyClicks(d.fields[k], "typed by the officer")      # as the officer types
    d.drafts.save_now()
    saved = db.get_draft("letter", f"End of service letter|{eid}")
    assert saved["data"]["values"][k] == "typed by the officer"
    asked = _answer(monkeypatch, "keep")                 # closing: keep the draft
    d.reject()
    assert asked == ["Close the letter?"] and db.get_draft("letter", f"End of service letter|{eid}")
    work = win.pages["dashboard"]                          # listed on My work until it is finished
    work.refresh()
    assert [(r["_what"], r["_eid"]) for r in work.s_drafts.table.model.rows] == [("End of service letter", eid)]

    asked = _answer(monkeypatch, "restore")
    d = letter_dialog.LetterDialog(win, eid, "End of service letter")
    d._offer_draft()
    assert asked == ["Unfinished letter"]
    assert letter_dialog._get(d.fields[k]) == "typed by the officer" and k in d.edited
    asked = _answer(monkeypatch, "discard")              # closing: discard what was typed
    d.reject()
    assert db.get_draft("letter", f"End of service letter|{eid}") is None
    work.refresh()
    assert work.s_drafts.table.model.rows == [] and work.s_drafts.isHidden()


def test_closing_a_letter_can_be_cancelled(win, db, eid, monkeypatch):
    from wspstaff import letter_dialog
    d = letter_dialog.LetterDialog(win, eid, "End of service letter")
    d.show()
    k = next(k for k, w in d.fields.items() if k not in letter_dialog.letters.STAFF_FIELDS
             and isinstance(w, letter_dialog.QLineEdit))
    QTest.keyClicks(d.fields[k], "still working")
    _answer(monkeypatch, "cancel")                      # "Keep working"
    d.reject()
    assert d.isVisible() and letter_dialog._get(d.fields[k]) == "still working"
    d.done(0)


def test_unsaved_staff_changes_are_offered_again(win, db, eid, monkeypatch):
    from wspstaff.employee_dialog import EmployeeDialog
    d = EmployeeDialog(win, eid)
    d.f["name"].setText("G SAMPLE CHANGED")
    d.drafts.save_now()
    assert db.get_draft("staff", str(eid))["data"]["fields"] == {"name": "G SAMPLE CHANGED"}
    d.drafts.stop()
    d.done(0)                                            # e.g. the program stopped
    asked = _answer(monkeypatch, "restore")
    d = EmployeeDialog(win, eid)
    d._offer_draft()
    assert asked == ["Unsaved changes found"] and d.f["name"].text() == "G SAMPLE CHANGED" and d.dirty()
    d._save()                                            # saved: the draft goes
    assert db.get_employee(eid)["name"] == "G SAMPLE CHANGED"
    assert db.get_draft("staff", str(eid)) is None


def test_small_windows_ask_before_closing_with_typed_values(win, monkeypatch):
    from wspstaff import dialogs
    d = dialogs.DocTypeDialog(win, [os.path.join("x", "Sample scan.pdf")])
    d.show()
    assert not d.unsaved()
    d.title.setText("Sample scan – corrected")
    assert d.unsaved()
    asked = []
    monkeypatch.setattr(dialogs, "ask", lambda *a, **k: asked.append(a[1]) or False)
    d.reject()                                           # "Keep editing"
    assert asked and d.isVisible()
    d.mark_saved()
    d.reject()
    assert not d.isVisible()


def test_settings_keep_typed_values_and_ask_before_closing(win, db, monkeypatch):
    from PySide6.QtWidgets import QSpinBox

    from wspstaff import app as app_mod
    page = win.pages["settings"]
    page.refresh()
    spin = next(w for w in page.rule_w.values() if isinstance(w, QSpinBox))
    spin.setValue(spin.value() + 1)
    typed = spin.value()
    page.refresh()                                       # e.g. another PC changed something: typed value stays
    assert spin.value() == typed and page.unsaved() == ["Rules"]
    asked = []
    monkeypatch.setattr(app_mod, "ask", lambda *a, **k: asked.append(k.get("yes")) or False)
    assert win.leave_ok() is False and asked == ["Close without saving"]
    win.sign_out()                                       # declined: stays signed in
    assert asked[-1] == "Sign out without saving"
    page._save_rules()
    assert page.unsaved() == [] and win.leave_ok() is True


def test_back_up_now_from_the_window(win, db, monkeypatch, tmp_path_factory):
    from wspstaff import app as app_mod
    from wspstaff import backup
    usb = tmp_path_factory.mktemp("usb")
    monkeypatch.setattr(app_mod, "copy_folder", lambda: str(usb))
    monkeypatch.setattr(win.settings, "setValue", lambda *a: None)       # leave this PC's settings alone
    assert win.auto_backup(force=True, quiet=False)
    assert not win.auto_backup(force=True)                # one round at a time
    win._bak_thread.join(60)
    win._backup_poll()
    assert app_mod.BACKUP_STATE["error"] is None and app_mod.BACKUP_STATE["copy_error"] is None
    assert backup.auto_backups(db.backups_dir)
    assert backup.auto_backups(str(usb / backup.COPY_DIR / backup.BAK_DIR))
    page = win.pages["settings"]
    page.show_backups()
    assert "Newest backup" in page.bak_lbl.text() and backup.COPY_DIR in page.copy_lbl.text()


def test_a_missing_second_drive_is_reported_once(win, monkeypatch, tmp_path_factory):
    from wspstaff import app as app_mod
    gone = str(tmp_path_factory.mktemp("usb") / "unplugged")
    monkeypatch.setattr(app_mod, "copy_folder", lambda: gone)
    monkeypatch.setattr(app_mod, "BACKUP_STATE", {"error": None, "copy_error": None, "copy_mono": None, "at": None})
    toasts = []
    monkeypatch.setattr(win, "toast", lambda msg, **k: toasts.append(msg))
    for _ in range(3):
        win.auto_backup(copy=True)
        win._bak_thread.join(60)
        win._backup_poll()
    assert app_mod.BACKUP_STATE["copy_error"] and len(toasts) == 1
    tried = app_mod.BACKUP_STATE["copy_mono"]
    assert win.auto_backup()                              # the check every 15 minutes
    win._bak_thread.join(60)
    win._backup_poll()
    assert len(toasts) == 1 and app_mod.BACKUP_STATE["copy_mono"] == tried      # no new try before an hour
