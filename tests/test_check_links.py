"""Tests for scripts/check_links.py."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_links  # noqa: E402


def site(tmp_path: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_good_links_pass(tmp_path):
    root = site(
        tmp_path,
        {
            "index.html": (
                '<a href="guide/">guide</a> <a href="guide/#install">install</a>'
                ' <a href="/docs/guide/index.html#install">absolute</a>'
                ' <a href="#top">top</a><h1 id="top">Home</h1>'
                ' <img src="assets/map.webp"> <a href="https://example.com/nope">other site</a>'
                ' <a href="mailto:someone@example.com">mail</a>'
                ' <link rel="canonical" href="https://example.com/docs/">'
                ' <a href="guide/a%20b/">encoded</a>'
            ),
            "guide/index.html": '<h2 id="install">Install</h2><a href="../">home</a><a name="old"></a>',
            "guide/a b/index.html": '<a href="../#old">old</a>',
            "assets/map.webp": "",
        },
    )
    assert check_links.check(root, "/docs/") == []


def test_broken_links_are_reported(tmp_path):
    root = site(
        tmp_path,
        {
            "index.html": (
                '<a href="missing/">gone</a> <a href="guide/#nope">no anchor</a>'
                ' <img src="assets/missing.webp"> <a href="/elsewhere/">outside</a>'
                ' <a href="#nowhere">here</a>'
            ),
            "guide/index.html": '<h2 id="install">Install</h2>',
        },
    )
    broken = check_links.check(root, "/docs/")
    assert broken == [
        "index.html: missing/ (no such file)",
        "index.html: guide/#nope (no anchor #nope)",
        "index.html: assets/missing.webp (no such file)",
        "index.html: /elsewhere/ (outside the site's path /docs/)",
        "index.html: #nowhere (no anchor #nowhere)",
    ]
