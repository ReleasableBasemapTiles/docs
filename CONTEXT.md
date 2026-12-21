# CONTEXT.md

This is the background to this repository, for anyone, human or agent, about to change it: why the Releasable Basemap Tiles documentation site is built the way it is, how its build and its scripts work, and the words used for its parts. The working rules are in two places. [CLAUDE.md](CLAUDE.md) has those that hold for any change: the commands, the checks, what not to edit, how to finish a change. [`.claude/rules/`](.claude/rules/) has those for one part of the repository (the build, the BTIS documents, the look, the controls and the home page map, the checks in a browser, a Zensical bump), each in a file that Claude Code loads when a file it names is opened. The maintainers' guide for people is [README.md](README.md).

## Background

### Why the site exists

The RBT documentation lives in three repositories of the `ReleasableBasemapTiles` organization, and each publishes a site of its own on GitHub Pages. The Basemap Tile Interoperability Standard (BTIS) existed only as Word files. This site puts all of it at one address, <https://releasablebasemaptiles.io/>, under one navigation and one look, without moving any page out of the repository that owns it.

### Who it serves

- **Readers.** Operators deploying RBT read Deploy RBT. People building the tiles read Build Tiles. Cartographers, GIS users and integrators read Guidance: how each feature is drawn, and what the standard says. Some read the site on .mil networks, through a web isolation service that opens it read-only (see [Design decisions](#design-decisions)).
- **The maintainers of the three source repositories.** They keep editing their pages where they always have. Each built page ends with a link to the file it was made from.
- **The maintainers of this repository.** They own the build, the home page, the look and the BTIS documents.

### Where it sits

- **RBT-Public**, `feature-guide/` on the `feature-guide` branch until it is merged into `main`: the feature guide. Its pages, its `mkdocs.yml` and its map images are made by its own tooling, which draws from the public tile server. On this site it is Guidance › Features.
- **rbt-local**, `main`: `README.md`, `CHANGELOG.md` and `docs/`, which its own `scripts/prepare_pages.py` turns into pages. On this site it is the Deploy RBT tab.
- **abt**, `main`: `docs/`. Its pages include files from elsewhere in its repository by path. On this site it is the Build Tiles tab.
- **`documents/btis/` in this repository**: the five BTIS volumes as Word files, the BTIS overview page written here, and SVG renderings of the volumes' EMF figures. On this site it is Guidance › Basemap Tile Interoperability Standard.
- **The public tile server**, `tileserver.releasablebasemaptiles.io`. It serves the RBT viewer and the styles the home page map draws, and makes the home page's still images. The feature guide's renderer draws from it, so `assemble.py render` needs it.
- **Each source's own site** (`releasablebasemaptiles.github.io/<repo>/`) still exists. Links to it from a page are pointed at the same page here when the page exists here (`[links]` in `sources.toml`).
- **Publishing.** GitHub Pages, published by Actions, on the custom domain `releasablebasemaptiles.io`, which is set in the repository's Pages settings (Actions-based publishing uses no `CNAME` file). The DNS is in Cloudflare with the proxy off, so GitHub issues and renews the certificate. `site_url` in `zensical.toml` gives the canonical links, the sitemap and `404.html`'s absolute paths.

### Design decisions

- **Pages are pulled, not copied in.** Each page stays in the repository that owns it. The build downloads each source as GitHub's public tarball of `repo@ref`, with no git and no credentials. A nightly build picks up upstream changes, so the site can break with no change to this repository. A failed build publishes nothing, and the live site stays as it was.
- **The navigation comes from the sources.** Each source's `mkdocs.yml` decides which pages exist and their order within a section, so a page added to an existing section upstream appears here with no change to this repository. `sources.toml` only arranges those sections under this site's tabs. The build stops if any page of any source is left out of every tab, so a new upstream section cannot go missing without anyone noticing.
- **A page's address is its path in its source.** Each source keeps a page in the folder of the section its nav lists it under (abt's Operate pages are in `abt/operate/`, rbt-local's Install pages in `rbt-local/install/`), so the address says where the page sits. Tabs and groups add nothing to an address. A page that moves upstream gets a redirect here from its old address.
- **Every page in a tab has the navigation on the left.** Guidance, Deploy RBT and Build Tiles look alike: their sections on the left, the page's own headings on the right. The feature guide hides the navigation on its home page, which is the front page of its own site, and the build takes that out. Only this site's home page, written here, hides the navigation, the headings and the path.
- **Guidance has two sections.** The BTIS comes first, then Features. Features opens on the feature guide's home page and holds the feature table and the feature pages ("All features") and "Changes by version". The tab opens on its first page, the BTIS overview.
- **The BTIS is shown word for word.** The requirement is that nothing in the documents is modified or removed. So the converter draws Word's own heading and list numbers (which are not in the text), keeps Word's spacing, and leaves out only print layout (page numbers, line numbers and page breaks). CI compares every word, footnote and picture of the built pages with the Word files. The one repair is to link addresses that a mail filter rewrote with a `Blocked` prefix; their visible text is unchanged.
- **A volume is one page.** A reader scrolls through a whole volume as in Word, and the browser's find covers all of it. The navigation on the left lists the volume's chapters under it, and "On this page" on the right lists every heading. Each chapter and appendix has an anchor named as its page was (`#section-5`, `#appendix-a`): until December 2026 each was a page of its own, and those 43 addresses redirect to the anchors.
- **EMF figures are rendered once and committed.** Browsers cannot show EMF or WMF, so each is shown as an SVG that LibreOffice made, committed to `documents/btis/rendered/`. CI needs no LibreOffice.
- **A cover's banner and seal have no white round them.** They are JPEGs drawn on white: a white notch under the banner, white corners round the seal. On the dark scheme that white was a box, so each is shown as a PNG rendering in which the white that reaches the picture's edge is transparent, made once by `scripts/clear_white.py` and committed beside the EMF renderings. It is the one change to a picture. White inside a picture is kept, and over white a rendering shows as the picture does. Every other picture is drawn on white, as on the printed page.
- **Zensical is pinned.** `rbt.css`, `buttons.js`, `tab-line.js` and the feature guide's `guide.js` depend on the theme's markup and script.
- **The look is the RBT brand, Lifted Tile** (draft 0.1, December 2026). Graphite does the work, and amber marks the one thing that is selected or primary.
  - Release Amber `#F2A900` does not pass contrast as text on light backgrounds, so on light it is only a fill, and amber text is Amber Text `#8A5A00`. That is why the light scheme's accent and link colours are `#8A5A00` and the dark scheme's are `#F2A900`.
  - The header is graphite in both schemes, so what the theme and `guide.js` put in it (search, the scheme switch, the version menu) is always drawn as on dark.
  - The logo is an inline SVG, not an image, so its tiles can take the colour of where they sit: light on the header, graphite or light in the phone menu. Only the lifted tile is fixed amber. The favicon is the brand sheet's 16px "A" variant, and turns its tiles light under `prefers-color-scheme: dark`.
  - The fonts are served from the site, not a font service, and only the faces the brand uses: IBM Plex Sans 400, 400 italic, 500, 600 and 600 italic, and Mono 400 and 500. Bold draws with the 600 face, the brand's heaviest.
- **The site works where form inputs are refused.** On a .mil network (2026-12-18), a web isolation service opened the site read-only: readers could press buttons, but a radio input could not be changed, so the home page map's style labels did nothing. The map's script now swaps them for buttons, which were confirmed to work on those machines the same day. Much of the theme is form inputs too (see [Controls without form inputs](#controls-without-form-inputs)), so `buttons.js` makes those work by a button press as well. That part is not yet confirmed on that network. With scripting off, nothing is changed and the theme works as it always has.
- **Typing is not worked around.** The search box and the feature table's filter are text inputs. If a network blocks typing into the site, that is its security control at work. The remedy is the network's administrators allowing the site, not capturing keystrokes to feed the inputs.
- **The home page map is a picture until asked.** Still images show every style with no script. The live map loads its library and asks the tile server for anything only after "Explore the map" is pressed, so viewing the home page requests nothing from either.
- **The line under an in-page tab is measured again when the fonts arrive.** See [The line under a tab](#the-line-under-a-tab).
- **The rules for a part load with its files.** CLAUDE.md is read in every session, so it holds only what applies to any change. A rule about one part (the converter, the look, the home page map) is in `.claude/rules/`, scoped by `paths` to the files it bears on, so it is in front of an agent when it opens one of them and costs nothing otherwise. This file is read on demand: each rule file names the section behind its rules.

## How the build works

### Pipeline

`sources.toml` → `assemble.py fetch` → `assemble.py render` → `assemble.py build` → `zensical build` → `check_links.py` → `docx_pages.py check` → `check_tabs.mjs`

- **fetch** downloads each source as GitHub's tarball of `repo@ref` into `.sources/<repo-name>/` and writes `.source.json` (repo, ref, commit sha) into it. A download that fails is tried again over about two minutes (`RETRY_WAITS`, with a line printed for each try), except on 401, 403 and 404. Paths in `KEEP` (the feature guide's rendered maps, build manifest and `node_modules`) are carried over from the previous checkout, so a re-fetch does not throw away 15 minutes of rendering.
- **render** runs the feature guide's own tooling inside its checkout (`npm run render`, then `tools/pages.py`), which makes its Markdown pages and `mkdocs.yml`. The first run takes about 15 minutes; later runs redraw only what changed. `build` fails with a pointer to `render` if this has not been done.
- **build** does everything else, per source: copies its pages to `docs/<mount>/`, rewrites each Markdown file (see [Per-page rewrites](#per-page-rewrites)), builds the navigation, and writes `.build/build-info.md`, the "Built … from" line on the home page. It also turns each `[documents]` table's Word files into pages.

Problems the person running the build can fix are raised as `AssembleError`, with a message that says what to do, and `main()` reports them as `error: ...` with no traceback.

### Source kinds

Each source in `sources.toml` has a `kind` that maps to a function in `KINDS` (`_abt`, `_rbt_local`, `_feature_guide`). Each returns the folder of pages as that source publishes them, the text of its `mkdocs.yml`, and an `origin(page)` function giving the path in the source repository that a page was made from, for the Source line. `_rbt_local` runs that repository's own `scripts/prepare_pages.py` first, which turns `README.md` into `index.md` and `CHANGELOG.md` into `release-notes.md`.

### Navigation

`[[tabs]]` in `sources.toml` lists the site's tabs in order. A tab is either one page (Home) or an optional `index` (the page it opens on) and `items`. An item is a selector, such as `"abt:Operate > Troubleshooting"`, or a table with `select` and optionally `as` (another title) and `except` (titles inside the section to leave out, to place them elsewhere). An item can also be a group, `{ title, index, items }`: a section of this site's own around entries from any source. A tab or group with no `index` opens on its first page.

`build_nav` places every selected entry under its source's mount, then checks that every page in every source's nav, and every document's, was placed. A selector that matches nothing (an entry renamed or removed upstream) also stops the build. The result is written into `zensical.toml` between the `# >>> nav` and `# <<< nav` marker lines.

The BTIS is placed like a source. `[documents.btis]` lists the five Word files in `documents/btis/`, each with a `slug` (its folder, `volume-N`) and a nav `title`, plus the section `title`, the `mount`, and the `repo` and `ref` its Source lines point at. `build_documents` copies `documents/btis/index.md` (the overview) to `docs/btis/index.md`, converts each file into one page, `docs/btis/<slug>/index.md`, appends a Source line linking to the `.docx` on GitHub, and returns the nav (`documents_nav`: the overview, then one entry per volume), which is registered in `navs` and `mounts` like a source's. So the selector `"btis:Basemap Tile Interoperability Standard"` places it, and the every-page check covers it.

### Per-page rewrites

- `add_heading_ids` (rbt-local only): rbt-local's pages link to headings by GitHub's anchors, which keep a doubled hyphen where Zensical's collapse it. Each heading gets its GitHub anchor as an explicit `{ #id }`.
- `show_navigation`: takes `navigation` out of a page's YAML front matter `hide` list.
- `rewrite_site_links`: a link to a source's own site (`[links]`) becomes a relative link to the same page on this site, when that page exists here.
- `source_line`: appends the Source line.

The Markdown rewrites go through `_outside_code`, which skips fenced code blocks.

### How the BTIS pages are made

`scripts/docx_pages.py` reads a `.docx` with the standard library only (zipfile, ElementTree).

- **The page.** A volume is one page, `index.md`, made of parts in order (`split_parts`): the front matter (cover, contents, lists of figures and tables, revision history), then each chapter and appendix. Section 0 is the cover when the document has a section break. A chapter starts at a body heading numbered at the first level of its list, or titled "Appendix X", no deeper in the outline than the first chapter. Its heading is an h2 whose anchor is `section-<n>` or `appendix-<x>`; Word's own id for it (`_Toc…`) is kept in a `<span id>` inside the heading. A chapter anchor that is already an id in the document stops the conversion with a `ConvertError`. The page's one h1 is the volume's title, and the theme leaves a leading h1 out of the page's contents, so the contents' first level is the front matter's headings and the chapters. Footnotes are written at the end of the part that holds them. A heading with nothing but its number (Vol 4 has one) is drawn as a paragraph, not a heading.
- **The chapters on the left.** The theme writes the page's own contents (`partials/toc.html`) into the navigation under the active page (`partials/nav-item.html`) and hides it with `.md-nav--primary .md-nav__link[for=__toc] ~ .md-nav`. On a volume's page, found by `.md-main__inner:has(.md-content .btis)`, `rbt.css` shows it again at 76.25em and wider, where the navigation is a sidebar, with only its first level. The theme's script tracks every `[data-md-component=toc]`, so this copy marks the heading in view as the right column does, and `:has(.md-nav__link--active)` marks the chapter whose subsection is in view. A browser without `:has()` shows the right column only. On a narrow screen the theme's floating "On this page" button lists every heading.
- **Numbers.** Word draws heading and list numbers; they are not in the text. `Numbering` keeps a counter per abstract list. A `startOverride` restarts the list at the first paragraph of that `num`. Levels above the one used that the list has not used yet count as used once. In Vols 3 to 5, "1.1 Purpose" uses the heading list's second level under an "Introduction" numbered by another list, and the next heading is "2 Scope", as Word and LibreOffice draw it. Labels go in `<span class="btis-label">`. They were checked against LibreOffice's own text export of all five volumes (`soffice --headless --convert-to txt`): 1160 labels, no difference.
- **Spacing.** Each paragraph keeps Word's space before and after (`--btis-before`, `--btis-after`; none under `contextualSpacing`). A run of empty paragraphs is not written, but marks the next block `btis-gap`, a line's space. Page numbers, line numbers (Vols 2 to 5 print them in the margin) and page breaks are print layout and are not reproduced.
- **Text Word draws itself.** Text boxes: only `mc:Choice` is read, never `mc:Fallback`, which repeats it. Fields: the saved result is shown, the instruction is not. Floating drawings in one paragraph are ordered by their vertical offset (`_stack_floats`): Figure 2's caption in Vols 1 and 2 is a text box anchored before the picture it stands under.
- **The seal on a cover.** Word floats it at the left of the page, over the paragraph that holds the identifier at the right: a `wp:anchor` set from the page's left edge, with no wrapping. `float_left` finds a cover's picture that floats in the left half of its page (the width and left margin are the cover section's, `_page`), with the text beside it, and `_left_floats` writes it as a `span.btis-float` in the paragraph, which `rbt.css` floats left; the lines after the next gap start below it (`clear`). Pictures Word sets at one place share a `btis-float` and lie on one another there, as in Word: Vol 2's cover has the seal twice, the second anchored inside the identifier. Only on a cover: a float in the body would run into what follows it.
- **Markdown.** The running header and the title come first, then the whole body in one `<div class="btis" markdown>`. Headings are Markdown (`## <span class="btis-label">6</span> Title { #section-6 }`, `### … { #_Toc… }`), so the theme's "on this page" and search see them; everything else is raw HTML, one block per line. Text in headings is written with every Markdown character as a numeric reference (`_escape_markdown`). Tabs are `&#9;`, because Markdown turns a literal tab into spaces. `.btis-p` has `white-space: pre-wrap`, so a paragraph's own spaces are kept.
- **JSON and XML.** The documents show them as ordinary paragraphs: Vol 1's Appendix B is one paragraph with no space in it, Vol 2's Appendix A is a line to a paragraph with no indent, and Vol 3's two layers are indented with spaces. `read_code` finds a run of paragraphs of the body's own flow that is one whole JSON object or array, or one XML element with what stands before it, and ends where a paragraph does; `Converter.code_block` writes the run as one block in the theme's code markup (`<div class="btis-code language-json highlight"><pre><code>`), its tokens in the theme's classes (`nt`, `s2`, `na`, …), so it takes the theme's colours and its copy button. Lines the document has are kept; code on one line gets a line to a member or element. Each line is a `span.btis-code__line` with its depth in `--btis-depth`, and `rbt.css` draws the indent. Nothing is added to the text, because the fidelity check counts words: where the document has white space between two lines, one newline is written between their blocks (as `&#10;`, so the block stays one line of the page), where `code`'s `white-space: normal` keeps it from drawing or copying as a second break; where it has none, the break is only the block. A colon with no space after it gets `btis-code__colon`, which draws one. Runs keep their formatting (Vol 3 highlights lines the text refers to), links and bookmarks. A list item, a heading, a paragraph with a picture or a footnote mark, and anything in a table are never taken. XML is read as written, not validated, so an excerpt with undeclared prefixes still counts.
- **Links.** Internal links (`w:anchor`, and `REF` or `PAGEREF` with `\h`) are written as `@@a:<bookmark>@@` and resolved to `#bookmark` on the same page. A link to a bookmark the document does not have is kept as text with no `href`, and printed. External addresses with a mail filter's `Blocked` or `BLOCKED` prefix are repaired (`repair_url`), and `convert()` returns the repairs.
- **Pictures.** Copied from `word/media/` to `docs/btis/<slug>/media/`. An EMF or WMF is shown as `documents/btis/rendered/<sha256 of the EMF>.svg`. A new EMF with no rendering stops the build with a `ConvertError` (an `AssembleError` in `build`), unless `soffice` is installed, when it is rendered (`render_vector`). LibreOffice draws the picture on an A4 page, so the rendering is cut to the picture's own bounding box (`crop_svg`). A picture of any other kind that has a rendering, `<sha256 of the picture>.png`, is shown as it, with `btis-img--clear`, which takes away the white it would be drawn on: a cover's banner and seal (`rendering`). A picture with none is shown as it is, so a new banner or seal needs `scripts/clear_white.py` run again. That script reads each document's cover pictures (`cover_pictures`), and `clear_white` makes white joined to the picture's edge through white fully transparent, and gives each pixel beside it the opacity and colour that show the same over white, so no light fringe is left on a dark page. It needs Pillow to read a JPEG, which the build does not. Pictures in tables and on the cover get `off-glb`, so the lightbox leaves them alone.
- **Colours.** Black, auto and the documents' near-black greys take the theme's text colour. Word's link blues take the link colour (`.btis-c-link`, Amber Text on light). Highlights keep Word's colours with graphite text in both schemes, because the text names them ("highlighted in green").
- **Look.** The `BTIS documents` section at the end of `rbt.css`. Indents come in as `--btis-left` and `--btis-hang`, capped at 30vw so a deep indent does not overrun a phone. Tables keep Word's column widths (`table-layout: fixed`) with a 32rem minimum, narrower than the page on a desktop, and scroll sideways inside `.btis-table`.

### The checks

- **pytest** (`tests/`) covers only the pure functions (nav building, TOML writing, slugging, link rewriting, the navigation rewrite, the link checker) and `_download`'s retries, with `urlopen` replaced and the sleep passed in, plus `docx_pages.py` on small Word files each test writes into `tmp_path` (numbering, the chapters and their anchors, escaping, tables, text boxes, fields, link repair, footnotes, JSON and XML, cutting a rendering to its picture, a cover's floating pictures, a picture shown as its rendering, and the fidelity check's two readers), and `clear_white.py` on pictures written a pixel at a time. No test touches the network or waits. `fetch`, `render` and `build` are exercised by the workflow.
- **`zensical build --clean --strict`** fails on a broken Markdown link or a missing page.
- **`check_links.py`** reads the built HTML in `site/`, not Markdown, and resolves absolute links against the path in `site_url` (`/`). It covers what Zensical's own check does not: raw HTML links, and anchors in pages copied from the sources.
- **`docx_pages.py check [site]`** is the fidelity check. `docx_words` reads each `.docx` without the converter (skipping `mc:Fallback`, deleted text, field instructions and hidden runs). `_PageWords` reads the text inside `div.btis` of the volume's built page, leaving out `.btis-label` and the theme's permalinks. Body words, footnote words and picture checksums must match exactly.
- **`check_tabs.mjs`** checks the tab sets in pages in a browser (see [The line under a tab](#the-line-under-a-tab)). It uses the Playwright and Chromium installed for the feature guide's renderer (`.sources/RBT-Public/feature-guide/node_modules`), so it adds no dependency here.

`hero-map.js` has no automated test. `buttons.js` has only what `check_tabs.mjs` checks of it on the tabs in a page. Both are checked in a browser by hand (`.claude/rules/browser-checks.md`).

## The home page map

The map in `docs/index.md` works at two levels.

- **No script.** Six radio inputs (`#rbt-style-<name>`) and six still images in `docs/assets/hero/`. `rbt.css` shows the image of the checked input with sibling selectors, which is why the inputs come first in the markup; `order` lays them out beside their labels, so a browser scrolling to the focused input stays at the labels. Unchosen images are `display: none` and `loading="lazy"`, so with scripting on they are not downloaded until chosen (a browser with scripting off ignores `loading="lazy"` and fetches all six). Each image has `off-glb`, which keeps the lightbox from opening it on a click.
- **`docs/assets/hero-map.js`.** It puts a `<button>` in the place of each style's label and removes the radio inputs. It marks the chosen button with `aria-pressed` and the chosen image with `rbt-sheet__img--on`, which `rbt.css` draws as its `:checked` rules do; with the inputs gone, those rules match nothing. It adds "Explore the map", which loads MapLibre GL JS from `docs/assets/vendor/maplibre-gl/` on the first click and draws the chosen style from the tile server. It keeps the zoom and scale line and the kilometre and mile scale bars (`--rbt-km`, `--rbt-mi`) true to the frame's width and, once the map is live, keeps those, the corner coordinates and the "RBT viewer" link true to the view. The 1:n is the true scale at the map's centre for a CSS pixel of 1/96 inch, not the feature guide's nominal scale for each zoom level. The script runs on every page through `document$`, and removes its map when the page is left.

The script reads the view and the styles only from the figure's `data-server`, `data-center` and `data-zoom` and, for each input, its `value` (the tile server's style id), its `id` (`rbt-style-<name>` names the image `.rbt-sheet__img--<name>`) and its label's text, so a new style needs no change to the script. The no-script page states the same view in fixed text. The still images are the tile server's own render of that view: `<server>/styles/<ID>/static/<lng>,<lat>,<zoom + 1>/480x300@2x.webp`, because its static endpoint counts zoom one higher than MapLibre does. The 480 is `STILL_WIDTH` in `hero-map.js`, which opens the live map on the same ground as the image where the frame is at least that wide.

MapLibre is pinned to the version the tile server's viewer runs. `VERSION.txt` beside it records the release and checksum.

## Controls without form inputs

The isolation service refuses every form input, and much of the theme is form inputs. The light and dark switch, the menu and its sections, search and "on this page" below about 1220px, and the tabs in a page are each a hidden checkbox or radio input switched by a `label[for]`. The feature guide's version menu is a `<select>` that `guide.js` builds. `docs/assets/buttons.js` makes all of these work by a button press. Known from that network: script-made buttons work, and changes to attributes show (the home page map). Not yet confirmed there: these controls.

- **Switches.** For each `label[for]` whose control is a checkbox or radio input, the script appends `<button class="rbt-press" tabindex="-1" aria-hidden="true">` and gives the label the class `rbt-switch`; `rbt.css` stretches the button over the label and draws nothing. One capturing `click` listener on the document takes a click anywhere in such a label: it cancels the label's own switching, sets `input.checked` (a disabled input accepts that from a script) and dispatches the `change` event the theme's script waits for. It also keeps each input's `checked` attribute in step with its state. The inputs stay, because the theme's CSS and script read them.
- **Version menu.** The script hides `guide.js`'s `label.rbt-version-menu` and adds `.rbt-version-buttons` after it: a button that says the version, and a list of buttons under it. A pick sets the `<select>`'s value and dispatches `change`, so `guide.js` stores and applies the choice as before. If the feature guide renames `select.rbt-version` or `.rbt-version-menu`, the script quietly does nothing, and the drop-down shows again.
- **Scripting off.** Nothing here runs, and the CSS matches nothing. The theme's labels work as they always have.

Where it leans on the pinned theme:

- The theme listens for `change` on the palette inputs, the tab inputs and `[data-md-toggle=search]`.
- The theme links same-named tabs by marking a label `data-md-switching` and calling `input.click()`, which a refused input ignores. The script sets the inputs whose labels still carry the mark.
- The theme closes the menu by `input.click()` on `[data-md-toggle=drawer]`. The script closes it on each page and on `hashchange`.
- The theme wraps a tab label's text in a link that calls `label.click()`. The script leaves a click on a label's own link or button alone. That also keeps the logo link in the menu's title working, which `rbt.css` raises above the press button.
- `:where(.rbt-switch)` makes a label `position: relative` only where the theme sets no position (the menu's overlay is fixed, its titles sticky). If the theme ever set one of these labels back to `static`, its button would spread over the nearest positioned ancestor and take every click there.

## The line under a tab

`docs/assets/tab-line.js` leans on how the pinned theme draws the line under the chosen tab of a tab set. The theme's script sets `--md-indicator-x` and `--md-indicator-width` on each `.tabbed-set`, in px, from the `offsetLeft` and `offsetWidth` of the checked input's label. It measures when a tab is chosen, and when the set changes size or comes into view, but not when a label changes width. The fonts are served with `font-display: swap`, so a label measured in the fallback font narrows when IBM Plex Sans 500 arrives, and the line stayed about 5px too wide until a tab was pressed. `tab-line.js` sets the same two properties the same way on `loadingdone` and, on each page, on `document.fonts.ready`. The theme's own writes still replace them.

`check_tabs.mjs` picks its pages from `site/`: the first feature page with two or more tab sets, the next feature page with tabs, and the first page with tabs outside the feature guide (abt's Norway walkthrough). It stops with an error if the feature guide has none. It serves `site/` on 127.0.0.1 and lets no request leave the machine. It holds back IBM Plex Sans 500 until the theme has drawn the line and every other font is in, releases it, and requires the line to match the chosen label within 1px: at 1440px and 390px wide, in both schemes, with a remembered tab, and on a page reached by instant navigation. Holding the font, not delaying it by a fixed time, is what keeps the check from depending on the machine's speed.

Each of those cases runs again with `tab-line.js` blocked, where the theme must not measure the line again once the font is in. In at least one of them the line must stay visibly wrong, so a pass cannot come from a run that no longer shows the problem. Not every case need look wrong: on a GitHub runner the fallback for IBM Plex Sans is Liberation Sans, in which a short label such as "Overlay" is within 1px of its width in Plex.

The check also requires the tabs to behave the same with and without `tab-line.js` (pressing tabs, linked tabs, a remembered tab after a reload and on another page, back, and the arrow keys), normally and with every form input disabled. It checks the two `buttons.js` guards on the tab labels, and that with scripting off the labels still switch the tabs. It never runs with `buttons.js` left out.

## Language

**Releasable Basemap Tiles (RBT)**:
The program and its map products: vector basemaps that can be released to coalition partners.
_Avoid_: "RBT" for this repository (it is "the docs repository" or "this site")

**Source**:
One of the three repositories in `[sources]` in `sources.toml` (feature-guide, rbt-local, abt), fetched at its `ref` into `.sources/<repo-name>/`.
_Avoid_: "source" for the Source line, or for a page's Markdown

**Kind**:
The function in `KINDS` that knows where a source keeps its pages and its `mkdocs.yml`, and which file a page was made from.

**Mount**:
The folder under `docs/`, and the path on the site, that a source's or document's pages go under: `feature-guide`, `rbt-local`, `abt`, `btis`.

**Document**:
A Word file kept in this repository and turned into pages, listed under `[documents]` in `sources.toml`. Today only the BTIS volumes.

**BTIS**:
The NSG Basemap Tile Interoperability Standard, NGA.STND.0081.
_Avoid_: "the spec" (the feature guide's DPS are specifications too)

**Volume**:
One of the five BTIS documents, one page at `/btis/volume-N/`: 1 Basemap Tile Package, 2 Basemap Tile Service, 3 Topographic Style Maps, 4 The Overlay Style, 5 Dark Style Maps.

**Chapter**:
A chapter or appendix of a volume: a part of its page, with an anchor (`#section-<n>`, `#appendix-<x>`) and an entry in the navigation on the left.
_Avoid_: "chapter page" (each was a page until December 2026; their addresses now redirect to the anchors)

**Label**:
A heading or list number that Word draws and the converter reproduces, in `span.btis-label`. Not part of the document's text, so the fidelity check leaves it out.

**Fidelity check**:
`docx_pages.py check`: every word, footnote and picture of a volume's built page against its Word file.

**Rendering**:
A file in `documents/btis/rendered/` shown in a picture's place and named by the picture's sha256: an SVG that LibreOffice made from an EMF figure, or a PNG of a cover's banner or seal with the white round it transparent.

**Feature guide**:
RBT-Public's guide to how each map feature is drawn in the Topographic, Dark and Overlay styles, the zoom levels it appears at, and the DPS it follows. On this site: Guidance › Features.

**Feature page**:
One feature guide page per map feature, under `/feature-guide/features/` (Bridge, Road, ...). Listed under Guidance › Features › All features.

**DPS**:
An NGA Data Product Specification (TM, JOG, TPC, ...), which each feature's portrayal follows.

**Version menu**:
The RBT version picker (`select.rbt-version`) that `guide.js` puts in the header of the feature guide's pages. `buttons.js` adds its button form, `.rbt-version-buttons`.

**Tab**:
One of the site's top-level tabs: Home, Guidance, Deploy RBT and Build Tiles. Each is a `[[tabs]]` entry in `sources.toml`.
_Avoid_: "tab" for the tabs inside a page (that is a Tab set)

**Group**:
A section of this site's own inside a tab, `{ title, index, items }` in `sources.toml`. Guidance › Features is one.

**Selector**:
`"<source>:<title>"` or `"<source>:<section> > <title>"`: names an entry of a source's nav, in `sources.toml`.

**Nav block**:
The `nav = [...]` between the `# >>> nav` and `# <<< nav` marker lines in `zensical.toml`, written by `assemble.py build`.

**Redirect**:
An entry in `[project.plugins.redirects.redirect_maps]` in `zensical.toml`: an old page path, and the page it moved to.

**Source line**:
The "Source: `<path>` in `<repo>`" link at the foot of each built page, to the file it was made from.

**Tab set**:
The tabs inside a page (`.tabbed-set`), such as a feature page's examples in each style, or abt's Norway walkthrough. What `tab-line.js` and `check_tabs.mjs` are about.

**Switch**:
A theme control made of a hidden checkbox or radio input and a `label[for]`: the light and dark switch, the menu and its sections, search and "on this page" on a narrow screen, and the tabs of a tab set.

**Press button**:
`button.rbt-press`, the invisible button `buttons.js` lays over each switch's label.

**Isolation service**:
The web isolation service on a .mil network that opened the site read-only on 2026-12-18: buttons could be pressed, form inputs could not be changed.

**Still image**:
The tile server's static render of the home page view in one style, in `docs/assets/hero/`. What the home page shows before "Explore the map".

**Live map**:
The MapLibre map that "Explore the map" loads on the home page.

**RBT viewer**:
The tile server's own map page, `tileserver.releasablebasemaptiles.io`.

**Lifted Tile**:
The RBT brand: its colours, type, corners and mark.

**Release Amber**, **Amber Text**:
`#F2A900`, the brand's amber, a fill on light backgrounds and text on dark; and `#8A5A00`, the amber used for text on light.

## Relationships

- Each **Source** has one **Kind** and one **Mount**. Its `mkdocs.yml` nav lists its pages and their order.
- Each **Tab** places entries of the sources' and documents' navs by **Selector**, directly or inside a **Group**. Together the tabs must place every page.
- A page's address is its **Mount** plus its path in its **Source**. **Tabs** and **Groups** add nothing to it, and moving a page between them changes no address.
- Each **Volume** is one Word file, made into one page (`index.md`): its front matter, then one **Chapter** per chapter and appendix. The **Fidelity check** compares them.
- The **Feature guide** is one **Source**, shown as the Features **Group** of the Guidance **Tab**. Its **Version menu** shows only on its own pages.
- Each style on the home page is a radio input, a **Still image** and a label with no script; a button with the script; and a style of the **Live map** after "Explore the map".
- Each **Switch** gets one **Press button** from `buttons.js`.

## Example dialogue

> **Dev:** "abt renamed its Operate section to Run, and tonight's build failed. Can I fix the nav in `zensical.toml`?"
> **Maintainer:** "Not by hand: the **Nav block** is written by `assemble.py build`. Change the **Selector** in `sources.toml` from `abt:Operate` to `abt:Run`, run the build, and commit the regenerated block. If abt moved the pages to another folder as well, their addresses changed, so add each old path as a **Redirect**."

> **Dev:** "`check_tabs.mjs` failed. Did my change to the Guidance tab break it?"
> **Maintainer:** "Unlikely: it checks the **Tab sets** inside pages, not the site's **Tabs**. Look at what changed in `tab-line.js`, `buttons.js`, `rbt.css` or the Zensical version."

## Flagged ambiguities

- "tab" is used for the site's **Tabs** (Home, Guidance, ...) and for the **Tab sets** inside pages. `tab-line.js`, `check_tabs.mjs` and the "tabs in a page" in `buttons.js` are about tab sets.
- "source" is used for a **Source** repository, the **Source line** under a page, `.sources/` (where sources are fetched), and a page's Markdown.
- "front matter" is used for a volume's front matter (cover, contents, lists of figures and tables, revision history: the start of its page) and for a Markdown page's YAML header (`hide`, `title`), which `show_navigation` edits.
- "section" is used for a section of the navigation, a Word section (section 0 is the cover), and a volume's chapters (`#section-<n>`).
- "render" is used for `assemble.py render` (the feature guide's map images and pages), a **Rendering** of an EMF figure or a cover picture, the tile server's static render (a **Still image**), and MapLibre drawing the **Live map**.
- "feature" is used for a map feature (a **Feature page**), Guidance › Features, and `theme.features` in `zensical.toml` (`navigation.tabs`, `content.tabs.link`, ...).
- "guide" is used for the **Feature guide**, its `guide.css` and `guide.js`, the Guidance tab, and rbt-local's install guides.
- "index" is used for a tab's or group's `index` (the page it opens on), any `index.md`, and the theme's `navigation.indexes`.
- "build" is used for `assemble.py build`, `zensical build`, a run of the CI workflow, `.build/` (the build-info line) and `feature-guide/build` (the renderer's manifest). The built site is `site/`.
- "version" is used for an RBT version (the **Version menu**), a BTIS volume's version, and the pinned versions of Zensical, MapLibre and the fonts.
- "map" is used for the home page's map (**Still images** and the **Live map**), the feature guide's map images (`docs/feature-guide/maps/`), and the **RBT viewer**.
