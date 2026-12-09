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
        assert len(pictures) == (0 if t in ("Contract extension letter", "Gratuity particulars") else 2), t


def test_only_the_office_formats_are_offered(tmp_path):
    assert set(letters.LETTER_TYPES) == {"Appointment letter", "Contract extension letter", "Service certificate",
                                         "End of service letter", "Release letter", "Gratuity particulars"}
    assert letters.OFFICIAL == set(letters.LETTER_TYPES)
    text = "\n".join(p.text for p in docx.Document(letters.builtin_template("Appointment letter", str(tmp_path)))
                     .paragraphs)
    assert "{{salutation_si}}," in text and "{{interview_date:month_si}} මස" in text
    assert "{{project_address_si}}" in text and "වාර්තා කරමි / නොකරමි" in text
    form = docx.Document(letters.builtin_template("Gratuity particulars", str(tmp_path)))
    cells = "\n".join(c.text for t in form.tables for r in t.rows for c in r.cells)
    for field in ("{{total_salary}}", "{{completed_years}}", "{{gratuity_rate}}", "{{gratuity_net}}",
                  "{{bank_details}}"):
        assert field in cells, field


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


def _with_body_xml(tmp_path, xml: str) -> str:
    """A .docx whose body gets the given WordprocessingML (text boxes, content controls, links…)."""
    from lxml import etree
    d = docx.Document()
    d.add_paragraph("first")
    wrap = ('<w:body xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">' + xml + '</w:body>')
    for el in etree.fromstring(wrap):
        d.element.body.insert(len(d.element.body) - 1, el)          # before sectPr
    path = str(tmp_path / "x.docx")
    d.save(path)
    return path


def _all_text(path) -> str:
    root = docx.Document(path).element
    ns = {"w": letters.W_NS}
    return "|".join("".join(t.text or "" for t in p.iterfind(".//w:t", ns)) for p in root.iter(letters._W + "p")
                    if not list(p.iter(letters._W + "p"))[1:])


def test_text_boxes_content_controls_links_and_deleted_text(tmp_path):
    src = _with_body_xml(tmp_path, """
      <w:p><w:r><w:t>Box: </w:t></w:r><w:r><w:pict><wps:txbx><w:txbxContent>
        <w:p><w:r><w:t>{{name}}</w:t></w:r></w:p></w:txbxContent></wps:txbx></w:pict></w:r></w:p>
      <w:p><w:sdt><w:sdtContent><w:r><w:t>NIC {{</w:t></w:r><w:r><w:t>nic}}</w:t></w:r></w:sdtContent></w:sdt></w:p>
      <w:p><w:hyperlink r:id="rId99"><w:r><w:t>{{email}}</w:t></w:r></w:hyperlink></w:p>
      <w:p><w:del><w:r><w:delText>{{old}}</w:delText></w:r></w:del><w:r><w:t>kept {{emp_no}}</w:t></w:r></w:p>""")
    assert letters.scan_placeholders(src) == ["name", "nic", "email", "emp_no"]
    out = letters.fill(src, str(tmp_path / "o.docx"),
                       {"name": "A.B. SAMPLE", "nic": "199012345678", "email": "a@b.lk", "emp_no": "9900001"})
    text = _all_text(out)
    for want in ("A.B. SAMPLE", "NIC 199012345678", "a@b.lk", "kept 9900001"):
        assert want in text, (want, text)
    assert "{{" not in text and letters.scan_placeholders(out) == []


def test_other_names_and_capitals_for_fields(tmp_path):
    d = docx.Document()
    d.add_paragraph("{{Employee Name}} / {{NIC No}} / {{Ref No}} / {{DATE:dmy}} / {{Post}} / {{Emp. No}} / {{flight_no}}")
    src = str(tmp_path / "a.docx")
    d.save(src)
    assert letters.scan_placeholders(src) == ["name", "nic", "letter_no", "letter_date", "designation", "emp_no",
                                              "flight_no"]
    vals = {"name": "A SAMPLE", "nic": "1990", "letter_no": "W/1", "letter_date": "2026-12-07",
            "designation": "Engineer", "emp_no": "99", "flight_no": "UL 225"}
    o = docx.Document(letters.fill(src, str(tmp_path / "o.docx"), vals))
    assert o.paragraphs[0].text == "A SAMPLE / 1990 / W/1 / 07.12.2026 / Engineer / 99 / UL 225"
    for alias, target in letters.ALIASES.items():          # every other name leads to a real field
        assert target in letters.PLACEHOLDERS or target in letters.EXTRA_LABELS, (alias, target)
        assert letters.canonical(alias) == target


def test_line_breaks_in_values_and_no_stretched_lines(tmp_path):
    d = docx.Document()
    d.add_paragraph("Address: {{address}} end")
    src = str(tmp_path / "a.docx")
    d.save(src)
    out = letters.fill(src, str(tmp_path / "o.docx"), {"address": "No. 1, Main Street,\nAmpara"})
    o = docx.Document(out)
    p = o.paragraphs[0]._p
    assert len(p.findall(".//" + letters._W + "br")) == 1
    assert o.paragraphs[0].text == "Address: No. 1, Main Street,\nAmpara end"
    compat = o.settings.element.find(letters._W + "compat")
    assert compat is not None and compat.find(letters._W + "doNotExpandShiftReturn") is not None
    # without line breaks the format's settings are left alone
    o = docx.Document(letters.fill(src, str(tmp_path / "p.docx"), {"address": "Ampara"}))
    compat = o.settings.element.find(letters._W + "compat")
    assert compat is None or compat.find(letters._W + "doNotExpandShiftReturn") is None
    # the built-in formats have it set
    b = docx.Document(letters.builtin_template("Appointment letter", str(tmp_path)))
    assert b.settings.element.find(letters._W + "compat").find(letters._W + "doNotExpandShiftReturn") is not None


def test_pdf_engines_and_errors(tmp_path, monkeypatch):
    import pytest

    from wspstaff import pdf
    with pytest.raises(pdf.PdfError):
        pdf.to_pdf(str(tmp_path / "missing.docx"))
    src = str(tmp_path / "a.docx")
    docx.Document().save(src)
    monkeypatch.setattr(pdf, "engines", lambda: [])
    with pytest.raises(pdf.PdfError, match="Microsoft Word"):
        pdf.to_pdf(src)


def test_letter_to_pdf_with_libreoffice(tmp_path):
    import pytest

    from wspstaff import pdf
    if not pdf.soffice_path():
        pytest.skip("LibreOffice is not installed")
    t = "Appointment letter"
    p = letters.builtin_template(t, str(tmp_path))
    names = letters.scan_placeholders(p)
    out = letters.fill(p, str(tmp_path / "filled.docx"), {n: f"<{n}>" for n in names})
    made = pdf.to_pdf(out, str(tmp_path / "letter.pdf"), engine="libreoffice")
    with open(made, "rb") as f:
        assert f.read(5) == b"%PDF-"
