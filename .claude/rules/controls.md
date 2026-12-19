---
paths:
  - "docs/assets/buttons.js"
  - "docs/assets/hero-map.js"
  - "docs/assets/tab-line.js"
  - "docs/assets/rbt.css"
  - "docs/index.md"
  - "docs/assets/hero/**"
  - "docs/assets/vendor/maplibre-gl/**"
  - "scripts/check_tabs.mjs"
---

# Controls and the home page map

Background in CONTEXT.md: [The home page map](../../CONTEXT.md#the-home-page-map), [Controls without form inputs](../../CONTEXT.md#controls-without-form-inputs) and [The line under a tab](../../CONTEXT.md#the-line-under-a-tab). Read the one for the file being changed first.

## Controls and form inputs

- With scripting, no control may depend on a form input: make a new control a `<button>`, or a `label[for]` on a checkbox or radio input, which `buttons.js` picks up with no change.
- Do not capture keystrokes to work around a network that blocks typing into the search box or the feature table's filter.

## Keep in step

- **A change of the home page map's view** means changing, in `docs/index.md`, the figure's `data-center` and `data-zoom`, the four corner coordinates, the zoom and scale line (`data-rbt-zoom`, the scale at the still image's own 480px), both scale bars' labels and their `aria-label`, and the viewer link's `href`; in `rbt.css`, the `--rbt-km` and `--rbt-mi` fallbacks; and new still images, made as [The home page map](../../CONTEXT.md#the-home-page-map) describes.
- **A seventh map style** needs an input, a still image and a label in `docs/index.md`, and a line in each of `rbt.css`'s sibling selector lists for the styles. Keep the inputs first in the markup, and keep `off-glb` on each image. `hero-map.js` needs no change.
- **MapLibre** stays at the version the tile server's viewer runs. Replace all five files and `VERSION.txt` together, and check the home page in a browser.
- **`check_tabs.mjs`** uses the feature guide's Playwright and Chromium. If the feature guide stops using Playwright, give the check its own.

A change to `hero-map.js`, the home page markup, the MapLibre version, `buttons.js` or its rules in `rbt.css` needs a check in a browser: see `browser-checks.md`, which loads with the same files.
