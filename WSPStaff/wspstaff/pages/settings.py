"""Data & Settings: database location, backups, import, rules, letter head and signature, users and
authority levels, the audit log and About."""
from __future__ import annotations

import glob
import html
import os
import shutil
from datetime import datetime

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)

from .. import backup, letters, logic, runtime, theme
from ..dialogs import FormGrid, ResetPasswordDialog, UserEditDialog, ask, error, info
from ..widgets import Card, DataTable, icon_button, scroll_page
from . import Page, label, search_box

RULE_FIELDS = [
    ("age_limit", "Age limit (years)", 50, 70, "Contracts should not run past the day before this birthday."),
    ("warn_days", "Show contracts ending within (days)", 30, 365, "'Expiring soon' on My work and in the lists."),
    ("urgent_days", "Urgent when ending within (days)", 7, 120, "'Expires ≤ N days' – shown in orange."),
    ("default_months", "Default extension period (months)", 1, 60, "Suggested period for new extensions."),
]
RULE_FLAGS = [
    ("cap_to_project", "Stop suggested periods at the project closing date"),
    ("block_age_limit", "Do not allow extensions past the age limit (otherwise only a warning)"),
    ("require_recommendation", "Requests need a recommendation (level 3) before approval (level 4)"),
    ("separation_of_duties", "The officer who prepared or recommended a request cannot approve it"),
    ("pd_request_recommends", "A request a Project Director submits counts as their recommendation (it goes "
                              "straight to approval)"),
]


class SettingsPage(Page):
    def __init__(self, main):
        super().__init__(main)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.lay.addWidget(self.tabs, 1)
        self._data_tab()
        self._rules_tab()
        self._letters_tab()
        self._users_tab()
        self._audit_tab()
        self._pc_tab()
        self._about_tab()

    # ================================================================== data
    def _data_tab(self):
        outer, _sa, _b, lay = scroll_page(margins=(0, 12, 8, 8))
        c = Card("Database", "All staff, projects, approvals, requests and users are kept in one file. Put it on a "
                 "shared office folder so the whole section works on the same data; documents and backups are kept "
                 "in folders next to it.")
        self.db_lbl = label("", "Muted")
        self.db_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        c.lay.addWidget(self.db_lbl)
        row = QHBoxLayout()
        self.b_db_open = icon_button("Open another database…", "open")
        self.b_db_open.clicked.connect(self._open_db)
        self.b_db_move = icon_button("Move to a shared folder…", "folder")
        self.b_db_move.clicked.connect(self._move_db)
        self.b_db_new = icon_button("New empty database…", "add")
        self.b_db_new.clicked.connect(self._new_db)
        self.b_db_folder = icon_button("Open data folder", "folder")
        self.b_db_folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.main.db.folder)))
        for b in (self.b_db_open, self.b_db_move, self.b_db_new, self.b_db_folder):
            row.addWidget(b)
        row.addStretch(1)
        c.lay.addLayout(row)
        lay.addWidget(c)

        c = Card("Import", "Add or update staff from an Excel staff list (EmployeeDetails layout or similar headings). "
                 "You see a preview before anything changes. A 'Name in Sinhala' column fills Sinhala names that are "
                 "still empty; one already in the program is kept.")
        row = QHBoxLayout()
        self.b_import = icon_button("Import Excel staff list…", "import", primary=True)
        self.b_import.clicked.connect(lambda: self.main.import_excel())
        row.addWidget(self.b_import)
        self.b_si = icon_button("Sinhala names and designations…", "edit")
        self.b_si.setToolTip("Type or correct the Sinhala names and designations used in the letters, or fill them "
                             "from a prepared list (the program does not translate)")
        self.b_si.clicked.connect(self._sinhala_list)
        row.addWidget(self.b_si)
        row.addStretch(1)
        c.lay.addLayout(row)
        self.import_card = c
        lay.addWidget(c)

        c = Card("Backups", "The program backs up the data by itself: when it starts, every "
                 f"{backup.EVERY_HOURS} hours while it is open and when it closes. Each backup is checked before it "
                 f"is kept. Kept are the backups of the last {backup.KEEP_DAYS} days and one for each of the last "
                 f"{backup.KEEP_MONTHS} months, in '{backup.BAK_DIR}' next to the database. Before a new version "
                 "of the program changes the data, a copy is kept as well.")
        self.bak_lbl = label("", "Muted")
        self.bak_lbl.setWordWrap(True)
        self.bak_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        c.lay.addWidget(self.bak_lbl)
        row = QHBoxLayout()
        self.b_bak = icon_button("Back up now", "save", primary=True)
        self.b_bak.setToolTip("Makes and checks a backup now (and updates the second copy, when one is set)")
        self.b_bak.clicked.connect(lambda: self.main.auto_backup(force=True, quiet=False))
        self.b_bak_save = icon_button("Save a copy elsewhere…", "export")
        self.b_bak_save.clicked.connect(self._backup)
        self.b_restore = icon_button("Restore from a backup…", "history", danger=True)
        self.b_restore.clicked.connect(self._restore)
        self.b_bak_folder = icon_button("Open backups folder", "folder")
        self.b_bak_folder.clicked.connect(self._open_backups)
        for b in (self.b_bak, self.b_bak_save, self.b_restore, self.b_bak_folder):
            row.addWidget(b)
        row.addStretch(1)
        c.lay.addLayout(row)
        self.copy_box = QWidget()
        cl = QVBoxLayout(self.copy_box)
        cl.setContentsMargins(0, 10, 0, 0)
        cl.addWidget(label("<b>Second copy on another drive</b> (set on each PC)", ""))
        self.copy_lbl = label("", "Muted")
        self.copy_lbl.setWordWrap(True)
        self.copy_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cl.addWidget(self.copy_lbl)
        row = QHBoxLayout()
        self.b_copy_choose = icon_button("Choose folder…", "folder")
        self.b_copy_choose.clicked.connect(self._choose_copy_folder)
        self.b_copy_now = icon_button("Copy now", "sync")
        self.b_copy_now.clicked.connect(lambda: self.main.auto_backup(copy=True, quiet=False))
        self.b_copy_open = icon_button("Open", "open")
        self.b_copy_open.clicked.connect(self._open_copy_folder)
        self.b_copy_stop = icon_button("Stop copying", "close")
        self.b_copy_stop.clicked.connect(self._stop_copy)
        for b in (self.b_copy_choose, self.b_copy_now, self.b_copy_open, self.b_copy_stop):
            row.addWidget(b)
        row.addStretch(1)
        cl.addLayout(row)
        c.lay.addWidget(self.copy_box)
        lay.addWidget(c)

        c = Card("Program updates", f"Put new '{theme.APP_SHORT.replace('WSP Staff', 'WSP Project Staff')} Setup x.y.z.exe' "
                 "files in a shared folder; every PC checks it at start-up and offers the update.")
        g = FormGrid(1)
        self.upd_folder = QLineEdit()
        self.upd_folder.setPlaceholderText(r"e.g. \\server\HR\WSP Staff\Updates")
        g.add("Update folder", self.upd_folder)
        c.lay.addLayout(g)
        row = QHBoxLayout()
        self.b_upd_browse = icon_button("Choose…", "folder")
        self.b_upd_browse.clicked.connect(self._choose_update_folder)
        self.b_upd_save = icon_button("Save", "save")
        self.b_upd_save.clicked.connect(self._save_update_folder)
        b = icon_button("Check now", "update")
        b.clicked.connect(lambda: self.main.check_updates(quiet=False))
        for w in (self.b_upd_browse, self.b_upd_save, b):
            row.addWidget(w)
        row.addStretch(1)
        c.lay.addLayout(row)
        self.update_card = c
        lay.addWidget(c)
        lay.addStretch(1)
        self.tabs.addTab(outer, "Data && backups")

    def _sinhala_list(self):
        from ..sinhala_dialog import open_list
        open_list(self.main)

    def _open_db(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open database", self.main.db.folder, "WSP Staff database (*.db)")
        if not path:
            return
        try:
            self.main.db.check_file(path)
        except Exception as e:  # noqa: BLE001
            error(self, "Not a WSP Staff database", e)
            return
        self.main.open_database(path)

    def _new_db(self):
        path, _ = QFileDialog.getSaveFileName(self, "New empty database", os.path.join(self.main.db.folder, "WSP Staff.db"),
                                              "WSP Staff database (*.db)")
        if not path:
            return
        if os.path.exists(path):
            info(self, "File exists", "Choose a new file name – an existing database is never overwritten.", kind="warning")
            return
        self.main.open_database(path)

    def _move_db(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose the shared folder for the data")
        if not folder:
            return
        db = self.main.db
        dest = os.path.join(folder, os.path.basename(db.path))
        if os.path.abspath(dest) == os.path.abspath(db.path):
            return
        if os.path.exists(dest):
            def when(p):
                return f"{datetime.fromtimestamp(os.path.getmtime(p)):%d %b %Y at %H:%M}"
            if ask(self, "A database is already there", f"<b>{dest}</b> already exists (last changed {when(dest)}; the "
                   f"one in use now was last changed {when(db.path)}).<br><br>Open it instead of copying yours there? "
                   "The two are separate: what is only in the present one is not in it.", yes="Open it"):
                self.main.open_database(dest)
            return
        if not ask(self, "Move to shared folder", f"Copy the database, its documents and letter formats to "
                   f"<b>{folder}</b> and use it from there?<br><br>Then point the other PCs to the same file with "
                   "<b>Open another database</b>. The present copy is kept as it is.", yes="Copy and switch"):
            return
        try:
            # the files first: if something fails there is no database there yet that could be opened without them
            for sub in (os.path.basename(db.documents_dir), os.path.basename(db.templates_dir)):
                src = os.path.join(db.folder, sub)
                if os.path.isdir(src):
                    shutil.copytree(src, os.path.join(folder, sub), dirs_exist_ok=True)
            db.backup_to(dest)
        except Exception as e:  # noqa: BLE001
            error(self, "Copy failed", e)
            return
        self.main.open_database(dest)

    def _backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "Back up database",
                                              os.path.join(os.path.expanduser("~"), "Documents",
                                                           f"WSP Staff backup {datetime.now():%Y-%m-%d %H%M}.db"),
                                              "Database (*.db)")
        if not path:
            return
        try:
            self.main.db.backup_to(path)
        except Exception as e:  # noqa: BLE001
            error(self, "Backup failed", e)
            return
        self.main.toast("Backup saved")

    def _restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore from backup", self.main.db.backups_dir, "Database (*.db)")
        if not path:
            return
        if not ask(self, "Restore", f"Replace <b>all</b> data with the backup<br><code>{os.path.basename(path)}</code>?"
                   "<br><br>The present data is saved first as a safety copy in the backups folder. Other users "
                   "should close the program first. Documents are not changed. You sign in again afterwards.",
                   yes="Restore", danger=True) or not self.main.leave_ok("Go on without saving"):
            return
        try:
            safety = self.main.db.restore_from(path)
        except Exception as e:  # noqa: BLE001
            error(self, "Restore failed", e)
            return
        info(self, "Restored", f"The data was restored. The previous data was saved as<br><code>{safety}</code><br><br>"
             "Please sign in with your user name and password as they were in that backup.", kind="success")
        self.main.ctrl.sign_out()              # the users and authority levels are those of the backup now

    def _open_backups(self):
        os.makedirs(self.main.db.backups_dir, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.main.db.backups_dir))

    def show_backups(self):
        """When the newest backup was made, and anything that needs the officer's attention."""
        from ..app import BACKUP_STATE, COPY_LAST_KEY, copy_folder
        db = self.main.db
        bdir = db.backups_dir
        try:
            n = len(glob.glob(os.path.join(bdir, "*.db")))
            _f, when = backup.newest(bdir)
        except OSError:
            n, when = 0, None
        warn = f"color:{theme.DANGER}"
        if when is None:
            txt = f"No backup yet – the first one is made a few seconds after the program starts.<br>{bdir}"
        else:
            days = (datetime.now() - when).total_seconds() / 86400
            txt = (f"Newest backup: <b>{when:%d %b %Y at %H:%M}</b> · {n} backup(s) in {bdir}")
            if days > backup.OLD_AFTER_DAYS:
                txt += (f"<br><span style='{warn}'><b>The newest backup is {int(days)} days old.</b> Press "
                        "<b>Back up now</b>.</span>")
        if BACKUP_STATE.get("error"):
            txt += (f"<br><span style='{warn}'><b>The last automatic backup failed:</b> "
                    f"{html.escape(BACKUP_STATE['error'])}</span>")
        self.bak_lbl.setText(txt)
        admin = self.main.can("settings")
        self.copy_box.setVisible(admin)
        folder = copy_folder()
        if not folder:
            self.copy_lbl.setText("Not set. Choose a folder on another drive (a USB drive, another disk or a server "
                                  "folder): every backup and all documents and letter formats are then copied there "
                                  "as well, so the data is safe even if this disk or the shared folder fails.")
        else:
            last = self.main.settings.value(COPY_LAST_KEY, "") or ""
            try:
                last = f"last copied {datetime.fromisoformat(last):%d %b %Y at %H:%M}"
            except ValueError:
                last = "not copied yet"
            txt = f"Copied to <b>{html.escape(os.path.join(folder, backup.COPY_DIR))}</b> · {last}"
            if BACKUP_STATE.get("copy_error"):
                txt += (f"<br><span style='{warn}'><b>The last copy failed:</b> "
                        f"{html.escape(BACKUP_STATE['copy_error'])}</span>")
            self.copy_lbl.setText(txt)
        for b in (self.b_copy_now, self.b_copy_open, self.b_copy_stop):
            b.setVisible(bool(folder))

    def _choose_copy_folder(self):
        from ..app import COPY_FOLDER_KEY
        f = QFileDialog.getExistingDirectory(self, "Folder for the second copy (on another drive)")
        if not f:
            return
        if backup.is_inside(f, self.main.db.path):
            error(self, "Second copy", "Choose a folder on another drive (a USB drive, another disk or a server "
                  "folder), not the folder of the database: a copy next to the data is lost with it.")
            return
        self.main.settings.setValue(COPY_FOLDER_KEY, f)
        self.main.db.audit("Second backup copy set", "database", None, f)
        self.show_backups()
        self.main.auto_backup(copy=True, quiet=False)

    def _open_copy_folder(self):
        from ..app import copy_folder
        f = os.path.join(copy_folder(), backup.COPY_DIR)
        if not os.path.isdir(f):
            f = copy_folder()
        QDesktopServices.openUrl(QUrl.fromLocalFile(f))

    def _stop_copy(self):
        from ..app import COPY_FOLDER_KEY
        if not ask(self, "Stop the second copy", "Stop copying the backups and documents to this folder? What is "
                   "already there is kept.", yes="Stop copying"):
            return
        self.main.settings.remove(COPY_FOLDER_KEY)
        self.main.db.audit("Second backup copy stopped", "database", None, "")
        self.show_backups()

    def _choose_update_folder(self):
        f = QFileDialog.getExistingDirectory(self, "Update folder")
        if f:
            self.upd_folder.setText(f)
            self._save_update_folder()

    def _save_update_folder(self):
        folder = self.upd_folder.text().strip()
        try:
            with self.main.db.change():
                self.main.db.set_meta("update_folder", folder)
                self.main.db.audit("Update folder set", "settings", None, folder)
        except Exception as e:  # noqa: BLE001
            error(self, "Not saved", e)
            return
        self._upd_loaded = folder
        self.main.toast("Update folder saved")

    # ================================================================== rules
    def _rules_tab(self):
        outer, _sa, _b, lay = scroll_page(margins=(0, 12, 8, 8))
        c = Card("Contract and extension rules", "Used by My work, the alerts and the checks on every extension "
                 "request. Set them to match the current MSD / DMS and NWSDB circulars.")
        g = FormGrid(1)
        self.rule_w = {}
        for k, lbl, lo, hi, tip in RULE_FIELDS:
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setMaximumWidth(120)
            self.rule_w[k] = g.add(lbl, s, tip=tip)
        for k, lbl in RULE_FLAGS:
            self.rule_w[k] = g.add("", QCheckBox(lbl))
        c.lay.addLayout(g)
        row = QHBoxLayout()
        self.b_rules = icon_button("Save rules", "save", primary=True)
        self.b_rules.clicked.connect(self._save_rules)
        row.addWidget(self.b_rules)
        row.addStretch(1)
        c.lay.addLayout(row)
        lay.addWidget(c)
        lay.addStretch(1)
        self.tabs.addTab(outer, "Rules")

    def _rules_now(self) -> dict:
        return {k: (w.value() if isinstance(w, QSpinBox) else w.isChecked()) for k, w in self.rule_w.items()}

    def _let_now(self) -> dict:
        return {k: (w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()) for k, w in self.let_w.items()}

    def unsaved(self) -> list[str]:
        """The cards with changes not saved yet."""
        out = []
        if hasattr(self, "_rules_loaded") and self._rules_now() != self._rules_loaded:
            out.append("Rules")
        if hasattr(self, "_let_loaded") and self._let_now() != self._let_loaded:
            out.append("Letters (letter head and signature)")
        if self._upd_typed():
            out.append("Program updates (update folder)")
        return out

    def _upd_typed(self) -> bool:
        return self.upd_folder.text().strip() != getattr(self, "_upd_loaded", "")

    def _save_rules(self):
        r = {}
        for k, w in self.rule_w.items():
            r[k] = w.value() if isinstance(w, QSpinBox) else (1 if w.isChecked() else 0)
        try:
            self.main.db.set_rules(r)
        except Exception as e:  # noqa: BLE001
            error(self, "Rules not saved", e)
            return
        self._rules_loaded = self._rules_now()
        self.main.reload()
        self.main.toast("Rules saved")

    # ================================================================== letters
    def _letters_tab(self):
        outer, _sa, _b, lay = scroll_page(margins=(0, 12, 8, 8))
        c = Card("Letter head and signature", "Filled into the letters ({{signatory_name}}, {{signatory_name_si}} …). "
                 "The built-in formats print the Water Supply Projects Division letter head; the office name and "
                 "address below are for uploaded formats that use {{office_name}}. The Word formats themselves are "
                 "managed in Letters → Letter formats.")
        g = FormGrid(1)
        self.let_w = {}
        for k, lbl in (("letter_office_name", "Office name"), ("letter_office_sub", "Division / office"),
                       ("letter_office_address", "Address / telephone"), ("letter_signatory_name", "Signing officer"),
                       ("letter_signatory_designation", "Signing officer's designation"),
                       ("letter_signatory_for", "Signs for (e.g. for General Manager)"),
                       ("letter_signatory_name_si", "Signing officer (Sinhala)"),
                       ("letter_signatory_designation_si", "Signing officer's designation (Sinhala)"),
                       ("letter_gm_name_si", "General Manager (Sinhala, approves extensions)"),
                       ("letter_gm_designation_si", "General Manager's designation (Sinhala)"),
                       ("letter_cola", "Cost of living allowance (gratuity form)"),
                       ("letter_copies_to", "Copies to"), ("letter_prefix", "Letter number prefix")):
            w = QPlainTextEdit() if k in ("letter_copies_to", "letter_office_address") else QLineEdit()
            if isinstance(w, QPlainTextEdit):
                w.setFixedHeight(70)
            self.let_w[k] = g.add(lbl, w)
        self.let_w["letter_prefix"].setToolTip("Letter numbers are PREFIX/TYPE/YEAR/NNNN, e.g. WSP/HRO/EXT/2026/0001")
        c.lay.addLayout(g)
        row = QHBoxLayout()
        self.b_let = icon_button("Save", "save", primary=True)
        self.b_let.clicked.connect(self._save_letters)
        b2 = icon_button("Letter formats…", "mail")
        b2.clicked.connect(self._go_formats)
        row.addWidget(self.b_let)
        row.addWidget(b2)
        row.addStretch(1)
        c.lay.addLayout(row)
        lay.addWidget(c)
        lay.addStretch(1)
        self.tabs.addTab(outer, "Letters")

    def _save_letters(self):
        db = self.main.db
        try:
            for k, w in self.let_w.items():
                db.set_meta(k, (w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()).strip(), commit=False)
            db.audit("Letter settings changed", "settings", None, "", commit=False)
            db.conn.commit()
        except Exception as e:  # noqa: BLE001
            db.conn.rollback()
            error(self, "Letter settings not saved", e)
            return
        self._let_loaded = self._let_now()
        self.main.toast("Letter settings saved")

    def _go_formats(self):
        self.main.go("letters")
        self.main.pages["letters"].tabs.setCurrentIndex(1)

    # ================================================================== users
    def _users_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 12, 0, 0)
        self.me_lbl = label("", "Muted")
        lay.addWidget(self.me_lbl)
        row = QHBoxLayout()
        self.b_u_add = icon_button("Add user", "addperson", primary=True)
        self.b_u_add.clicked.connect(lambda: self._edit_user(None))
        self.b_u_edit = icon_button("Edit…", "edit")
        self.b_u_edit.clicked.connect(lambda: self._edit_user(self._sel_user()))
        self.b_u_pw = icon_button("Reset password…", "key")
        self.b_u_pw.clicked.connect(self._reset_pw)
        self.b_u_me = icon_button("Change my password…", "lock")
        self.b_u_me.clicked.connect(lambda: self.main.change_password())
        for b in (self.b_u_add, self.b_u_edit, self.b_u_pw):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.b_u_me)
        lay.addLayout(row)
        self.users = DataTable([("username", "User name", "text"), ("full_name", "Full name", "text"),
                                ("designation", "Designation", "text"), ("_role", "Authority level", "text"),
                                ("_scope", "Projects", "text"), ("_active", "Status", "chip"),
                                ("last_login", "Last sign-in", "text")], table_id="users", multi=False,
                               widths={"_role": 230, "_scope": 260})
        self.users.activated.connect(self._edit_user)
        self.users.selection_changed.connect(self._user_buttons)
        lay.addWidget(self.users, 1)
        roles = "<br>".join(f"<b>Level {k} – {v}:</b> {logic.ROLE_HELP[k]}" for k, v in logic.ROLES.items())
        lay.addWidget(label(roles, "Muted"))
        self.tabs.addTab(w, "Users && access")

    def _sel_user(self):
        s = self.users.selected_rows()
        return s[0] if s else None

    def _user_buttons(self):
        ok = bool(self._sel_user()) and self.main.can("users")
        self.b_u_edit.setEnabled(ok)
        self.b_u_pw.setEnabled(ok)

    def _edit_user(self, u):
        if not self.main.can("users"):
            return
        if UserEditDialog(self.main, u).exec():
            self.refresh()
            self.main.toast("User saved")

    def _reset_pw(self):
        u = self._sel_user()
        if u and ResetPasswordDialog(self.main, u).exec():
            self.main.toast(f"Password of {u['username']} reset")

    # ================================================================== audit
    def _audit_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 12, 0, 0)
        row = QHBoxLayout()
        self.a_search = search_box("Search user, action, details…")
        self.a_search.textChanged.connect(lambda t: self.audit.proxy.set_text(t))
        row.addWidget(self.a_search, 2)
        self.a_views = QCheckBox("Show 'viewed' entries")
        self.a_views.toggled.connect(self._audit_filter)
        row.addWidget(self.a_views)
        row.addStretch(1)
        b = icon_button("Reload", "refresh")
        b.clicked.connect(self._load_audit)
        row.addWidget(b)
        lay.addLayout(row)
        self.audit = DataTable([("ts", "When", "text"), ("user", "User", "text"), ("action", "Action", "text"),
                                ("entity", "Record", "text"), ("details", "Details", "text")], table_id="audit",
                               widths={"ts": 150, "action": 200, "entity": 90}, stretch_key="details",
                               empty_title="Nothing logged", empty_text="")
        lay.addWidget(self.audit, 1)
        self.audit_idx = self.tabs.addTab(w, "Audit log")
        self._audit_old = True
        self.tabs.currentChanged.connect(self._show_audit)

    def _show_audit(self, *_):
        """The log can be long: it is read when its tab is opened, not each time anything changes."""
        if self._audit_old and self.tabs.currentIndex() == self.audit_idx and self.main.can("audit"):
            self._audit_old = False
            self._load_audit()

    def _load_audit(self):
        rows = self.main.db.list_audit(limit=20000)
        for r in rows:
            r["ts"] = (r.get("ts") or "").replace("T", "  ")
            r["_search"] = " ".join(str(r.get(k) or "") for k in ("user", "action", "entity", "details")).lower()
        self.audit.set_rows(rows)
        self._audit_filter()

    def _audit_filter(self, *_):
        show = self.a_views.isChecked()
        self.audit.proxy.set_predicate(lambda r: show or r.get("action") != "Viewed")

    # ================================================================== this PC
    def _pc_tab(self):
        outer, _sa, _b, lay = scroll_page(margins=(0, 12, 8, 8))
        c = Card("Sinhala letters on this PC", "Whether Sinhala prints correctly depends on the PC: on its version of "
                 "Word and on its Sinhala font. The settings on this page are for this PC only.")
        self.pc_lbl = QLabel()
        self.pc_lbl.setWordWrap(True)
        self.pc_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.pc_lbl.setStyleSheet("background: transparent;")
        c.lay.addWidget(self.pc_lbl)
        g = FormGrid(1)
        self.pc_engine = g.add("Make PDFs with", QComboBox(), tip="Automatic: Microsoft Word 2013 or later where the PC "
                               "has it, otherwise the program itself. If the Sinhala in a PDF is wrong on this PC, "
                               "choose “The program itself”.")
        for key, text in (("auto", "Automatic (recommended)"), ("builtin", "The program itself (no Word needed)"),
                          ("word", "Microsoft Word"), ("libreoffice", "LibreOffice")):
            self.pc_engine.addItem(text, key)
        self.pc_engine.activated.connect(self._pc_engine_chosen)
        c.lay.addLayout(g)
        note = label("Test it: the check page has phrases of the letters beside a picture of how they must look. Open it "
                     "as a PDF, and in Word when letters are printed from Word on this PC.", "Muted")
        c.lay.addWidget(note)
        row = QHBoxLayout()
        for text, icon, slot, main in (("Check page as PDF", "view", lambda: self._pc_check(True), True),
                                       ("Check page in Word", "doc", lambda: self._pc_check(False), False),
                                       ("Copy these details", "copy", self._pc_copy, False)):
            b = icon_button(text, icon, primary=main)
            b.clicked.connect(lambda _=False, s=slot: s())
            row.addWidget(b)
        row.addStretch(1)
        c.lay.addLayout(row)
        lay.addWidget(c)
        lay.addStretch(1)
        self.pc_idx = self.tabs.addTab(outer, "This PC")
        self.tabs.currentChanged.connect(lambda i: i == self.pc_idx and self._show_pc())

    def _show_pc(self):
        from .. import pccheck, pdf
        self.pc_engine.setCurrentIndex(max(0, self.pc_engine.findData(pdf.engine_choice())))
        mark = {True: (theme.SUCCESS, "✓"), False: (theme.DANGER, "⚠"), None: (theme.FAINT, "•")}
        self.pc_lbl.setText("<table cellpadding='3'>" + "".join(
            f"<tr><td style='color:{mark[good][0]}'><b>{mark[good][1]}</b></td><td><b>{what}</b></td>"
            f"<td>{html.escape(found)}</td></tr>" for what, found, good in pccheck.report()) + "</table>")

    def _pc_engine_chosen(self, _i):
        from .. import pdf
        key = self.pc_engine.currentData()
        pdf.set_engine_choice(key)
        if key != "auto" and pdf.engines()[0] != key:
            pdf.set_engine_choice("auto")
            info(self, "PDFs on this PC", f"{self.pc_engine.currentText()} is not installed on this PC.", kind="warning")
        self._show_pc()

    def _pc_check(self, as_pdf):
        from .. import pccheck, pdf
        from ..dialogs import open_file
        try:
            path = pccheck.check_page(pdf.preview_dir())
        except Exception as e:  # noqa: BLE001
            error(self, "The check page could not be made", e)
            return
        if as_pdf:
            pdf.view_or_save(self, path)
        else:
            open_file(self, path)

    def _pc_copy(self):
        from .. import pccheck
        QGuiApplication.clipboard().setText(pccheck.report_text())
        self.main.toast("Copied – paste it into a message")

    # ================================================================== about
    def _about_tab(self):
        outer, _sa, _b, lay = scroll_page(margins=(0, 12, 8, 8))
        c = Card(theme.APP_NAME, f"Version {theme.VERSION} · {theme.ORG_NAME}")
        self.about_lbl = label("", "Muted")
        self.about_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        c.lay.addWidget(self.about_lbl)
        row = QHBoxLayout()
        b = icon_button("Open log folder", "folder")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(runtime.data_dir())))
        row.addWidget(b)
        row.addStretch(1)
        c.lay.addLayout(row)
        credit = QLabel(theme.CREDITS)
        credit.setObjectName("Credits")
        credit.setWordWrap(True)
        credit.setTextInteractionFlags(Qt.TextSelectableByMouse)
        credit.setStyleSheet(f"color: {theme.FAINT}; font-size: 8pt; background: transparent; margin-top: 6px;")
        c.lay.addWidget(credit)
        lay.addWidget(c)
        lay.addStretch(1)
        self.tabs.addTab(outer, "About")

    # ================================================================== refresh
    def refresh(self):
        m, db = self.main, self.main.db
        admin = m.can("settings")
        cnt = db.counts()
        self.db_lbl.setText(f"<b>{db.path}</b><br>{cnt['employees']} staff · {cnt['projects']} projects · "
                            f"{cnt['extensions']} extension requests · {cnt['cabinet']} Cabinet decisions · "
                            f"{cnt['circulars']} circulars · {cnt['documents']} documents · {cnt['letters']} letters")
        for b in (self.b_db_move, self.b_db_new, self.b_restore):
            b.setVisible(admin)
        self.import_card.setVisible(m.can("import") or m.can("edit_staff"))
        self.b_import.setVisible(m.can("import"))
        self.b_si.setVisible(m.can("edit_staff"))
        self.update_card.setVisible(admin)
        if not self._upd_typed():
            self._upd_loaded = db.get_meta("update_folder") or ""
            self.upd_folder.setText(self._upd_loaded)
        self.show_backups()
        # the boxes are refilled from the database only when they hold no unsaved changes: the page is refreshed
        # whenever anything changes (also on another PC), and what an officer is typing must not be wiped
        rules = m.rules
        keep_rules = self._rules_now() != getattr(self, "_rules_loaded", None) and hasattr(self, "_rules_loaded")
        for k, w in self.rule_w.items():
            if not keep_rules:
                if isinstance(w, QSpinBox):
                    w.setValue(int(rules.get(k, logic.DEFAULT_RULES[k])))
                else:
                    w.setChecked(bool(int(rules.get(k, logic.DEFAULT_RULES[k]))))
            w.setEnabled(admin)
        if not keep_rules:
            self._rules_loaded = self._rules_now()
        self.b_rules.setVisible(admin)
        st = letters.letter_settings(db)
        keep_let = hasattr(self, "_let_loaded") and self._let_now() != self._let_loaded
        for k, w in self.let_w.items():
            if not keep_let:
                (w.setPlainText if isinstance(w, QPlainTextEdit) else w.setText)(st.get(k) or "")
            w.setReadOnly(not m.can("letter_formats"))
        if not keep_let:
            self._let_loaded = self._let_now()
        self.b_let.setVisible(m.can("letter_formats"))
        # users
        names = {p["id"]: p.get("short_name") or p["name"] for p in m.projects_all}
        from ..db import scope_ids
        if m.can("users"):
            users = db.list_users()
        else:
            users = [u for u in db.list_users() if u["id"] == m.user.get("id")]
        for u in users:
            u["_role"] = f"Level {u['level']} – {logic.ROLES.get(u['level'], '')}"
            ids = scope_ids(u.get("scope"))
            u["_scope"] = "All projects" if not ids or u["level"] >= 5 else ", ".join(names.get(i, str(i)) for i in ids)
            u["_active"] = "Active" if u.get("active") else "Withdrawn"
            u["last_login"] = (u.get("last_login") or "").replace("T", " ")[:16]
        self.users.set_rows(users)
        self.b_u_add.setVisible(m.can("users"))
        self.b_u_edit.setVisible(m.can("users"))
        self.b_u_pw.setVisible(m.can("users"))
        self._user_buttons()
        lvl = m.level
        self.me_lbl.setText(f"You are signed in as <b>{m.user.get('full_name') or m.user_name()}</b> – Level {lvl} "
                            f"({logic.ROLES.get(lvl)}). " + ("" if m.can("users") else
                                                            "Only the System Administrator manages users."))
        self.tabs.setTabVisible(self.audit_idx, m.can("audit"))
        self._audit_old = True
        self._show_audit()
        self.about_lbl.setText(
            f"For the {theme.ORG_NAME} – Water Supply Projects: project staff records, contract extensions with "
            "recommendation and approval by authority level, Cabinet decisions, MSD / DMS circulars, letters and "
            f"notifications.<br><br><b>Database:</b> {db.path}<br><b>Program data and log:</b> {runtime.data_dir()}"
            f"<br><b>Signed in:</b> {m.user_name()} (Level {lvl})"
            "<br><b>Keys:</b> Ctrl+F search · Ctrl+N new · Ctrl+S save in a window · Enter open the selected row · "
            "Esc close · F5 refresh · Ctrl+1 to Ctrl+8 the pages on the left")
