"""Tests for scripts/docx_pages.py, on small Word documents made in each test."""

from __future__ import annotations

import collections
import hashlib
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import docx_pages  # noqa: E402

NAMESPACES = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
    'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
    'xmlns:v="urn:schemas-microsoft-com:vml"'
)

STYLES = f"""<w:styles {NAMESPACES}>
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>
    <w:pPr><w:numPr><w:numId w:val="1"/></w:numPr><w:outlineLvl w:val="0"/></w:pPr></w:style>
  <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/>
    <w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr><w:outlineLvl w:val="1"/></w:pPr></w:style>
  <w:style w:type="paragraph" w:styleId="Appendix"><w:name w:val="Appendix"/><w:basedOn w:val="Normal"/>
    <w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>
</w:styles>"""

# numId 1: headings, "1", "1.1". numId 2: a list "a." / "i." that numId 3
# restarts at 1. numId 4: the same list as 1 with its first level restarted.
NUMBERING = f"""<w:numbering {NAMESPACES}>
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1"/></w:lvl>
    <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1.%2"/></w:lvl>
  </w:abstractNum>
  <w:abstractNum w:abstractNumId="1">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="%1."/></w:lvl>
    <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="lowerRoman"/><w:lvlText w:val="%2."/></w:lvl>
    <w:lvl w:ilvl="2"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="\uf0b7"/></w:lvl>
  </w:abstractNum>
  <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
  <w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>
  <w:num w:numId="3"><w:abstractNumId w:val="1"/>
    <w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>
</w:numbering>"""


def p(text: str = "", *, style: str | None = None, num: tuple[str, int] | None = None, runs: str = "") -> str:
    ppr = ""
    if style or num:
        ppr = "<w:pPr>"
        if style:
            ppr += f'<w:pStyle w:val="{style}"/>'
        if num:
            ppr += f'<w:numPr><w:ilvl w:val="{num[1]}"/><w:numId w:val="{num[0]}"/></w:numPr>'
        ppr += "</w:pPr>"
    body = f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>' if text else ""
    return f"<w:p>{ppr}{body}{runs}</w:p>"


SECTION_BREAK = "<w:p><w:pPr><w:sectPr/></w:pPr></w:p>"


def make_docx(
    tmp_path: Path,
    body: str,
    *,
    rels: str = "",
    footnotes: str | None = None,
    media: dict[str, bytes] | None = None,
) -> Path:
    path = tmp_path / "doc.docx"
    with zipfile.ZipFile(path, "w") as z:
        for name, data in (media or {}).items():
            z.writestr(f"word/media/{name}", data)
        z.writestr("word/document.xml", f"<w:document {NAMESPACES}><w:body>{body}<w:sectPr/></w:body></w:document>")
        z.writestr("word/styles.xml", STYLES)
        z.writestr("word/numbering.xml", NUMBERING)
        z.writestr(
            "word/_rels/document.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{rels}</Relationships>",
        )
        if footnotes is not None:
            z.writestr("word/footnotes.xml", f"<w:footnotes {NAMESPACES}>{footnotes}</w:footnotes>")
    return path


def convert(tmp_path: Path, body: str, **kwargs) -> tuple[list, list, dict[str, str]]:
    out = tmp_path / "out"
    chapters, repaired = docx_pages.convert(make_docx(tmp_path, body, **kwargs), out, title="Doc")
    pages = {f.name: f.read_text(encoding="utf-8") for f in out.glob("*.md")}
    return chapters, repaired, pages


def headings(page: str) -> list[str]:
    return [line for line in page.splitlines() if line.startswith("#")]


# --- numbering ---------------------------------------------------------------------------


def numbering() -> docx_pages.Numbering:
    styles = docx_pages.Styles(ET.fromstring(STYLES))
    return docx_pages.Numbering(ET.fromstring(NUMBERING), styles)


def labels(steps: list[tuple[str, int]]) -> list[str]:
    n = numbering()
    return [n.next_label(num, ilvl)[0] for num, ilvl in steps]


def test_numbers_count_by_level_and_deeper_levels_restart():
    assert labels([("1", 0), ("1", 1), ("1", 1), ("1", 0), ("1", 1)]) == ["1", "1.1", "1.2", "2", "2.1"]


def test_a_list_starting_at_its_second_level_counts_the_first_as_used():
    # As Word and LibreOffice draw it: "1.1" under a heading of another list,
    # then the next first-level paragraph is "2".
    assert labels([("1", 1), ("1", 0)]) == ["1.1", "2"]


def test_letters_roman_numerals_and_bullets():
    steps = [("2", 0), ("2", 1), ("2", 1), ("2", 2), ("2", 0)]
    assert labels(steps) == ["a.", "i.", "ii.", "\u2022", "b."]


def test_a_start_override_restarts_the_shared_list():
    assert labels([("2", 0), ("2", 0), ("3", 0), ("3", 0), ("2", 0)]) == ["a.", "b.", "a.", "b.", "c."]


@pytest.mark.parametrize(
    ("n", "fmt", "text"),
    [
        (3, "decimal", "3"),
        (27, "lowerLetter", "aa"),
        (28, "upperLetter", "BB"),
        (14, "lowerRoman", "xiv"),
        (1999, "upperRoman", "MCMXCIX"),
    ],
)
def test_format_number(n, fmt, text):
    assert docx_pages.format_number(n, fmt) == text


# --- the page --------------------------------------------------------------------------------


def document(*chapters: str) -> str:
    """A cover, a section break, front matter, then `chapters`."""
    return p("Cover title") + SECTION_BREAK + p("Revision History") + "".join(chapters)


def test_one_page_holds_the_front_matter_then_each_chapter_and_appendix(tmp_path):
    body = document(
        p("Introduction", style="Heading1"),
        p("Purpose", style="Heading2"),
        p("Text."),
        p("Scope", style="Heading1"),
        p("Appendix A \u2013 Samples", style="Appendix"),
    )
    chapters, _, pages = convert(tmp_path, body)
    assert list(pages) == ["index.md"]
    assert chapters == [("section-1", "1 Introduction"), ("section-2", "2 Scope"), ("appendix-a", "Appendix A \u2013 Samples")]
    page = pages["index.md"]
    assert 'class="btis-cover"' in page
    assert page.index("Cover title") < page.index("Revision History") < page.index("Introduction")
    # One h1, the document's title; the chapters are h2 with their anchors as ids.
    assert headings(page) == [
        "# Doc { #out }",
        '## <span class="btis-label">1</span> Introduction { #section-1 }',
        '### <span class="btis-label">1.1</span> Purpose',
        '## <span class="btis-label">2</span> Scope { #section-2 }',
        "## Appendix A \u2013 Samples { #appendix-a }",
    ]


def test_a_chapters_anchor_is_its_id_and_words_own_id_is_kept_beside_it(tmp_path):
    bookmark = '<w:bookmarkStart w:id="1" w:name="_Toc1"/><w:bookmarkEnd w:id="1"/>'
    _, _, pages = convert(tmp_path, document(p("Introduction", style="Heading1", runs=bookmark)))
    assert '## <span id="_Toc1"></span><span class="btis-label">1</span> Introduction { #section-1 }' in pages["index.md"]


def test_a_chapter_anchor_the_document_uses_already_stops_the_conversion(tmp_path):
    bookmark = '<w:bookmarkStart w:id="1" w:name="section-1"/><w:bookmarkEnd w:id="1"/>'
    body = document(p("Lead", runs=bookmark), p("Introduction", style="Heading1"))
    with pytest.raises(docx_pages.ConvertError, match="section-1"):
        convert(tmp_path, body)


def test_a_heading_with_only_its_number_is_a_paragraph_and_starts_no_chapter(tmp_path):
    body = document(p(style="Heading1"), p("Introduction", style="Heading1"))
    chapters, _, pages = convert(tmp_path, body)
    assert chapters == [("section-2", "2 Introduction")]
    assert '<span class="btis-label">1</span>' in pages["index.md"]


def test_a_document_of_one_section_has_no_cover(tmp_path):
    chapters, _, pages = convert(tmp_path, p("Lead.") + p("Introduction", style="Heading1"))
    assert chapters == [("section-1", "1 Introduction")]
    assert "btis-cover" not in pages["index.md"]


def test_markdown_characters_in_a_heading_are_written_as_references(tmp_path):
    _, _, pages = convert(tmp_path, document(p("Use *stars* and [brackets]_", style="Heading1")))
    heading = next(line for line in pages["index.md"].splitlines() if line.startswith("## "))
    assert "*" not in heading and "[" not in heading and "_" not in heading
    assert "&#42;stars&#42;" in heading


def test_spaces_and_tabs_are_kept(tmp_path):
    runs = '<w:r><w:t xml:space="preserve">  key:</w:t><w:tab/><w:t>1</w:t></w:r>'
    _, _, pages = convert(tmp_path, document(p(runs=runs)))
    assert '<p class="btis-p">  key:&#9;1</p>' in pages["index.md"]


# --- tables ------------------------------------------------------------------------------------


def cell(text: str, props: str = "") -> str:
    return f"<w:tc><w:tcPr>{props}</w:tcPr>{p(text)}</w:tc>"


def test_table_spans(tmp_path):
    table = (
        '<w:tbl><w:tblGrid><w:gridCol w:w="1000"/><w:gridCol w:w="1000"/><w:gridCol w:w="2000"/></w:tblGrid>'
        f'<w:tr>{cell("wide", "<w:gridSpan w:val=\"2\"/>")}{cell("tall", "<w:vMerge w:val=\"restart\"/>")}</w:tr>'
        f'<w:tr>{cell("a")}{cell("b")}{cell("", "<w:vMerge/>")}</w:tr>'
        "</w:tbl>"
    )
    _, _, pages = convert(tmp_path, document(table))
    page = pages["index.md"]
    assert 'colspan="2"' in page
    assert 'rowspan="2"' in page
    assert page.count("<td") == 4
    assert '<col style="width:25.0%">' in page and '<col style="width:50.0%">' in page


# --- text boxes, fields and links ------------------------------------------------------------


def textbox(text: str) -> str:
    """A text box as Word writes it: a DrawingML shape, and a VML copy for old readers."""
    content = f"<w:txbxContent>{p(text)}</w:txbxContent>"
    return (
        "<w:r><mc:AlternateContent>"
        '<mc:Choice Requires="wps"><w:drawing><wp:anchor><wp:extent cx="100" cy="100"/>'
        '<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        f"<wps:wsp><wps:txbx>{content}</wps:txbx></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing>"
        "</mc:Choice>"
        f'<mc:Fallback><w:pict><v:shape><v:textbox>{content}</v:textbox></v:shape></w:pict></mc:Fallback>'
        "</mc:AlternateContent></w:r>"
    )


def test_a_text_box_is_drawn_once(tmp_path):
    _, _, pages = convert(tmp_path, document(p(runs=textbox("DISTRIBUTION STATEMENT A"))))
    assert pages["index.md"].count("DISTRIBUTION STATEMENT A") == 1


def field(instr: str, result: str) -> str:
    return (
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        f'<w:r><w:instrText xml:space="preserve"> {instr} </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        f"<w:r><w:t>{result}</w:t></w:r>"
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
    )


def test_field_results_are_shown_and_their_instructions_are_not(tmp_path):
    _, _, pages = convert(tmp_path, document(p("Table ", runs=field("SEQ Table \\* ARABIC", "3"))))
    assert "Table 3" in pages["index.md"]
    assert "SEQ" not in pages["index.md"]


def test_a_blocked_link_address_is_repaired_and_its_text_kept(tmp_path):
    rels = (
        '<Relationship Id="rId9" TargetMode="External" Target="Blockedhttps://example.com/a" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"/>'
    )
    body = document(
        p(runs='<w:hyperlink r:id="rId9"><w:r><w:t>Blockedhttps://example.com/a</w:t></w:r></w:hyperlink>'),
        p(runs=field('HYPERLINK "BLOCKEDhttps://example.com/b"', "the b page")),
    )
    _, repaired, pages = convert(tmp_path, body, rels=rels)
    page = pages["index.md"]
    assert 'href="https://example.com/a"' in page
    assert ">Blockedhttps://example.com/a<" in page
    assert 'href="https://example.com/b"' in page
    assert ">the b page<" in page
    assert repaired == [
        ("BLOCKEDhttps://example.com/b", "https://example.com/b"),
        ("Blockedhttps://example.com/a", "https://example.com/a"),
    ]


def test_repair_url_leaves_other_addresses_alone():
    assert docx_pages.repair_url("Blockedmailto:a@example.com") == "mailto:a@example.com"
    assert docx_pages.repair_url("https://example.com/Blockedhttps") == "https://example.com/Blockedhttps"
    assert docx_pages.repair_url("Blocked") == "Blocked"


def test_a_cross_reference_links_to_its_target_on_the_page(tmp_path):
    body = document(
        p("Introduction", style="Heading1"),
        p("See ", runs=field("REF _Ref1 \\h", "Figure 2")),
        p("Scope", style="Heading1"),
        p(runs='<w:bookmarkStart w:id="1" w:name="_Ref1"/><w:r><w:t>Figure 2</w:t></w:r><w:bookmarkEnd w:id="1"/>'),
        p("See ", runs=field("REF _Nowhere \\h", "Table 9")),
    )
    _, _, pages = convert(tmp_path, body)
    page = pages["index.md"]
    assert '<a href="#_Ref1">Figure 2</a>' in page
    assert 'id="_Ref1"' in page
    # A reference to a bookmark the document does not have is kept as text.
    assert "Table 9" in page and "_Nowhere" not in page


def test_footnotes_keep_their_numbers_and_link_both_ways(tmp_path):
    notes = (
        '<w:footnote w:type="separator" w:id="-1"><w:p/></w:footnote>'
        '<w:footnote w:id="5"><w:p><w:r><w:footnoteRef/></w:r><w:r><w:t xml:space="preserve"> A source.</w:t></w:r></w:p></w:footnote>'
    )
    body = document(
        p("Introduction", style="Heading1"),
        p("Claim", runs='<w:r><w:footnoteReference w:id="5"/></w:r>'),
        p("Scope", style="Heading1"),
    )
    _, _, pages = convert(tmp_path, body, footnotes=notes)
    page = pages["index.md"]
    # The footnotes of a chapter follow it, before the next chapter starts.
    assert page.index("Claim") < page.index("btis-footnotes") < page.index("Scope")
    assert 'href="#fn-1">1</a>' in page
    assert 'id="fn-1"' in page and 'href="#fnref-1"' in page
    assert "A source." in page


def test_floating_drawings_stand_in_their_order_on_the_page():
    caption = docx_pages.Seg("html", "caption", below=1800)
    picture = docx_pages.Seg("html", "picture", below=80)
    text = docx_pages.Seg("text", "words")
    assert [s.value for s in docx_pages._stack_floats([caption, text, picture])] == ["picture", "words", "caption"]


# --- pictures ----------------------------------------------------------------------------------

IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
SEAL = f'<Relationship Id="rId9" Type="{IMAGE}" Target="media/image2.jpeg"/>'
SEAL_WIDTH = 1114425  # EMU: the seal on a volume's cover


def at(x: int, *, origin: str = "page", wrap: str = "wrapNone") -> str:
    """Where Word sets a floating picture: `x` EMU from `origin`, at the top of its paragraph."""
    return (
        f'<wp:positionH relativeFrom="{origin}"><wp:posOffset>{x}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="paragraph"><wp:posOffset>-121464</wp:posOffset></wp:positionV><wp:{wrap}/>'
    )


def picture(place: str = "", *, rel: str = "rId9") -> str:
    """A run holding a picture: floating where `place` says, or in the line of text."""
    frame = "anchor" if place else "inline"
    return (
        f'<w:r><w:drawing><wp:{frame}>{place}<wp:extent cx="{SEAL_WIDTH}" cy="{SEAL_WIDTH}"/>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:pic><pic:blipFill><a:blip r:embed="{rel}"/></pic:blipFill></pic:pic>'
        f"</a:graphicData></a:graphic></wp:{frame}></w:drawing></w:r>"
    )


def text(words: str) -> str:
    return f"<w:r><w:t>{words}</w:t></w:r>"


def test_a_picture_floating_at_the_left_of_a_cover_stands_there(tmp_path):
    # As on Vol 2's cover: the seal twice at one place, the second anchored
    # inside the identifier.
    seal = picture(at(822325))
    cover = p(runs=seal + text("N") + seal + text("GA.STND.0081")) + p("2026-12-16")
    _, _, pages = convert(tmp_path, cover + SECTION_BREAK + p("Body"), rels=SEAL, media={"image2.jpeg": b"seal"})
    page = pages["index.md"]
    assert page.count('<span class="btis-float">') == 1
    assert page.count("<img ") == 2
    floated = page[page.index('<span class="btis-float">') : page.index("NGA.STND.0081")]
    assert floated.count("<img ") == 2 and floated.endswith("</span>")


def test_pictures_floating_at_different_places_do_not_share_one(tmp_path):
    cover = p(runs=picture(at(822325)) + picture(at(2000000)) + text("Identifier"))
    _, _, pages = convert(tmp_path, cover + SECTION_BREAK + p("Body"), rels=SEAL, media={"image2.jpeg": b"seal"})
    assert pages["index.md"].count('<span class="btis-float">') == 2


@pytest.mark.parametrize(
    "runs",
    [
        picture(),  # in the line of text
        picture(at(5000000)),  # in the right half of the page
        picture(at(822325, wrap="wrapTopAndBottom")),  # the text makes room above and below
        picture(at(822325, origin="character")),
    ],
)
def test_other_pictures_on_a_cover_stay_in_the_text(tmp_path, runs):
    cover = p("Identifier", runs=runs)
    _, _, pages = convert(tmp_path, cover + SECTION_BREAK + p("Body"), rels=SEAL, media={"image2.jpeg": b"seal"})
    assert "btis-float" not in pages["index.md"] and pages["index.md"].count("<img ") == 1


def test_a_picture_floating_at_the_left_of_the_body_stays_in_the_text(tmp_path):
    body = document(p("Words", runs=picture(at(822325))))
    _, _, pages = convert(tmp_path, body, rels=SEAL, media={"image2.jpeg": b"seal"})
    assert "btis-float" not in pages["index.md"] and pages["index.md"].count("<img ") == 1


@pytest.mark.parametrize(
    ("place", "x"),
    [
        (at(822325), 822325),
        (at(0, origin="margin"), 980 * 635),  # from the left margin, 980 twips in
        (at(100, origin="column"), 980 * 635 + 100),
        ('<wp:positionH relativeFrom="margin"><wp:align>left</wp:align></wp:positionH>', 980 * 635),
        ('<wp:positionH relativeFrom="margin"><wp:align>right</wp:align></wp:positionH>', None),
        # Half of a 12240-twip page is 3886200 EMU: the picture's right edge decides.
        (at(3886200 - SEAL_WIDTH), 3886200 - SEAL_WIDTH),
        (at(3886200 - SEAL_WIDTH + 1), None),
    ],
)
def test_float_left_is_a_pictures_distance_from_the_pages_left_edge(place, x):
    frame = ET.fromstring(f'<wp:anchor {NAMESPACES}>{place}<wp:extent cx="{SEAL_WIDTH}" cy="1"/></wp:anchor>')
    assert docx_pages.float_left(frame, 12240, 980) == x


def test_a_sections_page_is_letter_where_it_does_not_say():
    sect = ET.fromstring(f'<w:sectPr {NAMESPACES}><w:pgSz w:w="11906"/><w:pgMar w:left="980"/></w:sectPr>')
    assert docx_pages._page(sect) == (11906, 980)
    assert docx_pages._page(ET.fromstring(f"<w:sectPr {NAMESPACES}/>")) == docx_pages.LETTER
    assert docx_pages._page(None) == docx_pages.LETTER


def test_a_picture_is_shown_as_its_rendering_and_the_check_counts_the_rendering(tmp_path):
    rendered = tmp_path / "rendered"
    rendered.mkdir()
    (rendered / f"{hashlib.sha256(b'seal').hexdigest()}.png").write_bytes(b"seal, its white transparent")
    rels = SEAL + f'<Relationship Id="rId8" Type="{IMAGE}" Target="media/image1.jpeg"/>'
    cover = p(runs=picture(rel="rId8")) + p(runs=picture())
    docx = make_docx(
        tmp_path, cover + SECTION_BREAK + p("Body"), rels=rels, media={"image1.jpeg": b"banner", "image2.jpeg": b"seal"}
    )
    docx_pages.convert(docx, tmp_path / "out", title="Doc", rendered=rendered)
    page = (tmp_path / "out" / "index.md").read_text(encoding="utf-8")
    # The seal has a rendering, the banner has none.
    assert '<img class="btis-img btis-img--clear off-glb" src="media/image2.png"' in page
    assert '<img class="btis-img off-glb" src="media/image1.jpeg"' in page
    assert (tmp_path / "out" / "media" / "image2.png").read_bytes() == b"seal, its white transparent"
    assert (tmp_path / "out" / "media" / "image1.jpeg").read_bytes() == b"banner"
    assert docx_pages.docx_words(docx, rendered)[2] == collections.Counter(
        [hashlib.sha256(b"seal, its white transparent").hexdigest(), hashlib.sha256(b"banner").hexdigest()]
    )


# --- JSON and XML ------------------------------------------------------------------------------


def drawn(paragraphs: list[str]) -> tuple[str, int, list[str]] | None:
    """The code `paragraphs` start with: its language, how many of them it
    takes, and its lines as the page draws them, two spaces to a level."""
    code = docx_pages.read_code(paragraphs)
    if code is None:
        return None
    return code.lang, code.count, ["  " * line.depth + code.text[line.start : line.end] for line in code.lines]


def test_json_on_one_line_is_set_out_a_member_to_a_line():
    assert drawn(['{"a":1,"b":{"c":[true,null],"d":{}},"e":[]}', "After."]) == (
        "json",
        1,
        [
            "{",
            '  "a":1,',
            '  "b":{',
            '    "c":[',
            "      true,",
            "      null",
            "    ],",
            '    "d":{}',
            "  },",
            '  "e":[]',
            "}",
        ],
    )


def test_json_written_on_lines_keeps_them_and_is_indented_by_depth():
    # As Vol 3 has it: an excerpt whose first line lost its indent.
    paragraphs = [
        "{",
        '      "id": "x",',
        '      "filter": [',
        '        "all", ["get", "class"]',
        "      ]",
        "    } ",
        "The following figure shows it.",
    ]
    assert drawn(paragraphs) == (
        "json",
        6,
        ["{", '  "id": "x",', '  "filter": [', '    "all", ["get", "class"]', "  ]", "}"],
    )


def test_xml_lines_are_indented_by_depth():
    # As Vol 2 has it: a line to a paragraph, none of them indented.
    paragraphs = [
        '<Capabilities xmlns:ows="http://www.opengis.net/ows/1.1">',
        "<!--  Service Identification  -->",
        "<ows:ServiceIdentification>",
        "<ows:Title>TileServer GL</ows:Title>",
        "</ows:ServiceIdentification>",
        '<ResourceURL\xa0format="image/png"\xa0template="https://example.org/{TileMatrix}.png"/>',
        "</Capabilities>",
        "The sample below is another.",
    ]
    assert drawn(paragraphs) == (
        "xml",
        7,
        [
            '<Capabilities xmlns:ows="http://www.opengis.net/ows/1.1">',
            "  <!--  Service Identification  -->",
            "  <ows:ServiceIdentification>",
            "    <ows:Title>TileServer GL</ows:Title>",
            "  </ows:ServiceIdentification>",
            '  <ResourceURL\xa0format="image/png"\xa0template="https://example.org/{TileMatrix}.png"/>',
            "</Capabilities>",
        ],
    )


def test_xml_on_one_line_is_set_out_an_element_to_a_line():
    assert drawn(['<?xml version="1.0"?><a><b>text</b><c/><!-- note --><d><e></e></d>tail</a>']) == (
        "xml",
        1,
        [
            '<?xml version="1.0"?>',
            "<a>",
            "  <b>text</b>",
            "  <c/>",
            "  <!-- note -->",
            "  <d>",
            "    <e></e>",
            "  </d>",
            "  tail",
            "</a>",
        ],
    )


def test_a_tag_and_its_text_continued_on_other_lines_stand_under_their_start():
    paragraphs = ["<a", 'x="1"', 'y="2">', "words", "and more", "</a>"]
    assert drawn(paragraphs) == ("xml", 6, ["<a", '  x="1"', '  y="2">', "  words", "  and more", "</a>"])


@pytest.mark.parametrize(
    "paragraphs",
    [
        ["Plain words."],
        ["[OGC 17-083r2]"],
        ["[1]"],
        ["{z},{y},{x} are the three variables."],
        ['{"a": 1} and words after it'],
        ['{"a": 1,', "words"],
        ['{"a" 1}'],
        ["<ows:Title> names the service."],
        ["<a>", "</b>"],
        ["<a>one</a> and <b>two</b>"],
        ["<!-- only a comment -->"],
        [""],
    ],
)
def test_what_is_not_whole_json_or_xml_stays_as_it_is(paragraphs):
    assert docx_pages.read_code(paragraphs) is None


def test_only_the_documents_own_white_space_is_written_between_lines():
    # A line break the page adds is drawn, not written: the words stay as they are.
    tight = docx_pages.read_code(['{"a": 1,"b":2}'])
    assert [line.newline for line in tight.lines] == [False, False, False, False]
    spaced = docx_pages.read_code(['{ "a":1, "b":2 }'])
    assert [line.newline for line in spaced.lines] == [True, True, True, False]
    lines = docx_pages.read_code(["<a>", "<b/>", "</a>"])
    assert [line.newline for line in lines.lines] == [True, True, False]


def marks(paragraphs: list[str]) -> list[tuple[str, str]]:
    code = docx_pages.read_code(paragraphs)
    return [(code.text[start:end], name) for start, end, name in code.marks]


def test_json_and_xml_are_marked_with_the_themes_classes():
    assert marks(['{"a":[1, 2.5,true],"b": "c"}']) == [
        ("{", "p"),
        ('"a"', "nt"),
        (":", "p btis-code__colon"),  # no space after it in the document: one is drawn
        ("[", "p"),
        ("1", "mi"),
        (",", "p"),
        ("2.5", "mf"),
        (",", "p"),
        ("true", "kc"),
        ("]", "p"),
        (",", "p"),
        ('"b"', "nt"),
        (":", "p"),
        ('"c"', "s2"),
        ("}", "p"),
    ]
    assert marks(['<a x="1" y=\'2\'>', "words <!-- c --></a>"]) == [
        ("<a", "nt"),
        ("x=", "na"),
        ('"1"', "s"),
        ("y=", "na"),
        ("'2'", "s"),
        (">", "nt"),
        ("<!-- c -->", "c"),
        ("</a>", "nt"),
    ]


def page_words(page: str) -> list[str]:
    """A page's words as the check reads them. The page must have no headings:
    its Markdown is then HTML as it stands."""
    words = docx_pages._PageWords(Path("index.html"))
    words.feed(page)
    return "".join(words.body).split()


def test_json_and_xml_become_code_blocks_with_every_word_of_the_document(tmp_path):
    highlighted = '<w:r><w:rPr><w:highlight w:val="cyan"/></w:rPr><w:t xml:space="preserve">  "b":[true]</w:t></w:r>'
    body = (
        p("Before.")
        + p()
        + p('{"a":{"c":1},"d": "x &amp; y"}')
        + p("Between.")
        + p("{")
        + p(runs=highlighted)
        + p("}")
        + p("&lt;a&gt;", runs='<w:bookmarkStart w:id="1" w:name="here"/>')
        + p("&lt;b n=\"1\"&gt;x &amp;lt; y&lt;/b&gt;")
        + p("&lt;/a&gt;")
        + p("After.")
    )
    docx = make_docx(tmp_path, body)
    _, _, pages = convert(tmp_path, body)
    page = pages["index.md"]

    assert page.count('<pre><code>') == 3
    # An empty paragraph before it is a line's space, as before any other block.
    assert '<div class="btis-gap btis-code language-json highlight"><pre><code><span class="btis-code__line">' in page
    assert '<span class="btis-code__line" style="--btis-depth:2"><span class="nt">"c"</span>' in page
    # Formatting the document gives the text is kept, and so are its bookmarks.
    assert '<mark class="btis-hl btis-hl--cyan">"b"</mark>' in page
    assert '<div class="btis-code language-xml highlight"><span id="here"></span><pre><code>' in page
    # A line break of the document is written as a reference, so a block stays one line of the page.
    assert '<span class="nt">&lt;a&gt;</span></span>&#10;<span class="btis-code__line" style="--btis-depth:1">' in page
    assert all(line.count("<pre>") == line.count("</pre>") for line in page.splitlines())
    assert "Before.</p>" in page and '<p class="btis-p">Between.</p>' in page and "After.</p>" in page

    assert page_words(page) == docx_pages.docx_words(docx, None)[0]


def test_a_list_item_or_a_heading_is_not_taken_into_code(tmp_path):
    body = p("Scope", style="Heading1") + p("{", num=("2", 0)) + p('"a": 1') + p("}")
    _, _, pages = convert(tmp_path, body)
    assert "<pre>" not in pages["index.md"]
    assert '<span class="btis-label">a.</span>{</p>' in pages["index.md"]


# --- the check ---------------------------------------------------------------------------------


def test_the_checks_reading_skips_fallbacks_field_instructions_and_deletions(tmp_path):
    body = document(
        p(runs=textbox("Boxed words")),
        p("Table ", runs=field("SEQ Table", "3")),
        p("Kept", runs="<w:del><w:r><w:delText>Gone</w:delText></w:r></w:del>"),
    )
    words, notes, pictures = docx_pages.docx_words(make_docx(tmp_path, body), None)
    assert words == ["Cover", "title", "Revision", "History", "Boxed", "words", "Table", "3", "Kept"]
    assert notes == [] and not pictures


def test_the_checks_page_reading_leaves_out_labels_and_permalinks(tmp_path):
    page = tmp_path / "index.html"
    page.write_text(
        '<html><body><h1>Title</h1><div class="btis">'
        '<h2 id="x"><span class="btis-label">1.1</span> Purpose<a class="headerlink" href="#x">¶</a></h2>'
        '<p class="btis-p">One<span class="btis-tb"><span class="btis-p">two</span></span></p>'
        '<div class="btis-footnotes"><p><a class="btis-label">1</a> Note.</p></div>'
        "</div><p>Source</p></body></html>",
        encoding="utf-8",
    )
    words = docx_pages._PageWords(page)
    words.feed(page.read_text(encoding="utf-8"))
    assert "".join(words.body).split() == ["Purpose", "One", "two"]
    assert "".join(words.notes).split() == ["Note."]


def test_the_checks_report_names_what_differs():
    found = docx_pages._differences(["a", "b", "c", "d"], ["a", "c", "d", "e"])
    text = "\n".join(found)
    assert "b" in text and "e" in text


def test_empty_paragraphs_become_one_lines_space_and_spacing_is_kept(tmp_path):
    spaced = '<w:p><w:pPr><w:spacing w:before="120" w:after="240"/></w:pPr><w:r><w:t>Spaced</w:t></w:r></w:p>'
    _, _, pages = convert(tmp_path, document(p("One"), p(), p(), p("Two"), spaced))
    page = pages["index.md"]
    assert '<p class="btis-p">One</p>' in page
    assert '<p class="btis-gap btis-p">Two</p>' in page
    assert "--btis-before:0.50em;--btis-after:1.00em" in page


def test_a_text_box_with_an_outline_is_framed(tmp_path):
    framed = textbox("Boxed").replace(
        "<wps:wsp>", '<wps:wsp><wps:spPr><a:ln w="9525"><a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:ln></wps:spPr>'
    )
    _, _, pages = convert(tmp_path, document(p(runs=framed), p(runs=textbox("Plain"))))
    assert '<span class="btis-tb btis-tb--line">' in pages["index.md"]
    assert pages["index.md"].count('<span class="btis-tb">') == 1


def test_crop_svg_cuts_libreoffices_page_to_the_picture():
    svg = (
        b'<?xml version="1.0"?><svg version="1.2" width="210mm" height="297mm" viewBox="0 0 21000 29700">'
        b'<g class="Page"><g class="Graphic"><rect class="BoundingBox" stroke="none" fill="none" '
        b'x="2418" y="8117" width="16163" height="13465"/></g></g></svg>'
    )
    cropped = docx_pages.crop_svg(svg)
    assert b'width="161.63mm" height="134.65mm" viewBox="2418 8117 16163 13465"' in cropped
    assert docx_pages.crop_svg(b"<svg></svg>") == b"<svg></svg>"
