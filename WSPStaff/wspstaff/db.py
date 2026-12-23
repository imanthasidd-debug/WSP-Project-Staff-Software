"""SQLite persistence: staff, projects, Cabinet decisions, approved cadre, circulars, contract
history, extension requests (with their approval trail), documents, users and the audit log.

One database file. It can live on the PC (%LOCALAPPDATA%) or on a shared office folder so a
whole HR section works on the same data; documents and automatic backups are kept in folders
next to it. SQLite's default rollback journal is used (not WAL), which is the safe choice on
Windows network shares."""
from __future__ import annotations

import functools
import hashlib
import json
import os
import secrets
import shutil
import logging
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from . import backup, logic
from .theme import VERSION

SCHEMA_VERSION = 2
DOC_DIR = backup.DOC_DIR
BAK_DIR = backup.BAK_DIR
BAK_PREFIX = backup.BAK_PREFIX
LOG = logging.getLogger("wspstaff")

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE COLLATE NOCASE, full_name TEXT,
    designation TEXT, level INTEGER NOT NULL DEFAULT 1, scope TEXT, salt TEXT, pw_hash TEXT,
    must_change INTEGER DEFAULT 0, active INTEGER DEFAULT 1, failed INTEGER DEFAULT 0, locked_until TEXT,
    created_at TEXT, last_login TEXT
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT, cost_centre TEXT, name TEXT NOT NULL, short_name TEXT,
    category TEXT, funding TEXT, director TEXT, start_date TEXT, closing_date TEXT, closing_source TEXT,
    status TEXT DEFAULT 'Ongoing', notes TEXT, created_at TEXT, updated_at TEXT, updated_by TEXT,
    name_si TEXT, short_name_si TEXT
);
CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT, emp_no TEXT, title TEXT, name TEXT NOT NULL, full_name TEXT,
    designation TEXT, nic TEXT, dob TEXT, gender TEXT, project_id INTEGER, work_place TEXT, pmu_om TEXT,
    personal_file_no TEXT, appointment_basis TEXT, salary_scale TEXT, salary REAL, current_salary REAL,
    appointment_date TEXT, duty_report_date TEXT, contract_end TEXT, status TEXT DEFAULT 'Active',
    status_date TEXT, status_note TEXT, mobile TEXT, email TEXT, address TEXT, qualifications TEXT,
    notes TEXT, created_at TEXT, updated_at TEXT, updated_by TEXT, deleted INTEGER DEFAULT 0,
    name_si TEXT, designation_si TEXT
);
CREATE INDEX IF NOT EXISTS ix_emp_project ON employees(project_id);
CREATE INDEX IF NOT EXISTS ix_emp_no ON employees(emp_no);
CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER NOT NULL, kind TEXT, start_date TEXT,
    end_date TEXT, salary REAL, salary_scale TEXT, letter_no TEXT, letter_date TEXT, approval_ref TEXT,
    extension_id INTEGER, notes TEXT, created_at TEXT, created_by TEXT
);
CREATE INDEX IF NOT EXISTS ix_contracts_emp ON contracts(employee_id);
CREATE TABLE IF NOT EXISTS cabinet (
    id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, ref_no TEXT, decision_date TEXT,
    subject TEXT, approved_until TEXT, approved_cost TEXT, notes TEXT, created_at TEXT, updated_at TEXT,
    updated_by TEXT
);
CREATE TABLE IF NOT EXISTS cadre (
    id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, designation TEXT, approved INTEGER,
    approval_ref TEXT, approval_date TEXT, valid_until TEXT, notes TEXT, updated_at TEXT, updated_by TEXT
);
CREATE TABLE IF NOT EXISTS circulars (
    id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT, issued_by TEXT, issue_date TEXT, subject TEXT,
    category TEXT, status TEXT DEFAULT 'In force', superseded_by TEXT, project_ids TEXT, summary TEXT,
    created_at TEXT, updated_at TEXT, updated_by TEXT
);
CREATE TABLE IF NOT EXISTS extensions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ref_no TEXT UNIQUE, batch_ref TEXT, employee_id INTEGER NOT NULL,
    current_end TEXT, start_date TEXT, end_date TEXT, approved_end TEXT, salary REAL, salary_scale TEXT,
    performance TEXT, justification TEXT, cabinet_id INTEGER, circular_ids TEXT, warnings TEXT,
    status TEXT DEFAULT 'Draft', letter_no TEXT, letter_date TEXT,
    created_by TEXT, created_at TEXT, submitted_by TEXT, submitted_at TEXT, recommended_by TEXT,
    recommended_at TEXT, approved_by TEXT, approved_at TEXT, updated_at TEXT, updated_by TEXT,
    request_from TEXT, request_ref TEXT, request_date TEXT, request_text TEXT, request_doc_id INTEGER
);
CREATE INDEX IF NOT EXISTS ix_ext_emp ON extensions(employee_id);
CREATE TABLE IF NOT EXISTS ext_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, extension_id INTEGER, ts TEXT, user TEXT, level INTEGER,
    action TEXT, from_status TEXT, to_status TEXT, remarks TEXT
);
CREATE INDEX IF NOT EXISTS ix_extact ON ext_actions(extension_id);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_type TEXT, owner_id INTEGER, doc_type TEXT, title TEXT,
    filename TEXT, stored TEXT, size INTEGER, sha256 TEXT, added_at TEXT, added_by TEXT
);
CREATE INDEX IF NOT EXISTS ix_docs_owner ON documents(owner_type, owner_id);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, user TEXT, action TEXT, entity TEXT, entity_id INTEGER,
    details TEXT
);
CREATE INDEX IF NOT EXISTS ix_audit_entity ON audit(entity, entity_id);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, kind TEXT, title TEXT, body TEXT, target_user TEXT,
    min_level INTEGER DEFAULT 1, project_id INTEGER, link_type TEXT, link_id INTEGER, link_ids TEXT,
    dedup TEXT UNIQUE, created_by TEXT
);
CREATE TABLE IF NOT EXISTS alert_keys (dedup TEXT PRIMARY KEY, ts TEXT);
CREATE INDEX IF NOT EXISTS ix_notif_ts ON notifications(ts);
CREATE TABLE IF NOT EXISTS notif_reads (
    notification_id INTEGER, username TEXT COLLATE NOCASE, read_at TEXT, PRIMARY KEY (notification_id, username)
);
CREATE TABLE IF NOT EXISTS templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT, letter_type TEXT, name TEXT, filename TEXT, stored TEXT,
    active INTEGER DEFAULT 1, notes TEXT, updated_at TEXT, updated_by TEXT
);
CREATE TABLE IF NOT EXISTS letters (
    id INTEGER PRIMARY KEY AUTOINCREMENT, letter_no TEXT, letter_date TEXT, letter_type TEXT, template TEXT,
    employee_id INTEGER, extension_id INTEGER, subject TEXT, fields TEXT, document_id INTEGER,
    created_by TEXT, created_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_letters_emp ON letters(employee_id);
CREATE TABLE IF NOT EXISTS drafts (
    username TEXT NOT NULL, kind TEXT NOT NULL, key TEXT NOT NULL, title TEXT, data TEXT, saved_at TEXT,
    PRIMARY KEY (username, kind, key)
);
"""

EMP_FIELDS = ["emp_no", "title", "name", "full_name", "designation", "nic", "dob", "gender", "project_id",
              "work_place", "pmu_om", "personal_file_no", "appointment_basis", "salary_scale", "salary",
              "current_salary", "appointment_date", "duty_report_date", "contract_end", "status",
              "status_date", "status_note", "mobile", "email", "address", "qualifications", "notes",
              "name_si", "designation_si"]
EMP_LABELS = {
    "emp_no": "Employee No.", "title": "Title", "name": "Name with initials", "full_name": "Full name",
    "designation": "Designation", "nic": "NIC", "dob": "Date of birth", "gender": "Gender",
    "project_id": "Cost centre / project", "work_place": "Current work place", "pmu_om": "PMU / O&M",
    "personal_file_no": "Personal file No.", "appointment_basis": "Appointment basis",
    "salary_scale": "Salary scale / code", "salary": "Salary at recruitment", "current_salary": "Present salary",
    "appointment_date": "Appointment date", "duty_report_date": "Duty report date",
    "contract_end": "Contract valid until", "status": "Status", "status_date": "Status date",
    "status_note": "Status note", "mobile": "Mobile", "email": "E-mail", "address": "Address",
    "qualifications": "Qualifications", "notes": "Notes",
    "name_si": "Name in Sinhala", "designation_si": "Designation in Sinhala",
    "short_name_si": "Short name in Sinhala",
    "request_from": "Requested by", "request_ref": "Request letter No.", "request_date": "Request letter date",
    "request_text": "Request",
}
DATE_FIELDS = {"dob", "appointment_date", "duty_report_date", "contract_end", "status_date", "start_date",
               "closing_date", "decision_date", "approved_until", "approval_date", "valid_until", "issue_date",
               "end_date", "letter_date", "current_end", "approved_end", "request_date"}
MONEY_FIELDS = {"salary", "current_salary"}
PROJECT_FIELDS = ["cost_centre", "name", "short_name", "category", "funding", "director", "start_date",
                  "closing_date", "closing_source", "status", "notes", "name_si", "short_name_si"]
# columns added after the first release: (table, column) – added to older databases when they are opened
ADDED_COLUMNS = [("employees", "name_si"), ("employees", "designation_si"), ("projects", "name_si"),
                 ("projects", "short_name_si"),
                 # the Project Director's request for an extension (1.3.0)
                 ("extensions", "request_from"), ("extensions", "request_ref"), ("extensions", "request_date"),
                 ("extensions", "request_text"), ("extensions", "request_doc_id", "INTEGER")]
CABINET_FIELDS = ["project_id", "ref_no", "decision_date", "subject", "approved_until", "approved_cost", "notes"]
CADRE_FIELDS = ["project_id", "designation", "approved", "approval_ref", "approval_date", "valid_until", "notes"]
CIRCULAR_FIELDS = ["number", "issued_by", "issue_date", "subject", "category", "status", "superseded_by",
                   "project_ids", "summary"]
EXT_EDIT_FIELDS = ["start_date", "end_date", "salary", "salary_scale", "performance", "justification",
                   "cabinet_id", "circular_ids", "warnings", "batch_ref",
                   "request_from", "request_ref", "request_date", "request_text"]


class ConflictError(Exception):
    """The record was changed by someone else since it was opened."""


class AccessError(Exception):
    """The signed-in user's authority level does not allow this."""


def _now():
    return datetime.now().isoformat(timespec="seconds")


def hash_password(pw: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()


def _clean_value(k, v):
    if isinstance(v, str):
        v = v.strip() or None
    if v is None:
        return None
    if k in DATE_FIELDS:
        return logic.iso(v)
    if k in MONEY_FIELDS:
        return logic.to_num(v)
    return v


def _ver(v) -> tuple:
    try:
        return tuple(int(x) for x in str(v).split("."))
    except (TypeError, ValueError):
        return (0,)


def _one_change(fn):
    """For methods that change the data: all of it is saved, or nothing (see Database.change)."""
    @functools.wraps(fn)
    def run(self, *args, **kw):
        with self.change(kw.get("commit", True)):
            return fn(self, *args, **kw)
    return run


class Database:
    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.update_backup = self._backup_before_update()
        self.conn = sqlite3.connect(self.path, timeout=20)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=OFF")
        self.user = "system"          # set after sign-in
        self.level = 5
        self._prepare()

    def _prepare(self):
        """Creates the tables of a new file, or brings an older one (also a restored backup) up to date."""
        self.conn.executescript(SCHEMA)
        if not self.get_meta("schema_version"):
            self.set_meta("schema_version", SCHEMA_VERSION, commit=False)
            self.set_meta("created_at", _now(), commit=False)
        else:
            self._migrate()
        if _ver(VERSION) > _ver(self.get_meta("app_version_max")):
            self.set_meta("app_version_max", VERSION, commit=False)
        self.conn.commit()

    @contextmanager
    def change(self, commit=True):
        """A change to the data that is saved as a whole or not at all. No other PC can write between its first read
        and its last write; when something fails everything is undone, so that a failed change never stays open (it
        would lock a shared database for the others and stop the automatic drafts). Inside a larger change it is
        part of that one. With commit=False the caller saves it."""
        if self.conn.in_transaction:
            yield
            return
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
            if commit and self.conn.in_transaction:
                self.conn.commit()
        except BaseException:
            if self.conn.in_transaction:
                self.conn.rollback()
            raise

    def _backup_before_update(self) -> str | None:
        """The first time a newer version of the program opens a database, a copy of it is kept as it was."""
        if not os.path.exists(self.path) or os.path.getsize(self.path) == 0:
            return None
        try:
            con = sqlite3.connect(self.path, timeout=20)
            try:
                if not con.execute("SELECT 1 FROM sqlite_master WHERE name='employees'").fetchone():
                    return None
                r = con.execute("SELECT value FROM meta WHERE key='app_version_max'").fetchone()
            finally:
                con.close()
        except sqlite3.Error:
            r = None
        if _ver(VERSION) <= _ver(r[0] if r else None):
            return None
        try:
            return backup.before_update(self.path, VERSION)
        except Exception:  # noqa: BLE001 – the program still opens; the daily backups go on
            LOG.exception("The copy before the update could not be made")
            return None

    def _migrate(self):
        """Bring a database made by an older version up to date (other PCs may still run the older version)."""
        for table, col, *kind in ADDED_COLUMNS:
            have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            if col not in have:
                try:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind[0] if kind else 'TEXT'}")
                except sqlite3.OperationalError as e:      # another PC added it at the same moment
                    if "duplicate column" not in str(e).lower():
                        raise
        if int(self.get_meta("schema_version") or 1) < 2:
            from .letters import RENAMED_TYPES
            for old, new in RENAMED_TYPES.items():
                for table, col in (("letters", "letter_type"), ("templates", "letter_type"), ("documents", "doc_type")):
                    self.conn.execute(f"UPDATE {table} SET {col}=? WHERE {col}=?", (new, old))
            self.set_meta("schema_version", SCHEMA_VERSION, commit=False)

    # ------------------------------------------------------------------ connection
    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def reconnect(self) -> bool:
        """Re-open the file (after Windows sleep a network-share handle can go stale)."""
        try:
            new = sqlite3.connect(self.path, timeout=20)
            new.row_factory = sqlite3.Row
            new.execute("SELECT 1 FROM meta LIMIT 1").fetchall()
        except Exception:
            return False
        old, self.conn = self.conn, new
        try:
            old.close()
        except Exception:
            pass
        return True

    @property
    def folder(self):
        return os.path.dirname(self.path)

    def data_version(self) -> int:
        """Changes whenever *another* connection (another PC) commits."""
        try:
            return self.conn.execute("PRAGMA data_version").fetchone()[0]
        except sqlite3.Error:
            return -1

    def set_session(self, username: str, level: int):
        self.user, self.level = username, int(level)

    def require(self, action: str):
        if not logic.can(self.level, action):
            raise AccessError(f"Your authority level ({logic.ROLES.get(self.level, self.level)}) does not allow this.")

    def _rows(self, sql, args=()):
        return [dict(r) for r in self.conn.execute(sql, args)]

    def _one(self, sql, args=()):
        r = self.conn.execute(sql, args).fetchone()
        return dict(r) if r else None

    # ------------------------------------------------------------------ meta / rules
    def get_meta(self, key, default=None):
        r = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    @_one_change
    def set_meta(self, key, value, commit=True):
        self.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)",
                          (key, "" if value is None else str(value)))

    def rules(self) -> dict:
        out = dict(logic.DEFAULT_RULES)
        for k in out:
            v = self.get_meta(f"rule_{k}")
            if v not in (None, ""):
                try:
                    out[k] = int(v)
                except ValueError:
                    pass
        return out

    @_one_change
    def set_rules(self, rules: dict):
        self.require("settings")
        old = self.rules()
        changes = [f"{k}: {old.get(k)} → {v}" for k, v in rules.items() if k in old and int(v) != int(old[k])]
        for k, v in rules.items():
            if k in logic.DEFAULT_RULES:
                self.set_meta(f"rule_{k}", int(v), commit=False)
        if changes:
            self.audit("Rules changed", "settings", None, "\n".join(changes), commit=False)

    # ------------------------------------------------------------------ audit
    @_one_change
    def audit(self, action, entity=None, entity_id=None, details="", commit=True, user=None):
        self.conn.execute("INSERT INTO audit (ts, user, action, entity, entity_id, details) VALUES (?,?,?,?,?,?)",
                          (_now(), user or self.user, action, entity, entity_id, details or ""))

    def list_audit(self, limit=5000, entity=None, entity_id=None) -> list[dict]:
        sql, args = "SELECT * FROM audit", []
        if entity:
            sql += " WHERE entity=?"
            args.append(entity)
            if entity_id is not None:
                sql += " AND entity_id=?"
                args.append(entity_id)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        return self._rows(sql, args)

    def recent_activity(self, limit=12) -> list[dict]:
        return self._rows("SELECT * FROM audit WHERE action NOT IN ('Viewed','Signed in','Signed out','Sign-in failed') "
                          "ORDER BY id DESC LIMIT ?", (limit,))

    def log_view(self, entity, entity_id, label):
        """Who opened which staff record (personal data) – kept for accountability."""
        try:
            self.audit("Viewed", entity, entity_id, label)
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------------ users
    def users_exist(self) -> bool:
        return self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0

    def list_users(self) -> list[dict]:
        return self._rows("SELECT id, username, full_name, designation, level, scope, must_change, active, "
                          "created_at, last_login, locked_until FROM users ORDER BY level DESC, username")

    def get_user(self, uid) -> dict | None:
        return self._one("SELECT id, username, full_name, designation, level, scope, must_change, active, "
                         "last_login FROM users WHERE id=?", (uid,))

    def save_user(self, data: dict, password: str | None = None, first_admin=False) -> int:
        if not first_admin:
            self.require("users")
        uname = (data.get("username") or "").strip()
        if not uname:
            raise ValueError("Enter a user name.")
        level = int(data.get("level") or 1)
        if level not in logic.ROLES:
            raise ValueError("Choose an authority level.")
        uid = data.get("id")
        scope = ",".join(str(int(x)) for x in (data.get("scope") or []) if str(x).strip())
        with self.change():
            if self._one("SELECT id FROM users WHERE username=? AND id<>?", (uname, uid or 0)):
                raise ValueError(f"The user name '{uname}' is already used. Choose another one.")
            if uid:
                old = self.get_user(uid) or {}
                if old.get("level") == 5 and old.get("active") and (level != 5 or not data.get("active", 1)) and self._admins() <= 1:
                    raise ValueError("At least one active System Administrator is needed.")
                self.conn.execute("UPDATE users SET username=?, full_name=?, designation=?, level=?, scope=?, active=? "
                                  "WHERE id=?", (uname, data.get("full_name"), data.get("designation"), level, scope,
                                                 1 if data.get("active", 1) else 0, uid))
                self.audit("User updated", "user", uid, f"{uname}: {logic.ROLES[level]}"
                           + ("" if data.get("active", 1) else " (disabled)"), commit=False)
            else:
                if not password:
                    raise ValueError("A password is needed for a new user.")
                cur = self.conn.execute(
                    "INSERT INTO users (username, full_name, designation, level, scope, active, must_change, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?)", (uname, data.get("full_name"), data.get("designation"), level, scope,
                                                 1, 0 if first_admin else 1, _now()))
                uid = cur.lastrowid
                self.audit("User created", "user", uid, f"{uname}: {logic.ROLES[level]}", commit=False)
            if password:
                self._set_pw(uid, password, must_change=not first_admin and data.get("must_change", True))
        return uid

    def _admins(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM users WHERE level=5 AND active=1").fetchone()[0]

    @staticmethod
    def password_problem(pw: str) -> str | None:
        if len(pw or "") < 8:
            return "The password must have at least 8 characters."
        if pw.isalpha() or pw.isdigit():
            return "Use both letters and numbers in the password."
        return None

    def _set_pw(self, uid, password, must_change=False):
        prob = self.password_problem(password)
        if prob:
            raise ValueError(prob)
        salt = secrets.token_hex(16)
        self.conn.execute("UPDATE users SET salt=?, pw_hash=?, must_change=?, failed=0, locked_until=NULL WHERE id=?",
                          (salt, hash_password(password, salt), 1 if must_change else 0, uid))

    def change_password(self, uid, old: str, new: str):
        r = self.conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not r or not secrets.compare_digest(hash_password(old, r["salt"]), r["pw_hash"]):
            raise ValueError("The present password is not correct.")
        if old == new:
            raise ValueError("Choose a password that is different from the present one.")
        with self.change():
            self._set_pw(uid, new, must_change=False)
            self.audit("Password changed", "user", uid, r["username"], commit=False)

    def reset_password(self, uid, new: str):
        self.require("users")
        with self.change():
            self._set_pw(uid, new, must_change=True)
            self.audit("Password reset", "user", uid, "", commit=False)

    def verify_user(self, username: str, password: str) -> tuple[dict | None, str | None]:
        """(user, None) on success, (None, reason) otherwise. 5 wrong passwords lock the account for 10 minutes."""
        r = self.conn.execute("SELECT * FROM users WHERE username=?", ((username or "").strip(),)).fetchone()
        if not r or not r["salt"]:
            return None, "The user name or password is not correct."
        if not r["active"]:
            return None, "This account is disabled. Contact the System Administrator."
        if r["locked_until"] and r["locked_until"] > _now():
            return None, f"Too many wrong passwords – the account is locked until {r['locked_until'][11:16]}."
        if not secrets.compare_digest(hash_password(password, r["salt"]), r["pw_hash"]):
            failed = (r["failed"] or 0) + 1
            lock = (datetime.now() + timedelta(minutes=10)).isoformat(timespec="seconds") if failed >= 5 else None
            with self.change():
                self.conn.execute("UPDATE users SET failed=?, locked_until=? WHERE id=?",
                                  (0 if lock else failed, lock, r["id"]))
                self.audit("Sign-in failed", "user", r["id"], "account locked for 10 minutes" if lock else "",
                           user=r["username"], commit=False)
            if lock:
                return None, f"Too many wrong passwords – the account is locked until {lock[11:16]}."
            return None, "The user name or password is not correct."
        with self.change():
            self.conn.execute("UPDATE users SET last_login=?, failed=0, locked_until=NULL WHERE id=?", (_now(), r["id"]))
            self.audit("Signed in", "user", r["id"], logic.ROLES.get(r["level"], ""), user=r["username"], commit=False)
        self.set_session(r["username"], r["level"])
        u = {k: r[k] for k in ("id", "username", "full_name", "designation", "level", "scope", "must_change")}
        u["scope_ids"] = scope_ids(r["scope"])
        return u, None

    # ------------------------------------------------------------------ projects
    def list_projects(self) -> list[dict]:
        return self._rows("SELECT * FROM projects ORDER BY name COLLATE NOCASE")

    def get_project(self, pid) -> dict | None:
        return self._one("SELECT * FROM projects WHERE id=?", (pid,))

    def find_project(self, cost_centre=None, name=None) -> dict | None:
        if cost_centre not in (None, ""):
            r = self._one("SELECT * FROM projects WHERE cost_centre=?", (str(cost_centre).strip(),))
            if r:
                return r
        if name:
            return self._one("SELECT * FROM projects WHERE lower(trim(name))=lower(trim(?))", (name,))
        return None

    @staticmethod
    def _still_there(what, row: dict | None, opened_at=None) -> dict:
        """The saved record – unless another officer deleted it, or changed it after it was opened at `opened_at`."""
        if not row:
            raise ConflictError(f"This {what} was deleted by another officer meanwhile.")
        if opened_at and row.get("updated_at") != opened_at:
            raise ConflictError(f"This {what} was changed by {row.get('updated_by') or 'another officer'} after you "
                                "opened it. Close it and open it again to see the change, then make yours.")
        return row

    @_one_change
    def save_project(self, data: dict, commit=True) -> int:
        self.require("edit_projects")
        d = {k: _clean_value(k, data.get(k)) for k in PROJECT_FIELDS if k in data}
        if not (d.get("name") or (data.get("id") and "name" not in d)):
            raise ValueError("Enter the project / cost centre name.")
        if d.get("cost_centre"):
            other = self._one("SELECT id FROM projects WHERE cost_centre=? AND id<>?", (d["cost_centre"], data.get("id") or 0))
            if other:
                raise ValueError(f"Cost centre {d['cost_centre']} is already used by another project.")
        pid = data.get("id")
        if pid:
            old = self._still_there("project", self.get_project(pid))
            changes = _diff(old, d, PROJECT_FIELDS)
            if changes:
                sets = ", ".join(f"{k}=?" for k in d) + ", updated_at=?, updated_by=?"
                self.conn.execute(f"UPDATE projects SET {sets} WHERE id=?", [*d.values(), _now(), self.user, pid])
                self.audit("Project updated", "project", pid, "\n".join(changes), commit=False)
        else:
            cols = list(d) + ["created_at", "updated_at", "updated_by"]
            cur = self.conn.execute(f"INSERT INTO projects ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                                    [*d.values(), _now(), _now(), self.user])
            pid = cur.lastrowid
            self.audit("Project added", "project", pid, d.get("name") or "", commit=False)
        return pid

    def delete_project(self, pid):
        self.require("delete")
        n = self.conn.execute("SELECT COUNT(*) FROM employees WHERE project_id=? AND deleted=0", (pid,)).fetchone()[0]
        if n:
            raise ValueError(f"{n} employee(s) belong to this project. Move them to another project first.")
        p = self.get_project(pid) or {}
        with self.change():
            files = self._delete_docs("project", pid)
            for c in self.list_cabinet(pid):
                files += self._delete_docs("cabinet", c["id"])
            for t in ("cabinet", "cadre"):
                self.conn.execute(f"DELETE FROM {t} WHERE project_id=?", (pid,))
            self.conn.execute("DELETE FROM projects WHERE id=?", (pid,))
            self.audit("Project deleted", "project", pid, p.get("name") or "", commit=False)
        self._park_files(files)

    @_one_change
    def refresh_project_closing(self, pid, commit=True):
        """Project closing date follows the latest Cabinet decision that states an approved end date."""
        r = self._one("SELECT ref_no, approved_until FROM cabinet WHERE project_id=? AND approved_until IS NOT NULL "
                      "ORDER BY approved_until DESC, decision_date DESC LIMIT 1", (pid,))
        if r:
            p = self.get_project(pid) or {}
            if p.get("closing_date") != r["approved_until"]:
                self.conn.execute("UPDATE projects SET closing_date=?, closing_source=?, updated_at=?, updated_by=? "
                                  "WHERE id=?", (r["approved_until"], f"Cabinet decision {r['ref_no'] or ''}".strip(),
                                                 _now(), self.user, pid))
                self.audit("Project closing date", "project", pid,
                           f"{logic.fmt_date(p.get('closing_date')) or '–'} → {logic.fmt_date(r['approved_until'])} "
                           f"(Cabinet decision {r['ref_no'] or ''})", commit=False)

    def _closing_after(self, old: dict):
        """After Cabinet decision `old` was deleted, moved to another project or lost its 'approved until' date: the
        project it set the closing date of follows its other decisions. When there are none the date stays, marked
        to be checked."""
        pid, name = old.get("project_id"), f"Cabinet decision {old.get('ref_no') or ''}".strip()
        p = self.get_project(pid) if pid and old.get("approved_until") else None
        if not p or p.get("closing_source") != name or p.get("closing_date") != old["approved_until"]:
            return
        if self._one("SELECT id FROM cabinet WHERE project_id=? AND approved_until IS NOT NULL", (pid,)):
            self.refresh_project_closing(pid, commit=False)
            return
        note = f"Please check – {name} no longer applies"
        self.conn.execute("UPDATE projects SET closing_source=?, updated_at=?, updated_by=? WHERE id=?",
                          (note, _now(), self.user, pid))
        self.audit("Project closing date", "project", pid,
                   f"{logic.fmt_date(p.get('closing_date'))}: {note}", commit=False)

    # ------------------------------------------------------------------ cabinet decisions
    def list_cabinet(self, project_id=None) -> list[dict]:
        if project_id:
            return self._rows("SELECT * FROM cabinet WHERE project_id=? ORDER BY decision_date DESC, id DESC", (project_id,))
        return self._rows("SELECT * FROM cabinet ORDER BY decision_date DESC, id DESC")

    def get_cabinet(self, cid) -> dict | None:
        return self._one("SELECT * FROM cabinet WHERE id=?", (cid,)) if cid else None

    def save_cabinet(self, data: dict) -> int:
        self.require("edit_library")
        d = {k: _clean_value(k, data.get(k)) for k in CABINET_FIELDS if k in data}
        if not d.get("ref_no") and not d.get("decision_date"):
            raise ValueError("Enter the Cabinet decision number or date.")
        cid = data.get("id")
        with self.change():
            if cid:
                old = self._still_there("Cabinet decision", self.get_cabinet(cid), data.get("updated_at"))
                changes = _diff(old, d, CABINET_FIELDS)
                sets = ", ".join(f"{k}=?" for k in d) + ", updated_at=?, updated_by=?"
                self.conn.execute(f"UPDATE cabinet SET {sets} WHERE id=?", [*d.values(), _now(), self.user, cid])
                if changes:
                    self.audit("Cabinet decision updated", "cabinet", cid, "\n".join(changes), commit=False)
            else:
                cols = list(d) + ["created_at", "updated_at", "updated_by"]
                cur = self.conn.execute(f"INSERT INTO cabinet ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                                        [*d.values(), _now(), _now(), self.user])
                cid = cur.lastrowid
                self.audit("Cabinet decision added", "cabinet", cid, f"{d.get('ref_no') or ''} {d.get('subject') or ''}",
                           commit=False)
                self.notify("library", f"New Cabinet decision {d.get('ref_no') or ''}".strip(),
                            f"{self._project_names().get(d.get('project_id'), 'General')} · {d.get('subject') or ''}",
                            project_id=d.get("project_id"), link_type="cabinet", link_id=cid, commit=False)
            now = self.get_cabinet(cid) or {}
            if now.get("project_id"):
                self.refresh_project_closing(now["project_id"], commit=False)
            if data.get("id") and (now.get("project_id") != old.get("project_id") or not now.get("approved_until")):
                self._closing_after(old)
        return cid

    def delete_cabinet(self, cid):
        self.require("delete")
        c = self.get_cabinet(cid) or {}
        with self.change():
            self.conn.execute("DELETE FROM cabinet WHERE id=?", (cid,))
            files = self._delete_docs("cabinet", cid)
            self.audit("Cabinet decision deleted", "cabinet", cid, c.get("ref_no") or "", commit=False)
            self._closing_after(c)
        self._park_files(files)

    # ------------------------------------------------------------------ approved cadre
    def list_cadre(self, project_id=None) -> list[dict]:
        if project_id:
            return self._rows("SELECT * FROM cadre WHERE project_id=? ORDER BY designation", (project_id,))
        return self._rows("SELECT * FROM cadre ORDER BY project_id, designation")

    def save_cadre(self, data: dict) -> int:
        self.require("edit_projects")
        d = {k: _clean_value(k, data.get(k)) for k in CADRE_FIELDS if k in data}
        if not d.get("designation"):
            raise ValueError("Enter the designation.")
        d["approved"] = int(logic.to_num(d.get("approved")) or 0)
        cid = data.get("id")
        with self.change():
            if cid:
                self._still_there("cadre line", self._one("SELECT * FROM cadre WHERE id=?", (cid,)),
                                  data.get("updated_at"))
                sets = ", ".join(f"{k}=?" for k in d) + ", updated_at=?, updated_by=?"
                self.conn.execute(f"UPDATE cadre SET {sets} WHERE id=?", [*d.values(), _now(), self.user, cid])
                self.audit("Cadre updated", "cadre", cid, f"{d['designation']}: {d['approved']}", commit=False)
            else:
                cols = list(d) + ["updated_at", "updated_by"]
                cur = self.conn.execute(f"INSERT INTO cadre ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                                        [*d.values(), _now(), self.user])
                cid = cur.lastrowid
                self.audit("Cadre added", "cadre", cid, f"{d['designation']}: {d['approved']}", commit=False)
        return cid

    def delete_cadre(self, cid):
        self.require("edit_projects")
        with self.change():
            self.conn.execute("DELETE FROM cadre WHERE id=?", (cid,))
            self.audit("Cadre deleted", "cadre", cid, "", commit=False)

    # ------------------------------------------------------------------ circulars
    def list_circulars(self) -> list[dict]:
        return self._rows("SELECT * FROM circulars ORDER BY issue_date DESC, id DESC")

    def get_circular(self, cid) -> dict | None:
        return self._one("SELECT * FROM circulars WHERE id=?", (cid,))

    def save_circular(self, data: dict) -> int:
        self.require("edit_library")
        d = {k: _clean_value(k, data.get(k)) for k in CIRCULAR_FIELDS if k in data}
        if not d.get("number") and not d.get("subject"):
            raise ValueError("Enter the circular number or subject.")
        if isinstance(data.get("project_ids"), (list, tuple, set)):
            d["project_ids"] = ",".join(str(int(x)) for x in data["project_ids"]) or None
        cid = data.get("id")
        with self.change():
            if cid:
                old = self._still_there("circular", self.get_circular(cid), data.get("updated_at"))
                changes = _diff(old, d, CIRCULAR_FIELDS)
                sets = ", ".join(f"{k}=?" for k in d) + ", updated_at=?, updated_by=?"
                self.conn.execute(f"UPDATE circulars SET {sets} WHERE id=?", [*d.values(), _now(), self.user, cid])
                if changes:
                    self.audit("Circular updated", "circular", cid, "\n".join(changes), commit=False)
            else:
                cols = list(d) + ["created_at", "updated_at", "updated_by"]
                cur = self.conn.execute(f"INSERT INTO circulars ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                                        [*d.values(), _now(), _now(), self.user])
                cid = cur.lastrowid
                self.audit("Circular added", "circular", cid, f"{d.get('number') or ''} {d.get('subject') or ''}",
                           commit=False)
                self.notify("library", f"New circular {d.get('number') or ''}".strip(),
                            f"{d.get('issued_by') or ''} · {d.get('subject') or ''}", link_type="circular", link_id=cid,
                            commit=False)
        return cid

    def delete_circular(self, cid):
        self.require("delete")
        c = self.get_circular(cid) or {}
        with self.change():
            self.conn.execute("DELETE FROM circulars WHERE id=?", (cid,))
            files = self._delete_docs("circular", cid)
            self.audit("Circular deleted", "circular", cid, c.get("number") or "", commit=False)
        self._park_files(files)

    # ------------------------------------------------------------------ employees
    def list_employees(self, include_deleted=False) -> list[dict]:
        sql = "SELECT * FROM employees" + ("" if include_deleted else " WHERE deleted=0")
        return self._rows(sql + " ORDER BY name COLLATE NOCASE")

    def get_employee(self, eid) -> dict | None:
        return self._one("SELECT * FROM employees WHERE id=?", (eid,))

    def find_employee(self, emp_no=None, nic=None, name=None, designation=None) -> dict | None:
        if emp_no:
            r = self._one("SELECT * FROM employees WHERE emp_no=? AND deleted=0", (str(emp_no),))
            if r:
                return r
        if nic:
            norm = logic.nic_key(nic) or str(nic).upper()       # the old and the new number of a person are the same
            for r in self._rows("SELECT * FROM employees WHERE nic IS NOT NULL AND deleted=0"):
                if (logic.nic_key(r["nic"]) or str(r["nic"]).upper()) == norm:
                    return r
        if name:
            rows = self._rows("SELECT * FROM employees WHERE lower(name)=lower(?) AND deleted=0", (name.strip(),))
            if designation:
                rows = [r for r in rows if (r["designation"] or "").lower() == designation.lower()] or rows
            if len(rows) == 1:
                return rows[0]
        return None

    @_one_change
    def save_employee(self, data: dict, expected_updated_at: str | None = None, action=None, commit=True) -> int:
        """Insert (no id) or update. Returns the id. Only keys present in `data` are changed."""
        self.require("edit_staff")
        d = {k: _clean_value(k, data.get(k)) for k in EMP_FIELDS if k in data}
        eid = data.get("id")
        if eid:
            old = self.get_employee(eid)
            if not old:
                raise ValueError("This employee record no longer exists.")
            if expected_updated_at is not None and (old.get("updated_at") or "") != (expected_updated_at or ""):
                raise ConflictError(f"{old.get('updated_by') or 'Another user'} changed this record at "
                                    f"{(old.get('updated_at') or '')[11:16]} while you had it open.")
            if "name" in d and not d["name"]:
                raise ValueError("Enter the employee's name.")
            changes = _diff(old, d, EMP_FIELDS, self._project_names())
            if not changes:
                return eid
            if d.get("emp_no") and str(d["emp_no"]) != str(old.get("emp_no") or ""):
                self._emp_no_free(d["emp_no"], eid)
            sets = ", ".join(f"{k}=?" for k in d) + ", updated_at=?, updated_by=?"
            self.conn.execute(f"UPDATE employees SET {sets} WHERE id=?", [*d.values(), _now(), self.user, eid])
            self.audit(action or "Employee updated", "employee", eid, "\n".join(changes), commit=False)
        else:
            if not d.get("name"):
                raise ValueError("Enter the employee's name.")
            d.setdefault("status", "Active")
            if d.get("emp_no"):
                self._emp_no_free(d["emp_no"])
            cols = list(d) + ["created_at", "updated_at", "updated_by"]
            cur = self.conn.execute(f"INSERT INTO employees ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                                    [*d.values(), _now(), _now(), self.user])
            eid = cur.lastrowid
            self.audit(action or "Employee added", "employee", eid,
                       f"{d.get('emp_no') or ''} {d.get('name')} – {d.get('designation') or ''}", commit=False)
            if not action:
                self.notify("staff", f"New appointment: {d.get('name')}",
                            f"{d.get('designation') or ''} · {self._project_names().get(d.get('project_id'), '')}"
                            f" · added by {self.user}", min_level=2, project_id=d.get("project_id"),
                            link_type="employee", link_id=eid, commit=False)
        return eid

    def _emp_no_free(self, emp_no, eid=0):
        other = self._one("SELECT name FROM employees WHERE emp_no=? AND deleted=0 AND id<>?", (str(emp_no), eid))
        if other:
            raise ValueError(f"Employee No. {emp_no} already exists ({other['name']}).")

    def _project_names(self) -> dict:
        return {r[0]: r[1] for r in self.conn.execute("SELECT id, name FROM projects")}

    def delete_employee(self, eid):
        """Soft delete – the record and its history stay in the file for audit."""
        self.require("delete")
        e = self.get_employee(eid) or {}
        with self.change():
            self.close_open_extension(eid, "The staff record was deleted")
            self.conn.execute("UPDATE employees SET deleted=1, updated_at=?, updated_by=? WHERE id=?", (_now(), self.user, eid))
            self.audit("Employee deleted", "employee", eid, f"{e.get('emp_no') or ''} {e.get('name') or ''}", commit=False)

    def sinhala_designation(self, designation) -> str | None:
        """The Sinhala designation most often entered for staff with this (English) designation."""
        if not designation:
            return None
        r = self.conn.execute("SELECT designation_si FROM employees WHERE designation=? COLLATE NOCASE AND "
                              "designation_si IS NOT NULL AND designation_si<>'' AND deleted=0 GROUP BY designation_si "
                              "ORDER BY COUNT(*) DESC LIMIT 1", (designation,)).fetchone()
        return r[0] if r else None

    def salary_scales(self) -> list[str]:
        """Salary scales / codes already used (staff, contracts, extensions), then the PA circular 10/2025 codes."""
        seen = []
        for t in ("employees", "contracts", "extensions"):
            for (v,) in self.conn.execute(f"SELECT DISTINCT salary_scale FROM {t} WHERE salary_scale IS NOT NULL AND "
                                          "salary_scale<>''"):
                if v.strip() and v.strip() not in seen:
                    seen.append(v.strip())
        seen.sort(key=str.lower)
        try:
            from . import circulars
            seen += [c for c in circulars.salary_codes() if c not in seen]
        except Exception:  # noqa: BLE001 – the circular text is optional
            pass
        return seen

    def usual_terms(self, designation, project_id=None) -> dict:
        """The salary scale and salary most often recorded for staff with this designation (the same project
        first) – suggested for a new appointment so they need not be typed."""
        out = {}
        if not designation:
            return out
        for col in ("salary_scale", "current_salary", "salary"):
            for where, args in ((" AND project_id=?", (project_id,)), ("", ())):
                if where and not project_id:
                    continue
                r = self.conn.execute(f"SELECT {col} FROM employees WHERE designation=? COLLATE NOCASE AND deleted=0 "
                                      f"AND {col} IS NOT NULL AND {col}<>''{where} GROUP BY {col} "
                                      "ORDER BY COUNT(*) DESC, MAX(id) DESC LIMIT 1", (designation, *args)).fetchone()
                if r:
                    out[col] = r[0]
                    break
        return out

    def distinct(self, col: str, table="employees") -> list[str]:
        assert col.isidentifier() and table in ("employees", "projects", "cadre", "circulars")
        return [r[0] for r in self.conn.execute(
            f"SELECT DISTINCT {col} FROM {table} WHERE {col} IS NOT NULL AND {col}<>'' ORDER BY {col} COLLATE NOCASE")]

    # ------------------------------------------------------------------ contract history
    def list_contracts(self, employee_id=None) -> list[dict]:
        if employee_id:
            return self._rows("SELECT * FROM contracts WHERE employee_id=? ORDER BY start_date, id", (employee_id,))
        return self._rows("SELECT * FROM contracts ORDER BY employee_id, start_date")

    def contract_salaries(self, day: date) -> dict:
        """Staff id → the salary of the extended contract that is in force on `day`, where one was agreed."""
        d = day.isoformat()
        return {r[0]: r[1] for r in self.conn.execute(
            "SELECT employee_id, salary FROM contracts WHERE kind='Extension' AND salary IS NOT NULL AND start_date<=? "
            "AND (end_date IS NULL OR end_date>=?) ORDER BY start_date, id", (d, d))}

    @_one_change
    def add_contract(self, data: dict, update_employee=True, commit=True) -> int:
        self.require("edit_staff")
        f = ["employee_id", "kind", "start_date", "end_date", "salary", "salary_scale", "letter_no", "letter_date",
             "approval_ref", "extension_id", "notes"]
        d = {k: _clean_value(k, data.get(k)) for k in f}
        if not d["employee_id"]:
            raise ValueError("No employee.")
        if d["start_date"] and d["end_date"] and d["end_date"] < d["start_date"]:
            raise ValueError("The end date is before the start date.")
        cid = data.get("id")
        before = (self._one("SELECT end_date FROM contracts WHERE id=?", (cid,)) or {}).get("end_date") if cid else None
        if cid:
            sets = ", ".join(f"{k}=?" for k in d if k != "employee_id")
            self.conn.execute(f"UPDATE contracts SET {sets} WHERE id=?", [v for k, v in d.items() if k != "employee_id"] + [cid])
            self.audit("Contract record updated", "employee", d["employee_id"],
                       f"{d['kind']}: {logic.fmt_date(d['start_date'])} – {logic.fmt_date(d['end_date'])}", commit=False)
        else:
            cols = list(d) + ["created_at", "created_by"]
            cur = self.conn.execute(f"INSERT INTO contracts ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                                    [*d.values(), _now(), self.user])
            cid = cur.lastrowid
            self.audit("Contract record added", "employee", d["employee_id"],
                       f"{d['kind']}: {logic.fmt_date(d['start_date'])} – {logic.fmt_date(d['end_date'])}", commit=False)
        if update_employee and d["end_date"]:
            latest = self.conn.execute("SELECT MAX(end_date) FROM contracts WHERE employee_id=?",
                                       (d["employee_id"],)).fetchone()[0]
            emp = self.get_employee(d["employee_id"]) or {}
            now = emp.get("contract_end")
            # an earlier contract added to the history does not shorten the present one; only a correction of the
            # very record the present end date came from moves it back
            if latest and (not now or latest > now or (before == now and latest != now)):
                self.save_employee({"id": d["employee_id"], "contract_end": latest}, action="Contract end updated",
                                   commit=False)
        return cid

    def delete_contract(self, cid):
        self.require("delete")
        c = self._one("SELECT * FROM contracts WHERE id=?", (cid,)) or {}
        with self.change():
            self.conn.execute("DELETE FROM contracts WHERE id=?", (cid,))
            self.audit("Contract record deleted", "employee", c.get("employee_id"),
                       f"{c.get('kind')}: {logic.fmt_date(c.get('start_date'))} – {logic.fmt_date(c.get('end_date'))}",
                       commit=False)

    # ------------------------------------------------------------------ extension requests
    def list_extensions(self) -> list[dict]:
        return self._rows("SELECT * FROM extensions ORDER BY id DESC")

    def get_extension(self, xid) -> dict | None:
        return self._one("SELECT * FROM extensions WHERE id=?", (xid,))

    def open_extension_for(self, employee_id, exclude_id=None) -> dict | None:
        q = f"SELECT * FROM extensions WHERE employee_id=? AND status IN ({','.join('?' * len(logic.EXT_OPEN))})"
        args = [employee_id, *logic.EXT_OPEN]
        if exclude_id:
            q += " AND id<>?"
            args.append(exclude_id)
        return self._one(q + " LIMIT 1", args)

    def close_open_extension(self, employee_id, reason: str) -> list[str]:
        """Cancels the open request of a staff member who has left or whose record is deleted (nobody could decide on
        it any more). Returns the reference numbers."""
        self.require("edit_staff")
        done = []
        with self.change():
            while x := self.open_extension_for(employee_id):
                self.conn.execute("UPDATE extensions SET status='Cancelled', updated_at=?, updated_by=? WHERE id=?",
                                  (_now(), self.user, x["id"]))
                self._ext_log(x["id"], "Cancelled", x["status"], "Cancelled", reason)
                self.audit("Extension cancelled", "employee", employee_id, f"{x['ref_no']}: {reason}", commit=False)
                done.append(x["ref_no"])
        return done

    def ext_actions(self, xid) -> list[dict]:
        return self._rows("SELECT * FROM ext_actions WHERE extension_id=? ORDER BY id", (xid,))

    def new_batch_ref(self) -> str:
        refs = [r[0] for r in self.conn.execute("SELECT DISTINCT batch_ref FROM extensions WHERE batch_ref IS NOT NULL")]
        return logic.next_ref("BATCH", refs, date.today().year)

    @_one_change
    def create_extension(self, data: dict, commit=True) -> int:
        self.require("ext_create")
        emp = self.get_employee(data["employee_id"])
        if not emp:
            raise ValueError("Employee not found.")
        if self.open_extension_for(emp["id"]):
            raise ValueError(f"{emp['name']} already has an extension request in progress.")
        refs = [r[0] for r in self.conn.execute("SELECT ref_no FROM extensions")]
        ref = logic.next_ref("EXT", refs, date.today().year)
        d = {k: _clean_value(k, data.get(k)) for k in EXT_EDIT_FIELDS if k in data}
        d["salary"] = logic.to_num(d.get("salary"))
        cols = ["ref_no", "employee_id", "current_end", "status", "created_by", "created_at", "updated_at", "updated_by", *d]
        vals = [ref, emp["id"], emp.get("contract_end"), "Draft", self.user, _now(), _now(), self.user, *d.values()]
        cur = self.conn.execute(f"INSERT INTO extensions ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals)
        xid = cur.lastrowid
        self._ext_log(xid, "Prepared", None, "Draft",
                      f"{logic.fmt_date(d.get('start_date'))} – {logic.fmt_date(d.get('end_date'))}")
        self.audit("Extension prepared", "employee", emp["id"],
                   f"{ref}: {logic.fmt_date(d.get('start_date'))} – {logic.fmt_date(d.get('end_date'))}", commit=False)
        return xid

    @_one_change
    def update_extension(self, xid, data: dict, expected_updated_at=None) -> list[str]:
        self.require("ext_create")
        old = self.get_extension(xid)
        if not old:
            raise ValueError("Request not found.")
        if old["status"] not in ("Draft", "Returned"):
            raise ValueError(f"A request that is '{old['status']}' cannot be changed.")
        if expected_updated_at is not None and old.get("updated_at") != expected_updated_at:
            raise ConflictError(f"{old.get('updated_by')} changed this request while you had it open.")
        d = {k: _clean_value(k, data.get(k)) for k in EXT_EDIT_FIELDS if k in data}
        if "salary" in d:
            d["salary"] = logic.to_num(d["salary"])
        changes = _diff(old, d, EXT_EDIT_FIELDS)
        if changes:
            sets = ", ".join(f"{k}=?" for k in d) + ", updated_at=?, updated_by=?"
            self.conn.execute(f"UPDATE extensions SET {sets} WHERE id=?", [*d.values(), _now(), self.user, xid])
            self._ext_log(xid, "Edited", old["status"], old["status"], "\n".join(changes))
        return changes

    def attach_request_letter(self, xid, src: str) -> int:
        """Saves the scanned request letter (e.g. from the Project Director) in the staff member's documents and links
        it to the request. A letter attached earlier stays in the documents."""
        self.require("ext_create")
        x = self.get_extension(xid)
        if not x:
            raise ValueError("Request not found.")
        if x["status"] not in logic.EXT_OPEN:
            raise ValueError(f"The request is '{x['status']}': the letter it was decided on cannot be changed now. "
                             "Add other letters in the staff member's documents.")
        title = " ".join(t for t in (x["ref_no"], "request letter", x.get("request_ref") or "") if t)
        did = self.add_document("employee", x["employee_id"], src, "Extension request letter", title)
        try:
            with self.change():
                self.conn.execute("UPDATE extensions SET request_doc_id=?, updated_at=?, updated_by=? WHERE id=?",
                                  (did, _now(), self.user, xid))
                self._ext_log(xid, "Request letter attached", x["status"], x["status"], os.path.basename(src))
        except Exception:
            self.delete_document(did)          # not linked: do not leave a stray copy in the documents
            raise
        return did

    def request_letter(self, x: dict | None) -> dict | None:
        """The scanned request letter linked to a request, if it is still in the staff member's documents."""
        if not x or not x.get("request_doc_id"):
            return None
        return next((d for d in self.list_documents("employee", x["employee_id"])
                     if d["id"] == int(x["request_doc_id"])), None)

    def _ext_log(self, xid, action, frm, to, remarks):
        self.conn.execute("INSERT INTO ext_actions (extension_id, ts, user, level, action, from_status, to_status, remarks) "
                          "VALUES (?,?,?,?,?,?,?,?)", (xid, _now(), self.user, self.level, action, frm, to, remarks or ""))

    @_one_change
    def act_extension(self, xid, action: str, remarks: str = "", extra: dict | None = None,
                      expected_updated_at=None, commit=True) -> dict:
        """Moves a request along the workflow. Enforces authority level, allowed transitions and
        separation of duties. Approval writes the contract record and the new contract end date."""
        ext = self.get_extension(xid)
        if not ext:
            raise ValueError("Request not found.")
        if expected_updated_at is not None and ext.get("updated_at") != expected_updated_at:
            raise ConflictError(f"{ext.get('updated_by')} acted on this request while you had it open.")
        rules = self.rules()
        if action not in logic.allowed_actions(ext, self.level, self.user, rules):
            raise AccessError(f"'{logic.ACTIONS.get(action, (action,))[0]}' is not possible for a request that is "
                              f"'{ext['status']}' at your authority level.")
        conflict = logic.sod_conflict(ext, action, self.user, rules)
        if conflict:
            raise AccessError(conflict)
        label, _frm, to, _perm, needs_remarks = logic.ACTIONS[action]
        past = logic.ACTION_PAST[action]
        if action == "submit" and logic.submit_recommends(self.level, rules):
            to, past = "Recommended", "Submitted and recommended"
        if needs_remarks and not (remarks or "").strip():
            raise ValueError("Please give the reason in the remarks.")
        extra = extra or {}
        now = _now()
        emp = self.get_employee(ext["employee_id"]) or {"deleted": 1}
        if action in ("submit", "recommend", "approve") and (emp["deleted"] or (emp["status"] or "Active") != "Active"):
            why = "was deleted" if emp["deleted"] else f"has the status '{emp['status']}'"
            raise ValueError(f"The staff record of {emp.get('name') or 'this request'} {why}: a contract can be extended "
                             "only for active staff. Cancel the request, or correct the staff record first.")
        sets = {"status": to, "updated_at": now, "updated_by": self.user}
        if action == "submit":
            if not ext.get("start_date") or not ext.get("end_date"):
                raise ValueError("Enter the extension period first.")
            sets.update(submitted_by=self.user, submitted_at=now, current_end=emp.get("contract_end"))
            if "warnings" in extra:            # the notes the officer submits it with, for the deciding officers
                sets["warnings"] = extra["warnings"] or None
            if to == "Recommended":       # a Project Director's own request is their recommendation
                sets.update(status=to, recommended_by=self.user, recommended_at=now)
        elif action in ("recommend", "not_recommend"):
            sets.update(recommended_by=self.user, recommended_at=now)
        elif action in ("approve", "reject"):
            sets.update(approved_by=self.user, approved_at=now)
            if action == "approve":
                end = logic.iso(extra.get("approved_end")) or ext["end_date"]
                if end < ext["start_date"]:
                    raise ValueError("The approved end date is before the start date.")
                sets["approved_end"] = end
        elif action == "letter":
            if not (extra.get("letter_no") or "").strip():
                raise ValueError("Enter the letter number.")
            sets.update(letter_no=extra["letter_no"].strip(), letter_date=logic.iso(extra.get("letter_date")) or date.today().isoformat())
        self.conn.execute(f"UPDATE extensions SET {', '.join(f'{k}=?' for k in sets)} WHERE id=?", [*sets.values(), xid])
        detail = remarks or ""
        if action == "approve":
            detail = (f"Approved until {logic.fmt_date(sets['approved_end'])}" +
                      (f" (requested {logic.fmt_date(ext['end_date'])})" if sets["approved_end"] != ext["end_date"] else "")
                      + (f"\n{remarks}" if remarks else ""))
            cab = self.get_cabinet(ext.get("cabinet_id"))
            self.add_contract({"employee_id": ext["employee_id"], "kind": "Extension",
                               "start_date": ext["start_date"], "end_date": sets["approved_end"],
                               "salary": ext.get("salary"), "salary_scale": ext.get("salary_scale"),
                               "approval_ref": f"{ext['ref_no']} approved by {self.user} on {now[:10]}"
                                               + (f"; Cabinet {cab['ref_no']}" if cab and cab.get("ref_no") else ""),
                               "extension_id": xid}, commit=False)
        elif action == "letter":
            detail = f"Letter {sets['letter_no']} dated {logic.fmt_date(sets['letter_date'])}" + (f"\n{remarks}" if remarks else "")
            self.conn.execute("UPDATE contracts SET letter_no=?, letter_date=? WHERE extension_id=?",
                              (sets["letter_no"], sets["letter_date"], xid))
        self._ext_log(xid, past, ext["status"], to, detail)
        self.audit(f"Extension {past.lower()}", "employee", ext["employee_id"],
                   f"{ext['ref_no']}: {detail}".strip(), commit=False)
        self._notify_ext(ext, action, sets, remarks, rules)
        return self.get_extension(xid)

    def _notify_ext(self, ext, action, sets, remarks, rules):
        emp = self.get_employee(ext["employee_id"]) or {}
        who = f"{emp.get('name') or ''} ({emp.get('designation') or ''})"
        period = f"{logic.fmt_date(ext.get('start_date'))} – {logic.fmt_date(sets.get('approved_end') or ext.get('end_date'))}"
        common = dict(project_id=emp.get("project_id"), link_type="extension", link_id=ext["id"], commit=False)
        owners = {u for u in (ext.get("created_by"), ext.get("submitted_by")) if u and u.lower() != self.user.lower()}
        if action == "submit":
            lvl = 3 if int(rules.get("require_recommendation", 1)) and sets.get("status") != "Recommended" else 4
            self.notify("queue", f"{'Recommendation' if lvl == 3 else 'Approval'} needed: {who}",
                        f"{ext['ref_no']} · extension {period} · submitted by {self.user}", min_level=lvl, **common)
        elif action == "recommend":
            self.notify("queue", f"Approval needed: {who}", f"{ext['ref_no']} · extension {period} · recommended by "
                        f"{self.user}", min_level=4, **common)
        elif action in ("approve", "reject", "not_recommend", "return_rec", "return_app", "letter"):
            kind = {"approve": "approved", "letter": "approved"}.get(action, "returned")
            title = {"approve": f"Extension approved: {who}", "reject": f"Extension rejected: {who}",
                     "not_recommend": f"Extension not recommended: {who}", "letter": f"Letter issued: {who}"}.get(
                action, f"Request returned for correction: {who}")
            body = f"{ext['ref_no']} · {period} · by {self.user}" + (f" – {remarks}" if remarks else "")
            if action == "approve":
                body += " · please issue the letter"
            for u in owners:
                self.notify(kind, title, body, target_user=u, **common)

    # ------------------------------------------------------------------ documents
    @property
    def documents_dir(self):
        return os.path.join(self.folder, DOC_DIR)

    def list_documents(self, owner_type, owner_id) -> list[dict]:
        rows = self._rows("SELECT * FROM documents WHERE owner_type=? AND owner_id=? ORDER BY id", (owner_type, owner_id))
        for r in rows:
            r["path"] = os.path.join(self.documents_dir, r["stored"])
        return rows

    def doc_counts(self, owner_type) -> dict:
        return {r[0]: r[1] for r in self.conn.execute(
            "SELECT owner_id, COUNT(*) FROM documents WHERE owner_type=? GROUP BY owner_id", (owner_type,))}

    def add_document(self, owner_type, owner_id, src: str, doc_type=None, title=None) -> int:
        self.require("documents")
        f = self._store_file(owner_type, owner_id, src)
        try:
            with self.change():
                return self._add_doc_row(owner_type, owner_id, f, doc_type, title)
        except BaseException:
            self._drop_file(f)                 # not recorded: do not leave a stray copy
            raise

    def _store_file(self, owner_type, owner_id, src: str) -> dict:
        """Copies a file into the documents folder, under a name not used there yet."""
        if not os.path.isfile(src):
            raise ValueError(f"File not found: {src}")
        folder = os.path.join(self.documents_dir, owner_type, str(owner_id))
        os.makedirs(folder, exist_ok=True)
        base = os.path.basename(src)
        name, ext = os.path.splitext(base)
        target, i = base, 2
        while True:
            path = os.path.join(folder, target)
            try:
                open(path, "xb").close()       # the name is taken at once, also when two PCs add the same name
                break
            except FileExistsError:
                target = f"{name} ({i}){ext}"
                i += 1
        h, size = hashlib.sha256(), 0
        f = {"name": name, "filename": target, "stored": f"{owner_type}/{owner_id}/{target}"}
        try:
            with open(src, "rb") as fi, open(path + ".part", "wb") as fo:
                for chunk in iter(lambda: fi.read(1 << 20), b""):
                    h.update(chunk)
                    fo.write(chunk)
                    size += len(chunk)
            os.replace(path + ".part", path)
        except BaseException:
            self._drop_file(f)
            raise
        return {**f, "size": size, "sha256": h.hexdigest()}

    def _drop_file(self, f: dict):
        path = os.path.join(self.documents_dir, f["stored"])
        for p in (path, path + ".part"):
            try:
                os.remove(p)
            except OSError:
                pass

    def _add_doc_row(self, owner_type, owner_id, f: dict, doc_type, title) -> int:
        cur = self.conn.execute(
            "INSERT INTO documents (owner_type, owner_id, doc_type, title, filename, stored, size, sha256, added_at, added_by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)", (owner_type, owner_id, doc_type, title or f["name"], f["filename"], f["stored"],
                                             f["size"], f["sha256"], _now(), self.user))
        self.audit("Document added", owner_type, owner_id, f"{doc_type or ''}: {f['filename']}", commit=False)
        return cur.lastrowid

    @_one_change
    def update_document(self, did, doc_type=None, title=None):
        self.require("documents")
        r = self._one("SELECT * FROM documents WHERE id=?", (did,))
        if r:
            self.conn.execute("UPDATE documents SET doc_type=?, title=? WHERE id=?", (doc_type, title, did))
            self.audit("Document renamed", r["owner_type"], r["owner_id"], f"{r['filename']}: {doc_type} / {title}",
                       commit=False)

    def delete_document(self, did):
        """Removes the document from the record. The file is moved to a '_removed' folder, not erased."""
        self.require("documents")
        r = self._one("SELECT * FROM documents WHERE id=?", (did,))
        if not r:
            return
        with self.change():
            self.conn.execute("DELETE FROM documents WHERE id=?", (did,))
            self.audit("Document removed", r["owner_type"], r["owner_id"], r["filename"], commit=False)
        self._park_file(r)                     # only once the removal is saved

    def _park_files(self, rows):
        for r in rows:
            self._park_file(r)

    def _park_file(self, r):
        src = os.path.join(self.documents_dir, r["stored"])
        if os.path.exists(src):
            dest_dir = os.path.join(self.documents_dir, "_removed")
            os.makedirs(dest_dir, exist_ok=True)
            dest, i = os.path.join(dest_dir, f"{datetime.now():%Y%m%d-%H%M%S} {r['filename']}"), 2
            while os.path.exists(dest):        # files of the same name removed in the same second
                dest = os.path.join(dest_dir, f"{datetime.now():%Y%m%d-%H%M%S} ({i}) {r['filename']}")
                i += 1
            try:
                shutil.move(src, dest)
            except OSError:
                LOG.warning("A removed document could not be moved to the '_removed' folder: %s", r["stored"])

    def _delete_docs(self, owner_type, owner_id) -> list[dict]:
        """Removes the documents of a record. Returns them, to move the files (_park_files) once this is saved."""
        rows = self._rows("SELECT * FROM documents WHERE owner_type=? AND owner_id=?", (owner_type, owner_id))
        self.conn.execute("DELETE FROM documents WHERE owner_type=? AND owner_id=?", (owner_type, owner_id))
        return rows

    # ------------------------------------------------------------------ backup / restore
    def backup_to(self, dest: str):
        """A checked copy of the database as `dest` (an existing file is replaced only by a complete copy)."""
        if os.path.exists(dest) and os.path.samefile(dest, self.path):
            raise ValueError("This is the database in use. Choose another name or folder for the backup.")
        backup.copy_db(self.path, dest)
        self.audit("Backup saved", "database", None, dest)

    @property
    def backups_dir(self):
        return os.path.join(self.folder, BAK_DIR)

    @staticmethod
    def rolling_backup_of(db_path: str) -> str | None:
        """Today's automatic backup (checked; older ones thinned out). Own connection, so it can run on a worker
        thread while the program closes. None when it failed."""
        try:
            return backup.make_backup(db_path)
        except Exception:  # noqa: BLE001
            LOG.exception("The automatic backup failed")
            return None

    @staticmethod
    def check_file(src: str):
        """Raises if `src` is not a sound WSP Staff database."""
        backup.verify(src)
        test = sqlite3.connect(src)
        try:
            test.execute("SELECT COUNT(*) FROM employees").fetchone()
            test.execute("SELECT COUNT(*) FROM users").fetchone()
        finally:
            test.close()

    def restore_from(self, src: str) -> str:
        """Replaces the data with a backup file. The present data is saved first as a safety copy."""
        self.require("settings")
        if os.path.samefile(src, self.path):
            raise ValueError("This is the database in use. Choose one of the backups.")
        self.check_file(src)
        self.conn.commit()
        name = f"Before restore {datetime.now():%Y-%m-%d %H%M%S}.db"
        try:
            safety = backup.make_backup(self.path, name)
        except backup.BackupError:             # the present data is damaged: it is still kept, as it is
            os.makedirs(self.backups_dir, exist_ok=True)
            safety = os.path.join(self.backups_dir, name)
            shutil.copy2(self.path, safety)
        src_conn = sqlite3.connect(src)
        try:
            src_conn.backup(self.conn)
        finally:
            src_conn.close()
        self._prepare()                        # a backup made by an older version of the program
        self.audit("Restored from backup", "database", None, f"{src} (previous data saved as {safety})")
        return safety

    # ------------------------------------------------------------------ notifications
    @_one_change
    def notify(self, kind, title, body="", target_user=None, min_level=1, project_id=None, link_type=None,
               link_id=None, dedup=None, commit=True, link_ids=None) -> bool:
        """Adds a notification. `dedup` makes condition alerts appear once only, even when several PCs
        check at the same time. Returns True when a new notification was added."""
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO notifications (ts, kind, title, body, target_user, min_level, project_id, link_type, "
            "link_id, link_ids, dedup, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (_now(), kind, title, body, target_user, min_level, project_id, link_type, link_id,
             ",".join(str(i) for i in link_ids) if link_ids else None, dedup, self.user))
        return cur.rowcount > 0

    def notifications_for(self, username, level, scope: set, limit=300, days=120) -> list[dict]:
        since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        rows = self._rows(
            "SELECT n.*, r.read_at FROM notifications n LEFT JOIN notif_reads r ON r.notification_id=n.id AND r.username=? "
            "WHERE n.ts>=? AND ((n.target_user IS NOT NULL AND lower(n.target_user)=lower(?)) OR "
            "(n.target_user IS NULL AND n.min_level<=?)) ORDER BY n.id DESC LIMIT ?",
            (username, since, username, level, limit * 3))
        out = [r for r in rows if r["target_user"] or not scope or not r["project_id"] or r["project_id"] in scope]
        return out[:limit]

    def new_alert_keys(self, keys) -> set:
        """Of the given condition keys, the ones never alerted before (and remembers them)."""
        if not keys:
            return set()
        have = set()
        keys = list(keys)
        for i in range(0, len(keys), 500):
            chunk = keys[i:i + 500]
            have |= {r[0] for r in self.conn.execute(
                f"SELECT dedup FROM alert_keys WHERE dedup IN ({','.join('?' * len(chunk))})", chunk)}
        new = [k for k in keys if k not in have]
        self.conn.executemany("INSERT OR IGNORE INTO alert_keys (dedup, ts) VALUES (?,?)", [(k, _now()) for k in new])
        return set(new)

    @_one_change
    def mark_read(self, ids, username):
        now = _now()
        self.conn.executemany("INSERT OR IGNORE INTO notif_reads (notification_id, username, read_at) VALUES (?,?,?)",
                              [(i, username, now) for i in ids])

    # ------------------------------------------------------------------ letter templates and register
    @property
    def templates_dir(self):
        return os.path.join(self.folder, backup.TPL_DIR)

    def list_templates(self) -> list[dict]:
        rows = self._rows("SELECT * FROM templates ORDER BY letter_type, name")
        for r in rows:
            r["path"] = os.path.join(self.templates_dir, r["stored"]) if r.get("stored") else None
        return rows

    def save_template(self, data: dict, src: str | None = None) -> int:
        self.require("letter_formats")
        tid = data.get("id")
        stored = filename = None
        if src:
            if not src.lower().endswith(".docx"):
                raise ValueError("Letter formats must be Word .docx files (save .doc files as .docx first).")
            os.makedirs(self.templates_dir, exist_ok=True)
            filename = os.path.basename(src)
            stored = f"{datetime.now():%Y%m%d-%H%M%S} {filename}"
            shutil.copy2(src, os.path.join(self.templates_dir, stored))
        with self.change():
            if tid:
                self.conn.execute("UPDATE templates SET letter_type=?, name=?, active=?, notes=?, updated_at=?, updated_by=? "
                                  "WHERE id=?", (data.get("letter_type"), data.get("name"), 1 if data.get("active", 1) else 0,
                                                 data.get("notes"), _now(), self.user, tid))
                if stored:
                    self.conn.execute("UPDATE templates SET filename=?, stored=? WHERE id=?", (filename, stored, tid))
            else:
                if not stored:
                    raise ValueError("Choose the Word (.docx) letter format.")
                cur = self.conn.execute("INSERT INTO templates (letter_type, name, filename, stored, active, notes, updated_at, "
                                        "updated_by) VALUES (?,?,?,?,?,?,?,?)",
                                        (data.get("letter_type"), data.get("name") or filename, filename, stored,
                                         1 if data.get("active", 1) else 0, data.get("notes"), _now(), self.user))
                tid = cur.lastrowid
            self.audit("Letter format saved", "template", tid, f"{data.get('letter_type')}: {data.get('name') or filename}",
                       commit=False)
        return tid

    def delete_template(self, tid):
        self.require("letter_formats")
        r = self._one("SELECT * FROM templates WHERE id=?", (tid,))
        with self.change():
            self.conn.execute("DELETE FROM templates WHERE id=?", (tid,))
            self.audit("Letter format removed", "template", tid, (r or {}).get("name") or "", commit=False)

    # ------------------------------------------------------------------ the built-in formats' wording
    def letter_wording(self) -> dict:
        """The office's own wording for the built-in letter formats (Letters → Letter formats → Change the wording):
        part → text. Parts not listed print in the built-in wording."""
        try:
            data = json.loads(self.get_meta("letter_wording") or "{}")
        except ValueError:
            LOG.warning("The saved letter wording could not be read; the built-in wording is used")
            return {}
        if not isinstance(data, dict):
            return {}
        return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}

    def save_letter_wording(self, changes: dict, labels: dict | None = None) -> dict:
        """Saves the changed parts (part → new text, or None to put back the built-in wording) and returns all the
        office's wording. Only the parts named change: two people changing different parts at the same time keep
        each other's work."""
        self.require("letter_formats")
        if not changes:
            return self.letter_wording()
        with self.change():
            # a write first, so that no one else can save between reading the wording and saving it
            self.conn.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('letter_wording', '{}')")
            current = self.letter_wording()
            for key, text in changes.items():
                if text is None:
                    current.pop(key, None)
                else:
                    current[key] = str(text)
            self.set_meta("letter_wording", json.dumps(current, ensure_ascii=False, sort_keys=True), commit=False)
            names = [(labels or {}).get(k, k) for k in changes]
            self.audit("Letter wording changed", "letter_formats", None, "\n".join(
                f"{n}: {'built-in wording put back' if changes[k] is None else 'changed'}"
                for n, k in zip(names, changes)), commit=False)
        return current

    def list_letters(self, employee_id=None) -> list[dict]:
        if employee_id:
            return self._rows("SELECT * FROM letters WHERE employee_id=? ORDER BY id DESC", (employee_id,))
        return self._rows("SELECT * FROM letters ORDER BY id DESC")

    def next_letter_no(self, prefix: str) -> str:
        refs = [r[0] for r in self.conn.execute("SELECT letter_no FROM letters WHERE letter_no LIKE ?", (prefix + "/%",))]
        refs += self._deleted_letter_nos()          # a deleted letter may have been sent: its number is not reused
        return logic.next_ref(prefix, refs, date.today().year)

    def _deleted_letter_nos(self) -> list[str]:
        try:
            v = json.loads(self.get_meta("deleted_letter_nos") or "[]")
        except ValueError:
            return []
        return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []

    def letter_no_used(self, no) -> bool:
        no = str(no or "").strip().lower()
        return bool(no) and any((r[0] or "").strip().lower() == no
                                for r in self.conn.execute("SELECT letter_no FROM letters"))

    def add_letter(self, data: dict, file_path: str | None = None, new_no=False) -> int:
        """Records an issued letter and keeps its file in the staff member's documents – both or neither. With
        `new_no` a number that is in the register already (taken on another PC a moment ago) raises ConflictError."""
        self.require("ext_letter")
        eid = data.get("employee_id")
        f = self._store_file("employee", eid, file_path) if file_path and eid else None
        try:
            with self.change():
                if new_no and self.letter_no_used(data.get("letter_no")):
                    raise ConflictError(f"Letter No. {data['letter_no']} was used for another letter a moment ago.")
                doc_id = self._add_doc_row("employee", eid, f, data.get("letter_type"),
                                           f"{data.get('letter_no') or ''} {data.get('subject') or ''}".strip()) if f else None
                cur = self.conn.execute(
                    "INSERT INTO letters (letter_no, letter_date, letter_type, template, employee_id, extension_id, subject, "
                    "fields, document_id, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (data.get("letter_no"), logic.iso(data.get("letter_date")), data.get("letter_type"),
                     data.get("template"), eid, data.get("extension_id"), data.get("subject"),
                     json.dumps(data.get("fields") or {}, ensure_ascii=False, default=str), doc_id, self.user, _now()))
                self.audit("Letter issued", "employee", eid, f"{data.get('letter_type')}: {data.get('letter_no') or ''}",
                           commit=False)
                return cur.lastrowid
        except BaseException:
            if f:
                self._drop_file(f)
            raise

    def get_letter(self, lid) -> dict | None:
        return self._one("SELECT * FROM letters WHERE id=?", (lid,))

    def can_delete_letter(self, letter: dict | None) -> bool:
        """The officer who issued a letter may delete it; an AGM or the administrator may delete any letter."""
        if not letter:
            return False
        if logic.can(self.level, "letter_delete"):
            return True
        return logic.can(self.level, "ext_letter") and (letter.get("created_by") or "").lower() == self.user.lower()

    def delete_letter(self, lid, reason: str = ""):
        """Removes an issued letter from the register. Its saved copy leaves the staff member's documents (the file is
        moved to the '_removed' folder, not erased). If the letter closed an extension request, the request goes back
        to 'Approved' so that a corrected letter can be issued."""
        r = self.get_letter(lid)
        if not r:
            return
        if not self.can_delete_letter(r):
            raise AccessError("Only the officer who issued this letter, an AGM or the administrator can delete it.")
        detail = f"{r.get('letter_type') or 'Letter'}: {r.get('letter_no') or ''}" + (f"\n{reason}" if reason else "")
        with self.change():
            self.conn.execute("DELETE FROM letters WHERE id=?", (lid,))
            doc = self._one("SELECT * FROM documents WHERE id=?", (r["document_id"],)) if r.get("document_id") else None
            if doc:
                self.conn.execute("DELETE FROM documents WHERE id=?", (doc["id"],))
            ext = self.get_extension(r["extension_id"]) if r.get("extension_id") else None
            if ext and ext["status"] == "Letter issued" and (ext.get("letter_no") or "") == (r.get("letter_no") or ""):
                self.conn.execute("UPDATE extensions SET status='Approved', letter_no=NULL, letter_date=NULL, "
                                  "updated_at=?, updated_by=? WHERE id=?", (_now(), self.user, ext["id"]))
                self.conn.execute("UPDATE contracts SET letter_no=NULL, letter_date=NULL WHERE extension_id=? AND "
                                  "letter_no=?", (ext["id"], r.get("letter_no")))
                self._ext_log(ext["id"], "Letter deleted", "Letter issued", "Approved", detail)
            self.audit("Letter deleted", "employee", r.get("employee_id"), detail, commit=False)
            if r.get("letter_no"):
                self.set_meta("deleted_letter_nos", json.dumps((self._deleted_letter_nos() + [r["letter_no"]])[-2000:],
                                                               ensure_ascii=False), commit=False)
        if doc:                     # only once the deletion is saved: a failed one leaves the file where it was
            self._park_file(doc)

    # ------------------------------------------------------------------ drafts
    # What an officer types in the letter and staff windows is saved here every few seconds, so a window closed by
    # mistake, a crash or a power cut loses nothing: it is offered back when the window is opened again.
    def save_draft(self, kind: str, key, data: dict, title: str = "") -> bool:
        if self.conn.in_transaction:      # never commit someone else's half-done change: try again later
            return False
        with self.change():
            self.conn.execute("INSERT OR REPLACE INTO drafts (username, kind, key, title, data, saved_at) "
                              "VALUES (?,?,?,?,?,?)", ((self.user or "").lower(), kind, str(key), title,
                                                       json.dumps(data, ensure_ascii=False, default=str), _now()))
        return True

    def get_draft(self, kind: str, key) -> dict | None:
        r = self._one("SELECT * FROM drafts WHERE username=? AND kind=? AND key=?",
                      ((self.user or "").lower(), kind, str(key)))
        if not r:
            return None
        try:
            r["data"] = json.loads(r.get("data") or "{}") or {}
        except ValueError:
            r["data"] = {}
        return r

    def list_drafts(self, kind: str | None = None) -> list[dict]:
        q, args = "SELECT username, kind, key, title, saved_at FROM drafts WHERE username=?", [(self.user or "").lower()]
        if kind:
            q += " AND kind=?"
            args.append(kind)
        return self._rows(q + " ORDER BY saved_at DESC", args)

    def delete_draft(self, kind: str, key):
        if self.conn.in_transaction:
            return
        with self.change():
            self.conn.execute("DELETE FROM drafts WHERE username=? AND kind=? AND key=?",
                              ((self.user or "").lower(), kind, str(key)))

    # ------------------------------------------------------------------ counts
    def counts(self) -> dict:
        q = lambda s: self.conn.execute(s).fetchone()[0]  # noqa: E731
        return {"employees": q("SELECT COUNT(*) FROM employees WHERE deleted=0"),
                "projects": q("SELECT COUNT(*) FROM projects"),
                "extensions": q("SELECT COUNT(*) FROM extensions"),
                "cabinet": q("SELECT COUNT(*) FROM cabinet"),
                "circulars": q("SELECT COUNT(*) FROM circulars"),
                "documents": q("SELECT COUNT(*) FROM documents"),
                "letters": q("SELECT COUNT(*) FROM letters")}


def scope_ids(scope) -> set:
    return {int(x) for x in str(scope or "").split(",") if x.strip().isdigit()}


def _diff(old: dict, new: dict, fields, project_names=None) -> list[str]:
    out = []
    for k in fields:
        if k not in new:
            continue
        a, b = old.get(k), new.get(k)
        if (a in (None, "") and b in (None, "")) or a == b:
            continue
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) < 1e-9:
            continue
        if str(a) == str(b):
            continue
        out.append(f"{EMP_LABELS.get(k, k.replace('_', ' ').capitalize())}: {_disp(k, a, project_names)} → "
                   f"{_disp(k, b, project_names)}")
    return out


def _disp(k, v, project_names=None):
    if v in (None, ""):
        return "–"
    if k in DATE_FIELDS:
        return logic.fmt_date(v)
    if k in MONEY_FIELDS:
        return logic.fmt_money(v)
    if k == "project_id" and project_names:
        return project_names.get(v, v)
    s = str(v).replace("\n", " ")
    return s if len(s) <= 60 else s[:57] + "…"


def dumps(v) -> str:
    return json.dumps(v, ensure_ascii=False)
