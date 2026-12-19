"""Tests for scripts/docx_pages.py, on small Word documents made in each test."""

from __future__ import annotations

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


def make_docx(tmp_path: Path, body: str, *, rels: str = "", footnotes: str | None = None) -> Path:
    path = tmp_path / "doc.docx"
    with zipfile.ZipFile(path, "w") as z:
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
