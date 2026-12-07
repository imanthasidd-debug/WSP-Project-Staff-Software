import re

import pytest

from wspstaff import circulars


@pytest.fixture(scope="module")
def docs():
    return circulars.load_all()


def by_label(doc, label):
    return [s for s in doc.sections if s.label == label]


def doc(docs, short):
    return next(d for d in docs if d.short == short)


def test_both_circulars_load_with_their_pdfs(docs):
    assert [d.short for d in docs] == ["MSD 02/2026", "PA 10/2025"]            # newest first
    for d in docs:
        assert d.meta["number"] and d.meta["title"] and d.meta["date"]
        assert d.pdf_path.endswith(".pdf")
        import os
        assert os.path.getsize(d.pdf_path) > 100_000
        secs = [s for s in d.sections if s.level]
        assert len(secs) > 100
        assert all(s.text.strip() for s in secs)
        assert all(1 <= s.page <= s.page_end for s in secs)


def test_sections_tree_pages_and_tags(docs):
    msd, pa = doc(docs, "MSD 02/2026"), doc(docs, "PA 10/2025")
    [s] = by_label(msd, "2.2.7")
    assert [p.label for p in s.path] == ["2", "2.2", "2.2.7"] and s.page == 6
    assert {"recruitment", "authority"} <= s.tags                              # own tag and the parent's
    assert by_label(msd, "Annexure 01")[0].pages == "pp. 16-27"
    assert [x.label for x in msd.top][:3] == ["", "1", "2"]                    # the introduction has no number
    assert len(by_label(pa, "Schedule I")) == 1 and len(by_label(pa, "Schedule II")) == 1
    for d in docs:
        assert d.tags() <= set(circulars.TOPICS)
        for s in d.sections:
            if s.level:
                pages = [b.lines[0] for b in s.blocks if b.kind == "page"]
                assert pages == sorted(pages) and all(s.page <= p <= s.page_end for p in pages)


def test_tables_are_rectangular_and_rowspans_have_a_cell_above(docs):
    n = 0
    for d in docs:
        for s in d.sections:
            for b in s.blocks:
                if b.kind != "table":
                    continue
                n += 1
                widths = {len(r) for r in b.rows}
                assert len(widths) == 1, (d.short, s.heading, widths)
                assert b.head == 1, (d.short, s.heading)
                for ri, r in enumerate(b.rows):
                    for ci, c in enumerate(r):
                        if c == "^":
                            assert ri > b.head and b.rows[ri - 1][ci], (s.heading, ri, ci)
    assert n > 40


def test_schedule_two_scales_add_up(docs):
    pa = doc(docs, "PA 10/2025")
    [st] = [s for s in pa.sections if s.label == "Salary Structure for the Public Service - 2025"]
    [sc] = [s for s in pa.sections if s.label == "Salary Scales of Public Service - 2025"]
    rows = [b for b in st.blocks if b.kind == "table"][0].rows[1:]
    scales = {r[2]: r[3] for r in [b for b in sc.blocks if b.kind == "table"][0].rows[1:]}
    assert len(rows) == 62 and len(scales) == 62
    num = lambda x: int(x.replace(",", ""))  # noqa: E731
    for r in rows:
        ini, steps = num(r[3]), [(r[i], r[i + 1]) for i in range(4, 12, 2) if r[i] != "-"]
        total = ini + sum(int(y) * num(v) for y, v in steps)
        if r[12] != "-":
            assert total == num(r[12]), r[:3]
        # the same scale in the second table
        parts = [f"{num(r[3]):,}"] + [f"{y} x {num(v):,}" for y, v in steps] + ([r[12]] if r[12] != "-" else [])
        assert scales[r[2]] == " - ".join(parts), r[2]


def test_every_schedule_one_code_is_in_schedule_two(docs):
    pa = doc(docs, "PA 10/2025")
    [one] = by_label(pa, "Schedule I")
    [st] = [s for s in pa.sections if s.label == "Salary Structure for the Public Service - 2025"]
    codes = {r[2] for b in st.blocks if b.kind == "table" for r in b.rows[1:]}
    used = [r[1] for s in one.children for b in s.blocks if b.kind == "table" for r in b.rows[1:]]
    assert len(used) > 150
    for c in used:
        assert re.sub(r" step \d+$", "", c) in codes, c


def test_search_words_phrases_numbers_and_topics(docs):
    hits = circulars.search(docs, "overtime")
    assert {"4.4", "4.6"} <= {s.label for s in hits if s.doc.short == "MSD 02/2026"}
    assert any(s.doc.short == "PA 10/2025" for s in hits)
    assert circulars.search(docs, "2.2.9")[0].label == "2.2.9"                 # a section number comes first
    assert circulars.search(docs, "retire")                                   # part of a word
    q = circulars.make_query("MN 7-2025", docs)
    assert q.phrase == "mn 7-2025"
    assert all("mn 7-2025" in circulars.norm(s.find) for s in circulars.search(docs, q))
    assert circulars.search(docs, "61880") and circulars.search(docs, "61,880")   # with or without commas
    assert circulars.search(docs, "engineer qualifications")                  # words of the heading above count
    assert circulars.search(docs, "Accountants’ Service") == circulars.search(docs, "accountants' service")
    assert not circulars.search(docs, "zzzz-not-there")
    only = circulars.search(docs, "", tag="overtime")
    assert only and all("overtime" in s.tags for s in only)
    assert all(s.doc.id == "pa-10-2025" for s in circulars.search(docs, "salary", doc_id="pa-10-2025"))


def test_html_highlights_and_trims_long_tables(docs):
    q = circulars.make_query("MN 7-2025", docs)
    hits = circulars.search(docs, q)
    h = circulars.results_html(hits, query=q)
    assert "background-color" in h and "Showing the" in h and f"{len(hits)} sections found" in h
    # the original text is escaped, markup turned into HTML
    msd = doc(docs, "MSD 02/2026")
    page = circulars.document_html(msd, query=circulars.make_query("W&OP", docs))
    assert "W&amp;OP" in page and "**" not in page and "<b>Table 01</b>" in page
    assert circulars.home_html(docs).count('href="doc:') == 2


def test_markup_parser():
    text = ("id: t\nnumber: Test 1/2026\nshort: T 1\ntitle: Test\ndate: 2026-01-01\n====\n"
            "@page 1\n# 1 :: One\n@tags leave\nA paragraph\non two lines.\n\n"
            "a) first\ncontinued\nb) second\n\n"
            "> a note\n\n"
            "@page 2\n## 1.1 ~~ Added caption\n| H1 | H2\n|---|---\n| x | y\n| ^ | z\n@page 3\n| w | v\n")
    d = circulars.parse(text, "t.txt")
    one, sub = d.sections[1], d.sections[2]
    assert (one.label, one.title, one.page, one.page_end) == ("1", "One", 1, 3)       # with its subsection
    assert (sub.label, sub.caption, sub.page, sub.page_end, sub.tags) == ("1.1", "Added caption", 2, 3, {"leave"})
    kinds = [b.kind for b in one.blocks]
    assert kinds == ["para", "list", "note"]
    assert one.blocks[1].lines == [("a)", ["first", "continued"]), ("b)", ["second"])]
    table = sub.blocks[0]
    assert table.head == 1 and table.rows == [["H1", "H2"], ["x", "y"], ["^", "z"], ["w", "v"]]
    assert 'rowspan="2"' in circulars.document_html(d)
    with pytest.raises(ValueError):
        circulars.parse(text.replace("@tags leave", "@tags nonsense"), "t.txt")
