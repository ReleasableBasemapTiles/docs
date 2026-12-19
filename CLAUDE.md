# CLAUDE.md

Working notes for Claude Code in this repository: what it is, the commands and checks, the rules that span files, and how to finish a change. [CONTEXT.md](CONTEXT.md) holds the background: why the site is built the way it is, how the build, the BTIS converter and the theme scripts work, and the words for its parts ("tab" against "tab set", the two kinds of "front matter", the four kinds of "render"). Read it before you change the navigation, a per-page rewrite, `scripts/docx_pages.py`, the home page map, `buttons.js`, `tab-line.js` or the look. [README.md](README.md) is the maintainers' guide for people.

## What this repository is

The build for the unified Releasable Basemap Tiles documentation site (<https://releasablebasemaptiles.io/>), made with [Zensical](https://zensical.org). Almost none of the site's pages live here. They are pulled at build time from three other repositories in the `ReleasableBasemapTiles` organization (RBT-Public, rbt-local, abt), listed in `sources.toml`. The exception is the five volumes of the Basemap Tile Interoperability Standard (BTIS), kept here as Word files in `documents/btis/` and turned into pages at build time.

What is authored here:

- `documents/btis/`: the BTIS Word files, the BTIS overview page `index.md`, and `rendered/`, SVG renderings of the volumes' EMF figures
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

Some things no automated check covers. Check them in a browser (`zensical serve`):

- **`hero-map.js`**, after changing it, the home page markup or the MapLibre version: normally, with scripting off, and with every `input` on the page disabled. Nothing from the map library or the tile server may be requested before "Explore the map" is pressed.
- **A volume's page**, after changing its rules in `rbt.css` or how the converter writes headings: at 1440px, the volume's chapters show under it on the left, a chapter there leads to its heading, and the chapter in view is marked while scrolling, also inside a subsection; with scripting off, the list and its links still work.
- **`buttons.js`**, after changing it, its rules in `rbt.css`, the Zensical version or the feature guide's version menu: normally, with scripting off, and with every `input`, `select` and `textarea` disabled. For each control the result must be the same as without the script. Two checks catch the dangerous failures: at the middle of every drawn switch label, the top element is its `.rbt-press`; and no `.rbt-press` is bigger than its label. `check_tabs.mjs` covers part of this, for the tabs in a page only.

## Rules

### The build and the navigation

- Every page in every source's nav must be placed by some tab. A new top-level section upstream stops the build and names its pages: add a selector to a `[[tabs]]` entry (or a group in one) in `sources.toml`. A selector that matches nothing (renamed or removed upstream) also stops the build: fix the selector.
- A page's address is its path in its source. A tab or group adds nothing to it, so rearranging tabs changes no address. When a source moves or renames a page, fix it there, and add the old path to `[project.plugins.redirects.redirect_maps]` in `zensical.toml` in the same change that updates anything here that links to it.
- Every page in a tab keeps the navigation on the left. Do not hide it on a source's page; `show_navigation` takes it out if a source does.
- A new rewrite of a page's Markdown goes in `build`'s per-page loop and through `_outside_code`, which skips fenced code blocks.
- A problem the person running the build can fix is raised as `AssembleError`, with a message that says what to do. Do not let exceptions escape for it.
- A fourth source needs a kind function in `KINDS`.

### The BTIS documents

- If a change to the converter makes `docx_pages.py check` fail, fix the converter. Never relax the check or edit a document.
- After changing `Numbering`, compare the labels with LibreOffice's text export of all five volumes (`soffice --headless --convert-to txt`) again: 1160 labels, no difference.
- A new EMF figure needs a rendering in `documents/btis/rendered/`, or the build stops. With `soffice` installed, the build makes it: commit it.
- To update a volume, replace its `.docx`, change its `file` in `sources.toml`, and update its row in `documents/btis/index.md`. A new volume also needs an entry in `files` and a row there.
- Each volume is one page, and each chapter and appendix an anchor on it named as its page was (`#section-5`, `#appendix-a`). Keep those names, and keep the 43 redirects in `zensical.toml` from the old chapter pages (`btis/volume-N/section-<n>.md`) to them. A new volume or chapter needs no redirect.

### The look

- Release Amber `#F2A900` is a fill on light backgrounds, never text. On light, amber text is Amber Text `#8A5A00`. The brand's tokens are at the top of `rbt.css`.
- The header stays graphite in both schemes: `rbt.css` sets the night palette on `.md-header` itself.
- The logo is `overrides/.icons/rbt/mark.svg`, inlined by `theme.icon.logo = "rbt/mark"` with `custom_dir = "overrides"`. Its seven tiles have no fill and take `currentcolor`; only the lifted tile is fixed amber. `docs/assets/logo.svg` is the standalone master and is not used by the theme.
- `theme.font` stays `false`. IBM Plex Sans and Mono come only from `docs/assets/vendor/ibm-plex/ibm-plex.css`, and `rbt.css` names them in `--md-text-font` and `--md-code-font`. Replace the font files, the CSS, both licences and `VERSION.txt` together.
- `extra_css` loads `guide.css` from the copied feature guide, then `ibm-plex.css`, then `rbt.css` last, to adjust the others. In `extra_javascript`, `buttons.js` is last: it needs the version menu `guide.js` builds, and it must run after `hero-map.js` has removed the map's own inputs.

### Controls and form inputs

- With scripting, no control may depend on a form input: make a new control a `<button>`, or a `label[for]` on a checkbox or radio input, which `buttons.js` picks up with no change.
- Do not capture keystrokes to work around a network that blocks typing into the search box or the feature table's filter.

### Keep in step

- **A change of the home page map's view** means changing, in `docs/index.md`, the figure's `data-center` and `data-zoom`, the four corner coordinates, the zoom and scale line (`data-rbt-zoom`, the scale at the still image's own 480px), both scale bars' labels and their `aria-label`, and the viewer link's `href`; in `rbt.css`, the `--rbt-km` and `--rbt-mi` fallbacks; and new still images, made as [CONTEXT.md](CONTEXT.md#the-home-page-map) describes.
- **A seventh map style** needs an input, a still image and a label in `docs/index.md`, and a line in each of `rbt.css`'s sibling selector lists for the styles. Keep the inputs first in the markup, and keep `off-glb` on each image. `hero-map.js` needs no change.
- **MapLibre** stays at the version the tile server's viewer runs. Replace all five files and `VERSION.txt` together, and check the home page in a browser.
- **`check_tabs.mjs`** uses the feature guide's Playwright and Chromium. If the feature guide stops using Playwright, give the check its own.
- **`site_url`** in `zensical.toml` matches the custom domain.
- **When the feature guide is merged into RBT-Public's `main`,** change `ref` under `[sources.feature-guide]` in `sources.toml` to `"main"`.

### After a Zensical bump

Zensical is pinned in `requirements.txt`. A bump needs a visual check, the browser checks of `hero-map.js` and `buttons.js` above, and these:

- The theme still listens for `change` on the palette inputs, the tab inputs and `[data-md-toggle=search]`; links same-named tabs through `data-md-switching` and `input.click()`; closes the menu by `input.click()` on `[data-md-toggle=drawer]`; and wraps a tab label's text in a link that calls `label.click()`. `buttons.js` relies on each.
- The theme still writes the page's own contents into the navigation under the active page, hides it with `.md-nav--primary .md-nav__link[for=__toc] ~ .md-nav`, leaves a leading h1 out of it, and tracks every `[data-md-component=toc]`. The chapters on the left of a volume's page rely on each.
- The theme sets no `position: static` on a switch label. If it did, that label's press button would spread over the nearest positioned ancestor and take every click there.
- If the theme now measures the line under a tab again when fonts load, `check_tabs.mjs`'s control cases (run with `tab-line.js` blocked) fail and say so. Then delete `tab-line.js`, its line in `extra_javascript`, and those cases.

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

The site is published on the custom domain `releasablebasemaptiles.io`, set in the repository's Pages settings. Its DNS is in Cloudflare with the proxy off. See [CONTEXT.md](CONTEXT.md#where-it-sits).
