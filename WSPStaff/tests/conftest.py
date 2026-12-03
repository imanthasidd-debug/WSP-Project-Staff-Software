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
