import docx

from wspstaff import letters


def test_builtin_formats_fill_completely(tmp_path):
    for t in letters.LETTER_TYPES:
        p = letters.builtin_template(t, str(tmp_path))
        names = letters.scan_placeholders(p)
        assert "designation" in names or "subject" in names
        out = letters.fill(p, str(tmp_path / f"{t}.docx"), {n: "X" for n in names})
        assert letters.scan_placeholders(out) == []


def test_placeholder_split_across_runs_keeps_formatting(tmp_path):
    d = docx.Document()
    p = d.add_paragraph()
    p.add_run("Dear {{sal")
    r = p.add_run("utation}}, No. {{ emp_no }}")
    r.bold = True
    d.sections[0].header.paragraphs[0].text = "Ref {{letter_no}}"
    t = d.add_table(rows=1, cols=1)
    t.cell(0, 0).paragraphs[0].add_run("{{country}} / {{office_address}}")
    src = str(tmp_path / "t.docx")
    d.save(src)
    assert letters.scan_placeholders(src) == ["salutation", "emp_no", "country", "office_address", "letter_no"]
    out = letters.fill(src, str(tmp_path / "o.docx"), {"salutation": "Madam", "emp_no": "123", "letter_no": "A/1"})
    o = docx.Document(out)
    assert o.paragraphs[0].text == "Dear Madam, No. 123"
    assert o.paragraphs[0].runs[1].bold
    assert o.sections[0].header.paragraphs[0].text == "Ref A/1"
    assert o.tables[0].cell(0, 0).text == f"{letters.BLANK} / "      # unknown -> dots, quiet field -> nothing
