from datetime import date

from wspstaff import logic


def test_nic_old_and_new():
    a = logic.nic_info("901234567V")          # 1990, day 123 -> 03 May
    assert a["valid"] and a["dob"] == date(1990, 5, 2)        # NIC days count 29 Feb in every year
    assert a["gender"] == "Male" and a["kind"] == "old"
    b = logic.nic_info("199062312345")        # 1990, day 623 -> female, day 123
    assert b["valid"] and b["gender"] == "Female" and b["kind"] == "new"
    assert b["dob"] == a["dob"]
    assert not logic.nic_info("12/05/1990")["valid"]
    assert "missing" in logic.nic_info("901234567")["error"]
    assert not logic.nic_info("1851234567V")["valid"]


def test_mask_and_dates():
    assert logic.mask_nic("199062312345").startswith("19") and "•" in logic.mask_nic("199062312345")
    assert logic.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert logic.to_date("31/12/2026") == date(2026, 12, 31)
    assert logic.fmt_date("2026-12-31") == "31 Dec 2026"
    assert logic.next_ref("EXT", ["EXT/2026/0007", "EXT/2025/0099"], 2026) == "EXT/2026/0008"


def test_suggest_period_caps_at_project_and_age():
    rules = dict(logic.DEFAULT_RULES)
    emp = {"contract_end": "2026-12-31", "dob": "1990-01-01"}
    s, e, why = logic.suggest_period(emp, {"closing_date": "2027-06-30"}, rules)
    assert s == date(2027, 1, 1) and e == date(2027, 6, 30) and "project" in why
    old = {"contract_end": "2026-12-31", "dob": "1967-03-10"}
    s, e, why = logic.suggest_period(old, {"closing_date": "2028-12-31"}, rules)
    assert e == logic.limit_date("1967-03-10", rules) and "age" in why


def test_check_extension_levels():
    rules = dict(logic.DEFAULT_RULES)
    emp = {"status": "Active", "contract_end": "2026-12-31", "dob": "1990-01-01", "pmu_om": "PMU", "designation": "X"}
    out = logic.check_extension(emp, {"closing_date": "2027-06-30"}, "2027-01-01", "2027-12-31", rules,
                                performance="Good")
    kinds = {k for k, _m in out}
    assert "warn" in kinds and "error" not in kinds
    out = logic.check_extension(emp, None, "2027-01-01", "2026-12-01", rules)
    assert any(k == "error" for k, _m in out)
    out = logic.check_extension(emp, None, "2027-01-01", "2027-12-31", rules, other_open=True)
    assert any(k == "error" and "in progress" in m for k, m in out)


def test_workflow_rules():
    x = {"status": "Submitted", "created_by": "deo", "submitted_by": "deo"}
    assert logic.allowed_actions(x, 2, "deo") == ["cancel"]
    assert "recommend" in logic.allowed_actions(x, 3, "pd")
    assert logic.sod_conflict(x, "recommend", "deo") is not None
    x = {"status": "Recommended", "created_by": "deo", "submitted_by": "deo", "recommended_by": "pd"}
    assert "approve" in logic.allowed_actions(x, 4, "agm")
    assert logic.sod_conflict(x, "approve", "pd")          # recommender cannot approve
    assert logic.sod_conflict(x, "approve", "agm") is None
    assert not logic.can(1, "view_personal") and logic.can(4, "letter_formats") and not logic.can(3, "letter_formats")
