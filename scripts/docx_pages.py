#!/usr/bin/env python3
"""Turn Word documents into pages of this site without changing what they say.

    python scripts/docx_pages.py check [site]

`scripts/assemble.py build` calls `convert()` for each document listed under
[documents] in sources.toml. It writes the document as one Markdown page, with
the images beside it: its front matter (cover, contents, revision history),
then each numbered chapter and appendix, each with an anchor of its own.

Word draws some of a document's text itself: list and heading numbers, the
contents of text boxes, field results. Each is written out as text here, so the
page shows what Word shows. What Word adds only for print is left out: page
numbers in footers, line numbers in the margin, and page and section breaks.
A run of empty paragraphs, which Word uses as spacing, becomes one line's space.
JSON and XML are drawn as code, each line indented by how deep it is nested,
with no character of the document changed and none added. A picture is shown
as its rendering when documents/btis/rendered/ has one: an EMF as SVG, and a
cover's banner and seal with the white around them transparent, which
scripts/clear_white.py makes.

`check` reads the built site and compares it with the .docx files, word for word
and image for image, with its own reading of the .docx that shares no code with
the conversion. It exits with status 1, listing the differences, if a single
word is missing, added or out of order.
"""

from __future__ import annotations

import bisect
import collections
import difflib
import hashlib
import html
import json
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class ConvertError(Exception):
    """A document this converter cannot turn into pages, with what to do about it."""


# --- names in the Office XML -----------------------------------------------------

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "v": "urn:schemas-microsoft-com:vml",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
}


def _q(name: str) -> str:
    prefix, local = name.split(":")
    return f"{{{NS[prefix]}}}{local}"


def _w(local: str) -> str:
    return f"{{{NS['w']}}}{local}"


W_VAL = _w("val")
R_ID = _q("r:id")
R_EMBED = _q("r:embed")
MC_ALT = _q("mc:AlternateContent")
MC_CHOICE = _q("mc:Choice")
MC_FALLBACK = _q("mc:Fallback")
A_BLIP = _q("a:blip")
V_IMAGEDATA = _q("v:imagedata")
TXBX = _w("txbxContent")
# Elements whose children are read as if they stood in their place.
TRANSPARENT = {_w(n) for n in ("smartTag", "customXml", "ins", "moveTo", "dir", "bdo")}
# Elements whose content Word does not show.
SKIPPED = {_w(n) for n in ("del", "moveFrom", "pPr", "rPr", "proofErr", "permStart", "permEnd")}

TWIPS_PER_EM = 240  # 12pt
COVER_RIGHT = 4680  # half a 6.5 in line, in twips
EMU_PER_PX = 9525
EMU_PER_TWIP = 635
LETTER = (12240, 1440)  # a page's width and left margin where a section gives none, in twips
VECTOR = ("emf", "wmf")

# Bullets that Word draws from a symbol font's private code points.
SYMBOL_GLYPHS = {
    "\uf0b7": "\u2022",  # Symbol: bullet
    "\uf0a7": "\u25aa",  # Wingdings: small square
    "\uf0a8": "\u25fb",  # Wingdings: white square
    "\uf0d8": "\u27a2",  # Wingdings: arrowhead
    "\uf0fc": "\u2713",  # Wingdings: tick
    "\uf076": "\u2756",  # Wingdings: diamond
    "\uf06e": "\u25a0",  # Wingdings: black square
    "\uf0e0": "\u27a4",  # Wingdings: arrow
}


def _glyph(text: str) -> str:
    return "".join(SYMBOL_GLYPHS.get(ch, ch) for ch in text)


def _on(el: ET.Element | None) -> bool:
    """A toggle property (<w:b/>, <w:i w:val="0"/>) as a boolean."""
    return el is not None and el.get(W_VAL, "true").lower() not in ("0", "false", "off")


# Links rewritten by a mail filter: "Blockedhttps://example.org" stands for
# "https://example.org". Only the address is repaired, never the text shown.
BLOCKED = re.compile(r"(?i)^blocked(?=[a-z][a-z0-9+.-]*:)")


def repair_url(url: str) -> str:
    return BLOCKED.sub("", url.strip())


# --- the package -------------------------------------------------------------------


class Package:
    """A .docx file: its parts and their relationships."""

    def __init__(self, path: Path):
        self.path = path
        try:
            self.zip = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile) as error:
            raise ConvertError(f"{path}: not a Word document ({error})") from error
        self.names = set(self.zip.namelist())

    def read(self, part: str) -> bytes | None:
        return self.zip.read(part) if part in self.names else None

    def xml(self, part: str) -> ET.Element | None:
        data = self.read(part)
        return ET.fromstring(data) if data is not None else None

    def rels(self, part: str) -> dict[str, tuple[str, bool]]:
        """{id: (target, external)}; internal targets as paths in the package."""
        folder, name = posixpath.split(part)
        root = self.xml(posixpath.join(folder, "_rels", name + ".rels"))
        found: dict[str, tuple[str, bool]] = {}
        for rel in root if root is not None else []:
            target, external = rel.get("Target", ""), rel.get("TargetMode") == "External"
            if not external:
                target = posixpath.normpath(posixpath.join(folder, target))
            found[rel.get("Id", "")] = (target, external)
        return found


# --- styles --------------------------------------------------------------------------


@dataclass
class ParaProps:
    style: str | None
    num_id: str | None
    ilvl: int
    outline: int | None  # 0-8 for a heading, None for body text
    ind: dict[str, int]
    jc: str | None
    tabs: dict[int, tuple[str, str]]  # position: (alignment, leader)
    rpr: list[ET.Element]  # run properties every run starts from, outermost first
    space: tuple[int, int] = (0, 0)  # space before and after, in twips


class Styles:
    def __init__(self, root: ET.Element | None):
        self.styles: dict[str, ET.Element] = {}
        self.default: dict[str, str] = {}
        self.doc_rpr = self.doc_ppr = None
        if root is None:
            return
        defaults = root.find(_w("docDefaults"))
        if defaults is not None:
            self.doc_rpr = defaults.find(f"{_w('rPrDefault')}/{_w('rPr')}")
            self.doc_ppr = defaults.find(f"{_w('pPrDefault')}/{_w('pPr')}")
        for style in root.iter(_w("style")):
            sid = style.get(_w("styleId"), "")
            self.styles[sid] = style
            if _on_attr(style.get(_w("default"))):
                self.default[style.get(_w("type"), "")] = sid

    def chain(self, sid: str | None, kind: str = "paragraph") -> list[ET.Element]:
        """The style and the styles it is based on, outermost first."""
        if sid is None or sid not in self.styles:
            sid = self.default.get(kind)
        found: list[ET.Element] = []
        while sid and sid in self.styles and len(found) < 20:
            style = self.styles[sid]
            if style in found:
                break
            found.append(style)
            based = style.find(_w("basedOn"))
            sid = based.get(W_VAL) if based is not None else None
        return found[::-1]

    def name(self, sid: str) -> str:
        style = self.styles.get(sid)
        name = style.find(_w("name")) if style is not None else None
        return name.get(W_VAL, sid) if name is not None else sid


def _on_attr(value: str | None) -> bool:
    return value is not None and value.lower() in ("1", "true", "on")


def _merge_ind(into: dict[str, int], ind: ET.Element | None) -> None:
    if ind is None:
        return
    for key, names in (("left", ("left", "start")), ("right", ("right", "end"))):
        for name in names:
            if ind.get(_w(name)) is not None:
                into[key] = int(ind.get(_w(name)))
    if ind.get(_w("hanging")) is not None:
        into["hanging"] = int(ind.get(_w("hanging")))
        into.pop("firstLine", None)
    if ind.get(_w("firstLine")) is not None:
        into["firstLine"] = int(ind.get(_w("firstLine")))
        into.pop("hanging", None)


def _merge_tabs(into: dict[int, tuple[str, str]], tabs: ET.Element | None) -> None:
    for tab in tabs if tabs is not None else []:
        pos = int(tab.get(_w("pos"), "0"))
        if tab.get(W_VAL) == "clear":
            into.pop(pos, None)
        else:
            into[pos] = (tab.get(W_VAL, "left"), tab.get(_w("leader"), "none"))


# --- numbering ------------------------------------------------------------------------


@dataclass
class Level:
    start: int = 1
    fmt: str = "decimal"
    text: str = ""
    suffix: str = "tab"
    legal: bool = False
    ind: ET.Element | None = None
    font: str = ""


def _level(el: ET.Element) -> Level:
    def val(name: str, default: str) -> str:
        child = el.find(_w(name))
        return child.get(W_VAL, default) if child is not None else default

    ppr = el.find(_w("pPr"))
    fonts = el.find(f"{_w('rPr')}/{_w('rFonts')}")
    return Level(
        start=int(val("start", "1")),
        fmt=val("numFmt", "decimal"),
        text=_glyph(val("lvlText", "")),
        suffix=val("suff", "tab"),
        legal=_on(el.find(_w("isLgl"))),
        ind=ppr.find(_w("ind")) if ppr is not None else None,
        font=(fonts.get(_w("ascii")) or "") if fonts is not None else "",
    )


class Numbering:
    """numbering.xml, and the counters Word keeps while it draws list numbers.

    Paragraphs whose numbering instances share an abstract definition continue
    one list. An instance that overrides a level's start restarts that level at
    the first paragraph that uses it.
    """

    def __init__(self, root: ET.Element | None, styles: Styles):
        self.abstract: dict[str, dict[int, Level]] = {}
        self.links: dict[str, str] = {}  # abstract id: style it takes its levels from
        self.nums: dict[str, tuple[str, dict[int, int], dict[int, Level]]] = {}
        self.styles = styles
        self.counts: dict[str, dict[int, int]] = {}
        self.started: set[str] = set()
        if root is None:
            return
        for ab in root.iter(_w("abstractNum")):
            aid = ab.get(_w("abstractNumId"), "")
            self.abstract[aid] = {int(lvl.get(_w("ilvl"), "0")): _level(lvl) for lvl in ab.iter(_w("lvl"))}
            link = ab.find(_w("numStyleLink"))
            if link is not None:
                self.links[aid] = link.get(W_VAL, "")
        for num in root.iter(_w("num")):
            ref = num.find(_w("abstractNumId"))
            starts: dict[int, int] = {}
            levels: dict[int, Level] = {}
            for over in num.iter(_w("lvlOverride")):
                ilvl = int(over.get(_w("ilvl"), "0"))
                start = over.find(_w("startOverride"))
                if start is not None:
                    starts[ilvl] = int(start.get(W_VAL, "0"))
                lvl = over.find(_w("lvl"))
                if lvl is not None:
                    levels[ilvl] = _level(lvl)
            self.nums[num.get(_w("numId"), "")] = (ref.get(W_VAL, "") if ref is not None else "", starts, levels)

    def _abstract_id(self, num_id: str) -> str | None:
        if num_id not in self.nums:
            return None
        aid = self.nums[num_id][0]
        if aid in self.links:  # the levels live in a numbering style
            for style in self.styles.chain(self.links[aid]):
                num = style.find(f"{_w('pPr')}/{_w('numPr')}/{_w('numId')}")
                if num is not None and num.get(W_VAL) in self.nums:
                    aid = self.nums[num.get(W_VAL)][0]
        return aid

    def level(self, num_id: str, ilvl: int) -> Level | None:
        aid = self._abstract_id(num_id)
        if aid is None:
            return None
        override = self.nums[num_id][2].get(ilvl)
        return override or self.abstract.get(aid, {}).get(ilvl)

    def next_label(self, num_id: str, ilvl: int) -> tuple[str, Level] | None:
        """Count a numbered paragraph and return the label Word draws for it."""
        aid = self._abstract_id(num_id)
        level = self.level(num_id, ilvl) if aid is not None else None
        if level is None:
            return None
        counts = self.counts.setdefault(aid, {})
        if num_id not in self.started:
            self.started.add(num_id)
            for over_ilvl, start in self.nums[num_id][1].items():
                counts[over_ilvl] = start - 1
                for deeper in [k for k in counts if k > over_ilvl]:
                    del counts[deeper]
        # Levels above this one that the list has not used yet count as having
        # been used once: their start value is drawn, and the next paragraph
        # at that level takes the number after it.
        for k in range(ilvl):
            if k not in counts:
                counts[k] = (self.level(num_id, k) or Level()).start
        counts[ilvl] = counts[ilvl] + 1 if ilvl in counts else level.start
        for deeper in [k for k in counts if k > ilvl]:
            del counts[deeper]
        if level.fmt == "bullet":
            return level.text, level

        def number(match: re.Match[str]) -> str:
            k = int(match.group(1)) - 1
            lvl = self.level(num_id, k) or Level()
            value = counts.get(k, lvl.start)
            return format_number(value, "decimal" if level.legal and k < ilvl else lvl.fmt)

        return re.sub(r"%([1-9])", number, level.text), level


def _roman(n: int) -> str:
    out = ""
    for value, letters in (
        (1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
        (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"),
    ):  # fmt: skip
        while n >= value:
            out, n = out + letters, n - value
    return out


def format_number(n: int, fmt: str) -> str:
    """A list number as Word writes it in the format `fmt`."""
    if fmt in ("lowerLetter", "upperLetter"):
        # Word goes a ... z, aa, bb ... zz, aaa: the letter repeated.
        letter = chr(ord("a") + (n - 1) % 26) * ((n - 1) // 26 + 1) if n > 0 else ""
        return letter.upper() if fmt == "upperLetter" else letter
    if fmt in ("lowerRoman", "upperRoman"):
        return _roman(n).upper() if fmt == "upperRoman" else _roman(n)
    if fmt == "decimalZero":
        return f"{n:02d}"
    if fmt == "none":
        return ""
    if fmt == "ordinal":
        suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suffix}"
    return str(n)


# --- run formatting -------------------------------------------------------------------

# Colours that are body text in the document: drawn in the theme's text colour,
# so they stay readable in the dark scheme.
TEXT_COLOURS = {"auto", "000000", "333333", "1F497D", "365F91", "17365D", "262626", "404040", "0D0D0D"}
# Colours of link-like text: drawn in the theme's link colour.
LINK_COLOURS = {"0000FF", "0563C1", "0000EE", "0070C0", "0F4761"}
MONO_FONTS = {"courier new", "courier", "consolas", "lucida console", "menlo"}
GREY_FILLS = re.compile(r"^(?:([C-F][0-9A-F])\1\1)$")  # light greys: E7E6E6 is near enough


def _grey(fill: str) -> bool:
    fill = fill.upper()
    if len(fill) != 6 or fill in ("FFFFFF", "AUTO"):
        return False
    r, g, b = (int(fill[i : i + 2], 16) for i in (0, 2, 4))
    return min(r, g, b) >= 0xC0 and max(r, g, b) - min(r, g, b) <= 0x10


def _read_rpr(rpr: ET.Element | None, into: dict) -> None:
    for child in rpr if rpr is not None else []:
        name = child.tag.rpartition("}")[2]
        if name in ("b", "i", "strike", "dstrike", "caps", "smallCaps", "vanish"):
            into[name] = _on(child)
        elif name == "u":
            into["u"] = child.get(W_VAL, "single") != "none"
        elif name == "vertAlign":
            into["vert"] = child.get(W_VAL)
        elif name == "highlight":
            into["highlight"] = child.get(W_VAL, "none")
        elif name == "color":
            into["color"] = child.get(W_VAL, "auto").upper()
        elif name == "rFonts" and child.get(_w("ascii")):
            into["font"] = child.get(_w("ascii"), "")
        elif name == "shd":
            into["shd"] = child.get(_w("fill"), "auto").upper()


def _format(props: dict, *, heading: bool = False) -> tuple[str, ...]:
    """The run's look, as the HTML that draws it: a sorted tuple of keys."""
    out = []
    if props.get("b") and not heading:
        out.append("b")
    if props.get("i"):
        out.append("i")
    if props.get("u"):
        out.append("u")
    if props.get("strike") or props.get("dstrike"):
        out.append("s")
    if props.get("vert") in ("superscript", "subscript"):
        out.append(props["vert"][:3])
    if props.get("highlight", "none") != "none":
        out.append("hl:" + props["highlight"].lower())
    color = props.get("color", "AUTO")
    if color in LINK_COLOURS:
        out.append("c:link")
    elif color not in TEXT_COLOURS and color != "AUTO" and re.fullmatch(r"[0-9A-F]{6}", color):
        out.append("c:" + color)
    if props.get("caps"):
        out.append("caps")
    if props.get("smallCaps"):
        out.append("smallcaps")
    if props.get("font", "").lower() in MONO_FONTS:
        out.append("mono")
    fill = props.get("shd", "AUTO")
    if fill not in ("AUTO", "FFFFFF") and re.fullmatch(r"[0-9A-F]{6}", fill):
        out.append("bg:grey" if _grey(fill) else "bg:" + fill)
    return tuple(out)


def _open(key: str, linked: bool) -> tuple[str, str] | None:
    """The opening and closing tags for one formatting key."""
    if key == "b":
        return "<strong>", "</strong>"
    if key == "i":
        return "<em>", "</em>"
    if key == "u":
        return (None if linked else ("<u>", "</u>"))
    if key == "s":
        return "<s>", "</s>"
    if key in ("sup", "sub"):
        return f"<{key}>", f"</{key}>"
    if key.startswith("hl:"):
        return f'<mark class="btis-hl btis-hl--{key[3:]}">', "</mark>"
    if key == "c:link":
        return (None if linked else ('<span class="btis-c-link">', "</span>"))
    if key.startswith("c:"):
        return f'<span class="btis-c" style="--btis-c:#{key[2:]}">', "</span>"
    if key in ("caps", "smallcaps", "mono"):
        return f'<span class="btis-{key}">', "</span>"
    if key.startswith("code:"):
        return f'<span class="{key[5:]}">', "</span>"
    if key == "bg:grey":
        return '<span class="btis-bg-grey">', "</span>"
    if key.startswith("bg:"):
        return f'<span class="btis-bg" style="--btis-bg:#{key[3:]}">', "</span>"
    return None


# --- inline content -------------------------------------------------------------------


@dataclass
class Seg:
    """A piece of a paragraph: text, a tab, a break, or HTML drawn as it is."""

    kind: str  # text, tab, br, html, anchor
    value: str = ""
    fmt: tuple[str, ...] = ()
    link: str | None = None  # a URL, or "@@a:<bookmark>@@" for a place in the document
    below: int | None = None  # a floating drawing: its distance below the top of its paragraph, in EMU
    # A picture floating at the left of a cover: its distance from the page's
    # left edge and below the top of its paragraph, in EMU.
    left: tuple[int, int] | None = None


@dataclass
class Field:
    instr: str = ""
    result: bool = False
    link: str | None = None


def field_link(instr: str) -> str | None:
    """The link a field makes of its result, if it makes one."""
    tokens = [quoted or bare for quoted, bare in re.findall(r'"([^"]*)"|(\S+)', instr)]
    if not tokens:
        return None
    kind = tokens[0].upper()
    if kind == "HYPERLINK":
        url = anchor = None
        rest = iter(tokens[1:])
        for token in rest:
            if token.lower() == "\\l":
                anchor = next(rest, None)
            elif token.startswith("\\"):
                if token.lower() in ("\\o", "\\t"):
                    next(rest, None)
            elif url is None:
                url = token
        if url:
            return repair_url(url) + (f"#{anchor}" if anchor else "")
        return f"@@a:{anchor}@@" if anchor else None
    if kind in ("REF", "PAGEREF", "NOTEREF") and len(tokens) > 1 and "\\h" in (t.lower() for t in tokens):
        return f"@@a:{tokens[1]}@@"
    return None


def _escape_markdown(text: str) -> str:
    """Text for a Markdown heading: HTML-escaped, and every character Markdown
    or its extensions could read as syntax written as a character reference."""
    text = html.escape(text, quote=False)
    return re.sub(r"[\\`*_{}\[\]()#+\-!|~=^:<>]", lambda m: f"&#{ord(m.group())};", text)


def _escape_html(text: str) -> str:
    return html.escape(text, quote=False)


# --- blocks and pages ------------------------------------------------------------------


@dataclass
class Heading:
    outline: int
    label: str
    ilvl: int
    id: str
    inline: str  # the heading's content as Markdown-safe HTML
    text: str  # plain text, for titles


@dataclass
class Block:
    html: str
    section: int
    heading: Heading | None = None
    ids: list[str] = field(default_factory=list)
    notes: list[int] = field(default_factory=list)
    # What `html` was made of, kept for a paragraph that may be a line of code:
    # its content, the bookmarks met before it, and whether it follows a gap.
    segs: list[Seg] | None = None
    lead: str = ""
    gap: bool = False


@dataclass
class Part:
    """The front matter, or one chapter or appendix, of a document's page."""

    slug: str  # "index" for the front matter, else the chapter's anchor
    title: str
    blocks: list[Block]


# --- JSON and XML ----------------------------------------------------------------------

# A document shows JSON and XML as ordinary paragraphs: a line to a paragraph,
# indented with spaces or not at all, or the whole of it in one paragraph. The
# page draws it as code, each line indented by how deep it is nested. Only the
# drawing changes. Every character from the first to the last stays where it
# is, apart from the white space around a line, and the page adds none: a line
# break it adds is a block of its own, not a character.


@dataclass
class CodeLine:
    start: int  # in Code.text, the white space around the line left out
    end: int
    depth: int
    newline: bool  # the document has white space between this line and the next


@dataclass
class Code:
    lang: str  # json or xml
    count: int  # how many paragraphs it takes
    text: str  # those paragraphs, a newline between them
    lines: list[CodeLine]
    marks: list[tuple[int, int, str]]  # (start, end, the classes the theme colours it by)


@dataclass
class _Token:
    start: int
    end: int
    depth: int  # how deep it is nested, when it starts a line
    kind: str
    breaks: bool = False  # it starts a line, where the document has the code on one line


_JSON = re.compile(
    r'(?P<space>\s+)|(?P<string>"(?:[^"\\\n]|\\.)*")|(?P<number>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)'
    r"|(?P<word>true|false|null)(?![A-Za-z0-9_])|(?P<mark>[{}\[\],:])"
)


def _read_json(text: str) -> tuple[int, list[_Token], list[tuple[int, int, str]]] | None:
    """The JSON object or array `text` starts with: where it ends, its tokens,
    and the class of each. None if `text` does not start with a whole one."""
    tokens: list[_Token] = []
    marks: list[tuple[int, int, str]] = []
    inside: list[str] = []  # the brackets that are open
    expect = "value"
    last = ""
    pos = 0
    while True:
        match = _JSON.match(text, pos)
        if match is None:
            return None
        start, pos = match.start(), match.end()
        kind, token = match.lastgroup, match.group()
        if kind == "space":
            continue
        depth, name, ended = len(inside), "p", False
        if token in ("{", "["):
            if expect not in ("value", "item or end"):
                return None
            inside.append(token)
            expect = "key or end" if token == "{" else "item or end"
        elif token in ("}", "]"):
            opener, empty = ("{", "key or end") if token == "}" else ("[", "item or end")
            if not inside or inside[-1] != opener or expect not in ("comma or end", empty):
                return None
            inside.pop()
            depth, ended = depth - 1, True
        elif token == ",":
            if expect != "comma or end":
                return None
            expect = "key" if inside[-1] == "{" else "value"
        elif token == ":":
            if expect != "colon":
                return None
            expect = "value"
            if not text[pos : pos + 1].isspace():
                name = "p btis-code__colon"  # the space after it is drawn
        elif kind == "string" and expect in ("key", "key or end"):
            name, expect = "nt", "colon"
        elif inside and expect in ("value", "item or end"):
            name = "s2" if kind == "string" else "kc" if kind == "word" else "mi" if token.lstrip("-").isdigit() else "mf"
            ended = True
        else:
            return None
        if token in ("}", "]"):
            breaks = last not in ("{", "[")  # "{}" stays together
        else:
            breaks = last in ("{", "[", ",")
        tokens.append(_Token(start, pos, depth, kind, breaks and bool(tokens)))
        marks.append((start, pos, name))
        last = token
        if ended:
            if not inside:
                return pos, tokens, marks
            expect = "comma or end"


_NAME = r"[A-Za-z_][\w.:-]*"
_XML = re.compile(
    rf"""(?P<comment><!--.*?-->)
       | (?P<other><\?.*?\?>|<!\[CDATA\[.*?\]\]>|<![A-Za-z][^<>]*>)
       | (?P<end></{_NAME}\s*>)
       | (?P<start><(?P<opens>{_NAME})(?P<attributes>(?:\s+{_NAME}\s*=\s*(?:"[^"<]*"|'[^'<]*'))*)\s*(?P<empty>/?)>)
       | (?P<text>[^<]+)""",
    re.S | re.X,
)
_ATTRIBUTE = re.compile(rf"""({_NAME}\s*=)\s*("[^"<]*"|'[^'<]*')""")


def _read_xml(text: str) -> tuple[int, list[_Token], list[tuple[int, int, str]]] | None:
    """The XML element `text` starts with, and what stands before it: where it
    ends, its tokens, and the class of each piece of them. None if `text` does
    not start with a whole one. It is read as written, not validated: a prefix
    needs no declaration, so an excerpt of a larger document is XML too."""
    tokens: list[_Token] = []
    marks: list[tuple[int, int, str]] = []
    inside: list[str] = []  # the elements that are open
    pos = 0
    while True:
        match = _XML.match(text, pos)
        if match is None:
            return None
        start, pos = match.start(), match.end()
        kind, token = match.lastgroup, match.group()
        depth, breaks = len(inside), True
        if kind == "text":
            words = token.strip()
            if not words:
                continue
            if not inside:
                return None
            start += len(token) - len(token.lstrip())
            tokens.append(_Token(start, start + len(words), depth, kind, tokens[-1].kind != "start"))
            continue
        if kind == "comment":
            marks.append((start, pos, "c"))
        elif kind == "other":
            marks.append((start, pos, "cp"))
        elif kind == "end":
            if not inside or inside.pop() != token[2:-1].strip():
                return None
            depth -= 1
            # An element with no element in it stays on one line: <a>text</a>.
            alone = [t.kind for t in tokens[-2:]]
            breaks = not (alone[-1:] == ["start"] or alone == ["start", "text"])
            marks.append((start, pos, "nt"))
        else:
            name = match.group("opens")
            marks.append((start, start + 1 + len(name), "nt"))
            for attribute in _ATTRIBUTE.finditer(text, match.start("attributes"), match.end("attributes")):
                marks.append((attribute.start(1), attribute.end(1), "na"))
                marks.append((attribute.start(2), attribute.end(2), "s"))
            marks.append((match.start("empty"), pos, "nt"))
            if match.group("empty"):
                kind = "empty"
            else:
                inside.append(name)
        tokens.append(_Token(start, pos, depth, kind, breaks and bool(tokens)))
        if kind in ("end", "empty") and not inside:
            return pos, tokens, marks


def read_code(paragraphs: list[str]) -> Code | None:
    """The JSON or XML that starts with the first of `paragraphs` and ends with
    one of them, and how the page draws it. None if they start with neither.

    Where the document has it on lines, the lines are kept. Where it is all on
    one line, a line starts at each member or element. Either way a line is
    indented by how deep it is nested, in place of the white space the document
    starts it with.
    """
    opening = paragraphs[0].lstrip()[:1] if paragraphs else ""
    if opening not in ("{", "[", "<"):
        return None
    lang, read = ("xml", _read_xml) if opening == "<" else ("json", _read_json)
    text = "\n".join(paragraphs)
    found = read(text)
    if found is None:
        return None
    end, tokens, marks = found
    # "[1]" is a reference, not an array.
    if lang == "json" and not any(name in ("nt", "s2") for _, _, name in marks):
        return None
    # It ends where a paragraph does, or the paragraph is not code.
    count = stop = 0
    for count, paragraph in enumerate(paragraphs, 1):
        stop += len(paragraph)
        if end <= stop:
            break
        stop += 1
    if text[end:stop].strip():
        return None
    text = text[:stop]

    starts = {0} | {i + 1 for i, ch in enumerate(text) if ch == "\n"}
    if "\n" not in text.strip():
        starts |= {t.start for t in tokens if t.breaks}
    edges = sorted(starts) + [len(text)]
    at = [t.start for t in tokens]

    def depth(offset: int) -> int:
        token = tokens[max(0, bisect.bisect_right(at, offset) - 1)]
        if offset == token.start or token.kind == "text":
            return token.depth
        return token.depth + 1  # a tag or a comment that goes on from the line before

    lines: list[CodeLine] = []
    for a, b in zip(edges, edges[1:]):
        part = text[a:b]
        if not part.strip():
            continue
        a += len(part) - len(part.lstrip())
        b = a + len(part.strip())
        if lines:
            lines[-1].newline = lines[-1].end < a
        lines.append(CodeLine(a, b, depth(a), False))
    return Code(lang, count, text, lines, marks)


def _seg_text(seg: Seg) -> str:
    """A piece of a paragraph as the characters code is read from."""
    return {"text": seg.value, "tab": "\t", "br": "\n"}.get(seg.kind, "")


# --- the converter -----------------------------------------------------------------------


class Converter:
    def __init__(self, path: Path, rendered: Path | None = None):
        self.pkg = Package(path)
        self.path = path
        self.rendered = rendered
        main = "word/document.xml"
        root = self.pkg.xml(main)
        if root is None:
            raise ConvertError(f"{path}: has no word/document.xml")
        self.body = root.find(_w("body"))
        self.styles = Styles(self.pkg.xml("word/styles.xml"))
        self.numbering = Numbering(self.pkg.xml("word/numbering.xml"), self.styles)
        self.doc_rels = self.pkg.rels(main)
        self.rels = self.doc_rels
        notes = self.pkg.xml("word/footnotes.xml")
        self.footnotes = {
            fn.get(_w("id"), ""): fn
            for fn in (notes if notes is not None else [])
            if fn.get(_w("type"), "normal") == "normal"
        }
        self.fields: list[Field] = []
        self.note_numbers: dict[str, int] = {}
        self.ids: list[str] = []  # bookmarks met in the block being read
        self.notes: list[int] = []  # footnotes met in the block being read
        self.media: dict[str, tuple[str, bytes]] = {}  # part: (file name, bytes)
        self.cleared: set[str] = set()  # file names of pictures shown with their white transparent
        self.page = LETTER  # the cover's page: its width and left margin, in twips
        self.repaired: list[tuple[str, str]] = []
        self.in_table = 0
        self.in_cover = False
        # The first section is the cover when the document has more than one.
        self.cover: int | None = None
        self.current_note: int | None = None
        self.base_indent = 0
        # The content of the paragraph just read, if it is nothing but text
        # in the body's flow: it may be a line of JSON or XML.
        self.plain: list[Seg] | None = None

    # --- properties ---

    def para_props(self, p: ET.Element) -> ParaProps:
        ppr = p.find(_w("pPr"))
        sid_el = ppr.find(_w("pStyle")) if ppr is not None else None
        sid = sid_el.get(W_VAL) if sid_el is not None else None
        chain = self.styles.chain(sid)
        num_id = outline = jc = None
        ilvl = 0
        ind: dict[str, int] = {}
        tabs: dict[int, tuple[str, str]] = {}
        rpr = [self.styles.doc_rpr] if self.styles.doc_rpr is not None else []
        space = {"before": 0, "after": 0}
        contextual = False
        for el in [self.styles.doc_ppr, *(s.find(_w("pPr")) for s in chain), ppr]:
            if el is None:
                continue
            spacing = el.find(_w("spacing"))
            if spacing is not None:
                for side in space:
                    if _on_attr(spacing.get(_w(f"{side}Autospacing"))):
                        space[side] = 280  # Word's 14 pt
                    elif (spacing.get(_w(side)) or "").lstrip("-").isdigit():
                        space[side] = int(spacing.get(_w(side)))
            if el.find(_w("contextualSpacing")) is not None:
                contextual = _on(el.find(_w("contextualSpacing")))
            if el is self.styles.doc_ppr:
                continue
            num = el.find(_w("numPr"))
            if num is not None:
                if num.find(_w("numId")) is not None:
                    num_id = num.find(_w("numId")).get(W_VAL)
                if num.find(_w("ilvl")) is not None:
                    ilvl = int(num.find(_w("ilvl")).get(W_VAL, "0"))
            if el.find(_w("outlineLvl")) is not None:
                outline = int(el.find(_w("outlineLvl")).get(W_VAL, "9"))
            if el.find(_w("jc")) is not None:
                jc = el.find(_w("jc")).get(W_VAL)
            _merge_tabs(tabs, el.find(_w("tabs")))
            if el is ppr:
                break
            _merge_ind(ind, el.find(_w("ind")))
        for style in chain:
            if style.find(_w("rPr")) is not None:
                rpr.append(style.find(_w("rPr")))
        if num_id == "0":
            num_id = None
        # The list level's indent sits between the style's and the paragraph's own.
        level = self.numbering.level(num_id, ilvl) if num_id else None
        if level is not None:
            _merge_ind(ind, level.ind)
        if ppr is not None:
            _merge_ind(ind, ppr.find(_w("ind")))
        if outline is not None and outline > 8:
            outline = None
        # Contextual spacing drops the space between paragraphs of one style,
        # which is how Word keeps a list's items together.
        gaps = (0, 0) if contextual else (max(0, space["before"]), max(0, space["after"]))
        return ParaProps(sid, num_id, ilvl, outline, ind, jc, tabs, rpr, gaps)

    def run_props(self, r: ET.Element, base: list[ET.Element]) -> dict:
        props: dict = {}
        for el in base:
            _read_rpr(el, props)
        rpr = r.find(_w("rPr"))
        if rpr is not None:
            rstyle = rpr.find(_w("rStyle"))
            if rstyle is not None:
                for style in self.styles.chain(rstyle.get(W_VAL), "character"):
                    _read_rpr(style.find(_w("rPr")), props)
            _read_rpr(rpr, props)
        return props

    # --- inline content ---

    def visible(self) -> bool:
        return all(f.result for f in self.fields)

    def field_target(self, link: str | None) -> str | None:
        for f in reversed(self.fields):
            if f.link:
                return f.link
        return link

    def inline(self, el: ET.Element, base: list[ET.Element], link: str | None = None) -> list[Seg]:
        segs: list[Seg] = []
        for child in el:
            tag = child.tag
            if tag == _w("r"):
                segs += self.run(child, base, link)
            elif tag == _w("hyperlink"):
                segs += self.inline(child, base, self.hyperlink(child) or link)
            elif tag in TRANSPARENT:
                segs += self.inline(child, base, link)
            elif tag == _w("sdt"):
                content = child.find(_w("sdtContent"))
                if content is not None:
                    segs += self.inline(content, base, link)
            elif tag == _w("fldSimple"):
                f = Field(child.get(_w("instr"), ""), True)
                f.link = self.instr_link(f.instr)
                self.fields.append(f)
                segs += self.inline(child, base, link)
                self.fields.pop()
            elif tag == _w("bookmarkStart"):
                name = child.get(_w("name"), "")
                if name and name != "_GoBack":
                    segs.append(Seg("anchor", name))
                    self.ids.append(name)
            elif tag == MC_ALT:
                choice = child.find(MC_CHOICE)
                if choice is not None:
                    segs += self.inline(choice, base, link)
            elif tag in (_q("m:oMath"), _q("m:oMathPara")):
                raise ConvertError(f"{self.path}: equations are not supported")
        return segs

    def instr_link(self, instr: str) -> str | None:
        """The link a field makes, noting any address repaired on the way."""
        for url in re.findall(r'"([^"]*)"', instr):
            if BLOCKED.match(url.strip()):
                self.repaired.append((url.strip(), repair_url(url)))
        return field_link(instr)

    def hyperlink(self, el: ET.Element) -> str | None:
        anchor = el.get(_w("anchor"))
        rid = el.get(R_ID)
        if rid and rid in self.rels:
            target, _ = self.rels[rid]
            url = repair_url(target)
            if url != target.strip():
                self.repaired.append((target, url))
            return url + (f"#{anchor}" if anchor else "")
        return f"@@a:{anchor}@@" if anchor else None

    def run(self, r: ET.Element, base: list[ET.Element], link: str | None) -> list[Seg]:
        props = self.run_props(r, base)
        fmt = _format(props)
        hidden = props.get("vanish", False)
        segs: list[Seg] = []

        def add(kind: str, value: str = "") -> None:
            if not hidden and self.visible():
                segs.append(Seg(kind, value, fmt, self.field_target(link)))

        for child in r:
            tag = child.tag
            if tag == _w("fldChar"):
                kind = child.get(_w("fldCharType"))
                if kind == "begin":
                    self.fields.append(Field())
                elif kind == "separate" and self.fields:
                    f = self.fields[-1]
                    f.result = True
                    f.link = self.instr_link(f.instr)
                elif kind == "end" and self.fields:
                    self.fields.pop()
            elif tag == _w("instrText"):
                if self.fields and not self.fields[-1].result:
                    self.fields[-1].instr += child.text or ""
            elif tag == _w("t"):
                add("text", child.text or "")
            elif tag in (_w("tab"), _w("ptab")):
                add("tab")
            elif tag == _w("br"):
                if child.get(_w("type"), "textWrapping") == "textWrapping":
                    add("br")
            elif tag == _w("cr"):
                add("br")
            elif tag == _w("noBreakHyphen"):
                add("text", "\u2011")
            elif tag == _w("softHyphen"):
                add("text", "\u00ad")
            elif tag == _w("sym"):
                add("text", _glyph(chr(int(child.get(_w("char"), "2022"), 16))))
            elif tag == _w("footnoteReference"):
                if not hidden and self.visible():
                    segs.append(Seg("html", self.footnote_mark(child.get(_w("id"), "")), (), None))
            elif tag == _w("footnoteRef"):
                n = self.current_note
                segs.append(Seg("html", f'<a class="btis-label btis-fn__back" href="#fnref-{n}">{n}</a>'))
            elif tag in (_w("drawing"), _w("pict"), _w("object")) or tag == MC_ALT:
                if not hidden and self.visible():
                    target = self.field_target(link)
                    segs += [Seg(s.kind, s.value, (), target, s.below, s.left) for s in self.graphic(child)]
        return segs

    def footnote_mark(self, note_id: str) -> str:
        if note_id not in self.footnotes:
            return ""
        first = note_id not in self.note_numbers
        n = self.note_numbers.setdefault(note_id, len(self.note_numbers) + 1)
        self.notes.append(n)
        ident = f' id="fnref-{n}"' if first else ""
        return f'<sup class="btis-fnref"><a class="btis-label"{ident} href="#fn-{n}">{n}</a></sup>'

    # --- pictures, shapes and text boxes ---

    def graphic(self, el: ET.Element) -> list[Seg]:
        if el.tag == MC_ALT:
            choice = el.find(MC_CHOICE)
            out = []
            for child in choice if choice is not None else []:
                out += self.graphic(child)
            return out
        if el.tag == _w("drawing"):
            return self.drawing(el)
        return self.vml(el)

    def drawing(self, d: ET.Element) -> list[Seg]:
        segs: list[Seg] = []
        for frame in d:
            start = len(segs)
            extent = frame.find(_q("wp:extent"))
            docpr = frame.find(_q("wp:docPr"))
            alt = (docpr.get("descr") or docpr.get("title") or "") if docpr is not None else ""
            data = frame.find(f"{_q('a:graphic')}/{_q('a:graphicData')}")
            if data is None:
                continue
            pics = list(data.iter(_q("pic:pic")))
            for pic in pics:
                blip = pic.find(f".//{A_BLIP}")
                ext = pic.find(f"{_q('pic:spPr')}/{_q('a:xfrm')}/{_q('a:ext')}")
                size = ext if ext is not None else extent
                if blip is not None and blip.get(R_EMBED):
                    segs.append(Seg("html", self.image(blip.get(R_EMBED), size, alt)))
            boxes = list(data.iter(TXBX))
            outlined = {
                id(box)
                for shape in data.iter(_q("wps:wsp"))
                if (line := shape.find(f"{_q('wps:spPr')}/{_q('a:ln')}")) is not None
                and line.find(_q("a:noFill")) is None
                for box in shape.iter(TXBX)
            }
            for box in boxes:
                segs.append(Seg("html", self.textbox(box, outlined=id(box) in outlined)))
            if not pics and not boxes and extent is not None:
                cx, cy = int(extent.get("cx", "0")), int(extent.get("cy", "0"))
                if cy <= 12700 * 4 and cx > cy * 20:  # a filled bar at most 4pt tall: a rule
                    segs.append(Seg("html", '<span class="btis-rule" role="presentation"></span>'))
            offset = frame.find(f"{_q('wp:positionV')}[@relativeFrom='paragraph']/{_q('wp:posOffset')}")
            if frame.tag == _q("wp:anchor") and offset is not None and (offset.text or "").strip().lstrip("-").isdigit():
                for seg in segs[start:]:
                    seg.below = int(offset.text.strip())
            if self.in_cover and pics and not boxes:
                x = float_left(frame, *self.page)
                for seg in segs[start:]:
                    seg.left = None if x is None else (x, seg.below or 0)
        return segs

    def vml(self, el: ET.Element) -> list[Seg]:
        segs: list[Seg] = []
        for shape in el:
            if shape.tag.startswith(f"{{{NS['v']}}}"):
                style = dict(
                    (k.strip(), v.strip())
                    for k, _, v in (part.partition(":") for part in shape.get("style", "").split(";"))
                )
                for data in shape.iter(V_IMAGEDATA):
                    if data.get(R_ID):
                        segs.append(Seg("html", self.image(data.get(R_ID), None, data.get(_q("v:title")) or "", style)))
                boxes = list(shape.iter(TXBX))
                for box in boxes:
                    segs.append(Seg("html", self.textbox(box)))
                if shape.tag == _q("v:rect") and not boxes and not list(shape.iter(V_IMAGEDATA)):
                    height = _points(style.get("height", "0"))
                    if 0 < height <= 4:
                        segs.append(Seg("html", '<span class="btis-rule" role="presentation"></span>'))
        return segs

    def image(self, rid: str, extent: ET.Element | None, alt: str, vml_style: dict | None = None) -> str:
        if rid not in self.rels:
            raise ConvertError(f"{self.path}: a picture refers to {rid}, which the document does not have")
        target, external = self.rels[rid]
        if external:
            raise ConvertError(f"{self.path}: a picture is linked from outside the document ({target})")
        name = self.media_name(target)
        clear = " btis-img--clear" if name in self.cleared else ""
        if extent is not None:
            width = round(int(extent.get("cx", "0")) / EMU_PER_PX)
            height = round(int(extent.get("cy", "0")) / EMU_PER_PX)
        else:
            width = round(_points((vml_style or {}).get("width", "0")) * 4 / 3)
            height = round(_points((vml_style or {}).get("height", "0")) * 4 / 3)
        classes = "btis-img" + clear + (" off-glb" if self.in_table or self.in_cover else "")
        size = f' width="{width}" height="{height}"' if width and height else ""
        return (
            f'<img class="{classes}" src="@@m:{html.escape(name)}@@"{size} '
            f'alt="{html.escape(alt)}" loading="lazy" decoding="async">'
        )

    def media_name(self, part: str) -> str:
        if part in self.media:
            return self.media[part][0]
        data = self.pkg.read(part)
        if data is None:
            raise ConvertError(f"{self.path}: picture {part} is missing from the document")
        stem, _, ext = posixpath.basename(part).rpartition(".")
        ext = ext.lower()
        if ext in VECTOR:
            data, ext = render_vector(data, ext, self.rendered, f"{self.path.name}: {part}"), "svg"
        elif (cleared := rendering(data, ext, self.rendered)) is not None and cleared.is_file():
            data, ext = cleared.read_bytes(), "png"
            self.cleared.add(f"{stem}.png")
        name = f"{stem}.{ext}"
        self.media[part] = (name, data)
        return name

    def textbox(self, box: ET.Element, *, outlined: bool = False) -> str:
        """A text box drawn in the flow of the paragraph that anchors it, framed
        when Word draws its outline."""
        parts = []
        for child in box:
            if child.tag == _w("p"):
                result = self.paragraph(child, span=True)
                parts.append(result[1] if isinstance(result, tuple) else result or "")
            elif child.tag == _w("tbl"):
                parts.append(self.table(child))
        frame = " btis-tb--line" if outlined else ""
        return f'<span class="btis-tb{frame}">{"".join(parts)}</span>'

    # --- paragraphs ---

    def paragraph(self, p: ET.Element, *, span: bool = False, top: bool = False):
        """A paragraph as HTML, or as a Heading block when it is a heading of the body.

        Returns None for a paragraph that shows nothing (a spacer), after
        counting its list number, which Word counts too.
        """
        props = self.para_props(p)
        self.plain = None
        label = level = None
        if props.num_id:
            found = self.numbering.next_label(props.num_id, props.ilvl)
            if found:
                label, level = found
        segs = _left_floats(_stack_floats(self.inline(p, props.rpr)))
        shows = bool(label) or any(
            (s.kind == "text" and s.value.strip()) or s.kind == "html" for s in segs
        )
        if not shows:
            # Keep the paragraph's bookmarks: links point at them.
            anchors = "".join(f'<span id="{html.escape(s.value)}"></span>' for s in segs if s.kind == "anchor")
            return ("anchors", anchors) if anchors else None

        # A heading with nothing but its number (Vol 4 has one) is drawn as a
        # paragraph: it would make an empty entry in "on this page".
        words = any((s.kind == "text" and s.value.strip()) or s.kind == "html" for s in segs)
        heading = top and props.outline is not None and not self.in_cover and words
        if heading:
            anchors = [s.value for s in segs if s.kind == "anchor"]
            ident = next((a for a in anchors if a.startswith("_Toc")), anchors[0] if anchors else "")
            rest = [s for s in segs if not (s.kind == "anchor" and s.value == ident)]
            inline = self.segs_html(rest, _escape_markdown, heading=True)
            text = "".join(s.value if s.kind == "text" else " " for s in segs if s.kind in ("text", "tab", "br"))
            label_html = f'<span class="btis-label">{_escape_markdown(label)}</span> ' if label else ""
            return Heading(
                props.outline, label or "", props.ilvl, ident, label_html + inline.strip(), " ".join(text.split())
            )

        classes = ["btis-p"]
        if props.style and props.style != self.styles.default.get("paragraph"):
            classes.append("btis-s-" + re.sub(r"[^a-z0-9]+", "-", props.style.lower()))
        jc = props.jc
        left = max(0, props.ind.get("left", 0) - (0 if self.in_table or span else self.base_indent))
        if self.in_cover and left > COVER_RIGHT and jc not in ("center", "right", "end"):
            # On the cover, Word sets the seal and identifier at the right
            # margin with a deep indent. A deep indent overruns a phone's
            # width, so it is drawn as the right alignment it stands for.
            jc, left = "right", 0
        if jc in ("center", "right", "end"):
            classes.append("btis-center" if jc == "center" else "btis-right")
        if props.outline is not None:
            classes.append(f"btis-h btis-h{min(props.outline + 1, 6)}")
        style = []
        if left and jc not in ("center", "right", "end"):
            style.append(f"--btis-left:{left / TWIPS_PER_EM:.2f}em")
        for side, twips in zip(("before", "after"), props.space):
            if twips:
                style.append(f"--btis-{side}:{twips / TWIPS_PER_EM:.2f}em")
        label_html = ""
        if label is not None:
            hang = props.ind.get("hanging", 0)
            classes.append("btis-li")
            if hang:
                style.append(f"--btis-hang:{hang / TWIPS_PER_EM:.2f}em")
            suffix = {"space": " ", "nothing": ""}.get(level.suffix if level else "tab", "")
            mono = " btis-mono" if level and level.font.lower() in MONO_FONTS else ""
            label_html = f'<span class="btis-label{mono}">{_escape_html(label)}</span>{suffix}'
        elif props.ind.get("firstLine"):
            style.append(f"text-indent:{props.ind['firstLine'] / TWIPS_PER_EM:.2f}em")
        elif props.ind.get("hanging"):
            # Word sets a tab stop at the hanging indent: "ADM<tab>Administrative
            # Division" lines up its second column there. A tab size of the
            # hanging indent, counted from the indent, stops at the same place.
            hang = props.ind["hanging"] / TWIPS_PER_EM
            style.append(f"text-indent:-{hang:.2f}em;tab-size:{hang:.2f}em")

        leader = any(align in ("right", "end") and lead not in ("none", "") for align, lead in props.tabs.values())
        tabs = [i for i, s in enumerate(segs) if s.kind == "tab"]
        if leader and tabs:
            # An entry of a contents list: text, dotted leader, page number.
            classes.append("btis-toc")
            cut = tabs[-1]
            content = (
                f'<span class="btis-toc__text">{self.segs_html(segs[:cut], _escape_html)}</span>'
                f'<span class="btis-leader">&#9;</span>'
                f'<span class="btis-toc__page">{self.segs_html(segs[cut + 1 :], _escape_html)}</span>'
            )
        else:
            content = self.segs_html(segs, _escape_html)
            if top and label is None and props.outline is None and not self.in_cover:
                if all(s.kind in ("text", "tab", "br", "anchor") for s in segs):
                    self.plain = segs
        tag = "span" if span else "p"
        attrs = f' class="{" ".join(classes)}"' + (f' style="{";".join(style)}"' if style else "")
        return f"<{tag}{attrs}>{label_html}{content}</{tag}>"

    def segs_html(self, segs: list[Seg], escape, *, heading: bool = False) -> str:
        """Segments as inline HTML: one link for a run of segments with the same
        target, and formatting opened and closed inside it."""
        out: list[str] = []
        closers: list[str] = []
        link: str | None = None
        fmt: tuple | None = None

        def close_fmt() -> None:
            while closers:
                out.append(closers.pop())

        for seg in segs:
            if seg.kind == "anchor":
                out.append(f'<span id="{html.escape(seg.value)}"></span>')
                continue
            if seg.link != link:
                close_fmt()
                if link:
                    out.append("</a>")
                link, fmt = seg.link, None
                if link:
                    out.append(f'<a href="{html.escape(link)}">')
            want = tuple(k for k in seg.fmt if not (heading and k == "b")) if seg.kind in ("text", "tab") else ()
            if want != fmt:
                close_fmt()
                fmt = want
                for k in want:
                    tags = _open(k, bool(link))
                    if tags:
                        out.append(tags[0])
                        closers.append(tags[1])
            if seg.kind == "text":
                out.append(escape(seg.value))
            elif seg.kind == "tab":
                out.append(" " if heading else "&#9;")
            elif seg.kind == "br":
                out.append(" " if heading else "<br>")
            elif seg.kind == "html":
                out.append(seg.value)
        close_fmt()
        if link:
            out.append("</a>")
        return "".join(out)

    # --- tables ---

    def table(self, tbl: ET.Element) -> str:
        self.in_table += 1
        try:
            return self._table(tbl)
        finally:
            self.in_table -= 1

    def _table(self, tbl: ET.Element) -> str:
        grid_el = tbl.find(_w("tblGrid"))
        grid = [int(c.get(_w("w"), "0")) for c in (grid_el if grid_el is not None else [])]
        rows = []
        for tr in _children(tbl, _w("tr")):
            trpr = tr.find(_w("trPr"))
            header = trpr is not None and _on(trpr.find(_w("tblHeader")))
            before = trpr.find(_w("gridBefore")) if trpr is not None else None
            col = int(before.get(W_VAL, "0")) if before is not None else 0
            cells = []
            for tc in _children(tr, _w("tc")):
                tcpr = tc.find(_w("tcPr"))
                span_el = tcpr.find(_w("gridSpan")) if tcpr is not None else None
                span = int(span_el.get(W_VAL, "1")) if span_el is not None else 1
                vm_el = tcpr.find(_w("vMerge")) if tcpr is not None else None
                vmerge = None if vm_el is None else vm_el.get(W_VAL, "continue")
                shd = tcpr.find(_w("shd")) if tcpr is not None else None
                fill = (shd.get(_w("fill")) or "auto").upper() if shd is not None else "AUTO"
                cells.append({"tc": tc, "col": col, "span": span, "vmerge": vmerge, "fill": fill, "rows": 1})
                col += span
            rows.append((header, cells))
        # A cell that starts a vertical merge spans the continuing cells below it.
        for r, (_, cells) in enumerate(rows):
            for cell in cells:
                if cell["vmerge"] != "restart":
                    continue
                for _, below in rows[r + 1 :]:
                    match = next((c for c in below if c["col"] == cell["col"]), None)
                    if match is None or match["vmerge"] != "continue":
                        break
                    cell["rows"] += 1
                    match["merged_into"] = cell

        total = sum(grid) or 1
        out = ['<div class="btis-table"><table class="btis-grid">']
        if grid:
            out.append("<colgroup>" + "".join(f'<col style="width:{w / total * 100:.1f}%">' for w in grid) + "</colgroup>")
        n_head = 0
        while n_head < len(rows) and rows[n_head][0]:
            n_head += 1
        body_html: list[str] = []
        head_html: list[str] = []
        contents: dict[int, list[str]] = {}
        for header, cells in rows:
            for cell in cells:
                contents[id(cell)] = [self.cell(cell["tc"])]
        # Anything written in a merged-away cell is shown in the cell it joins.
        for _, cells in rows:
            for cell in cells:
                if "merged_into" in cell and "".join(contents[id(cell)]).strip():
                    contents[id(cell["merged_into"])].append(contents[id(cell)][0])
        for r, (header, cells) in enumerate(rows):
            tag = "th" if r < n_head else "td"
            line = ["<tr>"]
            for cell in cells:
                if cell["vmerge"] == "continue" and "merged_into" in cell:
                    continue
                attrs = ""
                if cell["span"] > 1:
                    attrs += f' colspan="{cell["span"]}"'
                if cell["rows"] > 1:
                    attrs += f' rowspan="{cell["rows"]}"'
                fill = cell["fill"]
                if _grey(fill):
                    attrs += ' class="btis-shade"'
                elif fill not in ("AUTO", "FFFFFF") and re.fullmatch(r"[0-9A-F]{6}", fill):
                    attrs += f' class="btis-fill" style="--btis-bg:#{fill}"'
                line.append(f"<{tag}{attrs}>{''.join(contents[id(cell)])}</{tag}>")
            line.append("</tr>")
            (head_html if r < n_head else body_html).append("".join(line))
        if head_html:
            out.append("<thead>" + "".join(head_html) + "</thead>")
        out.append("<tbody>" + "".join(body_html) + "</tbody></table></div>")
        return "".join(out)

    def cell(self, tc: ET.Element) -> str:
        parts = []
        for child in _flatten(tc):
            if child.tag == _w("p"):
                result = self.paragraph(child)
                if isinstance(result, tuple):
                    parts.append(result[1])
                elif result:
                    parts.append(result)
            elif child.tag == _w("tbl"):
                parts.append(self.table(child))
            elif child.tag == _w("bookmarkStart") and child.get(_w("name"), "_GoBack") != "_GoBack":
                parts.append(f'<span id="{html.escape(child.get(_w("name")))}"></span>')
                self.ids.append(child.get(_w("name")))
        return "".join(parts)

    # --- the body ---

    def blocks(self) -> list[Block]:
        children = list(_flatten(self.body))
        breaks = any(el.find(f"{_w('pPr')}/{_w('sectPr')}") is not None for el in children if el.tag == _w("p"))
        self.cover = 0 if breaks else None
        sections = (el.find(f"{_w('pPr')}/{_w('sectPr')}") for el in children if el.tag == _w("p"))
        self.page = _page(next((s for s in sections if s is not None), None))
        self.base_indent = self._base_indent(children)
        out: list[Block] = []
        section = 0
        pending = ""
        # Word separates most paragraphs with an empty one. Each run of empty
        # paragraphs becomes a line's space above the next block (btis-gap).
        gap = False
        for el in children:
            self.ids, self.notes = [], []
            self.in_cover = section == self.cover
            if el.tag == _w("p"):
                result = self.paragraph(el, top=True)
                ends_section = el.find(f"{_w('pPr')}/{_w('sectPr')}") is not None
                if result is None or isinstance(result, tuple):
                    pending += result[1] if result else ""
                    gap = True
                elif isinstance(result, Heading):
                    if pending:
                        result.inline = pending + result.inline
                    out.append(Block("", section, result, self.ids, self.notes))
                    pending, gap = "", False
                else:
                    html_ = _with_class(result, "btis-gap") if gap else result
                    out.append(
                        Block(_prepend(pending, html_), section, None, self.ids, self.notes, self.plain, pending, gap)
                    )
                    pending, gap = "", False
                if ends_section:
                    section += 1
            elif el.tag == _w("tbl"):
                table = self.table(el)
                table = _with_class(table, "btis-gap") if gap else table
                out.append(Block(_prepend(pending, table), section, None, self.ids, self.notes))
                pending, gap = "", False
            elif el.tag == _w("bookmarkStart"):
                name = el.get(_w("name"), "")
                if name and name != "_GoBack":
                    pending += f'<span id="{html.escape(name)}"></span>'
                    self.ids.append(name)
            elif el.tag == _w("altChunk"):
                raise ConvertError(f"{self.path}: embedded documents (altChunk) are not supported")
        if pending:
            out.append(Block(f"<p>{pending}</p>", section))
        return self.with_code(out)

    # --- JSON and XML ---

    def with_code(self, blocks: list[Block]) -> list[Block]:
        """`blocks`, with each run of paragraphs that is JSON or XML as one block of code."""
        texts = [None if b.segs is None else "".join(_seg_text(s) for s in b.segs) for b in blocks]
        out: list[Block] = []
        i = 0
        while i < len(blocks):
            code = None
            if texts[i] is not None and texts[i].lstrip()[:1] in ("{", "[", "<"):
                j = i + 1
                while j < len(blocks) and texts[j] is not None and blocks[j].section == blocks[i].section:
                    j += 1
                code = read_code(texts[i:j])
            if code is None:
                out.append(blocks[i])
                i += 1
            else:
                out.append(self.code_block(blocks[i : i + code.count], code))
                i += code.count
        return out

    def code_block(self, run: list[Block], code: Code) -> Block:
        """The paragraphs of `run` as one block of code, set out as `code` says.

        A line is a block (.btis-code__line) indented by its depth. The white
        space the document has between two lines is written as one newline
        between their blocks, where it draws nothing and is not copied twice.
        No other character is added, and each run keeps its formatting and link.
        """
        pieces: list[tuple[int, Seg]] = []  # where each piece of text starts in code.text
        anchors = ""
        at = 0
        for block in run:
            anchors += block.lead
            for seg in block.segs or []:
                if seg.kind == "anchor":
                    anchors += f'<span id="{html.escape(seg.value)}"></span>'
                else:
                    pieces.append((at, seg))
                    at += len(_seg_text(seg))
            at += 1  # the newline between two paragraphs
        starts = [start for start, _ in pieces]
        mark_starts = [start for start, _, _ in code.marks]
        cuts = sorted(set(starts) | {edge for start, end, _ in code.marks for edge in (start, end)})

        lines = []
        for line in code.lines:
            inner = cuts[bisect.bisect_right(cuts, line.start) : bisect.bisect_left(cuts, line.end)]
            segs = []
            for a, b in zip([line.start, *inner], [*inner, line.end]):
                seg = pieces[bisect.bisect_right(starts, a) - 1][1]
                m = bisect.bisect_right(mark_starts, a) - 1
                name = code.marks[m][2] if m >= 0 and a < code.marks[m][1] else ""
                # The block is in the code font already.
                fmt = (*((f"code:{name}",) if name else ()), *(k for k in seg.fmt if k != "mono"))
                segs.append(Seg(seg.kind, code.text[a:b] if seg.kind == "text" else "", fmt, seg.link))
            style = f' style="--btis-depth:{line.depth}"' if line.depth else ""
            newline = "&#10;" if line.newline else ""
            lines.append(f'<span class="btis-code__line"{style}>{self.segs_html(segs, _escape_html)}</span>{newline}')
        markup = f'<div class="btis-code language-{code.lang} highlight"><pre><code>{"".join(lines)}</code></pre></div>'
        if run[0].gap:
            markup = _with_class(markup, "btis-gap")
        ids = [i for block in run for i in block.ids]
        notes = [n for block in run for n in block.notes]
        return Block(_prepend(anchors, markup), run[0].section, None, ids, notes)

    def _base_indent(self, children: list[ET.Element]) -> int:
        """The left indent of most body text, which the page's own margin replaces."""
        found: collections.Counter[int] = collections.Counter()
        section = 0
        for el in children:
            if el.tag == _w("p"):
                if section != self.cover:
                    props = self.para_props(el)
                    has_text = any((t.text or "").strip() for t in el.iter(_w("t")))
                    if has_text and props.outline is None and not props.num_id:
                        found[props.ind.get("left", 0)] += 1
                if el.find(f"{_w('pPr')}/{_w('sectPr')}") is not None:
                    section += 1
        return found.most_common(1)[0][0] if found else 0

    def footnote_html(self, number: int) -> str:
        note_id = next(k for k, v in self.note_numbers.items() if v == number)
        saved = self.rels, self.fields, self.current_note
        self.rels, self.fields, self.current_note = self.pkg.rels("word/footnotes.xml"), [], number
        self.in_cover = False
        try:
            parts = []
            for child in _flatten(self.footnotes[note_id]):
                if child.tag == _w("p"):
                    result = self.paragraph(child)
                    parts.append(result[1] if isinstance(result, tuple) else result or "")
                elif child.tag == _w("tbl"):
                    parts.append(self.table(child))
            return f'<div class="btis-fn" id="fn-{number}">{"".join(parts)}</div>'
        finally:
            self.rels, self.fields, self.current_note = saved

    def running_headers(self) -> list[str]:
        """The text of each section's default header: the document's identifier."""
        texts: list[str] = []
        last = ""
        for sect in self.body.iter(_w("sectPr")):
            for ref in sect.findall(_w("headerReference")):
                if ref.get(_w("type"), "default") == "default" and ref.get(R_ID) in self.doc_rels:
                    root = self.pkg.xml(self.doc_rels[ref.get(R_ID)][0])
                    last = " ".join(_visible_text(root).split()) if root is not None else last
            texts.append(last)
        return texts


def _with_class(markup: str, name: str) -> str:
    """`markup` with `name` added to the class of its first element."""
    return markup.replace('class="', f'class="{name} ', 1)


def _stack_floats(segs: list[Seg]) -> list[Seg]:
    """Put a paragraph's floating drawings in the order they stand on the page.

    Word places a floating drawing by its offset below the paragraph, not by
    where its anchor is in the text: Figure 2's caption in Vols 1 and 2 is a
    text box anchored before the picture it stands under. Only the drawings
    move, among the places they hold; text stays where it is.
    """
    places = [i for i, s in enumerate(segs) if s.below is not None]
    if len(places) < 2:
        return segs
    ordered = sorted((segs[i] for i in places), key=lambda s: s.below)
    out = list(segs)
    for i, seg in zip(places, ordered):
        out[i] = seg
    return out


def _page(sect: ET.Element | None) -> tuple[int, int]:
    """A section's page width and left margin, in twips: Letter's where it gives none."""
    size = sect.find(_w("pgSz")) if sect is not None else None
    margin = sect.find(_w("pgMar")) if sect is not None else None
    width = size.get(_w("w"), "") if size is not None else ""
    left = margin.get(_w("left"), "") if margin is not None else ""
    return (int(width) if width.isdigit() else LETTER[0], int(left) if left.isdigit() else LETTER[1])


def float_left(frame: ET.Element, width: int, margin: int) -> int | None:
    """How far from the page's left edge Word sets a floating picture, in EMU,
    if it lies in the left half of the page with the paragraph's text beside it.

    `frame` is the picture's `wp:anchor`; `width` and `margin` are the page's
    width and left margin, in twips. None for a picture in the line of text,
    one the text makes room for above and below, and one set anywhere else.
    """
    place = frame.find(_q("wp:positionH"))
    extent = frame.find(_q("wp:extent"))
    if frame.tag != _q("wp:anchor") or place is None or frame.find(_q("wp:wrapTopAndBottom")) is not None:
        return None
    origin = {"page": 0, "leftMargin": 0, "margin": margin, "column": margin}.get(place.get("relativeFrom", ""))
    offset = (place.findtext(_q("wp:posOffset")) or "").strip()
    if origin is None:
        return None
    if place.findtext(_q("wp:align")) == "left":
        x = origin * EMU_PER_TWIP
    elif offset.lstrip("-").isdigit():
        x = origin * EMU_PER_TWIP + int(offset)
    else:
        return None
    cx = extent.get("cx", "0") if extent is not None else "0"
    right = x + (int(cx) if cx.isdigit() else 0)
    return x if right <= width * EMU_PER_TWIP // 2 else None


def _left_floats(segs: list[Seg]) -> list[Seg]:
    """Gather a paragraph's pictures that float at the left of a cover.

    Word sets such a picture at a place on the page, whatever stands at its
    anchor in the text: on Vol 2's cover the seal is anchored between two
    letters of the identifier. Each is written as a `btis-float`, where the
    first picture set at its place is anchored, and the text closes up.
    Pictures Word sets at one place share a `btis-float`, in which they lie on
    one another as they do in Word: Vol 2's cover has the seal twice.
    """
    if not any(s.left is not None for s in segs):
        return segs
    out: list[Seg] = []
    groups: dict[tuple[int, int], Seg] = {}
    for seg in segs:
        if seg.left is None:
            out.append(seg)
        elif seg.left in groups:
            groups[seg.left].value += seg.value
        else:
            groups[seg.left] = Seg("html", seg.value, link=seg.link, left=seg.left)
            out.append(groups[seg.left])
    for group in groups.values():
        group.value = f'<span class="btis-float">{group.value}</span>'
    return out


def _points(value: str) -> float:
    match = re.match(r"([\d.]+)\s*(pt|in|px|cm|mm)?", value or "")
    if not match:
        return 0.0
    n = float(match.group(1))
    return n * {"pt": 1, None: 1, "in": 72, "px": 0.75, "cm": 28.3465, "mm": 2.83465}[match.group(2)]


def _prepend(anchors: str, block_html: str) -> str:
    """Put bookmarks met before a block inside its first element."""
    if not anchors:
        return block_html
    match = re.match(r"<(p|span|div)\b[^>]*>", block_html)
    if match:
        return block_html[: match.end()] + anchors + block_html[match.end() :]
    return anchors + block_html


def _children(el: ET.Element, tag: str):
    for child in el:
        if child.tag == tag:
            yield child
        elif child.tag in (_w("sdt"), _w("customXml")):
            content = child.find(_w("sdtContent")) if child.tag == _w("sdt") else child
            if content is not None:
                yield from _children(content, tag)


def _flatten(el: ET.Element):
    """Block-level children, with content controls and custom XML opened up."""
    for child in el:
        if child.tag == _w("sdt"):
            content = child.find(_w("sdtContent"))
            if content is not None:
                yield from _flatten(content)
        elif child.tag == _w("customXml"):
            yield from _flatten(child)
        else:
            yield child


def _visible_text(root: ET.Element) -> str:
    """Text Word shows in a header: no field codes, each text box once."""
    out: list[str] = []
    depth = [0]

    def walk(el: ET.Element) -> None:
        if el.tag == MC_FALLBACK:
            return
        if el.tag == _w("fldChar"):
            kind = el.get(_w("fldCharType"))
            if kind == "begin":
                depth[0] += 1
            elif kind == "end":
                depth[0] = max(0, depth[0] - 1)
        if el.tag == _w("t") and not depth[0]:
            out.append(el.text or "")
        elif el.tag in (_w("tab"), _w("p")):
            out.append(" ")
        for child in el:
            walk(child)

    walk(root)
    return "".join(out)


# --- renderings: EMF and WMF pictures, and pictures with their white made transparent ---------


def rendering(data: bytes, ext: str, rendered: Path | None) -> Path | None:
    """Where the rendering of a picture is kept, if it has one: an SVG for an
    EMF or WMF, and for any other picture a PNG with the white around it
    transparent, which scripts/clear_white.py makes. Named by the picture's checksum."""
    if rendered is None:
        return None
    return rendered / f"{hashlib.sha256(data).hexdigest()}.{'svg' if ext in VECTOR else 'png'}"


def render_vector(data: bytes, ext: str, rendered: Path | None, what: str) -> bytes:
    """An EMF or WMF picture as SVG, which browsers can show.

    Renderings are kept beside the documents, named by the picture's checksum,
    so that the site can be built without LibreOffice. A missing one is made
    with LibreOffice when it is installed.
    """
    digest = hashlib.sha256(data).hexdigest()
    path = rendering(data, ext, rendered)
    if rendered is None or path is None:
        raise ConvertError(f"{what}: an {ext.upper()} picture, and no folder for renderings was given")
    if path.is_file():
        return path.read_bytes()
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice is None:
        raise ConvertError(
            f"{what} is an {ext.upper()} picture with no rendering in {_shown(rendered)}. "
            "Install LibreOffice and run the build again where it can make one, then commit "
            f"{_shown(path)}."
        )
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / f"{digest}.{ext}"
        source.write_bytes(data)
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "svg", "--outdir", tmp, str(source)],
                check=True,
                capture_output=True,
                timeout=300,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            raise ConvertError(f"{what}: LibreOffice failed to render this {ext.upper()} picture: {error}") from error
        made = Path(tmp) / f"{digest}.svg"
        if not made.is_file():
            raise ConvertError(f"{what}: LibreOffice could not render this {ext.upper()} picture")
        rendered.mkdir(parents=True, exist_ok=True)
        path.write_bytes(crop_svg(made.read_bytes()))
    print(f"rendered {what} as {_shown(path)}: commit it")
    return path.read_bytes()


def crop_svg(svg: bytes) -> bytes:
    """LibreOffice's SVG of a picture, cut to the picture.

    LibreOffice draws the picture on an A4 page. Its bounding box, in
    hundredths of a millimetre, is the first <rect class="BoundingBox"> of the
    <g class="Graphic"> group: that becomes the drawing's size and view box.
    """
    text = svg.decode("utf-8")
    graphic = text.find('<g class="Graphic">')
    box = re.compile(r'<rect class="BoundingBox"[^>]*?\bx="(-?\d+)" y="(-?\d+)" width="(\d+)" height="(\d+)"')
    found = box.search(text, graphic) if graphic >= 0 else None
    root = re.search(r"<svg\b[^>]*>", text)
    if found is None or root is None:
        return svg
    x, y, w, h = found.groups()
    tag = re.sub(r'\swidth="[^"]*"', f' width="{int(w) / 100:g}mm"', root.group(0), count=1)
    tag = re.sub(r'\sheight="[^"]*"', f' height="{int(h) / 100:g}mm"', tag, count=1)
    tag = re.sub(r'\sviewBox="[^"]*"', f' viewBox="{x} {y} {w} {h}"', tag, count=1)
    return (text[: root.start()] + tag + text[root.end() :]).encode("utf-8")


def _shown(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


# --- the page: front matter, chapters and appendices ------------------------------------------

APPENDIX = re.compile(r"^\s*Appendix\s+([A-Za-z0-9]+)\b")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "page"


def split_parts(blocks: list[Block]) -> list[Part]:
    """The front matter, then one part per chapter and appendix.

    A chapter starts at a heading numbered at the first level of its list, or
    titled "Appendix ...", no deeper in the outline than the first chapter.
    """
    first = next(
        (b.heading for b in blocks if b.heading and b.heading.label and b.heading.ilvl == 0), None
    )
    top = first.outline if first else 0

    def starts(block: Block) -> bool:
        h = block.heading
        if h is None or h.outline > top:
            return False
        return bool((h.label and h.ilvl == 0) or APPENDIX.match(h.text))

    parts = [Part("index", "", [])]
    used = {"index"}
    for block in blocks:
        if starts(block):
            h = block.heading
            appendix = APPENDIX.match(h.text)
            if h.label and h.ilvl == 0:
                slug = "section-" + _slug(h.label)
            elif appendix:
                slug = "appendix-" + appendix.group(1).lower()
            else:
                slug = _slug(h.text)
            base, n = slug, 2
            while slug in used:
                slug, n = f"{base}-{n}", n + 1
            used.add(slug)
            parts.append(Part(slug, " ".join(f"{h.label} {h.text}".split()), []))
        parts[-1].blocks.append(block)
    return parts


_MARKDOWN_ID = re.compile(r"[A-Za-z_][\w.:-]*")


def convert(
    docx: Path, dest: Path, *, title: str, rendered: Path | None = None
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Write one document as one page, dest/index.md, with its pictures in dest/media.

    Returns its chapters and appendices in order, as (anchor, title) pairs
    ([("section-1", "1 Purpose"), ...]), and the link addresses that were
    repaired, as (written, repaired) pairs.
    """
    conv = Converter(docx, rendered)
    parts = split_parts(conv.blocks())

    ids: set[str] = set()
    for part in parts:
        for block in part.blocks:
            ids.update(block.ids)
            if block.heading and block.heading.id:
                ids.add(block.heading.id)
            ids.update(html.unescape(ident) for ident in re.findall(r'id="([^"]+)"', block.html))
    taken = sorted(ids & {part.slug for part in parts[1:]})
    if taken:
        raise ConvertError(
            f"{_shown(docx)}: the anchors of its chapters are ids the document already uses: {', '.join(taken)}"
        )
    dead: list[str] = []

    def link(match: re.Match[str]) -> str:
        name = html.unescape(match.group(1))
        if name not in ids:
            dead.append(name)
            return ""
        return f'href="#{html.escape(name)}"'

    text = _volume_markdown(conv, parts, title, dest.name, conv.running_headers())
    text = re.sub(r'href="@@a:([^"]*)@@"', link, text)
    text = re.sub(r"@@m:([^@]+)@@", lambda m: f"media/{m.group(1)}", text)

    shutil.rmtree(dest, ignore_errors=True)
    (dest / "media").mkdir(parents=True)
    (dest / "index.md").write_text(text, encoding="utf-8")
    for name, data in conv.media.values():
        (dest / "media" / name).write_bytes(data)
    if dead:
        print(f"{docx.name}: {len(dead)} links to places the document does not have, kept as text: "
              + ", ".join(sorted(set(dead))))
    return [(part.slug, part.title) for part in parts[1:]], sorted(set(conv.repaired))


def _heading_markdown(h: Heading, level: int, anchor: str | None = None) -> str:
    """A heading as a Markdown line. Markdown gives it one id, the chapter's
    anchor if it has one, else Word's; any other id is an empty span before its text."""
    ident = anchor or (h.id if h.id and _MARKDOWN_ID.fullmatch(h.id) else None)
    spans = "".join(f'<span id="{html.escape(i)}"></span>' for i in (h.id,) if i and i != ident)
    suffix = f" {{ #{ident} }}" if ident else ""
    return f"{'#' * level} {spans}{h.inline}{suffix}"


def _volume_markdown(conv: Converter, parts: list[Part], title: str, slug: str, headers: list[str]) -> str:
    """The whole document as one page: its front matter, then each chapter and appendix.

    The page's h1 is `title`. The front matter's headings and the chapters are
    h2, which the theme lists under the page in the navigation on the left; a
    chapter's h2 has its anchor as its id (#section-5, #appendix-a), and what is
    under it starts at h3. Each part's footnotes follow it, as they would on a
    page of their own.
    """
    body: list[str] = []
    for part in parts:
        chapter = part.blocks[0].heading if part.slug != "index" else None
        headings = [b.heading for b in part.blocks if b.heading]
        base = chapter.outline if chapter else min((h.outline for h in headings), default=0)
        lines: list[str] = []
        cover: list[str] = []
        notes: list[int] = []
        for block in part.blocks:
            notes += block.notes
            h = block.heading
            if chapter is None and block.section == conv.cover:
                cover.append(block.html)
            elif h is None:
                lines.append(block.html)
            elif h is chapter:
                lines.append(_heading_markdown(h, 2, part.slug))
            else:
                depth = 2 + h.outline - base
                lines.append(_heading_markdown(h, min(6, depth if chapter is None else max(3, depth))))
        if cover:
            lines.insert(0, '<div class="btis-cover">' + "\n".join(cover) + "</div>")
        if notes:
            lines.append(
                '<div class="btis-footnotes" role="doc-endnotes">'
                + "".join(conv.footnote_html(n) for n in sorted(set(notes)))
                + "</div>"
            )
        body += lines
    running = next((headers[part.blocks[0].section] for part in parts[1:]
                    if part.blocks[0].section < len(headers) and headers[part.blocks[0].section]), "")
    front = f"---\ntitle: {json.dumps(title, ensure_ascii=False)}\n---\n\n"
    eyebrow = f'<p class="btis-running">{_escape_html(running)}</p>\n\n' if running else ""
    heading = f"# {_escape_markdown(title)} {{ #{slug} }}\n\n"
    return front + eyebrow + heading + '<div class="btis" markdown>\n\n' + "\n\n".join(body) + "\n\n</div>\n"


# --- check: the built site against the .docx ------------------------------------------------------


def docx_words(path: Path, rendered: Path | None) -> tuple[list[str], list[str], collections.Counter]:
    """What a reader sees in the document, read without the converter.

    Returns the words of the body in order, the words of its footnotes in the
    order they are referred to, and the checksums of its pictures (a picture
    that has a rendering by its rendering).
    """
    pkg = Package(path)
    rels = pkg.rels("word/document.xml")
    body: list[str] = []
    note_order: list[str] = []
    pictures: collections.Counter[str] = collections.Counter()

    def walk(el: ET.Element, out: list[str], refs: list[str] | None) -> None:
        tag = el.tag
        if tag in (MC_FALLBACK, _w("del"), _w("moveFrom"), _w("instrText"), _w("delText")):
            return
        if tag == _w("r"):
            rpr = el.find(_w("rPr"))
            if rpr is not None and _on(rpr.find(_w("vanish"))):
                return
        if tag == _w("t"):
            out.append(el.text or "")
        elif tag in (_w("tab"), _w("br"), _w("cr"), _w("ptab")):
            out.append(" ")
        elif tag == _w("noBreakHyphen"):
            out.append("\u2011")
        elif tag == _w("softHyphen"):
            out.append("\u00ad")
        elif tag == _w("footnoteReference") and refs is not None:
            # The mark is a label, left out on both sides: "profile¹." reads "profile.".
            refs.append(el.get(_w("id"), ""))
        elif tag in (A_BLIP, V_IMAGEDATA) and refs is not None:
            rid = el.get(R_EMBED) or el.get(R_ID)
            if rid in rels:
                data = pkg.read(rels[rid][0]) or b""
                ext = rels[rid][0].rpartition(".")[2].lower()
                if rendered is not None:
                    kept = rendered / f"{hashlib.sha256(data).hexdigest()}.{'svg' if ext in ('emf', 'wmf') else 'png'}"
                    data = kept.read_bytes() if kept.is_file() else data
                pictures[hashlib.sha256(data).hexdigest()] += 1
        for child in el:
            walk(child, out, refs)
        if tag in (_w("p"), _w("tc")):
            out.append(" ")

    root = pkg.xml("word/document.xml")
    walk(root, body, note_order)
    notes_root = pkg.xml("word/footnotes.xml")
    notes = {fn.get(_w("id")): fn for fn in (notes_root if notes_root is not None else [])}
    note_words: list[str] = []
    seen: set[str] = set()
    for ref in note_order:
        if ref in seen or ref not in notes:
            continue
        seen.add(ref)
        text: list[str] = []
        walk(notes[ref], text, None)
        note_words += "".join(text).split()
    return "".join(body).split(), note_words, pictures


BLOCK_TAGS = {
    "p", "div", "td", "th", "tr", "table", "thead", "tbody", "br", "li", "ul", "ol",
    "h1", "h2", "h3", "h4", "h5", "h6", "figure", "figcaption",
}  # fmt: skip
VOID = {"br", "img", "col", "hr", "input", "meta", "link", "wbr", "source"}


class _PageWords(HTMLParser):
    """The words inside a page's <div class="btis">, as a reader sees them."""

    def __init__(self, page: Path):
        super().__init__(convert_charrefs=True)
        self.page = page
        self.stack: list[tuple[str, str]] = []  # (tag, role) role: btis, skip, notes or ""
        self.body: list[str] = []
        self.notes: list[str] = []
        self.pictures: collections.Counter[str] = collections.Counter()

    def _role(self) -> str:
        roles = {r for _, r in self.stack}
        if "btis" not in roles or "skip" in roles:
            return ""
        return "notes" if "notes" in roles else "body"

    def _out(self) -> list[str] | None:
        role = self._role()
        return self.notes if role == "notes" else self.body if role == "body" else None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {k: v or "" for k, v in attrs}
        classes = values.get("class", "").split()
        role = ""
        if tag == "div" and "btis" in classes:
            role = "btis"
        elif "btis-label" in classes or "headerlink" in classes:
            role = "skip"
        elif "btis-footnotes" in classes:
            role = "notes"
        out = self._out()
        if out is not None and (tag in BLOCK_TAGS or {"btis-p", "btis-tb"} & set(classes)):
            out.append(" ")
        if tag == "img" and self._role() == "body":
            src = values.get("src", "")
            file = (self.page.parent / src).resolve()
            data = file.read_bytes() if file.is_file() else src.encode()
            self.pictures[hashlib.sha256(data).hexdigest()] += 1
        if tag not in VOID:
            self.stack.append((tag, role))

    def handle_endtag(self, tag: str) -> None:
        out = self._out()
        if out is not None and tag in BLOCK_TAGS:
            out.append(" ")
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        out = self._out()
        if out is not None and tag in BLOCK_TAGS:
            out.append(" ")

    def handle_data(self, data: str) -> None:
        out = self._out()
        if out is not None:
            out.append(data)


def _nav_pages(nav: list, prefix: str) -> list[str]:
    found: list[str] = []
    for entry in nav:
        value = entry if isinstance(entry, str) else next(iter(entry.values()))
        if isinstance(value, list):
            found += _nav_pages(value, prefix)
        elif isinstance(value, str) and value.startswith(prefix):
            found.append(value)
    return found


def _differences(expected: list[str], found: list[str], limit: int = 12) -> list[str]:
    lines = []
    matcher = difflib.SequenceMatcher(None, expected, found, autojunk=False)
    for op, a1, a2, b1, b2 in matcher.get_opcodes():
        if op == "equal":
            continue
        context = " ".join(expected[max(0, a1 - 6) : a1])
        was = " ".join(expected[a1:a2])[:200]
        now = " ".join(found[b1:b2])[:200]
        lines.append(f"    after “…{context}”: document has “{was}”, site has “{now}”")
        if len(lines) >= limit:
            lines.append("    ...")
            break
    return lines


def check(site: Path) -> list[str]:
    config = tomllib.loads((ROOT / "sources.toml").read_text(encoding="utf-8"))
    zensical = tomllib.loads((ROOT / "zensical.toml").read_text(encoding="utf-8"))
    nav = zensical["project"]["nav"]
    problems: list[str] = []
    for name, doc in config.get("documents", {}).items():
        folder = ROOT / doc["folder"]
        rendered = folder / "rendered"
        for volume in doc["files"]:
            prefix = f"{doc['mount']}/{volume['slug']}/"
            pages = _nav_pages(nav, prefix)
            if not pages:
                problems.append(f"{name}: {volume['file']} has no pages in the navigation")
                continue
            body: list[str] = []
            notes: list[str] = []
            pictures: collections.Counter[str] = collections.Counter()
            for page in pages:
                built = site / (page[: -len("index.md")] if page.endswith("/index.md") else page[:-3] + "/")
                file = built / "index.html"
                if not file.is_file():
                    problems.append(f"{name}: {file} was not built")
                    continue
                words = _PageWords(file)
                words.feed(file.read_text(encoding="utf-8"))
                body += "".join(words.body).split()
                notes += "".join(words.notes).split()
                pictures += words.pictures
            want_body, want_notes, want_pictures = docx_words(folder / volume["file"], rendered)
            shown = volume["file"]
            found: list[str] = []
            if want_body != body:
                found.append(f"{shown}: the text of its pages differs from the document")
                found += _differences(want_body, body)
            if want_notes != notes:
                found.append(f"{shown}: the footnotes differ from the document")
                found += _differences(want_notes, notes)
            if want_pictures != pictures:
                missing = sum((want_pictures - pictures).values())
                extra = sum((pictures - want_pictures).values())
                found.append(f"{shown}: {missing} pictures of the document are not on its pages, {extra} are extra")
            if not found:
                print(f"{shown}: {len(body)} words, {len(notes)} in footnotes and "
                      f"{sum(pictures.values())} pictures, as in the document")
            problems += found
    return problems


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] != "check":
        sys.exit(__doc__)
    site = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "site"
    if not (site / "index.html").is_file():
        sys.exit(f"error: {site} has no index.html. Run: zensical build")
    try:
        problems = check(site)
    except ConvertError as error:
        sys.exit(f"error: {error}")
    if problems:
        print("\n".join(problems))
        sys.exit("error: the site does not show the documents as they are")


if __name__ == "__main__":
    main()
