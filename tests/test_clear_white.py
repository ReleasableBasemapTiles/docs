"""Tests for scripts/clear_white.py, on pictures written out a pixel at a time."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import clear_white  # noqa: E402
from test_docx_pages import IMAGE, SECTION_BREAK, make_docx, p, picture  # noqa: E402

W, K, G = (255, 255, 255), (0, 0, 0), (128, 128, 128)  # white, black, and the grey halfway


def rgb(*rows: list[tuple[int, int, int]]) -> tuple[int, int, bytes]:
    return len(rows[0]), len(rows), bytes(c for row in rows for pixel in row for c in pixel)


def pixels(width: int, rgba: bytes) -> list[list[tuple[int, ...]]]:
    cells = [tuple(rgba[i : i + 4]) for i in range(0, len(rgba), 4)]
    return [cells[i : i + width] for i in range(0, len(cells), width)]


def over_white(rgba: bytes) -> bytes:
    """A picture as it shows on a white page."""
    out = bytearray()
    for i in range(0, len(rgba), 4):
        alpha = rgba[i + 3]
        out += bytes(round((c * alpha + 255 * (255 - alpha)) / 255) for c in rgba[i : i + 3])
    return bytes(out)


def test_white_that_reaches_the_edge_is_cleared_and_white_inside_is_kept():
    # A black ring on white, with white inside it.
    width, height, data = rgb(
        [W, W, W, W, W],
        [W, K, K, K, W],
        [W, K, W, K, W],
        [W, K, K, K, W],
        [W, W, W, W, W],
    )
    out = pixels(width, clear_white.clear_white(width, height, data))
    clear, black, white = (255, 255, 255, 0), (0, 0, 0, 255), (255, 255, 255, 255)
    assert out[0] == [clear] * 5 and out[4] == [clear] * 5
    assert out[1] == [clear, black, black, black, clear]
    assert out[2] == [clear, black, white, black, clear]


def test_near_white_counts_as_white_as_a_jpeg_leaves_it():
    # A JPEG's white is uneven, and falls to about 235 beside a dark edge.
    off = (236, 240, 252)
    width, height, data = rgb([W, off, K, K])
    assert pixels(width, clear_white.clear_white(width, height, data))[0][:2] == [(255, 255, 255, 0)] * 2


def test_the_edge_blended_into_the_white_shows_as_it_did_on_white_and_carries_no_white():
    blue = (40, 60, 200)
    blend = (148, 158, 228)  # blue, half blended into white
    width, height, data = rgb([W, G, K, K], [W, blend, blue, blue])
    out = clear_white.clear_white(width, height, data)
    rows = pixels(width, out)
    # Half-transparent black, not opaque grey: nothing light is left to show on a dark page.
    assert rows[0][1] == (0, 0, 0, 127)
    assert rows[1][1][3] == 255 - 148 and rows[1][1][0] == 0
    # The pixels beyond the edge are untouched.
    assert rows[0][2:] == [(0, 0, 0, 255)] * 2 and rows[1][2:] == [(*blue, 255)] * 2
    # Over white, every pixel that was not cleared is the pixel the picture had.
    shown = over_white(out)
    assert all(abs(a - b) <= 1 for a, b in zip(shown, data))


def test_a_picture_with_no_white_at_its_edge_is_left_alone():
    width, height, data = rgb([K, K, K], [K, W, K], [K, K, K])
    assert clear_white.clear_white(width, height, data) is None


def test_cover_pictures_are_those_of_the_first_section(tmp_path):
    rels = "".join(
        f'<Relationship Id="rId{n}" Type="{IMAGE}" Target="media/image{n}.jpeg"/>' for n in (1, 2, 3)
    )
    media = {"image1.jpeg": b"banner", "image2.jpeg": b"seal", "image3.jpeg": b"figure"}
    seal = picture(rel="rId2")
    cover = p(runs=picture(rel="rId1")) + p(runs=seal + seal)
    docx = make_docx(tmp_path, cover + SECTION_BREAK + p(runs=picture(rel="rId3")), rels=rels, media=media)
    assert clear_white.cover_pictures(docx) == [("word/media/image1.jpeg", b"banner"), ("word/media/image2.jpeg", b"seal")]
    # A document of one section has no cover.
    assert clear_white.cover_pictures(make_docx(tmp_path, p(runs=seal), rels=rels, media=media)) == []
