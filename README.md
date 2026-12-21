# RBT documentation site

One site for the Releasable Basemap Tiles documentation, published at
<https://releasablebasemaptiles.io/>.

Most pages are not written here. They are pulled from three repositories each
time the site is built, so each page is still edited where it has always lived:

| Section of the site | Comes from | Path in the site |
|---|---|---|
| Guidance: the feature guide | [RBT-Public](https://github.com/ReleasableBasemapTiles/RBT-Public), `feature-guide/` on the `feature-guide` branch | `/feature-guide/` |
| Guidance: the Basemap Tile Interoperability Standard (BTIS) | The five volumes' Word files in this repository, `documents/btis/` | `/btis/` |
| Deploy RBT | [rbt-local](https://github.com/ReleasableBasemapTiles/rbt-local), `README.md`, `CHANGELOG.md` and `docs/` on `main` | `/rbt-local/` |
| Build Tiles | [abt](https://github.com/ReleasableBasemapTiles/abt), `docs/` on `main` | `/abt/` |

Every page ends with a link to the file it was made from. To change a page,
edit that file in its own repository. The site picks the change up on its next
build. The BTIS pages are made from the Word files: see
[Update a BTIS volume](#update-a-btis-volume).

## What is in this repository

| File | What it is for |
|---|---|
| `sources.toml` | The three sources (repository and branch), the documents kept here, and which tab each of their sections goes under |
| `scripts/assemble.py` | Fetches the sources, copies their pages into `docs/`, and writes the navigation into `zensical.toml` |
| `documents/btis/` | The five BTIS volumes as Word files, the BTIS overview page (`index.md`), and renderings shown in a picture's place (`rendered/`): the volumes' EMF figures as SVG, and each cover's banner and seal with the white round them transparent |
| `scripts/docx_pages.py` | Turns each Word file into pages, and checks the built pages against the Word files word for word and picture for picture |
| `scripts/clear_white.py` | Makes the renderings of a cover's banner and seal, run by hand when a volume's cover pictures change |
| `scripts/check_links.py` | Checks every internal link, image and `#anchor` in the built site |
| `scripts/check_tabs.mjs` | Checks the tabs in a page in a browser: the line under the chosen tab when its typeface arrives late, and that the tabs work as before |
| `zensical.toml` | Site settings for [Zensical](https://zensical.org). The `nav` block between the marker lines is generated |
| `docs/index.md`, `docs/assets/` | The home page, the brand's colours (`rbt.css`), the logo and the favicon |
| `docs/assets/vendor/ibm-plex/` | The brand's typefaces, IBM Plex Sans and Mono, served from the site |
| `overrides/.icons/rbt/mark.svg` | The RBT mark as the theme draws it in the header |
| `docs/assets/hero-map.js`, `docs/assets/hero/`, `docs/assets/vendor/maplibre-gl/` | The home page's map: the script that makes it live, the still image of each style, and the map library |
| `docs/assets/tab-line.js` | Keeps the line under the selected tab in a page the width of its label when the typeface arrives after the page is drawn |
| `docs/assets/buttons.js` | Makes the light and dark switch, the menu, the tabs in a page and the feature guide's version menu work on networks that refuse form inputs |
| `.github/workflows/docs.yml` | Builds, checks and publishes the site |
| `tests/` | Tests for the three scripts |
| `CLAUDE.md`, `.claude/rules/`, `CONTEXT.md` | For coding agents: the working rules, the rules for each part of the repository, and the background and vocabulary behind them |

`docs/abt/`, `docs/rbt-local/`, `docs/feature-guide/`, `docs/btis/` and
`.sources/` are made by the build and are not committed.

## When the site is rebuilt

- On every push to `main` of this repository
- Every night at 07:17 UTC, to pick up changes in the three sources
- By hand:

  ```bash
  gh workflow run docs.yml -R ReleasableBasemapTiles/docs
  ```

A pull request builds and checks the site without publishing it, and attaches
it as the `docs-site` artifact.

A build that fails (a broken link, or the tile server being unreachable while
the feature guide's images are drawn) publishes nothing, and the site stays as
it was.

The site is served on the custom domain `releasablebasemaptiles.io`, set
under **Settings > Pages > Custom domain** with **Enforce HTTPS** on. Its DNS
is in Cloudflare, as GitHub's records with the proxy off (DNS only): four `A`
and four `AAAA` records on the bare domain, and `www` as a `CNAME` to
`releasablebasemaptiles.github.io`. GitHub redirects the old address,
<https://releasablebasemaptiles.github.io/docs/>, and `www` to it. `site_url`
in `zensical.toml` must name the same domain.

GitHub turns off scheduled workflows in a repository with no activity for 60
days. If the nightly build stops, turn it back on under **Actions > Docs >
Enable workflow**.

## Build it on your machine

You need Python 3.11 or later and Node.js 24.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/assemble.py fetch
```

Draw the feature guide's map images. The first run takes about 15 minutes and
needs to reach the public RBT tile server. Later runs redraw only what changed.

```bash
(cd .sources/RBT-Public/feature-guide && npm ci && npx playwright install chromium)
.venv/bin/python scripts/assemble.py render
```

Assemble the pages and preview the site at <http://localhost:8000/>:

```bash
.venv/bin/python scripts/assemble.py build
.venv/bin/zensical serve
```

Run the same checks as the workflow before you open a pull request:

```bash
.venv/bin/pytest -q
.venv/bin/zensical build --clean --strict
.venv/bin/python scripts/check_links.py
.venv/bin/python scripts/docx_pages.py check
node scripts/check_tabs.mjs
```

The last opens the built site in headless Chromium, with the Playwright that the
feature guide's renderer installed above. It takes about a minute.

`assemble.py build` rewrites the `nav` block in `zensical.toml`. If a source
has added, moved or removed a page, commit the change it makes.

## Change where a source comes from

Edit its entry in `sources.toml`. When the feature guide is merged into
RBT-Public's `main`, change one line:

```toml
[sources.feature-guide]
ref = "main"
```

## Add a page or section from a source

A new page inside a section that is already listed in `sources.toml` appears
on its own. A new top-level section in a source's navigation has no tab yet,
so the build stops and names it. Add it to the `items` of a `[[tabs]]` entry
in `sources.toml`:

```toml
[[tabs]]
title = "Build Tiles"
items = ["abt:Overview", "abt:New section"]
```

## Update a BTIS volume

The BTIS pages under **Guidance** are made from the Word files in
`documents/btis/` each time the site is built. Nothing in them is written by
hand, and nothing in the documents is reworded or left out.

To publish a new version of a volume:

1. Put the new `.docx` in `documents/btis/` and delete the old one.
2. Change its `file` under `[documents.btis]` in `sources.toml` to the new name.
   Its `slug` decides its address (`/btis/volume-3/`): keep it.
3. Update the volume's row in `documents/btis/index.md`: identifier, version
   and date.
4. Build the site. If the volume has a new EMF figure, which browsers cannot
   show, the build stops and says to render it. With LibreOffice installed,
   `assemble.py build` renders it into `documents/btis/rendered/` itself;
   commit the new `.svg`.
5. Run `python scripts/clear_white.py` (it needs Pillow: `pip install pillow`).
   If the volume's banner or seal is a new picture, it writes a `.png` into
   `documents/btis/rendered/` with the white round it transparent, so it sits
   on the site's dark scheme; commit it and build again. It says so when there
   is nothing to do.

Each volume is one page: its cover, contents, lists of figures and tables, and
revision history, then each numbered chapter and each appendix. The navigation
on the left lists the chapters, and the old address of each chapter's page
(`/btis/volume-3/section-6/`) redirects to its place on the volume's page
(`/btis/volume-3/#section-6`). Word draws some text itself, and the pages write
it out:
heading and list numbers, the words in text boxes, and the saved results of
fields (cross-references, figure numbers, the contents). What Word adds only
for print is left out: page numbers in footers, line numbers in the margin, and
page breaks. A run of empty paragraphs, which Word uses as spacing, becomes one
line's space.

The workflow's last check, `scripts/docx_pages.py check`, reads every word and
picture straight from each `.docx` and compares them, in order, with the built
pages. Any difference fails the build and is listed.

Some of the volumes' link addresses were rewritten by a mail filter, as
`Blockedhttps://…`. The pages link to the address without the prefix; the
text shown is the document's own.

## Change the home page map

The map on the home page is a still image of each style until a reader chooses
"Explore the map", which loads the map library and draws the live map from the
public tile server.

- The styles offered are the radio inputs in `docs/index.md`. Each has a still
  image in `docs/assets/hero/`, drawn by the tile server. For the Brown style:

  ```bash
  curl -o docs/assets/hero/brown.webp "https://tileserver.releasablebasemaptiles.io/styles/RBT-BROWN/static/-77.4565,38.9531,12/480x300@2x.webp"
  ```

  The `12` is the map's zoom level 11: the tile server's still images count
  zoom one higher than the live map does.
- `docs/assets/rbt.css` names each style where it shows the chosen image and
  marks the chosen button, so a new style is added there too.
- With scripting on, `docs/assets/hero-map.js` puts a button in the place of
  each style's radio input and label. Some networks open sites through a web
  isolation service that lets a reader press buttons but not change form
  inputs, and there the labels did nothing. A style added to `docs/index.md`
  gets its button without a change to the script.
- The map library, MapLibre GL JS, is kept in `docs/assets/vendor/maplibre-gl/`
  at the version the tile server's own viewer runs. `VERSION.txt` in that
  folder says which, and how to replace it.

## Networks that refuse form inputs

Some networks open sites through a web isolation service that lets a reader
press buttons and follow links but not change a form input. This was seen on a
.mil network in December 2026.

Much of a documentation site's chrome is form inputs. The theme's light and
dark switch, its menu on a narrow screen, and the tabs in a page are each a
hidden checkbox or radio button switched by its label, and the feature guide's
version menu is a drop-down. On such a network none of them responded.

`docs/assets/buttons.js` makes them work there:

- It lays a button over each of those labels and sets the input from the
  script, so the theme carries on as if the label had been clicked.
- It puts a button and a short list of buttons in the place of the version
  drop-down.

A reader with scripting off gets the theme's own controls, unchanged.

Typing is not covered: the search box, and the filter above the feature table.
If a network blocks typing into a site, that is its security control at work,
and the site does not work around it. The remedy is for the network's
administrators to allow the site.

After a change to the script, to the theme's version in `requirements.txt` or
to the feature guide's version menu, check these controls in a browser three
ways: normally, with scripting off, and with every `input` and `select` on the
page disabled.

## Compute impact

The site builds on GitHub-hosted runners in a public repository, which GitHub
does not charge for. A build takes about 5 minutes with the image cache warm
and about 20 minutes without it; the tab check in a browser is about a minute
of that. It uses no AWS resources.

The home page's live map reads styles and tiles from the public RBT tile
server, but only for a reader who chooses "Explore the map". A visit that does
not adds no request to that server.
