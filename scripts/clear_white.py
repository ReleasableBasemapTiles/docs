#!/usr/bin/env python3
"""Make the white round the pictures on a volume's cover transparent.

    python scripts/clear_white.py

A cover has two JPEG pictures, the agency's banner and its seal, and a JPEG has
no transparency: the notch under the banner and the corners round the seal are
white, which shows as a white box on the site's dark scheme. For each picture
on the cover of each document in sources.toml, this writes a PNG rendering,
documents/btis/rendered/<sha256 of the picture>.png, in which the white that
reaches the picture's edge is transparent. `scripts/docx_pages.py` shows a
picture's rendering in its place, and its check counts the rendering as the
picture. White inside a picture, such as the seal's lettering, is not touched.

Run it when a volume's cover pictures change, and commit what it writes. A
picture that has a rendering, one with transparency of its own, and one with no
white at its edge are left alone.

Reading a picture needs Pillow, which the build does not use and
requirements.txt does not list: `pip install pillow`.
"""

from __future__ import annotations

import io
import sys
import tomllib
from pathlib import Path

import docx_pages

ROOT = Path(__file__).resolve().parents[1]

# A pixel is white when its red, green and blue are each at least this. A JPEG's
# white is not even: beside a dark edge it falls to about 235.
WHITE = 224


def clear_white(width: int, height: int, rgb: bytes) -> bytes | None:
    """A picture as RGBA, with the white that reaches its edge transparent.

    `rgb` is the picture row by row, three bytes to a pixel. White joined to
    the picture's edge through white becomes fully transparent. A pixel beside
    it is where the picture's own edge is blended into the white: it gets the
    opacity and colour that give the same pixel back over white, so it leaves
    no light fringe over a dark page. Every other pixel is kept as it is.
    None if no white reaches the picture's edge.
    """
    count = width * height
    light = bytes(min(rgb[i], rgb[i + 1], rgb[i + 2]) for i in range(0, 3 * count, 3))
    clear = bytearray(count)
    on_edge = (i for i in range(count) if i < width or i >= count - width or i % width in (0, width - 1))
    stack = [i for i in on_edge if light[i] >= WHITE]
    if not stack:
        return None
    for i in stack:
        clear[i] = 1
    while stack:
        i = stack.pop()
        x = i % width
        for j in (i - width, i + width, i - 1 if x else -1, i + 1 if x < width - 1 else -1):
            if 0 <= j < count and not clear[j] and light[j] >= WHITE:
                clear[j] = 1
                stack.append(j)

    beside = bytearray(count)
    for i in range(count):
        if clear[i]:
            x, y = i % width, i // width
            for yy in range(max(0, y - 1), min(height, y + 2)):
                for xx in range(max(0, x - 1), min(width, x + 2)):
                    beside[yy * width + xx] = 1

    rgba = bytearray(4 * count)
    for i in range(count):
        colour, alpha = rgb[3 * i : 3 * i + 3], 255
        if clear[i]:
            colour, alpha = b"\xff\xff\xff", 0
        elif beside[i] and light[i]:
            # Over white a pixel shows colour * alpha + white * (1 - alpha).
            alpha = 255 - light[i]
            colour = bytes(min(255, max(0, round((c - light[i]) * 255 / alpha))) for c in colour)
        rgba[4 * i : 4 * i + 4] = colour + bytes((alpha,))
    return bytes(rgba)


def cover_pictures(path: Path) -> list[tuple[str, bytes]]:
    """The pictures on a document's cover, as (its part in the package, its bytes).

    The cover is the document's first section. A document of one section has none.
    """
    pkg = docx_pages.Package(path)
    rels = pkg.rels("word/document.xml")
    root = pkg.xml("word/document.xml")
    body = root.find(docx_pages._w("body")) if root is not None else None
    found: list[tuple[str, bytes]] = []
    for el in docx_pages._flatten(body) if body is not None else []:
        for blip in el.iter(docx_pages.A_BLIP):
            target, external = rels.get(blip.get(docx_pages.R_EMBED, ""), ("", True))
            data = None if external else pkg.read(target)
            if data is not None and (target, data) not in found:
                found.append((target, data))
        if el.find(f"{docx_pages._w('pPr')}/{docx_pages._w('sectPr')}") is not None:
            return found
    return []


def main() -> None:
    try:
        from PIL import Image
    except ImportError:
        sys.exit("error: reading a picture needs Pillow. Run: pip install pillow")
    config = tomllib.loads((ROOT / "sources.toml").read_text(encoding="utf-8"))
    wrote = 0
    for doc in config.get("documents", {}).values():
        folder = ROOT / doc["folder"]
        for volume in doc["files"]:
            for part, data in cover_pictures(folder / volume["file"]):
                ext = part.rpartition(".")[2].lower()
                path = docx_pages.rendering(data, ext, folder / "rendered")
                if ext in docx_pages.VECTOR or path is None or path.is_file():
                    continue
                picture = Image.open(io.BytesIO(data))
                if "A" in picture.getbands() or "transparency" in picture.info:
                    continue
                picture = picture.convert("RGB")
                rgba = clear_white(*picture.size, picture.tobytes())
                if rgba is None:
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                Image.frombytes("RGBA", picture.size, rgba).save(path, optimize=True)
                wrote += 1
                print(f"{volume['file']}: {part} rendered as {path.relative_to(ROOT).as_posix()}: commit it")
    if not wrote:
        print("every cover picture with white at its edge has its rendering")


if __name__ == "__main__":
    main()
