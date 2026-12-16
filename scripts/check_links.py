#!/usr/bin/env python3
"""Check that every link inside the built site leads somewhere.

    python scripts/check_links.py [site]

Reads each HTML file under site/ and checks the pages, images, stylesheets and
scripts it refers to on this site, and each `#anchor`, against what was built.
Links to other sites are not followed. Exits with status 1 if any are broken.

Zensical checks Markdown links as it builds. This checks the result, which
also covers links written as HTML and pages copied in from other repositories.
"""

from __future__ import annotations

import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
# Attributes that hold one URL, by tag.
URL_ATTRIBUTES = {
    "a": ("href",),
    "area": ("href",),
    "img": ("src",),
    "source": ("src",),
    "video": ("src", "poster"),
    "audio": ("src",),
    "iframe": ("src",),
    "script": ("src",),
    "link": ("href",),
}
# <link rel> values that name a network hint or another site, not a file here.
SKIP_RELS = {"preconnect", "dns-prefetch", "canonical", "alternate", "prefetch", "prerender"}


class Page(HTMLParser):
    """The anchors a page defines and the URLs it refers to."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.urls: list[str] = []
        self.base: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value for name, value in attrs if value is not None}
        if "id" in values:
            self.ids.add(values["id"])
        if tag == "a" and "name" in values:
            self.ids.add(values["name"])
        if tag == "base" and "href" in values:
            self.base = values["href"]
        if tag == "link" and SKIP_RELS & set(values.get("rel", "").lower().split()):
            return
        for attribute in URL_ATTRIBUTES.get(tag, ()):
            if values.get(attribute):
                self.urls.append(values[attribute])


def site_base_path() -> str:
    """The path the site is served under, from site_url: "/docs/"."""
    config = tomllib.loads((ROOT / "zensical.toml").read_text(encoding="utf-8"))
    path = urlsplit(config["project"].get("site_url", "/")).path
    return path if path.endswith("/") else path + "/"


def check(site: Path, base_path: str) -> list[str]:
    pages: dict[Path, Page] = {}
    for file in sorted(site.rglob("*.html")):
        page = Page()
        page.feed(file.read_text(encoding="utf-8"))
        pages[file] = page

    broken: list[str] = []
    for file, page in pages.items():
        shown = file.relative_to(site).as_posix()
        for url in page.urls:
            parts = urlsplit(url)
            if parts.scheme or parts.netloc:
                continue  # another site, mailto:, data:, javascript:
            path = unquote(parts.path)
            if path.startswith("/"):
                if not path.startswith(base_path) and path + "/" != base_path:
                    broken.append(f"{shown}: {url} (outside the site's path {base_path})")
                    continue
                target = site / path[len(base_path) :]
            elif path:
                target = file.parent / path
            else:
                target = file
            target = Path(*target.parts)  # no trailing slash
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                broken.append(f"{shown}: {url} (no such file)")
                continue
            fragment = unquote(parts.fragment)
            if fragment and target.suffix == ".html":
                resolved = target.resolve()
                known = next((p for f, p in pages.items() if f.resolve() == resolved), None)
                if known is not None and fragment not in known.ids:
                    broken.append(f"{shown}: {url} (no anchor #{fragment})")
    return broken


def main() -> None:
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"
    if not (site / "index.html").is_file():
        sys.exit(f"error: {site} has no index.html. Run: zensical build")
    broken = check(site, site_base_path())
    count = sum(1 for _ in site.rglob("*.html"))
    if broken:
        print("\n".join(broken))
        sys.exit(f"error: {len(broken)} broken links in {count} pages")
    print(f"checked {count} pages: no broken links")


if __name__ == "__main__":
    main()
