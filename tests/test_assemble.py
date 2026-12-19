"""Tests for the pure parts of scripts/assemble.py, and for its download retries."""

from __future__ import annotations

import email.message
import io
import re
import sys
import tomllib
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import assemble  # noqa: E402


# --- reading a source's mkdocs.yml -------------------------------------------

MKDOCS_WITH_PYTHON_TAGS = """
site_name: Example
markdown_extensions:
  - pymdownx.superfences:
      custom_fences:
        - name: mermaid
          class: mermaid
          format: !!python/name:pymdownx.superfences.fence_code_format
nav:
  - Home: index.md
  - Guide:
      - guide/index.md
      - Install: guide/install.md
"""


def test_load_nav_ignores_python_tags():
    nav = assemble.load_nav(MKDOCS_WITH_PYTHON_TAGS)
    assert nav == [
        {"Home": "index.md"},
        {"Guide": ["guide/index.md", {"Install": "guide/install.md"}]},
    ]


def test_load_nav_without_nav_is_an_error():
    with pytest.raises(assemble.AssembleError, match="no nav"):
        assemble.load_nav("site_name: Example\n")


# --- building the site navigation --------------------------------------------

ABT_NAV = [
    {"Home": "index.md"},
    {"Overview": [{"Pipeline": "overview/pipeline.md"}, {"Glossary": "overview/glossary.md"}]},
    {"Reference": [{"CLI": "reference/cli.md"}, {"Troubleshooting": "reference/troubleshooting.md"}]},
]
LOCAL_NAV = [
    {"Home": "index.md"},
    {"Install": [{"macOS": "install-macos.md"}]},
    {"Release notes": "release-notes.md"},
]
NAVS = {"abt": ABT_NAV, "rbt-local": LOCAL_NAV}
MOUNTS = {"abt": "abt", "rbt-local": "rbt-local"}

TABS = [
    {"title": "Home", "page": "index.md"},
    {"title": "Deploy", "index": "rbt-local:Home", "items": ["rbt-local:Install"]},
    {
        "title": "Build",
        "index": "abt:Home",
        "items": ["abt:Overview", "abt:Reference > Troubleshooting"],
    },
    {
        "title": "Reference",
        "items": [
            {"select": "abt:Reference", "as": "Tools", "except": ["Troubleshooting"]},
            {"select": "rbt-local:Release notes", "as": "Local release notes"},
        ],
    },
]


def test_build_nav_places_every_entry_under_its_mount():
    nav = assemble.build_nav(TABS, NAVS, MOUNTS)
    assert nav == [
        {"Home": "index.md"},
        {"Deploy": ["rbt-local/index.md", {"Install": [{"macOS": "rbt-local/install-macos.md"}]}]},
        {
            "Build": [
                "abt/index.md",
                {
                    "Overview": [
                        {"Pipeline": "abt/overview/pipeline.md"},
                        {"Glossary": "abt/overview/glossary.md"},
                    ]
                },
                {"Troubleshooting": "abt/reference/troubleshooting.md"},
            ]
        },
        {
            "Reference": [
                {"Tools": [{"CLI": "abt/reference/cli.md"}]},
                {"Local release notes": "rbt-local/release-notes.md"},
            ]
        },
    ]


def test_build_nav_keeps_a_sections_own_index_page():
    navs = {"guide": [{"Features": ["features/index.md", {"Road": "features/road.md"}]}]}
    tabs = [{"title": "Guide", "items": ["guide:Features"]}]
    nav = assemble.build_nav(tabs, navs, {"guide": "fg"})
    assert nav == [
        {"Guide": [{"Features": ["fg/features/index.md", {"Road": "fg/features/road.md"}]}]}
    ]


def test_build_nav_makes_a_group_from_entries_of_several_sources():
    tabs = [
        {
            "title": "Help",
            "items": [
                {
                    "title": "Start here",
                    "index": "rbt-local:Home",
                    "items": [
                        {"select": "abt:Overview", "as": "Pipeline"},
                        {"title": "Notes", "items": ["rbt-local:Release notes"]},
                    ],
                },
                "abt:Home",
                "abt:Reference",
                "rbt-local:Install",
            ],
        }
    ]
    nav = assemble.build_nav(tabs, NAVS, MOUNTS)
    assert nav[0]["Help"][0] == {
        "Start here": [
            "rbt-local/index.md",
            {"Pipeline": [{"Pipeline": "abt/overview/pipeline.md"}, {"Glossary": "abt/overview/glossary.md"}]},
            {"Notes": [{"Release notes": "rbt-local/release-notes.md"}]},
        ]
    }


@pytest.mark.parametrize("group", [{"title": "Notes"}, {"items": ["rbt-local:Release notes"]}])
def test_build_nav_fails_on_a_group_without_title_or_items(group):
    tabs = [{"title": "Help", "items": [group]}]
    with pytest.raises(assemble.AssembleError, match='an item of "Help" needs `select`'):
        assemble.build_nav(tabs, NAVS, MOUNTS)


def test_build_nav_fails_on_a_page_no_tab_places():
    navs = {"abt": ABT_NAV + [{"Operations": [{"Backups": "ops/backups.md"}]}], "rbt-local": LOCAL_NAV}
    with pytest.raises(assemble.AssembleError) as error:
        assemble.build_nav(TABS, navs, MOUNTS)
    assert "abt" in str(error.value)
    assert "Operations > Backups" in str(error.value)
    assert "sources.toml" in str(error.value)


def test_build_nav_fails_on_a_selector_that_matches_nothing():
    tabs = [{"title": "Build", "items": ["abt:Walkthroughs"]}]
    with pytest.raises(assemble.AssembleError, match="abt:Walkthroughs"):
        assemble.build_nav(tabs, NAVS, MOUNTS)


def test_build_nav_fails_on_an_unknown_source():
    tabs = [{"title": "Build", "items": ["nope:Home"]}]
    with pytest.raises(assemble.AssembleError, match="nope"):
        assemble.build_nav(tabs, NAVS, MOUNTS)


def test_the_documents_are_placed_under_the_guidance_tab():
    config = tomllib.loads((Path(__file__).resolve().parents[1] / "sources.toml").read_text(encoding="utf-8"))
    guidance = next(tab for tab in config["tabs"] if tab["title"] == "Guidance")
    doc = config["documents"]["btis"]
    volume = ["index.md", {"1 Purpose": "section-1.md"}, {"Appendix A – Samples": "appendix-a.md"}]
    navs = {
        "feature-guide": [
            {"Home": "index.md"},
            {"Features": ["features/index.md"]},
            {"Changes by version": "changes.md"},
        ],
        "btis": assemble.documents_nav(doc, [volume] * len(doc["files"])),
    }
    mounts = {"feature-guide": "feature-guide", "btis": doc["mount"]}
    (tab,) = assemble.build_nav([guidance], navs, mounts)
    standard, features = tab["Guidance"]
    assert features == {
        "Features": [
            "feature-guide/index.md",
            {"All features": ["feature-guide/features/index.md"]},
            {"Changes by version": "feature-guide/changes.md"},
        ]
    }
    section = standard[doc["title"]]
    assert section[0] == "btis/index.md"
    assert section[1] == {
        doc["files"][0]["title"]: [
            "btis/volume-1/index.md",
            {"1 Purpose": "btis/volume-1/section-1.md"},
            {"Appendix A – Samples": "btis/volume-1/appendix-a.md"},
        ]
    }
    assert [next(iter(entry)) for entry in section[1:]] == [f["title"] for f in doc["files"]]


def test_external_links_in_a_source_nav_are_kept_and_need_no_placing():
    navs = {"abt": [{"Home": "index.md"}, {"GitHub": "https://github.com/example/abt"}]}
    tabs = [{"title": "Build", "index": "abt:Home", "items": ["abt:GitHub"]}]
    nav = assemble.build_nav(tabs, navs, {"abt": "abt"})
    assert nav == [{"Build": ["abt/index.md", {"GitHub": "https://github.com/example/abt"}]}]


# --- the navigation on every page ---------------------------------------------


def test_show_navigation_removes_the_front_matter_that_only_hid_it():
    text = "---\nhide:\n  - navigation\n---\n\n# Guide\n"
    assert assemble.show_navigation(text) == "\n# Guide\n"


def test_show_navigation_keeps_the_rest_of_the_front_matter():
    text = "---\ntitle: Guide\nhide: [navigation, toc]\n---\n# Guide\n"
    assert assemble.show_navigation(text) == "---\ntitle: Guide\nhide:\n- toc\n---\n# Guide\n"


@pytest.mark.parametrize(
    "text",
    [
        "# No front matter\n\n---\nhide: [navigation]\n---\n",
        "---\nhide:\n  - toc\n---\n# Guide\n",
        "---\ntitle: Guide\n---\n# Guide\n",
        "---\n---\n# Guide\n",
        "---\nhide: [navigation\n---\n# Not YAML\n",
    ],
)
def test_show_navigation_leaves_other_pages_alone(text):
    assert assemble.show_navigation(text) == text


# --- writing the navigation as TOML ------------------------------------------


def test_nav_toml_round_trips():
    nav = assemble.build_nav(TABS, NAVS, MOUNTS)
    nav.append({'Odd "title" / with \\ marks': "x.md"})
    text = assemble.nav_toml(nav)
    assert tomllib.loads(text)["nav"] == nav
    assert text.startswith("nav = [\n")


def test_replace_between_markers():
    text = "a = 1\n# >>> nav\nold\n# <<< nav\nb = 2\n"
    out = assemble.replace_between(text, "# >>> nav", "# <<< nav", "new\n")
    assert out == "a = 1\n# >>> nav\nnew\n# <<< nav\nb = 2\n"


def test_replace_between_markers_needs_both_markers():
    with pytest.raises(assemble.AssembleError, match="# <<< nav"):
        assemble.replace_between("# >>> nav\n", "# >>> nav", "# <<< nav", "x\n")


# --- heading anchors as GitHub writes them -----------------------------------


@pytest.mark.parametrize(
    ("heading", "slug"),
    [
        ("Quickstart", "quickstart"),
        ("Option A: Native Windows 11 (PowerShell + Chocolatey)", "option-a-native-windows-11-powershell--chocolatey"),
        ("Serving it from S3 (as PMTiles) instead", "serving-it-from-s3-as-pmtiles-instead"),
        ("The `deploy.sh` script", "the-deploysh-script"),
        ("[Verifying](verify.md) your **install**", "verifying-your-install"),
        ("EPSG:4087 & friends", "epsg4087--friends"),
    ],
)
def test_github_slug(heading, slug):
    assert assemble.github_slug(assemble.heading_text(heading)) == slug


def test_add_heading_ids_skips_code_and_numbers_repeats():
    text = (
        "# Title\n"
        "\n"
        "## Step 1: Install + run\n"
        "\n"
        "```bash\n"
        "# Install Chocolatey\n"
        "```\n"
        "\n"
        "## Notes\n"
        "\n"
        "### Notes\n"
        "\n"
        "## Already { #mine }\n"
        "\n"
        "## Trailing hashes ##\n"
    )
    assert assemble.add_heading_ids(text) == (
        "# Title { #title }\n"
        "\n"
        "## Step 1: Install + run { #step-1-install--run }\n"
        "\n"
        "```bash\n"
        "# Install Chocolatey\n"
        "```\n"
        "\n"
        "## Notes { #notes }\n"
        "\n"
        "### Notes { #notes_1 }\n"
        "\n"
        "## Already { #mine }\n"
        "\n"
        "## Trailing hashes { #trailing-hashes }\n"
    )


def test_add_heading_ids_leaves_indented_fences_alone():
    text = "1. Step\n\n   ```bash\n   # a comment\n   ```\n\n## After\n"
    assert assemble.add_heading_ids(text) == (
        "1. Step\n\n   ```bash\n   # a comment\n   ```\n\n## After { #after }\n"
    )


# --- links to the sources' own sites -----------------------------------------

LINKS = {
    "https://releasablebasemaptiles.github.io/abt/": "abt",
    "https://releasablebasemaptiles.github.io/rbt-local/": "rbt-local",
}
PAGES = {"abt/index.md", "abt/install/ubuntu.md", "rbt-local/index.md", "rbt-local/verify.md"}


def test_site_links_become_relative_page_links():
    text = (
        "See [Ubuntu](https://ReleasableBasemapTiles.github.io/abt/install/ubuntu/#automated-setup)"
        " and [the local guide](https://releasablebasemaptiles.github.io/rbt-local/).\n"
    )
    out = assemble.rewrite_site_links(text, "rbt-local/verify.md", LINKS, PAGES)
    assert out == (
        "See [Ubuntu](../abt/install/ubuntu.md#automated-setup) and [the local guide](index.md).\n"
    )


def test_site_links_to_unknown_pages_and_in_code_are_left():
    text = (
        "[gone](https://releasablebasemaptiles.github.io/abt/nope/)\n"
        "\n"
        "```\n"
        "[x](https://releasablebasemaptiles.github.io/abt/install/ubuntu/)\n"
        "```\n"
    )
    assert assemble.rewrite_site_links(text, "abt/index.md", LINKS, PAGES) == text


# --- the "Source" line under each page ---------------------------------------


def test_source_line_links_to_the_file_on_github():
    line = assemble.source_line("ReleasableBasemapTiles/abt", "main", "docs/install/ubuntu.md")
    assert 'href="https://github.com/ReleasableBasemapTiles/abt/blob/main/docs/install/ubuntu.md"' in line
    assert "docs/install/ubuntu.md" in line


def test_source_line_links_a_folder_as_a_tree():
    line = assemble.source_line("o/r", "feature-guide", "feature-guide/features", folder=True)
    assert 'href="https://github.com/o/r/tree/feature-guide/feature-guide/features"' in line


# --- downloading a source ----------------------------------------------------
# No test here touches the network or waits: urlopen is replaced, and the sleep
# is passed in.

ARCHIVE = "https://github.com/o/r/archive/main.tar.gz"


def refused() -> urllib.error.URLError:
    """What the archive host's outage on 2026-12-18 looked like to urlopen."""
    return urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(ARCHIVE, code, "an answer", email.message.Message(), None)


def fake_urlopen(monkeypatch, outcomes) -> list[str]:
    """Make urlopen give each of `outcomes` in turn: an exception is raised, bytes are the body.

    Returns the list that the URLs asked for are added to.
    """
    asked = []
    remaining = iter(outcomes)

    def urlopen(url, timeout):
        asked.append(url)
        outcome = next(remaining)
        if isinstance(outcome, Exception):
            raise outcome
        return io.BytesIO(outcome)

    monkeypatch.setattr(assemble.urllib.request, "urlopen", urlopen)
    return asked


def test_download_tries_again_after_each_wait(monkeypatch, capsys):
    asked = fake_urlopen(monkeypatch, [refused(), http_error(503), b"the archive"])
    slept = []

    assert assemble._download(ARCHIVE, waits=(1, 2, 3), sleep=slept.append) == b"the archive"

    assert asked == [ARCHIVE] * 3
    assert slept == [1, 2]
    first, second = capsys.readouterr().out.splitlines()
    assert "try 1 of 4" in first and "in 1s" in first and ARCHIVE in first and "Connection refused" in first
    assert "try 2 of 4" in second and "in 2s" in second and ARCHIVE in second and "503" in second


def test_download_gives_up_after_the_last_wait(monkeypatch):
    asked = fake_urlopen(monkeypatch, [refused() for _ in range(5)])
    slept = []

    with pytest.raises(assemble.AssembleError, match=re.escape(ARCHIVE)) as error:
        assemble._download(ARCHIVE, sleep=slept.append)

    assert "Connection refused" in str(error.value)
    assert asked == [ARCHIVE] * 5
    # The tries are spread over about two minutes.
    assert slept == [5, 15, 30, 60]


@pytest.mark.parametrize("code", [401, 403, 404])
def test_download_does_not_retry_an_answer_that_waiting_will_not_change(monkeypatch, capsys, code):
    asked = fake_urlopen(monkeypatch, [http_error(code)])
    slept = []

    with pytest.raises(assemble.AssembleError, match=re.escape(ARCHIVE)) as error:
        assemble._download(ARCHIVE, sleep=slept.append)

    assert str(code) in str(error.value)
    assert asked == [ARCHIVE]
    assert slept == []
    assert capsys.readouterr().out == ""
