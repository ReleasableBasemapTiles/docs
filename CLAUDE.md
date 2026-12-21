# CLAUDE.md

Working notes for Claude Code in this repository: what it is, what not to edit, the commands and checks, and how to finish a change. Three other places hold the rest:

- [`.claude/rules/`](.claude/rules/): the rules for each part of the repository. Each file loads when a file it names is opened (see [Rules](#rules)).
- [CONTEXT.md](CONTEXT.md): the background. Why the site is built the way it is, how the build, the BTIS converter and the theme scripts work, and the words for its parts ("tab" against "tab set", the two kinds of "front matter", the four kinds of "render"). It is not loaded on its own: each rule file names the section to read before changing its part.
- [README.md](README.md): the maintainers' guide for people.

## What this repository is

The build for the unified Releasable Basemap Tiles documentation site (<https://releasablebasemaptiles.io/>), made with [Zensical](https://zensical.org). Almost none of the site's pages live here. They are pulled at build time from three other repositories in the `ReleasableBasemapTiles` organization (RBT-Public, rbt-local, abt), listed in `sources.toml`. The exception is the five volumes of the Basemap Tile Interoperability Standard (BTIS), kept here as Word files in `documents/btis/` and turned into pages at build time.

What is authored here:

- `documents/btis/`: the BTIS Word files, the BTIS overview page `index.md`, and `rendered/`, renderings shown in a picture's place: SVGs of the volumes' EMF figures, and PNGs of each cover's banner and seal with the white round them transparent
- `docs/index.md`: the home page
- `docs/assets/`: CSS, logo, favicon, still images, the vendored map library and fonts, and three scripts: `hero-map.js` (the home page map), `buttons.js` (buttons over the theme's switches) and `tab-line.js` (the line under a tab in a page)
- `overrides/`: the RBT mark as a theme icon
- `sources.toml`, `zensical.toml`, the scripts in `scripts/` and their tests in `tests/`, and the workflow

## Do not edit

- **Anything under `docs/abt/`, `docs/rbt-local/`, `docs/feature-guide/`, `docs/btis/`, `.sources/` or `.build/`.** They are generated, ignored by git, and overwritten by the next build. To change a page's content, edit the file in its own repository (each built page ends with a Source line linking to it). To change how a page is transformed on the way in, edit `scripts/assemble.py`, or `scripts/docx_pages.py` for the BTIS pages.
- **The text of a BTIS volume, here or in its pages.** Nothing in the documents may be modified or removed, and CI checks it word for word.
- **The nav block in `zensical.toml`** (between `# >>> nav` and `# <<< nav`) by hand. Never remove the markers. `assemble.py build` rewrites it; a change to it is expected when a source adds, moves or removes a page, or when `[[tabs]]` changes, and is committed.

## Commands

Requires Python 3.11+ (CI uses 3.13) and Node.js 24. The venv is `.venv/`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# The pipeline, in order
.venv/bin/python scripts/assemble.py fetch     # download the three sources into .sources/
.venv/bin/python scripts/assemble.py render    # draw the feature guide's map images (see below)
.venv/bin/python scripts/assemble.py build     # copy pages into docs/<mount>/, rewrite nav in zensical.toml
.venv/bin/zensical serve                       # preview at http://localhost:8000/

# The checks CI runs
.venv/bin/pytest -q
.venv/bin/zensical build --clean --strict
.venv/bin/python scripts/check_links.py
.venv/bin/python scripts/docx_pages.py check     # the BTIS pages against the Word files
node scripts/check_tabs.mjs                    # needs the render setup below

# One test
.venv/bin/pytest -q tests/test_assemble.py::test_nav_toml_round_trips
```

`render` needs a one-time setup and network access to the public RBT tile server. The first run takes about 15 minutes; later runs redraw only what changed:

```bash
(cd .sources/RBT-Public/feature-guide && npm ci && npx playwright install chromium)
```

There is no linter configured. `# noqa` comments in the scripts follow Ruff's rule names.

## Checks

Run the five checks above, in that order, before committing. `zensical build` needs `.sources/` as well as `docs/`: `pymdownx.snippets.base_path` in `zensical.toml` includes `.sources/abt` and `.sources/abt/docs`, because abt's pages include files from its repository by path. The home page includes `.build/build-info.md` by a snippet, so it fails under `check_paths` until `assemble.py build` has run. Run `check_tabs.mjs` after `zensical build`; it serves `site/` on 127.0.0.1. What each check covers is in [CONTEXT.md](CONTEXT.md#the-checks).

New tests stay off the network and do not wait: replace `urlopen`, pass the sleep in, and write any Word file into `tmp_path`.

Some changes also need a check in a browser, which no automated check covers: to `hero-map.js`, the home page markup or the MapLibre version; to `buttons.js`, its rules in `rbt.css`, the Zensical version or the feature guide's version menu; and to a volume's page or its cover. [`.claude/rules/browser-checks.md`](.claude/rules/browser-checks.md) says what to check for each.

## Rules

A rule that holds whatever is being changed is in this file. A rule for one part of the repository is in `.claude/rules/`, in a file whose `paths` name the files it bears on. Claude Code loads that file when one of them is read or edited. When planning a change or answering a question before any of them is open, read the rule file first.

| Rule file | What it covers |
|---|---|
| `build.md` | `scripts/assemble.py`, `sources.toml` and `zensical.toml`: placing pages under tabs, addresses and redirects, per-page rewrites, `AssembleError`, a new source |
| `btis.md` | `scripts/docx_pages.py`, `scripts/clear_white.py` and `documents/btis/`: the converter and the fidelity check, numbering, EMF renderings, a cover's banner and seal, updating a volume, chapter anchors |
| `look.md` | `rbt.css`, the logo, the fonts and the theme's settings: amber as a fill or as text, the header, the mark, `theme.font`, the order of `extra_css` and `extra_javascript` |
| `controls.md` | `buttons.js`, `hero-map.js`, `tab-line.js` and `docs/index.md`: controls without form inputs, and what to keep in step for the home page map, a new map style and MapLibre |
| `browser-checks.md` | The checks in a browser, for every file whose change needs one |
| `zensical-bump.md` | `requirements.txt`: what to confirm in the theme after a Zensical bump |

Put a new rule where it will load: in this file only if it applies whatever is being changed. When a file is renamed or added, update the `paths` that should name it, or its rules stop loading. `.claude/rules/` is committed; the rest of `.claude/` is each machine's own and ignored by git.

## Finishing a change

When a change to this repository is complete, take it to a pull request without being asked and without asking first:

1. Run the checks CI runs (see Commands). If one fails, fix it or stop and report it. Do not commit a change that fails them.
2. Fetch `origin` and create a new branch from `origin/main`, carrying the change over. Never commit to `main`. If the current branch already has an open pull request for this work, stay on it instead. A branch whose pull request is merged or closed is finished: start a new one.
3. Commit, with a message that says what changed and why.
4. Push the branch. Never force-push.
5. Open a pull request against `main`. If one is already open for the branch, the push updates it: do not open a second.

Stop there and report the pull request's link. Do not merge it or turn on auto-merge unless asked.

## CI and publishing

`.github/workflows/docs.yml` runs pytest, then the pipeline, then the other four checks in the order above, on pull requests (uploads the site as the `docs-site` artifact, does not publish), on pushes to `main`, nightly at 07:17 UTC (to pick up upstream changes), and on `workflow_dispatch`. A failed build publishes nothing. Because of the nightly run, a build can break with no change to this repository: check what changed in the three sources first.

The rendered map images are cached in CI, keyed on the feature guide's inputs; a cold cache makes the build take about 20 minutes instead of 5.

The site is published on the custom domain `releasablebasemaptiles.io`, set in the repository's Pages settings; `site_url` in `zensical.toml` matches it. Its DNS is in Cloudflare with the proxy off. See [CONTEXT.md](CONTEXT.md#where-it-sits).
