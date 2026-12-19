---
paths:
  - "docs/assets/rbt.css"
  - "docs/assets/logo.svg"
  - "docs/assets/favicon.svg"
  - "docs/assets/vendor/ibm-plex/**"
  - "overrides/**"
  - "overrides/.icons/**"
  - "zensical.toml"
---

# The look

Background: the Lifted Tile entries under [Design decisions](../../CONTEXT.md#design-decisions) in CONTEXT.md. Read them before changing the look.

- Release Amber `#F2A900` is a fill on light backgrounds, never text. On light, amber text is Amber Text `#8A5A00`. The brand's tokens are at the top of `rbt.css`.
- The header stays graphite in both schemes: `rbt.css` sets the night palette on `.md-header` itself.
- The logo is `overrides/.icons/rbt/mark.svg`, inlined by `theme.icon.logo = "rbt/mark"` with `custom_dir = "overrides"`. Its seven tiles have no fill and take `currentcolor`; only the lifted tile is fixed amber. `docs/assets/logo.svg` is the standalone master and is not used by the theme.
- `theme.font` stays `false`. IBM Plex Sans and Mono come only from `docs/assets/vendor/ibm-plex/ibm-plex.css`, and `rbt.css` names them in `--md-text-font` and `--md-code-font`. Replace the font files, the CSS, both licences and `VERSION.txt` together.
- `extra_css` loads `guide.css` from the copied feature guide, then `ibm-plex.css`, then `rbt.css` last, to adjust the others. In `extra_javascript`, `buttons.js` is last: it needs the version menu `guide.js` builds, and it must run after `hero-map.js` has removed the map's own inputs.
