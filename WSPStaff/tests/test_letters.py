import docx

from wspstaff import letters


def test_builtin_formats_fill_completely(tmp_path):
    known = set(letters.PLACEHOLDERS) | set(letters.EXTRA_LABELS)
    for t, (_code, typed) in letters.LETTER_TYPES.items():
        p = letters.builtin_template(t, str(tmp_path))
        names = letters.scan_placeholders(p)
        assert "letter_no" in names and set(names) <= known, (t, set(names) - known)
        assert set(typed) <= set(names), t                   # every field typed for the letter is used in it
        out = letters.fill(p, str(tmp_path / f"{t}.docx"), {n: "X" for n in names})
        assert letters.scan_placeholders(out) == []


def test_office_formats_have_letterhead_and_sinhala_font(tmp_path):
    for t in letters.OFFICIAL:
        d = docx.Document(letters.builtin_template(t, str(tmp_path)))
        rfonts = d.styles["Normal"].element.rPr.rFonts
        assert rfonts.get(docx.oxml.ns.qn("w:cs")) == "Nirmala UI"
        assert round(d.sections[0].page_height.mm) == 297                  # A4
        pictures = d.inline_shapes
        assert len(pictures) == (0 if t == "Contract extension letter" else 2), t


def test_date_styles_and_day_blank(tmp_path):
    d = docx.Document()
    d.add_paragraph("{{letter_date}} | {{to_date:ymd}} | {{to_date:dmy}} | {{to_date:long}} | {{to_date:month_si}} | "
                    "{{to_date}}")
    d.add_paragraph("{{letter_date:ymd}} {{finance_date:ymd}}")
    src = str(tmp_path / "d.docx")
    d.save(src)
    assert letters.scan_placeholders(src) == ["letter_date", "to_date", "finance_date"]
    vals = {"letter_date": "15 Sep 2026", "to_date": "2027-03-31", "finance_date": "not known"}
    o = docx.Document(letters.fill(src, str(tmp_path / "a.docx"), vals))
    assert o.paragraphs[0].text == "15 Sep 2026 | 2027.03.31 | 31.03.2027 | 31 March 2027 | 2027 මාර්තු | 2027-03-31"
    assert o.paragraphs[1].text == "2026.09.15 not known"
    o = docx.Document(letters.fill(src, str(tmp_path / "b.docx"), {**vals, letters.DAY_BLANK: "1"}))
    assert o.paragraphs[1].text == "2026.09. not known"               # the day is written in when signing
    assert o.paragraphs[0].text.startswith("    Sep 2026 | 2027.03.31 |")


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
