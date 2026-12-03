from make_sample_data import make
from wspstaff import importer


def test_sample_import_and_reimport(db, tmp_path):
    path = make(str(tmp_path / "sample.xlsx"), rows=30)
    plan = importer.analyse(db, importer.read_workbook(path))
    assert plan["counts"]["new"] == 30
    assert plan["fixes"] >= 1                      # the date typed in the NIC column is moved
    res = importer.apply(db, plan)
    assert res["new"] == 30 and res["projects"] >= 1
    again = importer.analyse(db, importer.read_workbook(path))
    assert again["counts"].get("same") == 30 and not again["counts"].get("new")
    e = db.find_employee(emp_no="9900000")
    assert e and e["project_id"] and e["nic"]
