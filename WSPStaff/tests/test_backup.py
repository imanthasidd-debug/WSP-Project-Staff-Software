"""Automatic backups: made, checked, thinned out, copied to a second drive, and made before an update.
Fictitious staff only."""
import os
import sqlite3
from datetime import date, timedelta

import pytest

from wspstaff import backup


def _damage(path):
    """Overwrite everything after the first page (as a failing disk would)."""
    size = os.path.getsize(path)
    assert size > 8192
    with open(path, "r+b") as f:
        f.seek(4096)
        f.write(bytes((i * 37) % 251 for i in range(size - 4096)))


def _staff(db, n=3):
    for i in range(n):
        db.save_employee({"emp_no": f"99001{i:02d}", "name": f"SAMPLE {i}", "designation": "Driver"})


def test_backup_is_made_and_checked(db):
    _staff(db)
    path = backup.make_backup(db.path)
    assert os.path.basename(path) == f"{backup.BAK_PREFIX}{date.today():%Y-%m-%d}.db"
    assert backup.verify(path) == {"staff": 3, "users": 5}
    assert not [f for f in os.listdir(backup.backups_dir(db.path)) if f.endswith(".part")]
    db.save_employee({"emp_no": "9900199", "name": "SAMPLE 9", "designation": "Driver"})
    assert backup.verify(backup.make_backup(db.path))["staff"] == 4      # the day's file holds the latest data


def test_a_damaged_backup_is_not_kept(db, tmp_path):
    _staff(db, 40)
    good = backup.make_backup(db.path)
    bad = tmp_path / "copy.db"
    bad.write_bytes(open(db.path, "rb").read())
    _damage(bad)
    with pytest.raises(backup.BackupError):
        backup.verify(str(bad))
    (tmp_path / "not a database.db").write_text("x")
    with pytest.raises(backup.BackupError):
        backup.verify(str(tmp_path / "not a database.db"))
    db.close()                                             # the data itself is damaged now
    _damage(db.path)
    before = open(good, "rb").read()
    with pytest.raises(backup.BackupError):
        backup.make_backup(db.path)
    assert open(good, "rb").read() == before               # the last good backup is left as it was


def test_old_backups_are_thinned_out(tmp_path):
    bdir = tmp_path / backup.BAK_DIR
    bdir.mkdir()
    start = date(2025, 1, 1)
    days = [start + timedelta(days=i) for i in range(0, 600, 3)]
    for d in days:
        (bdir / f"{backup.BAK_PREFIX}{d:%Y-%m-%d}.db").write_bytes(b"x")
    (bdir / "WSP Staff before version 1.3.1 2025-01-01 101010.db").write_bytes(b"x")
    backup.prune(str(bdir))
    left = sorted(backup._day(f) for f in backup.auto_backups(str(bdir)))
    newest = days[-14:]
    firsts = {}
    for d in days:
        firsts.setdefault((d.year, d.month), d)
    months = [firsts[k] for k in sorted(firsts)[-12:]]
    assert left == sorted(set(newest) | set(months))
    assert (bdir / "WSP Staff before version 1.3.1 2025-01-01 101010.db").exists()     # never thinned out


def test_a_round_skips_when_the_newest_backup_is_recent(db):
    r = backup.run(db.path)
    assert r["made"] and not r["error"]
    assert backup.run(db.path)["made"] is None            # made a moment ago
    assert backup.run(db.path, force=True)["made"]
    r = backup.run(os.path.join(os.path.dirname(db.path), "missing", "none.db"), force=True)
    assert r["error"] and r["made"] is None               # reported, never raised


def test_second_copy_has_backups_documents_and_formats(db, tmp_path_factory):
    base = os.path.dirname(db.path)
    os.makedirs(os.path.join(base, backup.DOC_DIR, "employee", "1"))
    open(os.path.join(base, backup.DOC_DIR, "employee", "1", "scan.pdf"), "wb").write(b"%PDF sample")
    os.makedirs(os.path.join(base, backup.TPL_DIR))
    open(os.path.join(base, backup.TPL_DIR, "format.docx"), "wb").write(b"docx sample")
    backup.make_backup(db.path)
    usb = tmp_path_factory.mktemp("usb")
    out = backup.copy_to(db.path, str(usb))
    root = usb / backup.COPY_DIR
    assert out == {"backups": 1, "files": 2}
    assert (root / backup.DOC_DIR / "employee" / "1" / "scan.pdf").read_bytes() == b"%PDF sample"
    assert (root / backup.TPL_DIR / "format.docx").exists() and (root / "READ ME.txt").exists()
    assert backup.copy_to(db.path, str(usb)) == {"backups": 0, "files": 0}        # only what is new or changed
    os.remove(os.path.join(base, backup.DOC_DIR, "employee", "1", "scan.pdf"))
    backup.copy_to(db.path, str(usb))
    assert (root / backup.DOC_DIR / "employee" / "1" / "scan.pdf").exists()       # a removed file stays in the copy
    with pytest.raises(backup.BackupError):
        backup.copy_to(db.path, base)                                              # not next to the data
    with pytest.raises(backup.BackupError):
        backup.copy_to(db.path, str(usb / "unplugged"))


def test_a_copy_is_kept_before_a_newer_version_changes_the_data(tmp_path, monkeypatch):
    from wspstaff import db as dbmod
    path = str(tmp_path / "WSP Staff.db")
    d = dbmod.Database(path)
    assert d.update_backup is None                         # a new database: nothing to keep
    d.save_employee({"emp_no": "9900201", "name": "SAMPLE", "designation": "Driver"})
    d.close()
    d = dbmod.Database(path)
    assert d.update_backup is None                         # the same version again
    d.close()
    monkeypatch.setattr(dbmod, "VERSION", "99.0.0")
    d = dbmod.Database(path)
    assert d.update_backup and "before version 99.0.0" in d.update_backup
    assert backup.verify(d.update_backup)["staff"] == 1
    assert d.get_meta("app_version_max") == "99.0.0"
    d.close()
    monkeypatch.setattr(dbmod, "VERSION", "98.0.0")        # an older PC opening it does not make one
    d = dbmod.Database(path)
    assert d.update_backup is None and d.get_meta("app_version_max") == "99.0.0"
    d.close()


def test_restore_checks_the_backup_and_keeps_the_present_data(db, tmp_path):
    _staff(db, 30)
    good = backup.make_backup(db.path)
    db.save_employee({"emp_no": "9900301", "name": "LATER", "designation": "Driver"})
    bad = tmp_path / "bad.db"
    bad.write_bytes(open(good, "rb").read())
    _damage(bad)
    with pytest.raises(Exception):
        db.restore_from(str(bad))
    assert db.counts()["employees"] == 31                  # nothing changed
    safety = db.restore_from(good)
    assert db.counts()["employees"] == 30
    con = sqlite3.connect(safety)
    assert con.execute("SELECT COUNT(*) FROM employees").fetchone()[0] == 31
    con.close()
