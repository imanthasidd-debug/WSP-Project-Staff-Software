"""Built-in circulars: the full text of key circulars, shipped with the program in assets/circulars.

Each circular is a plain-text file (UTF-8) with a small markup, read into a tree of sections that the
"Circular texts" tab in Approvals & Circulars shows, searches and filters by topic.

File layout
    key: value lines (id, number, short, title, issued_by, ref, date, effective, replaces, addressed_to, pdf)
    ====
    body

Body markup
    @page N             the following text is on page N of the original PDF
    @tags a, b          topics of the section just started (its subsections inherit them)
    # / ## / ###        section heading, level 1-3:
                          "# 4 :: Other Benefits"    label and the circular's own title
                          "## 4.4 ~~ Overtime"        label and a caption added for the contents (not circular text)
                          "## 1.1"                   label only
    blank line          ends a paragraph, list, table or note
    a) (a) i. 1. 1) -   list items; a line without a marker continues the item on a new line
    | a | b             table row ("|---" marks the row above as the header; a cell "^" joins the cell above)
    > text              a note added for this program, shown apart from the circular's text
    **bold**  *italic*  <br> (line break inside a table cell)
"""
from __future__ import annotations

import html
import os
import re
from dataclasses import dataclass, field

from .letter_formats import asset

FOLDER = "circulars"
FILES = ("msd_02_2026.txt", "pa_10_2025.txt")

# topic tag -> label for the topic filter, in the order shown
TOPICS = {
    "general": "General provisions",
    "prerequisites": "Project prerequisites",
    "cadre": "Cadre and posts",
    "recruitment": "Recruitment",
    "interview": "Advertising and interview panels",
    "qualifications": "Qualifications",
    "experts": "Project experts",
    "age": "Age limits",
    "authority": "Appointing and disciplinary authority",
    "released": "Officers released from the public service",
    "contract": "Contracts, renewal and extension",
    "salary": "Salaries and salary scales",
    "conversion": "Salary conversion",
    "promotion": "Promotion and efficiency bars",
    "allowances": "Allowances and benefits",
    "overtime": "Overtime and holiday pay",
    "leave": "Leave",
    "deductions": "Tax, EPF / ETF, gratuity and recoveries",
    "pension": "Pensions",
    "closure": "Notice, gratuity and project closure",
    "training": "Training",
    "performance": "Performance appraisal",
    "psc": "Project Steering Committee",
    "projects": "Project staff salaries",
}

HEAD_RX = re.compile(r"^(#{1,3})\s+(.*)$")
LIST_RX = re.compile(r"^(\(?[a-z]\)|\([ivx]+\)|[ivx]+\.|\d+[.)]|-)\s+(.*)$")


# ---------------------------------------------------------------------------------------------- model
@dataclass
class Block:
    kind: str                     # para, list, table, note, page
    lines: list = field(default_factory=list)   # para / note: lines; list: [(marker, [lines])]; page: [n]
    head: int = 0                 # table: number of header rows
    rows: list = field(default_factory=list)    # table: list of cell lists


@dataclass
class Section:
    doc: "Circular"
    index: int                    # position in doc.sections (also its anchor)
    level: int                    # 0 = text before the first heading, 1-3 = heading level
    label: str = ""
    title: str = ""               # the circular's own heading text
    caption: str = ""             # a caption added for the contents list
    page: int = 1
    page_end: int = 1
    own_tags: list = field(default_factory=list)
    tags: set = field(default_factory=set)       # own tags plus those of the parent sections
    parent: "Section | None" = None
    children: list = field(default_factory=list)
    blocks: list = field(default_factory=list)
    text: str = ""                # plain text of the heading and the section's own body
    find: str = ""                # text searched: the headings above it and `text`

    @property
    def anchor(self) -> str:
        return f"s{self.index}"

    @property
    def heading(self) -> str:
        """'4.4 Overtime' – label with the title or the added caption."""
        return " ".join(x for x in (self.label, self.title or self.caption) if x)

    @property
    def path(self) -> list:
        out, s = [], self
        while s is not None and s.level:
            out.append(s)
            s = s.parent
        return out[::-1]

    @property
    def breadcrumb(self) -> str:
        return " › ".join(s.heading for s in self.path)

    @property
    def pages(self) -> str:
        return f"p. {self.page}" if self.page_end == self.page else f"pp. {self.page}-{self.page_end}"


@dataclass
class Circular:
    id: str
    meta: dict
    path: str
    sections: list = field(default_factory=list)  # in document order; sections[0] is the preamble (level 0)

    @property
    def number(self):
        return self.meta.get("number", self.id)

    @property
    def short(self):
        return self.meta.get("short", self.number)

    @property
    def title(self):
        return self.meta.get("title", "")

    @property
    def pdf_path(self) -> str:
        return os.path.join(os.path.dirname(self.path), self.meta["pdf"]) if self.meta.get("pdf") else ""

    @property
    def top(self) -> list:
        return [s for s in self.sections if s.level and s.parent is None]

    def tags(self) -> set:
        return set().union(*(s.tags for s in self.sections))


# ---------------------------------------------------------------------------------------------- parsing
def _split_heading(rest: str):
    if " :: " in f" {rest} ":
        label, _, title = rest.partition("::")
        return label.strip(), title.strip(), ""
    if " ~~ " in f" {rest} ":
        label, _, cap = rest.partition("~~")
        return label.strip(), "", cap.strip()
    return rest.strip(), "", ""


def _cells(line: str) -> list:
    return [c.strip() for c in line.strip()[1:].split("|")]


def parse(text: str, path: str = "") -> Circular:
    head, sep, body = text.partition("\n====\n")
    if not sep:
        raise ValueError(f"{os.path.basename(path) or 'circular'}: no '====' line after the header")
    meta = {}
    for ln in head.splitlines():
        if ln.strip():
            k, _, v = ln.partition(":")
            meta[k.strip()] = v.strip()
    doc = Circular(meta.get("id") or os.path.splitext(os.path.basename(path))[0], meta, path)
    page = 1
    cur = Section(doc, 0, 0, page=1, page_end=1)
    doc.sections.append(cur)
    stack: list = []                       # open headings by level
    blk: Block | None = None
    pending = None                         # a page break not yet followed by text

    def close():
        nonlocal blk
        if blk is not None:
            cur.blocks.append(blk)
        blk = None

    def start(kind):
        """Close the open block and start a new one, after any page break that comes before it."""
        nonlocal blk, pending
        close()
        if pending is not None:
            cur.blocks.append(Block("page", [pending]))
            cur.page_end = max(cur.page_end, pending)
            pending = None
        blk = Block(kind)

    for no, raw in enumerate(body.splitlines(), 1):
        line = raw.rstrip()
        if line.startswith("@page"):
            page = int(line.split()[1])
            if blk is not None and blk.kind == "table":     # a table that runs on to the next page
                cur.page_end = max(cur.page_end, page)
            else:
                close()
                pending = page
            continue
        if line.startswith("@tags"):
            cur.own_tags = [t.strip() for t in line[5:].split(",") if t.strip()]
            unknown = [t for t in cur.own_tags if t not in TOPICS]
            if unknown:
                raise ValueError(f"{os.path.basename(path)} line {no}: unknown topic {', '.join(unknown)}")
            continue
        m = HEAD_RX.match(line)
        if m:
            close()
            level = len(m.group(1))
            label, title, cap = _split_heading(m.group(2))
            stack[:] = [s for s in stack if s.level < level]
            pending = None                  # the heading starts the new page
            cur = Section(doc, len(doc.sections), level, label, title, cap, page, page,
                          parent=stack[-1] if stack else None)
            if cur.parent:
                cur.parent.children.append(cur)
            doc.sections.append(cur)
            stack.append(cur)
            continue
        if not line.strip():
            close()
            continue
        if line.startswith("|"):
            if blk is None or blk.kind != "table":
                start("table")
            if re.match(r"^\|\s*-{3}", line):
                blk.head = len(blk.rows)
            else:
                blk.rows.append(_cells(line))
            continue
        if line.startswith(">"):
            if blk is None or blk.kind != "note":
                start("note")
            blk.lines.append(line[1:].strip())
            continue
        lm = LIST_RX.match(line)
        if lm and (blk is None or blk.kind in ("list", "para")):
            if blk is None or blk.kind != "list":
                start("list")
            blk.lines.append((lm.group(1), [lm.group(2)]))
            continue
        if blk is not None and blk.kind == "list":
            blk.lines[-1][1].append(line)
            continue
        if blk is None or blk.kind != "para":
            start("para")
        blk.lines.append(line)
    close()

    for s in doc.sections:
        s.tags = set(s.own_tags) | (s.parent.tags if s.parent else set())
        s.text = " ".join([s.label, s.title, s.caption] + [plain(b) for b in s.blocks])
    for s in doc.sections:    # words of the headings above count too: "engineer qualifications" finds Annexure 01
        s.find = " ".join([p.heading for p in s.path[:-1]] + [s.text])
    # a section ends where the next one of the same or a higher level starts
    for i, s in enumerate(doc.sections):
        nxt = next((t for t in doc.sections[i + 1:] if t.level <= s.level), None) if s.level else None
        last = doc.sections[nxt.index - 1] if nxt else doc.sections[-1]
        s.page_end = max(s.page_end, last.page_end if s.level else s.page_end)
    return doc


def plain(b: Block) -> str:
    """Searchable text of a block, without markup."""
    if b.kind == "page":
        return ""
    if b.kind == "table":
        parts = [c for r in b.rows for c in r if c != "^"]
    elif b.kind == "list":
        parts = [f"{m} {' '.join(ls)}" for m, ls in b.lines]
    else:
        parts = b.lines
    return _strip(" ".join(parts))


def _strip(s: str) -> str:
    s = s.replace("<br>", " ").replace("**", "")
    return re.sub(r"(?<![\w*])\*(\S(?:.*?\S)?)\*(?![\w*])", r"\1", s)


_CACHE: dict = {}


def folder() -> str:
    return asset(FOLDER)


def load_all(path: str | None = None) -> list:
    """All built-in circulars, newest first (parsed once)."""
    base = path or folder()
    if base not in _CACHE:
        docs = []
        for name in FILES:
            p = os.path.join(base, name)
            with open(p, encoding="utf-8") as f:
                docs.append(parse(f.read(), p))
        docs.sort(key=lambda d: d.meta.get("date", ""), reverse=True)
        _CACHE[base] = docs
    return _CACHE[base]


# ---------------------------------------------------------------------------------------------- search
_CODES = None


def salary_codes() -> list:
    """The salary codes of PA circular 10/2025 (MN 1-2025, PL 2-2025 …), for the salary scale drop-downs."""
    global _CODES
    if _CODES is None:
        found = set()
        try:
            with open(os.path.join(folder(), "pa_10_2025.txt"), encoding="utf-8") as fh:
                found = set(re.findall(r"\b([A-Z]{1,4}) ?(\d{1,2})-(2025)\b", fh.read()))
        except OSError:
            pass
        _CODES = [f"{a} {n}-{y}" for a, n, y in sorted(found, key=lambda t: (t[0], int(t[1])))]
    return _CODES


def norm(s: str) -> str:
    """Lower case, one kind of quote and dash, no thousands separators, single spaces."""
    s = s.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-")
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)
    return re.sub(r"\s+", " ", s).strip()


def terms(query: str) -> list:
    """Words of the query; "quoted words" stay together."""
    out = []
    for q, w in re.findall(r'"([^"]+)"|(\S+)', norm(query)):
        t = (q or w).strip()
        if t:
            out.append(t)
    return out


@dataclass
class Query:
    text: str = ""
    phrase: str = ""              # the whole query, when it is found as written
    words: list = field(default_factory=list)

    @property
    def active(self):
        return bool(self.words or self.phrase)

    @property
    def needles(self) -> list:
        return [self.phrase] if self.phrase else self.words

    def matches(self, text: str) -> bool:
        t = norm(text)
        return all(n in t for n in self.needles) if self.active else True

    def hits(self, text: str) -> int:
        t = norm(text)
        return sum(t.count(n) for n in self.needles)

    def regex(self):
        """A pattern that finds the needles in the original (not normalised) text, for highlighting."""
        if not self.active:
            return None
        alts = []
        for n in sorted(self.needles, key=len, reverse=True):
            parts = []
            for i, ch in enumerate(n):
                if ch == " ":
                    parts.append(r"\s+")
                elif ch == "'":
                    parts.append("['’‘]")
                elif ch == "-":
                    parts.append("[-–—]")
                else:
                    parts.append(re.escape(ch))
                if ch.isdigit() and i + 1 < len(n) and n[i + 1].isdigit():
                    parts.append(",?")
            alts.append("".join(parts))
        return re.compile("|".join(alts), re.I)


def make_query(text: str, docs: list | None = None) -> Query:
    """The whole query as a phrase when it occurs somewhere, otherwise all of its words."""
    q = Query(text=text, words=terms(text))
    whole = norm(text.replace('"', " "))
    if len(q.words) > 1 and docs is not None:
        if any(whole in norm(s.find) for d in docs for s in d.sections):
            q.phrase = whole
    return q


def search(docs: list, query: str | Query = "", tag: str | None = None, doc_id: str | None = None) -> list:
    """Sections that match: in document order, a section whose number is the query first."""
    q = query if isinstance(query, Query) else make_query(query, docs)
    out = []
    for d in docs:
        if doc_id and d.id != doc_id:
            continue
        for s in d.sections:
            if not s.level and not s.blocks:
                continue
            if tag and tag not in s.tags:
                continue
            if q.active and not q.matches(s.find):
                continue
            out.append(s)
    lab = norm(q.text)
    exact = [s for s in out if lab and norm(s.label) == lab]
    return exact + [s for s in out if s not in exact]


# ---------------------------------------------------------------------------------------------- HTML
def _inline(s: str, rx=None, mark="#FDE68A") -> str:
    """Escape text, apply **bold** / *italic* / <br>, and highlight what `rx` finds."""
    out = []
    for i, part in enumerate(s.split("<br>")):
        if i:
            out.append("<br>")
        pos = 0
        for m in re.finditer(r"\*\*(.+?)\*\*|(?<![\w*])\*(\S(?:.*?\S)?)\*(?![\w*])", part):
            out.append(_mark(part[pos:m.start()], rx, mark))
            if m.group(1) is not None:
                out.append(f"<b>{_mark(m.group(1), rx, mark)}</b>")
            else:
                out.append(f"<i>{_mark(m.group(2), rx, mark)}</i>")
            pos = m.end()
        out.append(_mark(part[pos:], rx, mark))
    return "".join(out)


def _mark(s: str, rx, mark) -> str:
    if not rx or not s:
        return html.escape(s, quote=False)
    out, pos = [], 0
    for m in rx.finditer(s):
        out.append(html.escape(s[pos:m.start()], quote=False))
        out.append(f'<span style="background-color:{mark}; color:#0F172A;">{html.escape(m.group(0), quote=False)}</span>')
        pos = m.end()
    out.append(html.escape(s[pos:], quote=False))
    return "".join(out)


@dataclass
class Style:
    text: str = "#0F172A"
    muted: str = "#64748B"
    faint: str = "#94A3B8"
    border: str = "#CBD5E1"
    grid: str = "#B6C2D1"         # table rules
    header: str = "#EEF3F8"
    note_bg: str = "#ECFEFF"
    note_border: str = "#67E8F9"
    link: str = "#0E7490"
    title: str = "#0B1F3A"
    mark: str = "#FDE68A"


def _table(b: Block, rx, st: Style, rows=None) -> str:
    """rows: indexes of the body rows to show (all when None)."""
    body = list(range(b.head, len(b.rows)))
    keep = body if rows is None else rows
    ncol = max(len(r) for r in b.rows)
    # rowspans: a "^" cell joins the cell above it
    span = {}
    show = list(range(b.head)) + keep
    for ci in range(ncol):
        anchor = None
        for ri in show:
            r = b.rows[ri]
            c = r[ci] if ci < len(r) else ""
            if c == "^" and anchor is not None and (rows is None):
                span[anchor] = span.get(anchor, 1) + 1
            else:
                anchor = (ri, ci)
    out = [f'<table width="100%" cellspacing="0" cellpadding="5" border="1" '
           f'style="border-collapse:collapse; border-color:{st.grid}; border-style:solid; margin-top:4px; '
           f'margin-bottom:8px;">']
    for ri in show:
        r = b.rows[ri]
        is_head = ri < b.head
        out.append("<tr>")
        for ci in range(ncol):
            c = r[ci] if ci < len(r) else ""
            if c == "^":
                if rows is None:
                    continue
                c = _above(b, ri, ci)
            tag = "th" if is_head else "td"
            rs = span.get((ri, ci), 1)
            attrs = f' rowspan="{rs}"' if rs > 1 else ""
            bg = f' bgcolor="{st.header}"' if is_head else ""
            align = ' align="left"' if is_head else ""
            out.append(f'<{tag}{attrs}{bg}{align} valign="top" style="border:1px solid {st.grid};">'
                       f'{_inline(c, rx, st.mark)}</{tag}>')
        out.append("</tr>")
    out.append("</table>")
    return "".join(out)


def _above(b: Block, ri, ci) -> str:
    while ri > 0:
        ri -= 1
        c = b.rows[ri][ci] if ci < len(b.rows[ri]) else ""
        if c != "^":
            return c
    return ""


def _row_text(b: Block, ri) -> str:
    return " ".join(_above(b, ri, ci) if c == "^" else c for ci, c in enumerate(b.rows[ri]))


def block_html(b: Block, rx, st: Style, q: Query | None = None, show_pages=True) -> str:
    if b.kind == "page":
        return (f'<p align="right" style="color:{st.faint}; font-size:8pt; margin:2px 0;">page {b.lines[0]} of the '
                f'original</p>') if show_pages else ""
    if b.kind == "para":
        return f'<p style="margin:4px 0 8px 0;">{"<br>".join(_inline(x, rx, st.mark) for x in b.lines)}</p>'
    if b.kind == "note":
        txt = "<br>".join(_inline(x, rx, st.mark) for x in b.lines)
        return (f'<table width="100%" cellspacing="0" cellpadding="7" style="margin:4px 0 8px 0;" '
                f'bgcolor="{st.note_bg}" border="1" bordercolor="{st.note_border}"><tr><td>'
                f'<span style="color:{st.muted}; font-size:8pt;"><b>NOTE ADDED IN THIS PROGRAM</b> – not part of '
                f'the circular</span><br>{txt}</td></tr></table>')
    if b.kind == "list":
        rows = "".join(f'<tr><td width="34" valign="top">{html.escape(m) if m != "-" else "•"}</td>'
                       f'<td valign="top">{"<br>".join(_inline(x, rx, st.mark) for x in ls)}</td></tr>'
                       for m, ls in b.lines)
        return f'<table cellspacing="0" cellpadding="2" style="margin:2px 0 8px 8px;">{rows}</table>'
    if b.kind == "table":
        sel = None
        n = len(b.rows) - b.head
        if q is not None and q.active and n > 8:
            texts = {ri: _row_text(b, ri) for ri in range(b.head, len(b.rows))}
            sel = [ri for ri, t in texts.items() if q.matches(t)]
            if not sel:
                sel = [ri for ri, t in texts.items() if any(w in norm(t) for w in q.needles + q.words)]
            if not sel or len(sel) == n:
                sel = None
        h = _table(b, rx, st, sel)
        if sel is not None:
            h += (f'<p style="color:{st.muted}; font-size:8pt; margin:0 0 8px 0;">Showing the {len(sel)} matching '
                  f'row{"s" if len(sel) != 1 else ""} of {n}. Open the section to see the whole table.</p>')
        return h
    return ""


def heading_html(s: Section, rx, st: Style, link=False) -> str:
    size = {1: "14pt", 2: "12pt", 3: "10.5pt"}.get(s.level, "12pt")
    lab = _inline(s.label, rx, st.mark)
    if s.title:
        txt = f"{lab}&nbsp;&nbsp;{_inline(s.title, rx, st.mark)}" if s.label else _inline(s.title, rx, st.mark)
    else:
        cap = (f'&nbsp;&nbsp;<span style="color:{st.faint}; font-weight:normal; font-style:italic;">'
               f'{_inline(s.caption, rx, st.mark)}</span>') if s.caption else ""
        txt = f"{lab}{cap}"
    if link:
        txt = f'<a href="sec:{s.doc.id}:{s.index}" style="color:{st.title}; text-decoration:none;">{txt}</a>'
    top = {1: 18, 2: 12, 3: 8}.get(s.level, 10)
    return (f'<a name="{s.anchor}"></a><p style="margin:{top}px 0 4px 0; font-size:{size}; font-weight:bold; '
            f'color:{st.title};">{txt}</p>')


def meta_html(d: Circular, st: Style, rx=None) -> str:
    rows = [("Issued by", d.meta.get("issued_by")), ("Reference", d.meta.get("ref")),
            ("Date", _dmy(d.meta.get("date"))), ("Effective from", _dmy(d.meta.get("effective"))),
            ("Replaces", d.meta.get("replaces")), ("Addressed to", d.meta.get("addressed_to"))]
    cells = "".join(f'<tr><td width="120" style="color:{st.muted};">{k}</td><td>{_inline(v, rx, st.mark)}</td></tr>'
                    for k, v in rows if v)
    return (f'<p style="font-size:16pt; font-weight:bold; color:{st.title}; margin:0;">{html.escape(d.number)}</p>'
            f'<p style="font-size:12pt; margin:2px 0 8px 0;">{_inline(d.title, rx, st.mark)}</p>'
            f'<table cellspacing="0" cellpadding="2">{cells}</table>'
            f'<p style="color:{st.muted}; font-size:8.5pt; margin:8px 0 4px 0;">Typed from the scanned original. '
            f'Headings in <i style="color:{st.faint};">grey italics</i> and boxed notes were added in this program to '
            f'help find things; everything else is the circular\'s own text. Page numbers refer to the original PDF, '
            f'which can be opened from here.</p><hr>')


def _dmy(iso):
    if not iso or len(iso) != 10:
        return iso
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def document_html(d: Circular, st: Style | None = None, query: Query | None = None) -> str:
    st = st or Style()
    rx = query.regex() if query else None
    out = [_wrap_start(st), meta_html(d, st, rx)]
    shown = 1
    for s in d.sections:
        if s.level:
            if s.page > shown:
                out.append(block_html(Block("page", [s.page]), rx, st))
                shown = s.page
            out.append(heading_html(s, rx, st))
        for b in s.blocks:
            out.append(block_html(b, rx, st))
            if b.kind == "page":
                shown = b.lines[0]
    out.append("</body></html>")
    return "".join(out)


def results_html(hits: list, st: Style | None = None, query: Query | None = None, topic: str | None = None,
                 limit: int = 80) -> str:
    st = st or Style()
    q = query or Query()
    rx = q.regex()
    what = []
    if q.phrase:
        what.append(f'the phrase “{html.escape(q.text.strip())}”')
    elif len(q.words) == 1:
        what.append(f"“{html.escape(q.words[0])}”")
    elif q.words:
        what.append("all of the words " + ", ".join(f"“{html.escape(w)}”" for w in q.words))
    if topic:
        what.append(f"topic <b>{html.escape(TOPICS.get(topic, topic))}</b>")
    n = len(hits)
    out = [_wrap_start(st), f'<p style="font-size:13pt; font-weight:bold; color:{st.title}; margin:0;">'
                            f'{n} section{"s" if n != 1 else ""} found</p>',
           f'<p style="color:{st.muted}; margin:2px 0 10px 0;">Sections with {" and ".join(what) or "any text"}. '
           f'Click a heading to read it in the whole circular.</p>']
    if not hits:
        out.append(f'<p style="color:{st.muted};">Nothing found. Try fewer or shorter words (a part of a word also '
                   f'matches, e.g. “retire”), a section number such as 2.2.9, or another topic.</p>')
    for s in hits[:limit]:
        crumbs = " › ".join(p.heading for p in s.path[:-1])
        out.append(f'<p style="color:{st.muted}; font-size:8.5pt; margin:14px 0 0 0;"><b>{html.escape(s.doc.short)}'
                   f'</b>{" · " + html.escape(crumbs) if crumbs else ""} · {s.pages}</p>')
        if s.level:
            out.append(heading_html(s, rx, st, link=True).replace("margin:18px", "margin:2px")
                       .replace("margin:12px", "margin:2px").replace("margin:8px", "margin:2px"))
        else:
            out.append(f'<p style="font-weight:bold; margin:2px 0 4px 0;"><a href="sec:{s.doc.id}:0">'
                       f'{html.escape(s.doc.number)}</a></p>')
        out.extend(block_html(b, rx, st, q, show_pages=False) for b in s.blocks)
        out.append(f'<hr style="color:{st.border};">')
    if n > limit:
        out.append(f'<p style="color:{st.muted};">… and {n - limit} more. Add a word or pick a topic to narrow '
                   f'the list.</p>')
    out.append("</body></html>")
    return "".join(out)


def home_html(docs: list, st: Style | None = None) -> str:
    st = st or Style()
    out = [_wrap_start(st), f'<p style="font-size:14pt; font-weight:bold; color:{st.title}; margin:0;">'
                            f'Circular texts</p>',
           f'<p style="color:{st.muted}; margin:2px 0 12px 0;">The full text of these circulars is built into the '
           f'program. Type in the search box to find every section that mentions something, pick a topic to see all '
           f'the provisions on it together, or pick a section in the contents to read it.</p>']
    for d in docs:
        n = sum(1 for s in d.sections if s.level)
        topics = ", ".join(TOPICS[t] for t in TOPICS if t in d.tags())
        out.append(f'<table width="100%" cellspacing="0" cellpadding="10" border="1" bordercolor="{st.border}" '
                   f'style="margin-bottom:12px;"><tr><td>'
                   f'<p style="font-size:12.5pt; font-weight:bold; margin:0;"><a href="doc:{d.id}" '
                   f'style="color:{st.link};">{html.escape(d.number)}</a></p>'
                   f'<p style="margin:2px 0 6px 0;">{html.escape(d.title)}</p>'
                   f'<p style="color:{st.muted}; font-size:8.5pt; margin:0;">{html.escape(d.meta.get("issued_by", ""))}'
                   f' · dated {_dmy(d.meta.get("date"))} · effective {_dmy(d.meta.get("effective"))} · {n} sections'
                   f'</p><p style="color:{st.muted}; font-size:8.5pt; margin:4px 0 0 0;">Topics: {topics}</p>'
                   f'</td></tr></table>')
    out.append("</body></html>")
    return "".join(out)


def _wrap_start(st: Style) -> str:
    return f'<html><body style="color:{st.text}; font-size:10pt;">'
