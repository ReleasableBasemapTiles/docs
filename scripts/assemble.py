#!/usr/bin/env python3
"""Assemble this site's pages from the repositories that own them.

    python scripts/assemble.py fetch    download every source into .sources/
    python scripts/assemble.py render   draw the feature guide's map images and pages
    python scripts/assemble.py build    copy the pages under docs/ and write the nav

The documentation lives in three repositories (see sources.toml). Nothing they
publish is edited or stored here: `build` copies their pages under
docs/<mount>/ (ignored by git), and rewrites the navigation in zensical.toml
from each repository's own mkdocs.yml. Then `zensical build` makes the site.

The [documents] in sources.toml are Word files kept in this repository. `build`
turns them into pages under docs/<mount>/ too, with scripts/docx_pages.py.
"""

from __future__ import annotations

import argparse
import datetime
import html
import http.client
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path

import yaml

import docx_pages

ROOT = Path(__file__).resolve().parents[1]
SOURCES_DIR = ROOT / ".sources"
DOCS_DIR = ROOT / "docs"
BUILD_DIR = ROOT / ".build"
CONFIG = ROOT / "zensical.toml"
NAV_START = "# >>> nav: written by scripts/assemble.py from sources.toml. Do not edit by hand."
NAV_END = "# <<< nav"


class AssembleError(Exception):
    """A problem the person running the build can fix, reported without a traceback."""


# --- reading a source's mkdocs.yml -------------------------------------------


class _NavLoader(yaml.SafeLoader):
    """Reads an mkdocs.yml whose extensions use `!!python/name:` tags.

    Only the nav is wanted, so a tagged value is read as nothing instead of
    being imported, which the safe loader refuses to do.
    """


_NavLoader.add_multi_constructor("tag:yaml.org,2002:python/", lambda loader, suffix, node: None)


def load_nav(mkdocs_yml: str) -> list:
    nav = (yaml.load(mkdocs_yml, Loader=_NavLoader) or {}).get("nav")  # noqa: S506 (safe subclass)
    if not nav:
        raise AssembleError("mkdocs.yml has no nav")
    return nav


# --- building the site navigation --------------------------------------------
#
# A nav is a list of entries, as in mkdocs.yml. An entry is a page path, a
# {title: page path} or a {title: [entries]} section.


def _is_url(target: str) -> bool:
    return re.match(r"^[a-z][a-z0-9+.-]*:", target) is not None


def _title(entry) -> str | None:
    return next(iter(entry)) if isinstance(entry, dict) else None


def _find(entries: list, title: str):
    return next((e for e in entries if _title(e) == title), None)


def _pages(entries: list, trail: tuple[str, ...] = ()) -> dict[str, str]:
    """Every page in a nav, as {path: "Section > Title"}."""
    found: dict[str, str] = {}
    for entry in entries:
        if isinstance(entry, str):
            found[entry] = " > ".join((*trail, entry))
            continue
        title, value = next(iter(entry.items()))
        if isinstance(value, list):
            found.update(_pages(value, (*trail, title)))
        elif not _is_url(value):
            found[value] = " > ".join((*trail, title))
    return found


def _mounted(entry, mount: str):
    """An entry with its page paths moved under docs/<mount>/."""
    if isinstance(entry, str):
        return entry if _is_url(entry) else f"{mount}/{entry}"
    title, value = next(iter(entry.items()))
    if isinstance(value, list):
        return {title: [_mounted(child, mount) for child in value]}
    return {title: value if _is_url(value) else f"{mount}/{value}"}


def _select(selector: str, navs: dict[str, list]) -> tuple[str, object]:
    source, separator, path = selector.partition(":")
    if not separator or source not in navs:
        raise AssembleError(
            f'sources.toml: "{selector}" names a source that is not in [sources]: '
            f"expected one of {', '.join(sorted(navs))}"
        )
    entries, entry = navs[source], None
    for title in (part.strip() for part in path.split(">")):
        entry = _find(entries, title) if isinstance(entries, list) else None
        if entry is None:
            raise AssembleError(
                f'sources.toml: "{selector}" matches nothing in the navigation of {source}. '
                "Its mkdocs.yml may have renamed or removed the entry."
            )
        entries = entry[title]
    return source, entry


def _entries(group: dict, navs: dict[str, list], mounts: dict[str, str]) -> list:
    """The entries of a tab, or of a group in one: its index page, then its items.

    An item selects an entry of a source's navigation, or is itself a group: a
    section of this site's own, with a `title`, `items` and an optional `index`.
    """
    children: list = []
    if "index" in group:
        source, entry = _select(group["index"], navs)
        page = entry[_title(entry)]
        if isinstance(page, list):
            raise AssembleError(f'sources.toml: index "{group["index"]}" is a section, not a page')
        children.append(f"{mounts[source]}/{page}")
    for item in group.get("items", []):
        item = {"select": item} if isinstance(item, str) else item
        if "select" not in item:
            if "title" not in item or "items" not in item:
                raise AssembleError(
                    f'sources.toml: an item of "{group["title"]}" needs `select`, '
                    "or `title` and `items` to make a group"
                )
            children.append({item["title"]: _entries(item, navs, mounts)})
            continue
        source, entry = _select(item["select"], navs)
        title, value = next(iter(entry.items()))
        if isinstance(value, list) and item.get("except"):
            missing = [t for t in item["except"] if _find(value, t) is None]
            if missing:
                raise AssembleError(
                    f'sources.toml: "{item["select"]}" has no entry named {", ".join(missing)} to leave out'
                )
            value = [child for child in value if _title(child) not in item["except"]]
        children.append(_mounted({item.get("as", title): value}, mounts[source]))
    return children


def build_nav(tabs: list[dict], navs: dict[str, list], mounts: dict[str, str]) -> list:
    """The site navigation: each tab filled from the sources' own navigation."""
    nav: list = []
    for tab in tabs:
        if "page" in tab:
            nav.append({tab["title"]: tab["page"]})
            continue
        nav.append({tab["title"]: _entries(tab, navs, mounts)})

    placed = _pages(nav)
    unplaced = [
        f"  {source}: {where}"
        for source, entries in navs.items()
        for page, where in _pages(entries).items()
        if f"{mounts[source]}/{page}" not in placed
    ]
    if unplaced:
        raise AssembleError(
            "These pages are in a source's navigation but in no tab of this site.\n"
            "Add them to a [[tabs]] entry in sources.toml:\n" + "\n".join(unplaced)
        )
    return nav


# --- writing the navigation as TOML ------------------------------------------


def _toml_string(text: str) -> str:
    # A JSON string is a valid TOML basic string.
    return json.dumps(text, ensure_ascii=False)


def _toml_entry(entry, depth: int) -> list[str]:
    pad = "  " * depth
    if isinstance(entry, str):
        return [f"{pad}{_toml_string(entry)},"]
    title, value = next(iter(entry.items()))
    if isinstance(value, str):
        return [f"{pad}{{ {_toml_string(title)} = {_toml_string(value)} }},"]
    lines = [f"{pad}{{ {_toml_string(title)} = ["]
    for child in value:
        lines += _toml_entry(child, depth + 1)
    return [*lines, f"{pad}] }},"]


def nav_toml(nav: list) -> str:
    lines = ["nav = ["]
    for entry in nav:
        lines += _toml_entry(entry, 1)
    return "\n".join([*lines, "]"]) + "\n"


def replace_between(text: str, start: str, end: str, new: str) -> str:
    """Replace the lines between two marker lines, keeping the markers."""
    for marker in (start, end):
        if marker not in text:
            raise AssembleError(f"zensical.toml has lost its marker line: {marker}")
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{start}\n{new}{end}{tail}"


# --- Markdown that is not code ------------------------------------------------

# A fenced code block, which may be indented inside a list item.
_FENCE = re.compile(r"^([ \t]*)(`{3,}|~{3,})[^\n]*\n.*?^\1\2[ \t]*$", re.MULTILINE | re.DOTALL)


def _outside_code(text: str, change) -> str:
    """Apply `change` to the parts of a Markdown page that are not fenced code."""
    out, at = [], 0
    for fence in _FENCE.finditer(text):
        out += [change(text[at : fence.start()]), fence.group(0)]
        at = fence.end()
    return "".join([*out, change(text[at:])])


# --- heading anchors as GitHub writes them -----------------------------------
#
# rbt-local's pages link to headings by the anchors GitHub gives them, which
# keep a doubled hyphen where punctuation stood between two words. This site's
# own anchors collapse it. Writing each heading's GitHub anchor on it as an
# explicit id keeps those links working.

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", re.MULTILINE)
_HAS_ID = re.compile(r"\{[^}]*#[^}]*\}\s*$")


def heading_text(markdown: str) -> str:
    """A heading as a reader sees it: no link targets, code ticks or emphasis."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"(\*\*|__|\*|~~)(.+?)\1", r"\2", text)
    return html.unescape(text)


def github_slug(text: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", text.strip().lower(), flags=re.ASCII)
    return re.sub(r"\s", "-", slug)


def add_heading_ids(text: str) -> str:
    seen: dict[str, int] = {}

    def with_id(match: re.Match[str]) -> str:
        hashes, title = match.group(1), match.group(2)
        if _HAS_ID.search(title):
            return match.group(0)
        slug = github_slug(heading_text(title))
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        return f"{hashes} {title} {{ #{slug if not count else f'{slug}_{count}'} }}"

    return _outside_code(text, lambda part: _HEADING.sub(with_id, part))


# --- links to the sources' own sites -----------------------------------------

_LINK = re.compile(r"(\]\()([^)\s]+)(\))")


def rewrite_site_links(text: str, page: str, links: dict[str, str], pages: set[str]) -> str:
    """Point links at a source's own published site to the same page here.

    `page` is the path under docs/ of the page being rewritten and `pages` every
    page that exists. A link whose page is not on this site is left as it is.
    """

    def local(url: str) -> str:
        for prefix, mount in links.items():
            if not url.lower().startswith(prefix.lower()):
                continue
            path, _, fragment = url[len(prefix) :].partition("#")
            path = path.split("?")[0].strip("/")
            for candidate in (f"{mount}/{path}.md" if path else "", posixpath.join(mount, path, "index.md")):
                if candidate in pages:
                    relative = posixpath.relpath(candidate, posixpath.dirname(page) or ".")
                    return relative + (f"#{fragment}" if fragment else "")
        return url

    return _outside_code(
        text, lambda part: _LINK.sub(lambda m: f"{m.group(1)}{local(m.group(2))}{m.group(3)}", part)
    )


# --- the navigation on every page ---------------------------------------------
#
# A source can hide the navigation on a page of its own site, as the feature
# guide does on its home page. Here every page in a tab keeps the navigation on
# the left, so the tabs all look alike.

_FRONT_MATTER = re.compile(r"\A---[ \t]*\n(.*?)^---[ \t]*$\n?", re.MULTILINE | re.DOTALL)


def show_navigation(text: str) -> str:
    """A page with "navigation" taken out of its front matter's `hide` list."""
    match = _FRONT_MATTER.match(text)
    if not match:
        return text
    try:
        meta = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return text  # the site build reports it
    hide = meta.get("hide") if isinstance(meta, dict) else None
    if not isinstance(hide, list) or "navigation" not in hide:
        return text
    rest = [name for name in hide if name != "navigation"]
    if rest:
        meta["hide"] = rest
    else:
        del meta["hide"]
    body = text[match.end() :]
    if not meta:
        return body
    return f"---\n{yaml.safe_dump(meta, sort_keys=False, allow_unicode=True)}---\n{body}"


# --- the "Source" line under each page ---------------------------------------


def source_line(repo: str, ref: str, path: str, *, folder: bool = False) -> str:
    kind = "tree" if folder else "blob"
    url = f"https://github.com/{repo}/{kind}/{ref}/{path}"
    return (
        f'<p class="rbt-source">Source: <a href="{html.escape(url)}">'
        f"{html.escape(path)}</a> in {html.escape(repo)}</p>"
    )


# --- fetching ----------------------------------------------------------------

# What a source's own build leaves in its checkout, kept when it is fetched
# again: drawing the feature guide's images from nothing takes a quarter of an hour.
KEEP = {"feature-guide": ["feature-guide/docs/maps", "feature-guide/build", "feature-guide/node_modules"]}
# Written into each checkout by fetch: the repository, ref and commit it holds.
STAMP = ".source.json"


def checkout_dir(source: dict) -> Path:
    return SOURCES_DIR / source["repo"].split("/")[1]


# Seconds waited before each further try of a download: five tries over about
# two minutes, which a short outage of GitHub's archive host fits inside.
RETRY_WAITS = (5, 15, 30, 60)


def _download(
    url: str,
    waits: Sequence[float] = RETRY_WAITS,
    sleep: Callable[[float], None] = time.sleep,
) -> bytes:
    """The body at a URL. A failed try is made again after each of `waits` seconds.

    401, 403 and 404 are not tried again: waiting does not change them.
    """
    tries = len(waits) + 1
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310 (https, fixed host)
                return response.read()
        except (OSError, http.client.HTTPException) as error:
            if attempt == tries or getattr(error, "code", None) in (401, 403, 404):
                raise AssembleError(f"could not download {url}: {error!r}") from error
            wait = waits[attempt - 1]
            # Flushed, so that a log shows the wait while it is happening.
            print(
                f"download failed (try {attempt} of {tries}), trying again in {wait:g}s: {url}: {error!r}",
                flush=True,
            )
            sleep(wait)
    raise AssertionError("unreachable")


def fetch(sources: dict[str, dict]) -> None:
    """Download each source at its ref into .sources/, as GitHub's archive of it."""
    SOURCES_DIR.mkdir(exist_ok=True)
    for name, source in sources.items():
        dest = checkout_dir(source)
        url = f"https://github.com/{source['repo']}/archive/{source['ref']}.tar.gz"
        archive = io.BytesIO(_download(url))
        new = SOURCES_DIR / f".{dest.name}.new"
        shutil.rmtree(new, ignore_errors=True)
        with tarfile.open(fileobj=archive, mode="r:gz") as tar:
            tar.extractall(new, filter="data")
            # git writes the commit an archive was made from in its header.
            sha = tar.pax_headers.get("comment", "")
        (top,) = new.iterdir()
        for kept in KEEP.get(source["kind"], []):
            if (dest / kept).exists():
                (top / kept).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(dest / kept, top / kept)
        shutil.rmtree(dest, ignore_errors=True)
        top.rename(dest)
        new.rmdir()
        stamp = {"repo": source["repo"], "ref": source["ref"], "sha": sha}
        (dest / STAMP).write_text(json.dumps(stamp) + "\n", encoding="utf-8")
        print(f"{name}: {source['repo']}@{source['ref']} {sha[:7]}")


# --- the feature guide's own build -------------------------------------------


def render(sources: dict[str, dict]) -> None:
    """Draw the feature guide's map images, then write its pages and nav."""
    for source in sources.values():
        if source["kind"] != "feature-guide":
            continue
        guide = checkout_dir(source) / "feature-guide"
        if not (guide / "node_modules").exists():
            subprocess.run(["npm", "ci"], cwd=guide, check=True)  # noqa: S603, S607
        subprocess.run(["npm", "run", "render"], cwd=guide, check=True)  # noqa: S603, S607
        subprocess.run([sys.executable, "-I", "tools/pages.py"], cwd=guide, check=True)  # noqa: S603


# --- copying each source's pages ---------------------------------------------
#
# Each returns the folder holding the pages as that source publishes them, the
# text of its mkdocs.yml, and a function giving the path in the repository of
# the file a page was made from (and whether that path is a folder).


def _abt(checkout: Path):
    def origin(page: str) -> tuple[str, bool]:
        return f"docs/{page}", False

    return checkout / "docs", (checkout / "mkdocs.yml").read_text(encoding="utf-8"), origin


def _rbt_local(checkout: Path):
    # The repository's own script: README.md becomes index.md, CHANGELOG.md
    # becomes release-notes.md, and links to files that are not pages are
    # pointed at GitHub.
    subprocess.run([sys.executable, "-I", "scripts/prepare_pages.py"], cwd=checkout, check=True)  # noqa: S603
    roots = {"index.md": "README.md", "release-notes.md": "CHANGELOG.md"}

    def origin(page: str) -> tuple[str, bool]:
        return roots.get(page, f"docs/{page}"), False

    return checkout / "site-docs", (checkout / "mkdocs.yml").read_text(encoding="utf-8"), origin


def _feature_guide(checkout: Path):
    guide = checkout / "feature-guide"
    if not (guide / "docs" / "features" / "index.md").exists():
        raise AssembleError(
            "The feature guide's pages have not been made yet. Run:\n"
            "  python scripts/assemble.py render"
        )

    def origin(page: str) -> tuple[str, bool]:
        name = posixpath.basename(page)
        if page.startswith("features/") and name != "index.md":
            return f"feature-guide/features/{name}", False
        if page == "index.md":
            return "feature-guide/docs/index.md", False
        return "feature-guide/features", True  # the index and "Changes by version"

    return guide / "docs", (guide / "mkdocs.yml").read_text(encoding="utf-8"), origin


KINDS = {"abt": _abt, "rbt-local": _rbt_local, "feature-guide": _feature_guide}
# Folders in a source's docs that are not pages.
SKIP_DIRS = {"_hooks", "__pycache__"}


# --- documents kept in this repository ---------------------------------------


def build_documents(name: str, doc: dict) -> list:
    """Turn one [documents] table's Word files into pages under docs/<mount>/.

    Returns their navigation, as a source's mkdocs.yml would give it: one
    section titled `title`, opening on the folder's index.md, with a section
    for each file holding its front matter and then its chapters.
    """
    folder = ROOT / doc["folder"]
    dest = DOCS_DIR / doc["mount"]
    overview = folder / "index.md"
    if not overview.is_file():
        raise AssembleError(f"{overview.relative_to(ROOT)} is missing: it is the first page of [documents.{name}]")
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    shutil.copyfile(overview, dest / "index.md")
    origins = {"index.md": f"{doc['folder']}/index.md"}
    navs: list[list] = []
    for volume in doc["files"]:
        path = folder / volume["file"]
        if not path.is_file():
            raise AssembleError(
                f"{path.relative_to(ROOT)} is missing. Add it, or change its entry in [documents.{name}] in sources.toml"
            )
        try:
            nav, repaired = docx_pages.convert(
                path, dest / volume["slug"], title=volume["title"], rendered=folder / "rendered"
            )
        except docx_pages.ConvertError as error:
            raise AssembleError(str(error)) from error
        if repaired:
            print(f"{volume['file']}: {len(repaired)} link addresses written with a mail filter's prefix were repaired")
        for page in _pages(nav):
            origins[f"{volume['slug']}/{page}"] = f"{doc['folder']}/{volume['file']}"
        navs.append(nav)
    for page, origin in origins.items():
        path = dest / page
        text = path.read_text(encoding="utf-8")
        line = source_line(doc["repo"], doc["ref"], origin)
        path.write_text(f"{text.rstrip()}\n\n{line}\n", encoding="utf-8")
    return documents_nav(doc, navs)


def documents_nav(doc: dict, navs: list[list]) -> list:
    """The navigation of a [documents] table, given each file's own navigation."""
    entries: list = ["index.md"]
    for volume, nav in zip(doc["files"], navs, strict=True):
        entries.append({volume["title"]: [_mounted(entry, volume["slug"]) for entry in nav]})
    return [{doc["title"]: entries}]


def build(config: dict) -> None:
    sources: dict[str, dict] = config["sources"]
    navs: dict[str, list] = {}
    mounts = {name: source["mount"] for name, source in sources.items()}
    origins = {}
    shas = {}

    for name, source in sources.items():
        checkout = checkout_dir(source)
        if not (checkout / STAMP).exists():
            raise AssembleError(f"{checkout.relative_to(ROOT)} is missing. Run: python scripts/assemble.py fetch")
        folder, mkdocs_yml, origins[name] = KINDS[source["kind"]](checkout)
        navs[name] = load_nav(mkdocs_yml)
        shas[name] = json.loads((checkout / STAMP).read_text(encoding="utf-8"))["sha"] or source["ref"]
        dest = DOCS_DIR / source["mount"]
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(folder, dest, ignore=shutil.ignore_patterns(*SKIP_DIRS))

    documents: dict[str, dict] = config.get("documents", {})
    for name, doc in documents.items():
        if name in sources:
            raise AssembleError(f"sources.toml: [documents.{name}] has the name of a source. Give it another")
        navs[name] = build_documents(name, doc)
        mounts[name] = doc["mount"]

    pages = {p.relative_to(DOCS_DIR).as_posix() for p in DOCS_DIR.rglob("*.md")}
    for name, source in sources.items():
        mount = source["mount"]
        for path in sorted((DOCS_DIR / mount).rglob("*.md")):
            page = path.relative_to(DOCS_DIR).as_posix()
            text = path.read_text(encoding="utf-8")
            if source["kind"] == "rbt-local":
                text = add_heading_ids(text)
            text = show_navigation(text)
            text = rewrite_site_links(text, page, config.get("links", {}), pages)
            origin, folder = origins[name](page.removeprefix(f"{mount}/"))
            text = f"{text.rstrip()}\n\n{source_line(source['repo'], source['ref'], origin, folder=folder)}\n"
            path.write_text(text, encoding="utf-8")

    nav = build_nav(config["tabs"], navs, mounts)
    missing = sorted(page for page in _pages(nav) if not (DOCS_DIR / page).exists())
    if missing:
        raise AssembleError("The navigation names pages that do not exist:\n  " + "\n  ".join(missing))
    CONFIG.write_text(
        replace_between(CONFIG.read_text(encoding="utf-8"), NAV_START, NAV_END, nav_toml(nav)),
        encoding="utf-8",
    )

    BUILD_DIR.mkdir(exist_ok=True)
    built = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")
    parts = [
        f'<a href="https://github.com/{source["repo"]}/tree/{shas[name]}">'
        f'{html.escape(source["repo"].split("/")[1])}@{shas[name][:7]}</a>'
        for name, source in sources.items()
    ]
    (BUILD_DIR / "build-info.md").write_text(
        f'<p class="rbt-built">Built {built} from {", ".join(parts)}.</p>\n', encoding="utf-8"
    )
    print(f"wrote {len(pages)} pages under docs/ and the navigation in zensical.toml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["fetch", "render", "build"])
    step = parser.parse_args().step
    config = tomllib.loads((ROOT / "sources.toml").read_text(encoding="utf-8"))
    os.chdir(ROOT)
    try:
        if step == "fetch":
            fetch(config["sources"])
        elif step == "render":
            render(config["sources"])
        else:
            build(config)
    except AssembleError as error:
        sys.exit(f"error: {error}")
    except subprocess.CalledProcessError as error:
        sys.exit(f"error: {' '.join(map(str, error.cmd))} failed with status {error.returncode}")


if __name__ == "__main__":
    main()
