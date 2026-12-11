"""Automatic backups of the data, so nothing is lost if the PC, the disk or the shared folder fails, or a mistake
has to be undone.

* A backup of the database is made when the program starts, every few hours while it is open and when it closes
  (one file per day: later backups of the same day replace that day's file).
* Each backup is checked before it is kept: it is opened, SQLite checks every page of it, and the staff and users
  are read from it. A backup that fails the check is not kept, and the earlier good ones are not removed.
* Kept in 'WSP Staff Backups' next to the database: the backups of the last 14 days on which the program was used,
  and the first backup of each month for the last 12 months.
* Before a new version of the program changes the database, a copy of it is kept as it was.
* A second copy on another drive (a USB drive, another disk or a server folder, chosen on each PC in Data &
  Settings): the backups and all documents and letter formats are copied there as well.

Nothing here needs Qt: the functions run on a worker thread while the officer goes on working."""
from __future__ import annotations

import glob
import os
import re
import shutil
import sqlite3
import time
import uuid
from datetime import date, datetime

BAK_DIR = "WSP Staff Backups"
BAK_PREFIX = "WSP Staff auto-backup "
DOC_DIR = "WSP Staff Documents"
TPL_DIR = "WSP Staff Letter Templates"
COPY_DIR = "WSP Staff - second copy"
EVERY_HOURS = 4              # a new backup when the newest one is older than this
KEEP_DAYS = 14
KEEP_MONTHS = 12
OLD_AFTER_DAYS = 2           # Data & Settings warns when the newest backup is older than this

_DAY = re.compile(r"(\d{4})-(\d{2})-(\d{2})\.db$")


class BackupError(Exception):
    pass


def backups_dir(db_path: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(db_path)), BAK_DIR)


def _day(path: str) -> date | None:
    m = _DAY.search(os.path.basename(path))
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:
        return None


def auto_backups(bdir: str) -> list[str]:
    """The daily backups in `bdir`, oldest first."""
    return sorted((f for f in glob.glob(os.path.join(bdir, BAK_PREFIX + "*.db")) if _day(f)), key=_day)


def newest(bdir: str) -> tuple[str | None, datetime | None]:
    """The newest backup of any kind in `bdir` (daily, before an update or restore, or made with 'Back up now')
    and when it was made."""
    best = None
    for f in glob.glob(os.path.join(bdir, "*.db")):
        try:
            t = os.path.getmtime(f)
        except OSError:
            continue
        if best is None or t > best[1]:
            best = (f, t)
    return (best[0], datetime.fromtimestamp(best[1])) if best else (None, None)


def age_hours(bdir: str) -> float | None:
    _f, when = newest(bdir)
    return None if when is None else (datetime.now() - when).total_seconds() / 3600


def verify(path: str) -> dict:
    """Opens the file and checks it. Raises BackupError when it is not a sound WSP Staff database; returns the
    number of staff and users in it."""
    try:
        con = sqlite3.connect(path, timeout=5)
    except sqlite3.Error as e:
        raise BackupError(f"The backup could not be opened: {e}") from e
    try:
        res = [r[0] for r in con.execute("PRAGMA quick_check").fetchall()]
        if res != ["ok"]:
            raise BackupError("The backup is damaged: " + "; ".join(str(r) for r in res[:3]))
        return {"staff": con.execute("SELECT COUNT(*) FROM employees").fetchone()[0],
                "users": con.execute("SELECT COUNT(*) FROM users").fetchone()[0]}
    except sqlite3.Error as e:
        raise BackupError(f"The backup could not be read: {e}") from e
    finally:
        con.close()


def _copy_db(db_path: str, dest: str):
    """A consistent copy of the database (also while others are using it), checked, then put in place in one step
    so that an existing file is never left half written."""
    tmp = f"{dest}.{uuid.uuid4().hex[:8]}.part"
    try:
        src = sqlite3.connect(db_path, timeout=20)
        try:
            bk = sqlite3.connect(tmp)
            try:
                src.backup(bk)
            finally:
                bk.close()
        finally:
            src.close()
        verify(tmp)
        os.replace(tmp, dest)
    except sqlite3.Error as e:
        raise BackupError(f"The database could not be copied: {e}") from e
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def make_backup(db_path: str, name: str | None = None) -> str:
    """Makes and checks a backup in the backups folder; returns its path. Raises BackupError (or OSError)."""
    bdir = backups_dir(db_path)
    os.makedirs(bdir, exist_ok=True)
    dest = os.path.join(bdir, name or f"{BAK_PREFIX}{date.today():%Y-%m-%d}.db")
    _copy_db(db_path, dest)
    if not name:
        prune(bdir)
    _clear_parts(bdir)
    return dest


def before_update(db_path: str, version: str) -> str | None:
    """A copy of the database as it was, made before a newer version of the program changes it."""
    if not os.path.exists(db_path) or os.path.getsize(db_path) == 0:
        return None
    return make_backup(db_path, f"WSP Staff before version {version} {datetime.now():%Y-%m-%d %H%M%S}.db")


def prune(bdir: str, keep_days: int = KEEP_DAYS, keep_months: int = KEEP_MONTHS) -> list[str]:
    """Removes daily backups no longer needed: kept are the newest `keep_days` and the first one of each of the
    last `keep_months` months. Other backups (before an update or a restore) are never removed here."""
    files = auto_backups(bdir)
    keep = set(files[-keep_days:]) if keep_days else set()
    first_of_month = {}
    for f in files:                                   # oldest first: the first one of each month stays
        d = _day(f)
        first_of_month.setdefault((d.year, d.month), f)
    for ym in sorted(first_of_month)[-keep_months:] if keep_months else []:
        keep.add(first_of_month[ym])
    gone = []
    for f in files:
        if f not in keep:
            try:
                os.remove(f)
                gone.append(f)
            except OSError:
                pass
    return gone


def _clear_parts(folder: str, hours: float = 12):
    """Half-written files left by a program that was stopped while copying."""
    for f in glob.glob(os.path.join(folder, "*.part")):
        try:
            if time.time() - os.path.getmtime(f) > hours * 3600:
                os.remove(f)
        except OSError:
            pass


def _copy_file(src: str, dest: str) -> bool:
    """Copies when the copy is missing or differs. True when it copied."""
    try:
        s = os.stat(src)
        d = os.stat(dest)
        if d.st_size == s.st_size and d.st_mtime >= s.st_mtime - 2:
            return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = f"{dest}.{uuid.uuid4().hex[:8]}.part"
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return True


def mirror(src_dir: str, dest_dir: str) -> int:
    """Copies the new and changed files of `src_dir` into `dest_dir`. Nothing is removed from the copy (a file
    removed by mistake can then still be found there). Returns how many files were copied."""
    n = 0
    if not os.path.isdir(src_dir):
        return 0
    for root, _dirs, files in os.walk(src_dir):
        rel = os.path.relpath(root, src_dir)
        for f in files:
            if f.endswith(".part"):
                continue
            if _copy_file(os.path.join(root, f), os.path.normpath(os.path.join(dest_dir, rel, f))):
                n += 1
    return n


README = """This folder is a second copy of the WSP Project Staff data, kept by the program on its own.

  WSP Staff Backups         – backups of the database (staff, projects, requests, letters, users).
                              Each one was checked when it was made.
  WSP Staff Documents       – the scanned documents and saved letters.
  WSP Staff Letter Templates – the uploaded letter formats.

To use it after a failure: copy these three folders next to the database (or to a new folder), then in the
program use Data & Settings -> Restore from a backup and choose the newest backup in 'WSP Staff Backups'.
Files removed in the program are not removed from this copy.
"""


def copy_to(db_path: str, folder: str, files: bool = True) -> dict:
    """The second copy: the newest checked backups and (with `files`) the documents and letter formats, into
    '<folder>/WSP Staff - second copy'. Returns what was copied. Raises OSError / BackupError."""
    if not folder or not os.path.isdir(folder):
        raise BackupError(f"The second-copy folder {folder or ''} cannot be reached (is the drive connected?).")
    if is_inside(folder, db_path):
        raise BackupError("The second copy must be on another drive, not in the folder of the database.")
    root = os.path.join(folder, COPY_DIR)
    src_bak, dest_bak = backups_dir(db_path), os.path.join(root, BAK_DIR)
    os.makedirs(dest_bak, exist_ok=True)
    out = {"backups": 0, "files": 0}
    for f in glob.glob(os.path.join(src_bak, "*.db")):
        if _copy_file(f, os.path.join(dest_bak, os.path.basename(f))):
            out["backups"] += 1
    prune(dest_bak)
    _clear_parts(dest_bak)
    if files:
        base = os.path.dirname(os.path.abspath(db_path))
        for sub in (DOC_DIR, TPL_DIR):
            out["files"] += mirror(os.path.join(base, sub), os.path.join(root, sub))
    try:
        with open(os.path.join(root, "READ ME.txt"), "w", encoding="utf-8") as fh:
            fh.write(README)
    except OSError:
        pass
    return out


def is_inside(folder: str, db_path: str) -> bool:
    """True when `folder` is the database folder or inside it (no use as a second copy)."""
    a = os.path.normcase(os.path.abspath(folder))
    b = os.path.normcase(os.path.dirname(os.path.abspath(db_path)))
    return a == b or a.startswith(b + os.sep)


def run(db_path: str, copy_folder: str | None = None, force: bool = False, files: bool = True,
        every_hours: float = EVERY_HOURS) -> dict:
    """One round: a backup when the newest is older than `every_hours` (or `force`), then the second copy.
    Never raises: the result says what happened ({made, copied, error, copy_error})."""
    res = {"made": None, "copied": None, "error": None, "copy_error": None, "at": datetime.now()}
    try:
        age = age_hours(backups_dir(db_path))
        if force or age is None or age >= every_hours:
            res["made"] = make_backup(db_path)
    except Exception as e:  # noqa: BLE001 – reported to the officer, never stops the program
        res["error"] = str(e) or e.__class__.__name__
    if copy_folder:
        try:
            res["copied"] = copy_to(db_path, copy_folder, files=files)
        except Exception as e:  # noqa: BLE001
            res["copy_error"] = str(e) or e.__class__.__name__
    return res
