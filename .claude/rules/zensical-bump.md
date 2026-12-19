---
paths:
  - "requirements.txt"
---

# After a Zensical bump

Zensical is pinned in `requirements.txt`, because `rbt.css`, `buttons.js`, `tab-line.js` and the feature guide's `guide.js` depend on the theme's markup and script. A bump needs a visual check, the checks of `hero-map.js` and `buttons.js` in a browser (`browser-checks.md`, which loads with `requirements.txt`), and these:

- The theme still listens for `change` on the palette inputs, the tab inputs and `[data-md-toggle=search]`; links same-named tabs through `data-md-switching` and `input.click()`; closes the menu by `input.click()` on `[data-md-toggle=drawer]`; and wraps a tab label's text in a link that calls `label.click()`. `buttons.js` relies on each.
- The theme still writes the page's own contents into the navigation under the active page, hides it with `.md-nav--primary .md-nav__link[for=__toc] ~ .md-nav`, leaves a leading h1 out of it, and tracks every `[data-md-component=toc]`. The chapters on the left of a volume's page rely on each.
- The theme sets no `position: static` on a switch label. If it did, that label's press button would spread over the nearest positioned ancestor and take every click there.
- If the theme now measures the line under a tab again when fonts load, `check_tabs.mjs`'s control cases (run with `tab-line.js` blocked) fail and say so. Then delete `tab-line.js`, its line in `extra_javascript`, and those cases.

Background: [Controls without form inputs](../../CONTEXT.md#controls-without-form-inputs) and [The line under a tab](../../CONTEXT.md#the-line-under-a-tab) in CONTEXT.md say where each script leans on the theme.
