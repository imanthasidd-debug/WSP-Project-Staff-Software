"""Letters as PDF without Microsoft Word.

Reads a Word letter (.docx) and lays it out with the text engine of the program itself (Qt), which joins Sinhala
letters and vowel signs correctly on every PC. Older versions of Word do not, so the PDF of a Sinhala letter
depended on the Office version of each PC.

It covers what the built-in letters use, and simple formats made in Word: text in different fonts and sizes, bold,
italic, underline, colour, alignment, indents, tab stops, spacing, paragraph borders, tables (merged cells, borders,
shading), pictures in line with the text, headers and footers. A format with anything else (numbered lists made by
Word, text boxes, columns, fields …) raises Unsupported, and Word or LibreOffice makes that PDF (pdf.py).
"""
from __future__ import annotations

import functools
import os
import re
import struct
from dataclasses import dataclass, field, replace

from docx import Document
from docx.oxml.ns import qn
from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QPointF, QRectF, QSizeF, Qt, QTextBoundaryFinder
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QPageLayout, QPageSize, QPainter,
                           QPainterPath, QPdfWriter, QPen, QRawFont)

DPI = 1200
TW = DPI / 1440                 # one twip (1/20 point) in device units
EMU = DPI / 914400              # one EMU (picture sizes) in device units
PT = DPI / 72                   # one point in device units

SI_FONTS = ("Nirmala UI", "Nirmala Text", "Iskoola Pota", "Noto Sans Sinhala", "Noto Serif Sinhala")
_SINHALA = re.compile(r"[\u0D80-\u0DFF\u200C\u200D]")
_ATOM = re.compile("[\\t\u2028]| +|[^ \\t\u2028\u2013\u200b-]*[\u2013\u200b-]|[^ \\t\u2028\u2013\u200b-]+")

# What is understood (or safe to leave out) in each kind of properties; anything else: Unsupported
_RPR = {"rStyle", "rFonts", "b", "bCs", "i", "iCs", "sz", "szCs", "u", "color", "lang", "noProof", "cs", "kern",
        "webHidden", "rtl"}
_PPR = {"pStyle", "keepNext", "keepLines", "pageBreakBefore", "widowControl", "pBdr", "tabs", "spacing", "ind",
        "contextualSpacing", "jc", "rPr", "snapToGrid", "autoSpaceDE", "autoSpaceDN", "adjustRightInd", "outlineLvl",
        "suppressAutoHyphens", "suppressLineNumbers", "textAlignment", "overflowPunct", "wordWrap", "kinsoku",
        "topLinePunct", "bidi", "suppressOverlap", "mirrorIndents"}
_TBLPR = {"tblStyle", "tblW", "jc", "tblInd", "tblBorders", "tblLayout", "tblCellMar", "tblLook", "tblCaption",
          "tblDescription", "tblStyleRowBandSize", "tblStyleColBandSize"}
_TCPR = {"tcW", "gridSpan", "vMerge", "tcBorders", "shd", "noWrap", "tcMar", "vAlign", "hideMark"}
_TRPR = {"trHeight", "cantSplit", "tblHeader", "cnfStyle"}
_IGNORED = {"bookmarkStart", "bookmarkEnd", "proofErr", "permStart", "permEnd", "lastRenderedPageBreak"}
_JC = {"start": "left", "end": "right", "distribute": "both", "thaiDistribute": "both"}


class Unsupported(Exception):
    """The letter has something this module does not lay out (the text says what)."""


def _tag(el) -> str:
    return el.tag.split("}")[-1] if isinstance(el.tag, str) else ""


def _get(el, name, default=None):
    return default if el is None else el.get(qn("w:" + name), default)


def _on(el) -> bool:
    return _get(el, "val", "1") not in ("0", "false", "off", "none")


def _tw(v, what="a size") -> float:
    """A measure in twips; Word also writes them with a unit."""
    v = str(v)
    try:
        if v[-2:] in ("pt", "cm", "mm", "in"):
            return float(v[:-2]) * {"pt": 20, "cm": 566.93, "mm": 56.693, "in": 1440}[v[-2:]]
        return float(v)
    except ValueError:
        raise Unsupported(f"{what} given as “{v}”") from None


def sinhala_font() -> str | None:
    """The font of this PC used for Sinhala letters when the one named in the letter is not installed."""
    have = set(QFontDatabase.families())
    for f in SI_FONTS:
        if f in have:
            return f
    more = QFontDatabase.families(QFontDatabase.Sinhala)
    return more[0] if more else None


@functools.lru_cache(maxsize=64)
def line_heights(family: str, bold: bool, italic: bool) -> tuple[float, float] | None:
    """Height of a line above and below its base line, for a letter size of 1, by the rule of Word: the Windows
    ascent and descent in the font's own tables, and the font's line gap above them. (Qt takes other numbers of
    the font on some PCs, and the pages would end in other places than in Word.)"""
    f = QFont(family)
    f.setPixelSize(100)
    f.setBold(bold)
    f.setItalic(italic)
    raw = QRawFont.fromFont(f)
    os2, hhea, em = bytes(raw.fontTable("OS/2")), bytes(raw.fontTable("hhea")), raw.unitsPerEm()
    if len(os2) < 78 or len(hhea) < 10 or not em:
        return None
    asc, desc, gap = struct.unpack(">hhh", hhea[4:10])
    up, down = struct.unpack(">HH", os2[74:78])
    if not up + down:
        return None
    return (up + max(0, gap - (up + down - (asc - desc)))) / em, down / em


@functools.lru_cache(maxsize=64)
def mixed_up(family: str, bold: bool, italic: bool, sinhala: bool) -> bool:
    """Whether the PDF writer takes the bold (or italic) letters of a font for its regular ones. Windows 11 keeps all
    styles of Nirmala UI in one file, and Qt then puts only the first style it meets into the PDF, for all of them.
    Found by making a small PDF with both styles: it must hold two fonts."""
    if not (bold or italic):
        return False
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    w = QPdfWriter(buf)
    painter = QPainter(w)
    for b, i in ((False, False), (bold, italic)):
        f = QFont(family, 12)
        f.setBold(b)
        f.setItalic(i)
        painter.setFont(f)
        painter.drawText(QPointF(100, 100), "ක" if sinhala else "a")
    painter.end()
    return bytes(buf.data()).count(b"/Type /FontDescriptor") < 2


# ------------------------------------------------------------------------------------------- styles
class _Styles:
    """Fonts, sizes and paragraph settings: document defaults → styles → the paragraph or word itself."""

    def __init__(self, doc):
        root = doc.styles.element
        self.by_id = {_get(s, "styleId"): s for s in root if _tag(s) == "style"}
        self.default_p = next((i for i, s in self.by_id.items()
                               if _get(s, "type") == "paragraph" and _get(s, "default") in ("1", "true")), None)
        self.default_t = next((i for i, s in self.by_id.items()
                               if _get(s, "type") == "table" and _get(s, "default") in ("1", "true")), None)
        self.doc_r = root.find(f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}/{qn('w:rPr')}")
        self.doc_p = root.find(f"{qn('w:docDefaults')}/{qn('w:pPrDefault')}/{qn('w:pPr')}")
        self.theme = self._theme(doc)

    @staticmethod
    def _theme(doc) -> dict:
        for rel in doc.part.rels.values():
            if rel.reltype.endswith("/theme") and not rel.is_external:
                x = rel.target_part.blob.decode("utf-8", "replace")
                out = {}
                for kind in ("major", "minor"):
                    m = re.search(rf"<a:{kind}Font>(.*?)</a:{kind}Font>", x, re.S)
                    part = m.group(1) if m else ""
                    lat = re.search(r'<a:latin[^>]*typeface="([^"]*)"', part)
                    si = re.search(r'script="Sinh"[^>]*typeface="([^"]*)"', part)
                    out[kind] = lat.group(1) if lat else ""
                    out[kind + "Bidi"] = si.group(1) if si else ""
                return out
        return {}

    def chain(self, sid) -> list:
        out = []
        while sid in self.by_id and len(out) < 20:
            s = self.by_id[sid]
            out.insert(0, s)
            sid = _get(s.find(qn("w:basedOn")), "val")
        return out

    # ---------------------------------------------------------------- words
    def _apply_r(self, d, rpr):
        if rpr is None:
            return
        for el in rpr:
            t = _tag(el)
            if t not in _RPR:
                raise Unsupported(f"text effects ({t})")
            if t == "rFonts":
                for key, names in (("latin", ("ascii", "hAnsi")), ("si", ("cs",))):
                    for n in names:
                        v = _get(el, n)
                        th = _get(el, "cstheme" if n == "cs" else n + "Theme")
                        if th:
                            v = self.theme.get(("major" if th.startswith("major") else "minor")
                                               + ("Bidi" if n == "cs" else "")) or v
                        if v:
                            d[key] = v
                            break
            elif t in ("sz", "szCs"):
                d[t] = float(_get(el, "val")) / 2
            elif t in ("b", "bCs", "i", "iCs"):
                d[t] = _on(el)
            elif t == "u":
                v = _get(el, "val", "single")
                if v not in ("single", "none", "double", "thick", "words", "dotted", "dash"):
                    raise Unsupported(f"underline style ({v})")
                d["u"] = None if v == "none" else v
            elif t == "color":
                v = _get(el, "val", "auto")
                d["color"] = None if v == "auto" else v

    def run(self, base: dict, rpr) -> dict:
        d = dict(base)
        if rpr is not None:
            rs = _get(rpr.find(qn("w:rStyle")), "val")
            for s in self.chain(rs) if rs else ():
                self._apply_r(d, s.find(qn("w:rPr")))
            self._apply_r(d, rpr)
        return d

    # ---------------------------------------------------------------- paragraphs
    def _apply_p(self, d, ppr):
        if ppr is None:
            return
        for el in ppr:
            t = _tag(el)
            if t == "numPr" and _get(el.find(qn("w:numId")), "val") == "0":
                continue
            if t not in _PPR:
                raise Unsupported({"numPr": "a numbered or bulleted list made by Word", "sectPr": "several sections",
                                   "framePr": "a text frame", "shd": "a shaded paragraph"}.get(t, t))
            if t in ("keepNext", "keepLines", "pageBreakBefore", "widowControl", "contextualSpacing"):
                d[t] = _on(el)
            elif t == "bidi" and _on(el):
                raise Unsupported("right-to-left text")
            elif t == "jc":
                v = _get(el, "val", "left")
                d["jc"] = _JC.get(v, v)
            elif t == "spacing":
                for k in ("before", "after", "line"):
                    if _get(el, k) is not None:
                        d[k] = _tw(_get(el, k))
                if _get(el, "line") is not None:
                    d["lineRule"] = _get(el, "lineRule", "auto")
                for k in ("before", "after"):
                    if _get(el, k + "Autospacing") in ("1", "true", "on"):
                        d[k] = 280.0
            elif t == "ind":
                for k, names in (("left", ("left", "start")), ("right", ("right", "end"))):
                    for n in names:
                        if _get(el, n) is not None:
                            d[k] = _tw(_get(el, n))
                if _get(el, "hanging") is not None:
                    d["first"] = -_tw(_get(el, "hanging"))
                elif _get(el, "firstLine") is not None:
                    d["first"] = _tw(_get(el, "firstLine"))
            elif t == "tabs":
                stops = dict(d.get("tabs") or {})
                for tb in el:
                    pos, kind = round(_tw(_get(tb, "pos"))), _get(tb, "val", "left")
                    if kind == "clear":
                        stops.pop(pos, None)
                    elif _get(tb, "leader", "none") != "none":
                        raise Unsupported("tab stops with dots or lines")
                    elif kind != "bar":
                        stops[pos] = _JC.get(kind, kind)
                d["tabs"] = stops
            elif t == "pBdr":
                d["pBdr"] = {**(d.get("pBdr") or {}), **{_tag(b): _border(b) for b in el}}

    def paragraph(self, ppr, table_style=None) -> tuple[dict, dict]:
        """(paragraph settings, settings of its words)"""
        p, r = {}, {"latin": "Times New Roman", "si": "", "sz": 10.0, "szCs": 10.0}
        self._apply_p(p, self.doc_p)
        self._apply_r(r, self.doc_r)
        styles = self.chain(table_style) if table_style else []
        styles += self.chain(_get(ppr.find(qn("w:pStyle")) if ppr is not None else None, "val") or self.default_p)
        for s in styles:
            self._apply_p(p, s.find(qn("w:pPr")))
            self._apply_r(r, s.find(qn("w:rPr")))
        self._apply_p(p, ppr)
        return p, r


def _border(el) -> dict | None:
    v = _get(el, "val", "nil")
    if v in ("nil", "none"):
        return None
    c = _get(el, "color", "auto")
    return {"style": v, "w": max(float(_get(el, "sz", 4)) / 8, 0.25) * PT, "space": float(_get(el, "space", 0)) * PT,
            "color": "000000" if c == "auto" else c}


# ------------------------------------------------------------------------------------------- laid-out pieces
@dataclass
class _Piece:
    """Something with a height that is not divided between two pages; draw(painter, x, y)."""
    h: float
    draw: object = None


@dataclass
class _Atom:
    kind: str                       # word, space, tab, br
    text: str
    font: QFont
    fm: QFontMetricsF
    d: dict
    w: float


@dataclass
class _Block:
    pieces: list
    before: float = 0.0
    after: float = 0.0
    keep_next: bool = False
    keep_lines: bool = False
    new_page: bool = False
    widow: bool = False
    style: str | None = None
    contextual: bool = False
    table: bool = False
    deco: object = None             # deco(painter, x, y, height, first, last): borders around the lines on a page

    @property
    def height(self):
        return sum(p.h for p in self.pieces)


@dataclass
class _Cell:
    x: float
    w: float
    blocks: list
    margins: tuple
    valign: str
    borders: dict
    fill: str | None
    rows: int = 1
    h: float = field(default=0.0)


class _Layout:
    def __init__(self, doc, device):
        self.doc, self.device = doc, device
        self.st = _Styles(doc)
        have = set(QFontDatabase.families())
        self.si_default = sinhala_font()
        self.have = have
        s = doc.settings.element
        self.tab = _tw(_get(s.find(qn("w:defaultTabStop")), "val", 720)) or 720
        mode = [_get(c, "val") for c in s.iter(qn("w:compatSetting")) if _get(c, "name") == "compatibilityMode"]
        self.old_tables = not mode or int(mode[0] or 0) < 15        # the text, not the border, starts at the margin
        self._fonts: dict = {}
        self._tall: dict = {}

    # ---------------------------------------------------------------- fonts
    def font(self, r: dict, sinhala: bool) -> QFont:
        if sinhala:
            fam = r["si"] if r["si"] in self.have and self._has_sinhala(r["si"]) else self.si_default or r["latin"]
        else:
            fam = r["latin"]
        f = QFont(QFont(fam), self.device)
        f.setPointSizeF(max(1.0, r["szCs" if sinhala else "sz"]))
        f.setBold(bool(r.get("bCs" if sinhala else "b")))
        f.setItalic(bool(r.get("iCs" if sinhala else "i")))
        f.setHintingPreference(QFont.PreferNoHinting)
        f.setKerning(False)                                         # as Word sets these letters
        if not sinhala:
            for t in ("liga", "clig"):
                f.setFeature(QFont.Tag(t), 0)
        return f

    def metrics(self, r: dict, sinhala: bool) -> tuple[QFont, QFontMetricsF]:
        key = (sinhala, r["si"], r["latin"], r["szCs" if sinhala else "sz"], bool(r.get("bCs" if sinhala else "b")),
               bool(r.get("iCs" if sinhala else "i")))
        if key not in self._fonts:
            f = self.font(r, sinhala)
            fm = QFontMetricsF(f, self.device)
            self._fonts[key] = f, fm
            t, size = line_heights(f.family(), f.bold(), f.italic()), f.pointSizeF() * PT
            self._tall[id(fm)] = (t[0] * size, t[1] * size) if t else (fm.ascent() + fm.leading(), fm.descent())
        return self._fonts[key]

    @staticmethod
    def _has_sinhala(family) -> bool:
        return family in SI_FONTS or QFontDatabase.Sinhala in QFontDatabase.writingSystems(family)

    # ---------------------------------------------------------------- a paragraph
    def _runs(self, p, base, part):
        """[(text, settings)] of a paragraph, and its pictures."""
        out, pics = [], []

        def run(r):
            d = self.st.run(base, r.find(qn("w:rPr")))
            for el in r:
                t = _tag(el)
                if t == "t":
                    out.append((el.text or "", d))
                elif t == "tab":
                    out.append(("\t", d))
                elif t in ("br", "cr"):
                    kind = _get(el, "type", "textWrapping")
                    if kind == "column":
                        raise Unsupported("columns")
                    out.append(("\f" if kind == "page" else "\u2028", d))
                elif t == "noBreakHyphen":
                    out.append(("\u2011", d))
                elif t == "softHyphen":
                    pass
                elif t == "drawing":
                    pics.append(self._picture(el, part))
                elif t not in _IGNORED and t != "rPr":
                    raise Unsupported({"fldChar": "a field (such as a page number)", "instrText": "a field",
                                       "pict": "a drawing or text box", "object": "an embedded object",
                                       "AlternateContent": "a text box or shape"}.get(t, t))

        def walk(el):
            for c in el:
                t = _tag(c)
                if t == "r":
                    run(c)
                elif t in ("hyperlink", "smartTag"):
                    walk(c)
                elif t not in _IGNORED and t != "pPr":
                    raise Unsupported({"ins": "tracked changes", "del": "tracked changes", "sdt": "a content control",
                                       "fldSimple": "a field (such as a page number)",
                                       "oMath": "an equation"}.get(t, t))
        walk(p)
        return out, pics

    def _picture(self, el, part):
        inline = el.find("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}inline")
        if inline is None:
            raise Unsupported("a picture that is not in line with the text")
        ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        blip = next(iter(inline.iter(ns + "blip")), None)
        if blip is None or next(iter(inline.iter(ns + "srcRect")), None) is not None:
            raise Unsupported("a cropped picture or a chart")
        rid = blip.get(qn("r:embed"))
        img = QImage.fromData(part.related_parts[rid].blob) if rid in part.related_parts else QImage()
        if img.isNull():
            raise Unsupported("a picture of a kind it cannot read")
        ext = inline.find("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent")
        return img, int(ext.get("cx")) * EMU, int(ext.get("cy")) * EMU

    def paragraph(self, p, width, part, table_style=None) -> list[_Block]:
        """One paragraph as a block (or more, when it has page breaks in it)."""
        ppr = p.find(qn("w:pPr"))
        ps, base = self.st.paragraph(ppr, table_style)
        runs, pics = self._runs(p, base, part)
        mark = self.st.run(base, ppr.find(qn("w:rPr")) if ppr is not None else None)
        text = "".join(t for t, _d in runs)
        left, right, first = (ps.get(k, 0.0) * TW for k in ("left", "right", "first"))
        if pics:
            if text.strip():
                raise Unsupported("a picture in the middle of a line of text")
            return [self._picture_block(ps, pics, mark, left, width - left - right)]
        sid = _get(ppr.find(qn("w:pStyle")) if ppr is not None else None, "val")
        blocks, chunks = [], [[]]
        for t, d in runs:
            for i, piece in enumerate(t.split("\f")):
                if i:
                    chunks.append([])
                if piece:
                    chunks[-1].append((piece, d))
        for i, chunk in enumerate(chunks):
            lines = self._lines(chunk, ps, mark, left, right, first if not i else 0.0, width)
            b = _Block(lines, before=ps.get("before", 0) * TW if not i else 0.0,
                       after=ps.get("after", 0) * TW if i == len(chunks) - 1 else 0.0,
                       keep_next=bool(ps.get("keepNext")), keep_lines=bool(ps.get("keepLines")),
                       new_page=bool(ps.get("pageBreakBefore")) if not i else True,
                       widow=bool(ps.get("widowControl", True)), style=sid, contextual=bool(ps.get("contextualSpacing")))
            bdr = {k: v for k, v in (ps.get("pBdr") or {}).items() if v}
            if bdr:
                self._frame(b, bdr, left, width - left - right)
            blocks.append(b)
        return blocks

    def _picture_block(self, ps, pics, mark, left, avail) -> _Block:
        total = sum(w for _i, w, _h in pics)
        x = left + {"center": (avail - total) / 2, "right": avail - total}.get(ps.get("jc"), 0.0)
        h = max(h for _i, _w, h in pics)
        low = self._tall[id(self.metrics(mark, False)[1])][1]

        def draw(painter, x0, y0):
            at = x0 + x
            for img, w, ph in pics:
                painter.drawImage(QRectF(at, y0 + h - ph, w, ph), img)
                at += w
        return _Block([_Piece(h + low, draw)], before=ps.get("before", 0) * TW, after=ps.get("after", 0) * TW,
                      keep_next=bool(ps.get("keepNext")), new_page=bool(ps.get("pageBreakBefore")))

    def _frame(self, b, bdr, left, w):
        top, bottom = bdr.get("top"), bdr.get("bottom")
        b.before += (top["space"] + top["w"]) if top else 0.0
        b.after += (bottom["space"] + bottom["w"]) if bottom else 0.0

        def deco(painter, x, y, h, first, last):
            for k, d in bdr.items():
                if k == "top" and first:
                    _rule(painter, d, x + left, y - d["space"] - d["w"] / 2, x + left + w, None)
                elif k == "bottom" and last:
                    _rule(painter, d, x + left, y + h + d["space"] + d["w"] / 2, x + left + w, None)
                elif k in ("left", "right"):
                    at = x + left - d["space"] if k == "left" else x + left + w + d["space"]
                    _rule(painter, d, at, y, None, y + h)
        b.deco = deco

    def _atoms(self, runs) -> list[_Atom]:
        """The text in the smallest parts that are placed on a line: words (each in the font of its script), spaces,
        tabs and line breaks."""
        out = []
        for t, d in runs:
            for si, piece in _by_script(t):
                font, fm = self.metrics(d, si)
                for part in _ATOM.findall(piece):
                    kind = {"\t": "tab", "\u2028": "br"}.get(part) or ("space" if part[0] == " " else "word")
                    out.append(_Atom(kind, part, font, fm, d, fm.horizontalAdvance(part) if kind[0] in "sw" else 0.0))
        return out

    def _lines(self, runs, ps, mark, left, right, first, width) -> list[_Piece]:
        _f, mark_fm = self.metrics(mark, False)
        limit, stops = width - right, self._stops(ps, left, first, width)
        out: list[_Piece] = []
        line: list = []                                 # [(x, atom)] of the line being filled
        x = x0 = left + first
        if limit - max(x0, left) <= 0:
            raise Unsupported("a paragraph that is narrower than its indents")
        todo = self._atoms(runs)[::-1]                  # taken from the end

        def finish(kind):
            nonlocal line, x, x0
            out.append(self._line(line, ps, mark_fm, x0, limit, kind))
            line, x, x0 = [], left, left
        while todo:
            at = todo[-1]
            if at.kind == "br":
                line.append((x, todo.pop()))
                finish("break")
                if not todo:                            # a line break at the end leaves an empty line
                    finish("last")
                    return out
            elif at.kind == "space":
                line.append((x, todo.pop()))
                x += at.w
            elif at.kind == "tab":
                to = self._tab_to(stops, x, todo)
                if to > limit + 1 and line and (to - x0) > (limit - left) * 1.02:
                    finish("full")
                    continue
                line.append((x, todo.pop()))
                x = to
            else:
                n, w = 0, 0.0                           # the whole word: also when its parts have different fonts
                while n < len(todo) and todo[-1 - n].kind == "word":
                    w += todo[-1 - n].w
                    n += 1
                    if todo[-n].text[-1] in "-\u2013\u200b":           # may be divided after a hyphen
                        break
                if x + w > limit + 1:
                    if any(a.kind != "space" for _x, a in line):
                        finish("full")
                        continue
                    if at.w > limit - x:                # one word longer than the line: divided where it must be
                        self._divide(todo, limit - x)
                        at, n = todo[-1], 1
                for _i in range(n):
                    at = todo.pop()
                    line.append((x, at))
                    x += at.w
        finish("last")
        return out

    @staticmethod
    def _divide(todo, room):
        at = todo.pop()
        bf = QTextBoundaryFinder(QTextBoundaryFinder.Grapheme, at.text)
        cut = 0
        while (n := bf.toNextBoundary()) > 0 and at.fm.horizontalAdvance(at.text[:n]) <= room:
            cut = n
        cut = cut or max(bf.position(), 1)
        for t in (at.text[cut:], at.text[:cut]):
            if t:
                todo.append(replace(at, text=t, w=at.fm.horizontalAdvance(t)))

    def _stops(self, ps, left, first, width) -> list:
        """Tab stops from the margin: the paragraph's own, the indent of its other lines, then the regular ones."""
        own = {p * TW: k for p, k in (ps.get("tabs") or {}).items()}
        last = max(own, default=0.0)
        if first < 0 and all(abs(left - p) > TW for p in own):
            own[left] = "left"
        n = 1
        while n * self.tab * TW < width * 2:
            if n * self.tab * TW > last + 1:
                own.setdefault(n * self.tab * TW, "left")
            n += 1
        return sorted(own.items())

    @staticmethod
    def _tab_to(stops, x, todo) -> float:
        for p, kind in stops:
            if p > x + 1:
                if kind in ("right", "center", "decimal"):
                    w = blank = 0.0                     # the text up to the next tab is set against the stop
                    for a in todo[-2::-1]:
                        if a.kind in ("tab", "br"):
                            break
                        if a.kind == "space":
                            blank += a.w
                            continue
                        if kind == "decimal" and "." in a.text:
                            w += blank + a.fm.horizontalAdvance(a.text[:a.text.index(".")])
                            break
                        w, blank = w + blank + a.w, 0.0
                    return max(x, p - (w / 2 if kind == "center" else w))
                return p
        return x

    @staticmethod
    def _line_height(ps, up, down) -> tuple[float, float]:
        """(height of the line, where its base line is)"""
        natural, line, rule = up + down, ps.get("line", 240.0), ps.get("lineRule", "auto")
        if rule == "auto":
            h = natural * line / 240
        elif rule == "exact":
            h = line * TW
        else:
            h = max(natural, line * TW)
        return h, h - down

    def _line(self, line, ps, mark_fm, x0, limit, kind) -> _Piece:
        tall = [self._tall[i] for i in {id(a.fm) for _x, a in line} or {id(mark_fm)}]
        h, base = self._line_height(ps, max(up for up, _d in tall), max(down for _u, down in tall))
        while line and line[-1][1].kind in ("space", "br"):          # blanks at the end take no room
            line = line[:-1]
        if not line:
            return _Piece(h)
        end, jc = line[-1][0] + line[-1][1].w, ps.get("jc", "left")
        if jc == "both" and kind == "full" and end < limit:          # spread over the spaces after the last tab
            after = max((i for i, (_x, a) in enumerate(line) if a.kind == "tab"), default=-1)
            gaps = sum(len(a.text) for _x, a in line[after + 1:] if a.kind == "space")
            each, moved, wide = (limit - end) / gaps if gaps else 0.0, 0.0, []
            for i, (x, a) in enumerate(line):
                add = each * len(a.text) if i > after and a.kind == "space" else 0.0
                wide.append((x + moved, replace(a, w=a.w + add) if add else a))
                moved += add
            line = wide
        elif jc in ("center", "right"):
            shift = (limit - end) / (2 if jc == "center" else 1)
            line = [(x + shift, a) for x, a in line]
        rules = []                                                  # underlines, joined over the words
        for i, (x, a) in enumerate(line):
            if a.d.get("u") and not (a.d["u"] == "words" and a.kind != "word"):
                to = line[i + 1][0] if a.kind == "tab" and i + 1 < len(line) else x + a.w
                look = (a.d["u"], a.d.get("color"))
                size = a.font.pointSizeF() * PT
                if rules and abs(rules[-1][1] - x) < 2 and rules[-1][3] == look:
                    rules[-1] = (rules[-1][0], to, max(rules[-1][2], size), look)
                else:
                    rules.append((x, to, size, look))
        line = [(x, a) for x, a in line if a.kind != "tab"]

        def draw(painter, x1, y1):
            for x, a in line:
                color, at, f = QColor("#" + (a.d.get("color") or "000000")), QPointF(x1 + x, y1 + base), a.font
                if mixed_up(f.family(), f.bold(), f.italic(), bool(_SINHALA.search(a.text))):
                    if a.kind == "space":                        # even a blank would bring the font into the PDF
                        continue
                    shape = QPainterPath()                       # the right letters, as drawings
                    shape.addText(at, f, a.text)
                    shape.setFillRule(Qt.WindingFill)
                    painter.fillPath(shape, color)
                    continue
                painter.setPen(color)
                painter.setFont(f)
                painter.drawText(at, a.text)
            for a, b, size, (kind_, color) in rules:
                d = {"w": size * (0.09 if kind_ == "thick" else 0.05), "color": color or "000000",
                     "style": {"dotted": "dotted", "dash": "dashed"}.get(kind_, "single")}
                for low in (0.14, 0.24) if kind_ == "double" else (0.14,):
                    _rule(painter, d, x1 + a, y1 + base + size * low, x1 + b, None)
        return _Piece(h, draw)

    # ---------------------------------------------------------------- tables
    def table(self, tbl, width, part) -> _Block:
        pr = tbl.find(qn("w:tblPr"))
        for el in pr if pr is not None else ():
            if _tag(el) not in _TBLPR:
                raise Unsupported("a table with text around it" if _tag(el) == "tblpPr" else f"a table with {_tag(el)}")
        sid = _get(pr.find(qn("w:tblStyle")) if pr is not None else None, "val") or self.st.default_t
        margins = {"top": 0.0, "bottom": 0.0, "left": 108.0, "right": 108.0}
        borders: dict = {}
        ind, jc = 0.0, "left"
        for src in [s.find(qn("w:tblPr")) for s in self.st.chain(sid)] + [pr]:
            for el in src if src is not None else ():
                t = _tag(el)
                if t == "tblCellMar":
                    margins.update(_margins(el))
                elif t == "tblBorders":
                    borders.update({_tag(b): _border(b) for b in el})
                elif t == "tblInd":
                    ind = _tw(_get(el, "w", 0)) if _get(el, "type", "dxa") == "dxa" else 0.0
                elif t == "jc":
                    jc = _JC.get(_get(el, "val", "left"), _get(el, "val", "left"))
        for s in self.st.chain(sid):
            if s.find(qn("w:tblStylePr")) is not None:
                raise Unsupported("a table with a coloured or banded style")
        grid = [_tw(_get(c, "w", 0)) * TW for c in tbl.find(qn("w:tblGrid"))]
        x0 = {"center": (width - sum(grid)) / 2, "right": width - sum(grid)}.get(
            jc, (ind - (margins["left"] if self.old_tables else 0)) * TW)
        rows, open_cells = [], {}
        trs = []
        for el in tbl:
            t = _tag(el)
            if t == "tr":
                trs.append(el)
            elif t not in ("tblPr", "tblGrid") and t not in _IGNORED:
                raise Unsupported(f"a table with {t}")
        for ri, tr in enumerate(trs):
            cells, col, least, exact = [], 0, 0.0, None
            for el in tr:
                t = _tag(el)
                if t == "trPr":
                    for q in el:
                        if _tag(q) not in _TRPR:
                            raise Unsupported(f"a table row with {_tag(q)}")
                        if _tag(q) == "trHeight":
                            if _get(q, "hRule") == "exact":
                                exact = _tw(_get(q, "val")) * TW
                            else:
                                least = _tw(_get(q, "val", 0)) * TW
                elif t == "tc":
                    cell, span, merge = self._cell(el, grid, col, x0, margins, borders, part, sid, ri, len(trs))
                    if merge == "continue" and col in open_cells:
                        open_cells[col].rows += 1
                        open_cells[col].borders["bottom"] = cell.borders.get("bottom")
                    else:
                        cells.append(cell)
                        open_cells[col] = cell
                    col += span
                elif t not in _IGNORED:
                    raise Unsupported(f"a table row with {t}")
            rows.append((cells, least, exact))
        heights = [ex if ex is not None else max([least] + [c.h for c in cells if c.rows == 1])
                   for cells, least, ex in rows]
        for i, (cells, _l, _e) in enumerate(rows):
            for c in cells:
                if c.rows > 1:
                    lack = c.h - sum(heights[i:i + c.rows])
                    if lack > 0:
                        heights[i + c.rows - 1] += lack
        pieces, i = [], 0
        while i < len(rows):                        # rows joined by a merged cell stay on one page
            n = i + 1
            k = i
            while k < n:
                n = max([n] + [k + c.rows for c in rows[k][0]])
                k += 1
            pieces.append(_Piece(sum(heights[i:n]), self._rows(rows[i:n], heights[i:n])))
            i = n
        return _Block(pieces, table=True)

    def _cell(self, tc, grid, col, x0, margins, borders, part, sid, ri, nrows):
        pr = tc.find(qn("w:tcPr"))
        span, merge, valign, mar, own, fill = 1, None, "top", dict(margins), {}, None
        for el in pr if pr is not None else ():
            t = _tag(el)
            if t not in _TCPR and t != "cnfStyle":
                raise Unsupported("text turned sideways in a table" if t == "textDirection" else f"a table cell with {t}")
            if t == "gridSpan":
                span = int(_get(el, "val", 1))
            elif t == "vMerge":
                merge = _get(el, "val", "continue")
            elif t == "vAlign":
                valign = _get(el, "val", "top")
            elif t == "tcMar":
                mar.update(_margins(el))
            elif t == "tcBorders":
                own = {_tag(b): _border(b) for b in el}
            elif t == "shd" and _get(el, "fill", "auto") != "auto":
                fill = _get(el, "fill")
        x, w = x0 + sum(grid[:col]), sum(grid[col:col + span])
        edge = {"top": "top" if ri == 0 else "insideH", "bottom": "bottom" if ri == nrows - 1 else "insideH",
                "left": "left" if col == 0 else "insideV", "right": "right" if col + span >= len(grid) else "insideV"}
        b = {k: own.get(k, borders.get(v)) for k, v in edge.items()}
        m = tuple(mar[k] * TW for k in ("top", "right", "bottom", "left"))
        inner = w - m[1] - m[3]
        if inner <= 0:
            raise Unsupported("a table column that is narrower than its margins")
        cell = _Cell(x, w, [] if merge == "continue" else self.blocks(tc, inner, part, sid), m, valign, b, fill)
        cell.h = _stack_height(cell.blocks) + m[0] + m[2]
        return cell, span, merge

    @staticmethod
    def _rows(rows, heights):
        def draw(painter, x0, y0):
            y = y0
            for i, (cells, _l, _e) in enumerate(rows):
                for c in cells:
                    h = sum(heights[i:i + c.rows])
                    if c.fill:
                        painter.fillRect(QRectF(x0 + c.x, y, c.w, h), QColor("#" + c.fill))
                    top = y + c.margins[0] + {"center": (h - c.h) / 2, "bottom": h - c.h}.get(c.valign, 0.0)
                    _stack_draw(painter, c.blocks, x0 + c.x + c.margins[3], top)
                    for k, d in c.borders.items():
                        if d:
                            left, right = x0 + c.x, x0 + c.x + c.w
                            if k in ("top", "bottom"):
                                _rule(painter, d, left, y if k == "top" else y + h, right, None)
                            else:
                                _rule(painter, d, left if k == "left" else right, y, None, y + h)
                y += heights[i]
        return draw

    # ---------------------------------------------------------------- the story
    def blocks(self, parent, width, part, table_style=None) -> list[_Block]:
        out = []
        for el in parent:
            t = _tag(el)
            if t == "p":
                out += self.paragraph(el, width, part, table_style)
            elif t == "tbl":
                out.append(self.table(el, width, part))
            elif t not in _IGNORED and t not in ("tcPr", "sectPr"):
                raise Unsupported({"sdt": "a content control", "altChunk": "another document inside it"}.get(t, t))
        for a, b in zip(out, out[1:]):              # paragraphs of one list style without space between them
            if a.contextual and a.style == b.style:
                a.after = 0.0
            if b.contextual and a.style == b.style:
                b.before = 0.0
        return out


def _margins(el) -> dict:
    names = {"start": "left", "end": "right"}
    return {names.get(_tag(m), _tag(m)): _tw(_get(m, "w", 0)) for m in el}


def _by_script(text: str):
    """(is it Sinhala, piece) – each word in the font of its script, as Word does."""
    out = []
    for ch in text:
        si = bool(_SINHALA.match(ch))
        if out and out[-1][0] == si:
            out[-1][1].append(ch)
        else:
            out.append((si, [ch]))
    return [(si, "".join(p)) for si, p in out]


def _rule(painter, d, x1, y1, x2, y2):
    """A straight line: across when y2 is None, down when x2 is None."""
    if d["style"] in ("double", "thinThickSmallGap", "thickThinSmallGap") and y2 is None:
        one, thin = {**d, "style": "single"}, 0.75 * PT              # two lines with a small gap between them
        a, b = {"double": (thin, thin), "thinThickSmallGap": (thin, d["w"]),
                "thickThinSmallGap": (d["w"], thin)}[d["style"]]
        top = y1 - d["w"] / 2
        _rule(painter, {**one, "w": a}, x1, top + a / 2, x2, None)
        _rule(painter, {**one, "w": b}, x1, top + a + thin + b / 2, x2, None)
        return
    pen = QPen(QColor("#" + d["color"]), d["w"])
    pen.setCapStyle(Qt.FlatCap)
    pen.setStyle({"dotted": Qt.DotLine, "dashed": Qt.DashLine, "dashSmallGap": Qt.DashLine,
                  "dotDash": Qt.DashDotLine}.get(d["style"], Qt.SolidLine))
    painter.setPen(pen)
    painter.drawLine(QPointF(x1, y1), QPointF(x1 if x2 is None else x2, y1 if y2 is None else y2))


def _stack_height(blocks) -> float:
    return sum(b.before + b.height + b.after for b in blocks)


def _stack_draw(painter, blocks, x, y):
    for b in blocks:
        y += b.before
        if b.deco:
            b.deco(painter, x, y, b.height, True, True)
        for p in b.pieces:
            if p.draw:
                p.draw(painter, x, y)
            y += p.h
        y += b.after


# ------------------------------------------------------------------------------------------- pages
def _pages(blocks, room: float) -> list[list]:
    """Divides the blocks over pages of height `room`: [[(block, first piece, end piece, y), …], …]"""
    pages, y = [[]], 0.0

    def start(i):
        """What must be on the same page as the top of block i (the lines that may not stand alone, headings)."""
        b = blocks[i]
        n = len(b.pieces) if b.keep_lines or (b.widow and not b.table and len(b.pieces) <= 3) else \
            2 if b.widow and not b.table else 1
        h = sum(p.h for p in b.pieces[:n])
        if b.keep_next and i + 1 < len(blocks) and not blocks[i + 1].new_page:
            return b.height + b.after + blocks[i + 1].before + start(i + 1)
        return h
    for i, b in enumerate(blocks):
        if b.new_page and pages[-1]:
            pages.append([])
            y = 0.0
        elif pages[-1] and y + b.before + start(i) > room + 1 and start(i) <= room:
            pages.append([])
            y = 0.0
        if pages[-1] or len(pages) == 1 or b.new_page:      # no space above the first line after a page is full
            y += b.before
        k, n = 0, len(b.pieces)
        while k < n:
            e, h = k, 0.0
            while e < n and y + h + b.pieces[e].h <= room + 1:
                h += b.pieces[e].h
                e += 1
            if e == k:
                if not pages[-1] or (b.pieces[k].h > room):
                    raise Unsupported("something that is taller than a page")
            elif e < n and b.widow and not b.table and n - e == 1 and e - k > 2:
                e -= 1                                       # not one line alone at the top of the next page
                h -= b.pieces[e].h
            if e > k:
                pages[-1].append((b, k, e, y))
                y += h
            k = e
            if k < n:
                pages.append([])
                y = 0.0
        y += b.after
    return pages


def render(docx_path: str, pdf_path: str, title: str | None = None) -> int:
    """Writes the PDF of a letter; returns the number of pages. Raises Unsupported (and writes nothing) when the
    letter has something this module does not lay out."""
    doc = Document(docx_path)
    body = doc.element.body
    sect = body.find(qn("w:sectPr"))
    if len(doc.sections) != 1 or sect is None:
        raise Unsupported("several sections")
    for el in sect:
        if _tag(el) in ("titlePg", "pgBorders", "lnNumType") and _on(el):
            raise Unsupported("a different first page, page borders or line numbers")
        if _tag(el) == "cols" and int(_get(el, "num", 1)) > 1:
            raise Unsupported("columns")
    size, mar = sect.find(qn("w:pgSz")), sect.find(qn("w:pgMar"))
    pw, ph = _tw(_get(size, "w", 11906)), _tw(_get(size, "h", 16838))
    m = {k: abs(_tw(_get(mar, k, d))) for k, d in (("top", 1440), ("right", 1440), ("bottom", 1440), ("left", 1440),
                                                  ("header", 720), ("footer", 720), ("gutter", 0))}
    tmp = pdf_path + ".part"
    writer = QPdfWriter(tmp)
    writer.setResolution(DPI)
    writer.setPageLayout(QPageLayout(QPageSize(QSizeF(pw / 20, ph / 20), QPageSize.Point, "", QPageSize.ExactMatch),
                                     QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    writer.setTitle(title or os.path.splitext(os.path.basename(docx_path))[0])
    writer.setCreator("WSP Project Staff")
    ok = False
    painter = None
    try:
        lay = _Layout(doc, writer)
        left, width = (m["left"] + m["gutter"]) * TW, (pw - m["left"] - m["right"] - m["gutter"]) * TW
        extra = {}
        for name, part in (("header", doc.sections[0].header), ("footer", doc.sections[0].footer)):
            extra[name] = [] if part.is_linked_to_previous else lay.blocks(part._element, width, part.part)
        top, bottom = m["top"] * TW, m["bottom"] * TW
        if any(p.draw for b in extra["header"] for p in b.pieces):
            top = max(top, m["header"] * TW + _stack_height(extra["header"]))
        if any(p.draw for b in extra["footer"] for p in b.pieces):
            bottom = max(bottom, m["footer"] * TW + _stack_height(extra["footer"]))
        pages = _pages(lay.blocks(body, width, doc.part), ph * TW - top - bottom)
        while len(pages) > 1 and not any(p.draw for b, k, e, _y in pages[-1] for p in b.pieces[k:e]) and \
                not any(b.new_page for b, *_r in pages[-1]):
            pages.pop()                                      # only empty lines ran over
        painter = QPainter()
        if not painter.begin(writer):
            raise PermissionError(pdf_path)
        for n, items in enumerate(pages):
            if n:
                writer.newPage()
            _stack_draw(painter, extra["header"], left, m["header"] * TW)
            _stack_draw(painter, extra["footer"], left, ph * TW - m["footer"] * TW - _stack_height(extra["footer"]))
            for b, k, e, y in items:
                if b.deco:
                    b.deco(painter, left, top + y, sum(p.h for p in b.pieces[k:e]), k == 0, e == len(b.pieces))
                for p in b.pieces[k:e]:
                    if p.draw:
                        p.draw(painter, left, top + y)
                    y += p.h
        ok = True
    finally:
        if painter is not None and painter.isActive():
            painter.end()
        del writer
        if not ok and os.path.exists(tmp):
            os.remove(tmp)
    os.replace(tmp, pdf_path)
    return len(pages)
