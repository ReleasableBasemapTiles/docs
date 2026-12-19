# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

The build for the unified Releasable Basemap Tiles documentation site (<https://releasablebasemaptiles.io/>), made with [Zensical](https://zensical.org). Almost none of the site's pages live here. They are pulled at build time from three other repositories in the `ReleasableBasemapTiles` organization (RBT-Public, rbt-local, abt), listed in `sources.toml`. The exception is the five volumes of the Basemap Tile Interoperability Standard (BTIS), kept here as Word files in `documents/btis/` and turned into pages at build time.

What is authored here: `documents/btis/` (the BTIS Word files, the BTIS overview page `index.md`, and `rendered/`, SVG renderings of the volumes' EMF figures), `docs/index.md` (home page), `docs/assets/` (CSS, logo, favicon, the home page map's script, the script that puts buttons over the theme's switches, the script that keeps the line under a tab true to its label, still images, and the vendored map library and fonts), `overrides/` (the RBT mark as a theme icon), `sources.toml`, `zensical.toml`, the scripts in `scripts/` and their tests, and the workflow.

**Do not edit anything under `docs/abt/`, `docs/rbt-local/`, `docs/feature-guide/`, `docs/btis/`, `.sources/` or `.build/`.** They are generated, ignored by git, and overwritten by the next build. To change a page's content, edit the file in its own repository (each built page ends with a "Source" link to it). To change how a page is transformed on the way in, edit `scripts/assemble.py`, or `scripts/docx_pages.py` for the BTIS pages. **Never edit the text of a BTIS volume, here or in its pages**: the user's requirement is that nothing in the documents is modified or removed, and CI checks it word for word.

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

## Architecture

### Pipeline

`sources.toml` → `assemble.py fetch` → `assemble.py render` → `assemble.py build` → `zensical build` → `check_links.py` → `docx_pages.py check` → `check_tabs.mjs`

- **fetch** downloads each source as GitHub's tarball of `repo@ref` into `.sources/<repo-name>/` and writes `.source.json` (repo, ref, commit sha) into it. No git or credentials are involved; the sources are public. A download that fails is tried again over about two minutes (`RETRY_WAITS`, with a line printed for each try), except on 401, 403 and 404. Paths in `KEEP` (the feature guide's rendered maps, build manifest and `node_modules`) are carried over from the previous checkout so a re-fetch does not throw away 15 minutes of rendering.
- **render** runs the feature guide's own tooling inside its checkout (`npm run render`, then `tools/pages.py`), which produces its Markdown pages and `mkdocs.yml`. `build` fails with a pointer to `render` if this has not been done.
- **build** does everything else, per source: copies its pages to `docs/<mount>/`, post-processes each Markdown file, builds the navigation, and writes `.build/build-info.md`. It also turns each `[documents]` table's Word files into pages (see Documents kept here).

### Source kinds

Each source in `sources.toml` has a `kind` that maps to a function in `KINDS` (`_abt`, `_rbt_local`, `_feature_guide`). Each returns the folder of pages as that source publishes them, the text of its `mkdocs.yml`, and an `origin(page)` function giving the path in the source repository that a page was made from (used for the "Source" link). Adding a fourth source means adding a kind function. `_rbt_local` runs that repository's own `scripts/prepare_pages.py` first, which turns `README.md` into `index.md` and `CHANGELOG.md` into `release-notes.md`.

### Navigation is generated, in two layers

1. Each source's own `mkdocs.yml` nav decides which pages exist and their order within a section. A page added to an existing section upstream appears here with no change to this repository.
2. `[[tabs]]` in `sources.toml` arranges those sections under this site's top-level tabs, using selectors like `"abt:Operate > Troubleshooting"` with optional `as` (retitle) and `except` (leave out children, to place them under another tab). An item can also be a group, `{ title, index, items }`: a section of this site's own around entries from any source. Guidance uses one: its two sections are the BTIS and "Features", which opens on the feature guide's home page and holds its feature pages as "All features" and "Changes by version". A tab with no `index` (Guidance) opens on its first page.

`build_nav` enforces that **every page in every source's nav is placed by some tab**. A new top-level section upstream therefore stops the build and names the unplaced pages; the fix is to add a selector to `sources.toml`. A selector that matches nothing (renamed or removed upstream) also stops the build.

The result is written into `zensical.toml` between the `# >>> nav` and `# <<< nav` marker lines. Never edit that block by hand, and never remove the markers. `assemble.py build` changing that block is expected when a source adds, moves or removes a page; commit the change.

A page's address is its path in its source repository under the source's mount, and each source keeps a page in the folder of the section its nav lists it under (abt's Operate pages are in `abt/operate/`, rbt-local's Install pages in `rbt-local/install/`), so the address says where the page sits. A tab only groups sections and adds nothing to the address: the four tabs are Home, Guidance, Deploy RBT (rbt-local) and Build Tiles (abt). When a source moves or renames a page, fix it there, and add the old path to `[project.plugins.redirects.redirect_maps]` in `zensical.toml` in the same change that updates anything here that links to it, so the old address keeps working.

### Per-page transformations in `build`

- `add_heading_ids` (rbt-local only): rbt-local's pages link to headings using GitHub's anchor slugs, which differ from Zensical's (GitHub keeps doubled hyphens). Each heading gets its GitHub slug as an explicit `{ #id }`.
- `rewrite_site_links`: links to a source's own published site (the `[links]` table in `sources.toml`) are rewritten to relative links to the same page on this site, when that page exists here.
- `show_navigation`: takes `navigation` out of a page's front matter `hide` list, so every page in a tab has the navigation on the left. The feature guide hides it on its home page, which is its site's front page but here opens Guidance > Features.
- `source_line`: appends the "Source" link.

The Markdown rewrites go through `_outside_code`, which skips fenced code blocks. Keep new ones inside it.

### Coupling to know about

- `zensical.toml` `pymdownx.snippets.base_path` includes `.sources/abt` and `.sources/abt/docs`, because abt's pages include files from its repository by path. So `zensical build` needs `.sources/` present, not just `docs/`.
- `docs/index.md` includes `.build/build-info.md` via a snippet, so the home page fails under `check_paths` until `assemble.py build` has run.
- `extra_css` / `extra_javascript` load `guide.css`, `versions.js` and `guide.js` from the copied feature guide. `docs/assets/rbt.css` is loaded last to adjust them. `docs/assets/buttons.js` is the last script: it needs the version menu `guide.js` builds, and it must run after `hero-map.js` has removed the map's own inputs.
- Zensical is pinned in `requirements.txt` because `rbt.css` and the feature guide's `guide.js` depend on the theme's markup. Treat a version bump as a change that needs a visual check.
- `docs/assets/tab-line.js` leans on how the pinned theme draws the line under the chosen tab. The theme's script sets `--md-indicator-x` and `--md-indicator-width` on each `.tabbed-set`, in px, from the `offsetLeft` and `offsetWidth` of the checked input's label. It measures when a tab is chosen and when the set changes size or comes into view, but not when a label changes width. The fonts are served with `font-display: swap`, so a label measured in the fallback font narrows when IBM Plex Sans 500 arrives and the line stayed about 5px too wide until a tab was pressed. `tab-line.js` sets the same two properties the same way on `loadingdone` and, on each page, on `document.fonts.ready`. The theme's own writes still replace them. `scripts/check_tabs.mjs` checks this on every build. If a Zensical bump makes the theme measure again when fonts load, the check's controls (each case run again with `tab-line.js` blocked, where the theme must not measure again once the font is in) fail and say so: then delete the file, its line in `extra_javascript` and those cases.
- The look is the RBT brand, Lifted Tile. Its tokens (graphite, amber, Amber Text, slate, paper, night, the state colours, the 2px radius) are at the top of `rbt.css`. The rules that are easy to break:
  - Release Amber `#F2A900` is a fill on light backgrounds, never text. On light, amber text is Amber Text `#8A5A00`. That is why the light scheme's accent and link colours are `#8A5A00` and the dark scheme's are `#F2A900`.
  - The header is graphite in both schemes on purpose. `rbt.css` sets the night palette on `.md-header` itself, so what the theme and `guide.js` put inside it (search, scheme toggle, version menu) draws as on dark.
  - The logo is not an image. `theme.icon.logo = "rbt/mark"` with `custom_dir = "overrides"` inlines `overrides/.icons/rbt/mark.svg`. Its seven tiles have no fill and take `currentcolor` (light on the header, graphite or light in the phone drawer); only the lifted tile is fixed amber. `docs/assets/logo.svg` is the standalone master and is not used by the theme. The favicon is the sheet's 16px "A" variant and turns its tiles light under `prefers-color-scheme: dark`.
  - `theme.font = false`, so the theme loads no web fonts. IBM Plex Sans and Mono come only from `docs/assets/vendor/ibm-plex/ibm-plex.css` (in `extra_css` before `rbt.css`), and `rbt.css` names them in `--md-text-font` / `--md-code-font`. Only Sans 400, 400 italic, 500, 600 and 600 italic and Mono 400 and 500 are served: bold draws with the 600 face, which is the brand's heaviest. `VERSION.txt` there records the packages and checksums. Replace the files, the CSS and both licences together.
- `check_tabs.mjs` uses the Playwright and Chromium installed for the feature guide's renderer (`.sources/RBT-Public/feature-guide/node_modules`), so it adds no dependency here. If the feature guide stops using Playwright, give the check its own. It picks its pages from `site/`: the first feature page with two or more tab sets, the next feature page with tabs, and the first page with tabs outside the feature guide (abt's Norway walkthrough), and stops with an error if the feature guide has none.
- `check_links.py` reads the built HTML in `site/`, not Markdown, and resolves absolute links against the path in `site_url` (`/`). It covers links Zensical's own `--strict` check does not: raw HTML links and anchors in pages copied from the sources.

### Home page map

The map in `docs/index.md` works at two levels, and both must keep working:

- **No script:** six radio inputs (`#rbt-style-<name>`) and six still images in `docs/assets/hero/`. `rbt.css` shows the image of the checked input with sibling selectors, so a seventh style needs an input, an image, a label, and a line in each of those selector lists. Unchosen images are `display: none` and `loading="lazy"`, so with scripting on they are not downloaded until chosen (a browser with scripting off ignores `loading="lazy"` and fetches all six). The inputs come first in the markup because the sibling selectors need that; `order` lays them out beside their labels, so a browser scrolling to the focused input stays at the labels. Keep `off-glb` on each image, or the lightbox plugin opens it on a click.
- **`docs/assets/hero-map.js`:** puts a `<button>` in the place of each style's label and removes the radio inputs, then adds "Explore the map", which loads MapLibre GL JS from `docs/assets/vendor/maplibre-gl/` on the first click and draws the chosen style from the public tile server. It keeps the zoom and scale line and the kilometre and mile scale bars (`--rbt-km`, `--rbt-mi`) true to the frame's width, and once the map is live, those, the corner coordinates and the "RBT viewer" link true to the view. The 1:n is the true scale at the map's centre for a CSS pixel of 1/96 inch, not the feature guide's nominal scale for each zoom level. Nothing from the library or the tile server may be requested before that click. The script runs on every page through `document$` and removes its map when the page is left.

**With scripting, the styles must not depend on a form input.** On a .mil network (2026-12-18) a web isolation service opened the site read-only: readers could press buttons, but a radio input could not be changed, so the style labels did nothing. That is why the script swaps them for buttons, and the buttons were confirmed to work on those machines the same day. It marks the chosen button with `aria-pressed` and the chosen image with `rbt-sheet__img--on`, and `rbt.css` draws both as its `:checked` rules do; with the inputs gone, those rules match nothing. A new style needs no change to the script. After changing the styles, check them three ways: normally, with scripting off, and with every `input` on the page disabled.

The script reads the view and styles only from the figure's `data-server`, `data-center` and `data-zoom` and, for each input, its `value` (the tile server's style id), its `id` (`rbt-style-<name>` names the image `.rbt-sheet__img--<name>`) and its label's text. The no-script page states the same view in fixed text, so a change of view also means: the four corner coordinates, the zoom and scale line (`data-rbt-zoom`, the scale at the still image's own 480px), both scale bars' labels and their `aria-label`, and the viewer link's `href` in `docs/index.md`, the `--rbt-km` and `--rbt-mi` fallbacks in `rbt.css`, and new still images. The still images are the tile server's own render of that view: `<server>/styles/<ID>/static/<lng>,<lat>,<zoom + 1>/480x300@2x.webp` (its static endpoint counts zoom one higher than MapLibre does). The 480 is `STILL_WIDTH` in `hero-map.js`, which opens the live map on the same ground as the image where the frame is at least that wide.

MapLibre is pinned to the version the tile server's viewer runs. `VERSION.txt` beside it records the release and checksum. Replace all five files together, and check the home page in a browser.

### Controls where form inputs are refused

The isolation service described under Home page map refuses every form input, and much of the theme is form inputs. The light and dark switch, the menu and its sections, search and "on this page" below about 1220px, and the tabs in a page are each a hidden checkbox or radio input switched by a `label[for]`. The feature guide's version menu is a `<select>` that `guide.js` builds. `docs/assets/buttons.js` makes all of these work by a button press. Known from that network: script-made buttons work and changes to attributes show (the home page map). Not yet confirmed there: these controls.

- **Switches.** For each `label[for]` whose control is a checkbox or radio input, the script appends `<button class="rbt-press" tabindex="-1" aria-hidden="true">` and gives the label the class `rbt-switch`; `rbt.css` stretches the button over the label and draws nothing. One capturing `click` listener on the document takes a click anywhere in such a label: it cancels the label's own switching, sets `input.checked` (a disabled input accepts that from a script) and dispatches the `change` event the theme's script waits for. It also keeps each input's `checked` attribute in step with its state. The inputs stay, because the theme's CSS and script read them.
- **Version menu.** The script hides `guide.js`'s `label.rbt-version-menu` and adds `.rbt-version-buttons` after it: a button that says the version and a list of buttons under it. A pick sets the `<select>`'s value and dispatches `change`, so `guide.js` stores and applies the choice as before. If the feature guide renames `select.rbt-version` or `.rbt-version-menu`, the script quietly does nothing and the drop-down shows again.
- **Scripting off.** Nothing here runs and the CSS matches nothing. The theme's labels work as they always have.

Where it leans on the pinned theme (check these after a Zensical bump):

- The theme listens for `change` on the palette inputs, the tab inputs and `[data-md-toggle=search]`.
- The theme links same-named tabs by marking a label `data-md-switching` and calling `input.click()`, which a refused input ignores. The script sets the inputs whose labels still carry the mark.
- The theme closes the menu by `input.click()` on `[data-md-toggle=drawer]`. The script closes it on each page and on `hashchange`.
- The theme wraps a tab label's text in a link that calls `label.click()`. The script leaves a click on a label's own link or button alone; that also keeps the logo link in the menu's title, which `rbt.css` raises above the press button.
- `:where(.rbt-switch)` makes a label `position: relative` only where the theme sets no position (the menu's overlay is fixed, its titles sticky). If the theme ever set one of these labels back to `static`, its button would spread over the nearest positioned ancestor and take every click there.

**Typing is not worked around, on purpose.** The search box and the feature table's filter (`input.rbt-filter`) are text inputs. If a network blocks typing into the site, that is its security control at work: do not capture keystrokes to feed them. The remedy is the network's administrators allowing the site.

**With scripting, a new control must not depend on a form input.** Make it a `<button>`, or let it be a `label[for]` on a checkbox or radio input, which `buttons.js` picks up with no change.

After changing `buttons.js`, its rules in `rbt.css`, the Zensical version or the feature guide's version menu, check in a browser three ways (`scripts/check_tabs.mjs` covers part of this for the tabs in a page only, and never with `buttons.js` left out): normally, with scripting off, and with every `input`, `select` and `textarea` disabled. For each control the result must be the same as without the script. Two checks catch the dangerous failures: at the middle of every drawn switch label the top element is its `.rbt-press`, and no `.rbt-press` is bigger than its label.

### Documents kept here (BTIS)

`[documents.btis]` in `sources.toml` lists the five Word files in `documents/btis/`, each with a `slug` (its folder, `volume-N`) and a nav `title`, plus the section `title`, `mount` and the `repo`/`ref` the Source links point at. `assemble.py build_documents` copies `documents/btis/index.md` (the hand-written overview) to `docs/btis/index.md`, calls `docx_pages.convert()` for each file into `docs/btis/<slug>/`, appends a Source line linking to the `.docx` on GitHub, and returns the nav (`documents_nav`), which is registered in `navs` and `mounts` like a source's. So `"btis:Basemap Tile Interoperability Standard"` in the Guidance tab places it, and the "every page placed" check covers it.

`scripts/docx_pages.py` uses the standard library only (zipfile, ElementTree). What it does that matters when changing it:

- **Pages.** Section 0 is the cover when the document has a section break. The front matter (cover, contents, lists of figures and tables, revision history) is `index.md`. A chapter starts at a body heading numbered at the first level of its list, or titled "Appendix X", no deeper in the outline than the first chapter: `section-<n>.md`, `appendix-<x>.md`. A heading with nothing but its number (Vol 4 has one) is drawn as a paragraph, not a heading.
- **Numbers.** Word draws heading and list numbers; they are not in the text. `Numbering` keeps a counter per abstract list. A `startOverride` restarts the list at the first paragraph of that `num`. Levels above the one used that the list has not used yet count as used once (Vols 3 to 5: "1.1 Purpose" uses the heading list's second level under an "Introduction" numbered by another list, and the next heading is "2 Scope", as Word and LibreOffice draw it). Labels go in `<span class="btis-label">`. They were checked against LibreOffice's own text export of all five volumes (`soffice --headless --convert-to txt`): 1160 labels, no difference. Do that again after changing `Numbering`.
- **Spacing.** Each paragraph keeps Word's space before and after (`--btis-before`, `--btis-after`; none under `contextualSpacing`). A run of empty paragraphs is not written but marks the next block `btis-gap`, a line's space. Page numbers, line numbers (Vols 2 to 5 print them in the margin) and page breaks are print layout and are not reproduced.
- **Text Word draws itself.** Text boxes: only `mc:Choice` is read, never `mc:Fallback`, which repeats it. Fields: the saved result is shown, the instruction is not. Floating drawings in one paragraph are ordered by their vertical offset (`_stack_floats`): Figure 2's caption in Vols 1 and 2 is a text box anchored before the picture it stands under.
- **Markdown.** Each page's body is `<div class="btis" markdown>`. Headings are Markdown (`# <span class="btis-label">6</span> Title { #_Toc… }`) so the theme's "on this page" and search see them; everything else is raw HTML, one block per line. Text in headings is written with every Markdown character as a numeric reference (`_escape_markdown`). Tabs are `&#9;`, because Markdown turns a literal tab into spaces. `.btis-p` has `white-space: pre-wrap`, so spaces in Vol 3's JSON are kept.
- **Links.** Internal links (`w:anchor`, `REF`/`PAGEREF` with `\h`) are written as `@@a:<bookmark>@@` and resolved to `page/#bookmark` after the page split. A link to a bookmark the document does not have is kept as text with no `href`, and printed. External addresses with a mail filter's `Blocked`/`BLOCKED` prefix are repaired (`repair_url`); the visible text is unchanged. `convert()` returns the repairs.
- **Pictures.** Copied from `word/media/` to `docs/btis/<slug>/media/`. EMF and WMF are shown as `documents/btis/rendered/<sha256 of the EMF>.svg`, made with LibreOffice once and committed, so CI needs no LibreOffice. A new EMF without a rendering stops the build with a `ConvertError` (an `AssembleError` in `build`), or is rendered when `soffice` is installed. Pictures in tables and on the cover get `off-glb` so the lightbox leaves them alone.
- **Colours.** Black, auto and the documents' near-black greys take the theme's text colour; Word's link blues take the link colour (`.btis-c-link`, Amber Text on light). Highlights keep Word's colours with graphite text in both schemes: the text names them ("highlighted in green").

`docx_pages.py check [site]` is the fidelity check, run in CI after `check_links.py`. `docx_words` reads each `.docx` without the converter (skipping `mc:Fallback`, deleted text, field instructions and hidden runs), and `_PageWords` reads the text inside `div.btis` of the volume's built pages in nav order, leaving out `.btis-label` and the theme's permalinks. Body words, footnote words and picture checksums must match exactly. If a change to the converter makes the check fail, fix the converter: never relax the check or edit a document.

The look is the `BTIS documents` section at the end of `rbt.css`. Indents come in as `--btis-left` and `--btis-hang`, capped at 30vw so a deep indent does not overrun a phone. Tables keep Word's column widths (`table-layout: fixed`) with a 32rem minimum (narrower than the page on a desktop), and scroll sideways inside `.btis-table`.

To update a volume, replace its `.docx`, change its `file` in `sources.toml`, and update its row in `documents/btis/index.md`. A new volume also needs a new entry in `files` and a row there.

### Error handling convention

Problems the person running the build can fix are raised as `AssembleError` with a message that says what to do, and reported by `main()` as `error: ...` with no traceback. Follow that for new failure modes instead of letting exceptions escape.

### Tests

`tests/` covers only the pure functions (nav building, TOML writing, slugging, link rewriting, the link checker) and `_download`'s retries, plus `docx_pages.py` on small Word files each test writes into `tmp_path` (numbering, page split, escaping, tables, text boxes, fields, link repair, footnotes and the check's two readers), which are tested with `urlopen` replaced and the sleep passed in: no test touches the network or waits. `fetch`, `render` and `build` touch the network and filesystem and are exercised by the workflow, not by pytest. `hero-map.js` and `buttons.js` have no automated test: check them in a browser (`zensical serve`). For `hero-map.js`, after changing it, the home page markup or the MapLibre version; for `buttons.js`, see Controls where form inputs are refused.

`tab-line.js` is checked in a browser by `scripts/check_tabs.mjs`, which CI runs last, after the document check; run it after `zensical build`. It serves `site/` on 127.0.0.1 and lets no request leave the machine. It holds back IBM Plex Sans 500 until the theme has drawn the line and every other font is in, releases it, and requires the line to match the chosen label within 1px: at 1440px and 390px wide, in both schemes, with a remembered tab, and on a page reached by instant navigation. Each of those cases runs again with `tab-line.js` blocked, where the theme must not measure the line again once the font is in, and in at least one of them the line must stay visibly wrong, so a pass cannot come from a run that no longer shows the problem. Not every case need look wrong: on a GitHub runner the fallback for IBM Plex Sans is Liberation Sans, in which a short label such as "Overlay" is within 1px of its width in Plex. It also requires the tabs to do the same with and without `tab-line.js` (pressing tabs, linked tabs, a remembered tab after a reload and on another page, back, and the arrow keys), normally and with every form input disabled, checks the two `buttons.js` guards on the tab labels, and checks that with scripting off the labels still switch the tabs. Holding the font, not delaying it by a fixed time, is what keeps it from depending on the machine's speed.

## Finishing a change

When a change to this repository is complete, take it to a pull request without being asked and without asking first:

1. Run the checks CI runs (see Commands). If one fails, fix it or stop and report it. Do not commit a change that fails them.
2. Fetch `origin` and create a new branch from `origin/main`, carrying the change over. Never commit to `main`. If the current branch already has an open pull request for this work, stay on it instead. A branch whose pull request is merged or closed is finished: start a new one.
3. Commit, with a message that says what changed and why.
4. Push the branch. Never force-push.
5. Open a pull request against `main`. If one is already open for the branch, the push updates it: do not open a second.

Stop there and report the pull request's link. Do not merge it or turn on auto-merge unless asked.

## CI and publishing

`.github/workflows/docs.yml` runs the full pipeline, ending with `docx_pages.py check`, on pull requests (uploads the site as the `docs-site` artifact, does not publish), on pushes to `main`, nightly at 07:17 UTC (to pick up upstream changes), and on `workflow_dispatch`. A failed build publishes nothing. Because of the nightly run, a build can break with no change to this repository: check what changed in the three sources first.

The site is published on the custom domain `releasablebasemaptiles.io`, set in the repository's Pages settings (Actions-based publishing uses no `CNAME` file). Its DNS is in Cloudflare with the proxy off, so GitHub issues and renews the certificate. `site_url` in `zensical.toml` must match the custom domain: the canonical links, the sitemap and `404.html`'s absolute paths come from it.

Rendered map images are cached in CI keyed on the feature guide's inputs; a cold cache makes the build take about 20 minutes instead of 5.

When the feature guide is merged into RBT-Public's `main`, change `ref` under `[sources.feature-guide]` in `sources.toml` to `"main"`.
