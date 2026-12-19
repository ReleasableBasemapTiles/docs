---
paths:
  - "docs/assets/buttons.js"
  - "docs/assets/hero-map.js"
  - "docs/assets/rbt.css"
  - "docs/index.md"
  - "docs/assets/vendor/maplibre-gl/**"
  - "scripts/docx_pages.py"
  - "requirements.txt"
---

# Checks in a browser

No automated check covers these. Check them in a browser (`zensical serve`):

- **`hero-map.js`**, after changing it, the home page markup or the MapLibre version: normally, with scripting off, and with every `input` on the page disabled. Nothing from the map library or the tile server may be requested before "Explore the map" is pressed.
- **A volume's page**, after changing its rules in `rbt.css` or how the converter writes headings: at 1440px, the volume's chapters show under it on the left, a chapter there leads to its heading, and the chapter in view is marked while scrolling, also inside a subsection; with scripting off, the list and its links still work.
- **`buttons.js`**, after changing it, its rules in `rbt.css`, the Zensical version or the feature guide's version menu: normally, with scripting off, and with every `input`, `select` and `textarea` disabled. For each control the result must be the same as without the script. Two checks catch the dangerous failures: at the middle of every drawn switch label, the top element is its `.rbt-press`; and no `.rbt-press` is bigger than its label. `check_tabs.mjs` covers part of this, for the tabs in a page only.
