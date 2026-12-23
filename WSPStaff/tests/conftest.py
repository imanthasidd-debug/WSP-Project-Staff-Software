import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))


@pytest.fixture
def db(tmp_path):
    from wspstaff.db import Database
    d = Database(str(tmp_path / "WSP Staff.db"))
    d.save_user({"username": "admin", "full_name": "Admin", "level": 5}, "Admin#2026x", first_admin=True)
    u, why = d.verify_user("admin", "Admin#2026x")
    assert u, why
    for name, lvl in (("deo", 2), ("pd", 3), ("agm", 4), ("view", 1)):
        d.save_user({"username": name, "full_name": name.upper(), "level": lvl}, "Pass#2026x")
    yield d
    d.close()


def sign_in(db, name, pw="Pass#2026x"):
    u, why = db.verify_user(name, pw)
    assert u, why
    return u


# ------------------------------------------------------------------ the program's windows, offscreen
@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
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
